"""Cursor pagination for every list endpoint (issue #22).

Lists are ordered newest first by (created_at, id). The cursor encodes the last
item of a page, so new items added at the top never shift the next page. A page
returns {"items": [...], "next_cursor": "..." | null}; null means the last page.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from typing import Optional, TypeVar
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.orm import Query

from .errors import ApiError

DEFAULT_LIMIT = 50
MAX_LIMIT = 100

T = TypeVar("T")


def _encode(created_at: datetime, item_id: UUID) -> str:
    raw = f"{created_at.isoformat()}|{item_id}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode(cursor: str) -> tuple[datetime, UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        ts, item_id = raw.split("|", 1)
        return datetime.fromisoformat(ts), UUID(item_id)
    except (binascii.Error, ValueError, UnicodeDecodeError):
        raise ApiError(400, "invalid_cursor", "The cursor is not valid. Start again from the first page.")


def clamp_limit(limit: int) -> int:
    return max(1, min(limit, MAX_LIMIT))


def paginate(query: Query, model, cursor: Optional[str], limit: int) -> tuple[list, Optional[str]]:
    """Return (items, next_cursor) for a query on `model` (must have created_at and id)."""
    limit = clamp_limit(limit)
    query = query.order_by(model.created_at.desc(), model.id.desc())
    if cursor:
        after_ts, after_id = _decode(cursor)
        query = query.filter(or_(
            model.created_at < after_ts,
            and_(model.created_at == after_ts, model.id < after_id),
        ))
    rows = query.limit(limit + 1).all()
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = _encode(items[-1].created_at, items[-1].id) if has_more and items else None
    return items, next_cursor
