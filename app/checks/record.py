"""Open a catalogue warning once. Unknown codes are not invented."""
from sqlmodel import select

from app.content import get_content
from app.models import Event, LoanWarning


def warning_spec(code):
    for item in get_content().warnings['warnings']:
        if item['id'] == code:
            return item
    return None


def record_warning(db, user_id, code):
    spec = warning_spec(code)
    if spec is None:
        return None
    existing = db.exec(
        select(LoanWarning).where(
            LoanWarning.user_id == user_id,
            LoanWarning.code == code,
            LoanWarning.status == 'open',
        )
    ).first()
    if existing is not None:
        return existing
    row = LoanWarning(
        user_id=user_id, code=code, bucket=spec['bucket'], where=spec.get('where'), status='open',
    )
    db.add(row)
    db.add(Event(user_id=user_id, name='warning_raised', value=code))
    return row
