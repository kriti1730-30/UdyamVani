"""Loader for data/*.json: questions, documents, business types, messages, warnings, rules, templates.

Every module reads data through get_content(); see app/content/loader.py.
"""

from app.content.loader import (
    DATA_DIR,
    FALLBACK_LANGUAGES,
    Button,
    Content,
    ListMenu,
    ListRow,
    Message,
    get_content,
)

__all__ = [
    "DATA_DIR",
    "FALLBACK_LANGUAGES",
    "Button",
    "Content",
    "ListMenu",
    "ListRow",
    "Message",
    "get_content",
]
