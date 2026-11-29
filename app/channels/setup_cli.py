"""Lane 0 setup steps against the real WhatsApp Cloud API. Run from the repository folder:

    python -m app.channels.setup_cli check
    python -m app.channels.setup_cli register            (PIN from WHATSAPP_REGISTRATION_PIN)
    python -m app.channels.setup_cli subscribe
    python -m app.channels.setup_cli gen-flow-keys --out D:/secrets/udyamvani
    python -m app.channels.setup_cli upload-flow-key --public D:/secrets/udyamvani/flow_public.pem
    python -m app.channels.setup_cli create-flow --endpoint https://<host>/flows/endpoint
    python -m app.channels.setup_cli update-flow --id <FLOW_ID> [--endpoint https://<host>/flows/endpoint]
    python -m app.channels.setup_cli send-flow --to 91XXXXXXXXXX --lang hi [--id <FLOW_ID>]
    python -m app.channels.setup_cli send-picker --to 91XXXXXXXXXX

Reads WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_BUSINESS_ACCOUNT_ID and the
Flow settings from .env or the environment. Prints ids and Meta's answers, never the token.
Keys are written only outside the repository.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.channels.flows import flow_json, generate_key_pair, missing_flow_messages
from app.channels.meta import GraphClient, MetaApiError, MetaChannel
from app.channels.send_queue import SendQueue
from app.channels.settings import get_lane_settings
from app.config import get_settings

REPO = Path(__file__).resolve().parents[2]
FLOW_NAME = "udyamvani_bank_pdf_password"


def _graph() -> GraphClient:
    settings = get_settings()
    missing = [
        name
        for name, value in (
            ("WHATSAPP_ACCESS_TOKEN", settings.whatsapp_access_token),
            ("WHATSAPP_PHONE_NUMBER_ID", settings.whatsapp_phone_number_id),
            ("WHATSAPP_BUSINESS_ACCOUNT_ID", settings.whatsapp_business_account_id),
        )
        if not value
    ]
    if missing:
        sys.exit(f"Set {', '.join(missing)} first.")
    return GraphClient(settings)


def _show(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def check(_: argparse.Namespace) -> None:
    graph = _graph()
    fields = "display_phone_number,status,name_status,verified_name,code_verification_status,quality_rating"
    _show(graph.request("GET", f"/{graph.phone_number_id}", params={"fields": fields}))
    _show(graph.request("GET", f"/{graph.waba_id}/subscribed_apps"))


def register(args: argparse.Namespace) -> None:
    graph = _graph()
    pin = args.pin or get_lane_settings().whatsapp_registration_pin
    if not pin:
        sys.exit("Set WHATSAPP_REGISTRATION_PIN in .env first.")
    _show(graph.request("POST", f"/{graph.phone_number_id}/register",
                        json={"messaging_product": "whatsapp", "pin": pin}))
    _show(graph.request("GET", f"/{graph.phone_number_id}",
                        params={"fields": "display_phone_number,status,name_status,code_verification_status"}))


def subscribe(_: argparse.Namespace) -> None:
    graph = _graph()
    _show(graph.request("POST", f"/{graph.waba_id}/subscribed_apps"))


def gen_flow_keys(args: argparse.Namespace) -> None:
    out = Path(args.out).resolve()
    if out == REPO or REPO in out.parents:
        sys.exit("Write the keys outside the repository.")
    passphrase = get_lane_settings().flow_private_key_passphrase
    if not passphrase:
        sys.exit("Set FLOW_PRIVATE_KEY_PASSPHRASE first; the private key is written encrypted with it.")
    out.mkdir(parents=True, exist_ok=True)
    private_pem, public_pem = generate_key_pair(passphrase)
    (out / "flow_private.pem").write_bytes(private_pem)
    (out / "flow_public.pem").write_bytes(public_pem)
    print(f"Wrote {out / 'flow_private.pem'} and {out / 'flow_public.pem'}.")
    print(f"Set FLOW_PRIVATE_KEY={(out / 'flow_private.pem').as_posix()} in .env (or paste the PEM on the host).")


def upload_flow_key(args: argparse.Namespace) -> None:
    graph = _graph()
    public_pem = Path(args.public).read_text(encoding="ascii")
    _show(graph.request("POST", f"/{graph.phone_number_id}/whatsapp_business_encryption",
                        data={"business_public_key": public_pem}))
    _show(graph.request("GET", f"/{graph.phone_number_id}/whatsapp_business_encryption"))


def _require_flow_messages() -> None:
    missing = missing_flow_messages()
    if missing:
        sys.exit("data/messages.json has no " + ", ".join(missing) + ". Ask Kriti for these messages first.")


def create_flow(args: argparse.Namespace) -> None:
    graph = _graph()
    body = {
        "name": FLOW_NAME,
        "categories": ["OTHER"],
        "flow_json": json.dumps(flow_json()),
        "endpoint_uri": args.endpoint,
    }
    result = graph.request("POST", f"/{graph.waba_id}/flows", json=body)
    _show(result)
    print(f"Set WHATSAPP_FLOW_ID_PDF_PASSWORD={result.get('id')} in .env. The Flow stays in draft until published.")


def update_flow(args: argparse.Namespace) -> None:
    graph = _graph()
    _show(graph.request("POST", f"/{args.id}/assets",
                        data={"name": "flow.json", "asset_type": "FLOW_JSON"},
                        files={"file": ("flow.json", json.dumps(flow_json()).encode(), "application/json")}))
    if args.endpoint:
        _show(graph.request("POST", f"/{args.id}", json={"endpoint_uri": args.endpoint}))
    _show(graph.request("GET", f"/{args.id}", params={"fields": "id,name,status,validation_errors,health_status"}))


def send_flow(args: argparse.Namespace) -> None:
    _require_flow_messages()
    flow_id = args.id or get_lane_settings().whatsapp_flow_id_pdf_password
    if not flow_id:
        sys.exit("Pass --id or set WHATSAPP_FLOW_ID_PDF_PASSWORD.")
    queue = SendQueue(threaded=False, spacing_seconds=0)
    channel = MetaChannel(queue=queue)
    channel.send_password_flow(args.to, args.lang, "setup_test", flow_id=flow_id, draft=True)
    _report(queue)


def send_picker(args: argparse.Namespace) -> None:
    from app.content import get_content

    queue = SendQueue(threaded=False, spacing_seconds=0)
    channel = MetaChannel(queue=queue)
    channel.send_message(args.to, get_content().message("language_ask", args.lang))
    _report(queue)


def _report(queue: SendQueue) -> None:
    for ticket in queue.tickets.values():
        print(f"{ticket.kind}: {ticket.status} {ticket.message_id or ''} {ticket.error_code or ''}".rstrip())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.channels.setup_cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check").set_defaults(run=check)
    p = commands.add_parser("register")
    p.add_argument("--pin", help="the 6-digit PIN; defaults to WHATSAPP_REGISTRATION_PIN")
    p.set_defaults(run=register)
    commands.add_parser("subscribe").set_defaults(run=subscribe)
    p = commands.add_parser("gen-flow-keys")
    p.add_argument("--out", required=True)
    p.set_defaults(run=gen_flow_keys)
    p = commands.add_parser("upload-flow-key")
    p.add_argument("--public", required=True)
    p.set_defaults(run=upload_flow_key)
    p = commands.add_parser("create-flow")
    p.add_argument("--endpoint", required=True)
    p.set_defaults(run=create_flow)
    p = commands.add_parser("update-flow")
    p.add_argument("--id", required=True)
    p.add_argument("--endpoint")
    p.set_defaults(run=update_flow)
    p = commands.add_parser("send-flow")
    p.add_argument("--to", required=True)
    p.add_argument("--lang", default="hi")
    p.add_argument("--id")
    p.set_defaults(run=send_flow)
    p = commands.add_parser("send-picker")
    p.add_argument("--to", required=True)
    p.add_argument("--lang", default="hi")
    p.set_defaults(run=send_picker)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except MetaApiError as exc:
        sys.exit(f"{exc}
{exc.detail}".strip())


if __name__ == "__main__":
    main()
