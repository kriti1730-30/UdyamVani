"""S4 Checks and warnings (02_USER_FLOW.md).

enter() is what the engine calls. Warnings come from app.checks.evaluate.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from app.engine.common import doc_name, find, labels

if TYPE_CHECKING:
    from app.engine.core import Turn
    from app.models import LoanWarning

_BUCKETS = ('fix', 'wait', 'inform')


def needs_filing(turn: Turn) -> bool:
    return not turn.data.get('itr_filed') and turn.profile.filed_itr_before is not True


def _say_warning(turn: Turn, warning: LoanWarning) -> None:
    entry = find(turn.content.warnings['warnings'], warning.code)
    where = doc_name(warning.where or '') or {'en': entry.get('where') or warning.where or '-'}
    template = turn.content.warnings['buckets'][warning.bucket]['message_template']
    values = {'why': labels(entry.get('why')), 'fix': labels(entry.get('fix'))}
    if template != 'warn_wait':
        values['where'] = where
    turn.say(template, **values)


def enter(turn: Turn) -> None:
    warnings = turn.sync_warnings()
    turn.say('checks_intro')
    if warnings:
        for warning in sorted(warnings, key=lambda item: _BUCKETS.index(item.bucket)):
            _say_warning(turn, warning)
    else:
        turn.say('all_clear')
    turn.go('S5' if needs_filing(turn) else 'S6')


def handle(turn: Turn) -> None:
    if turn.step is None:
        enter(turn)
        return
    enter(turn)
