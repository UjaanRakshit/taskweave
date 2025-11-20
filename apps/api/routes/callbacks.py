"""Public callback endpoint that resumes a parked Webhook task.

This is the only mutating endpoint with no session/API-key auth: the unguessable,
single-use, expiring token in the URL is the credential. Treat it carefully.
"""

from __future__ import annotations

from typing import Any

from common.errors import ConflictError, NotFoundError
from db.execution import resume_callback
from db.session import get_db
from fastapi import APIRouter, Body, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/callbacks", tags=["callbacks"])


@router.post("/{token}")
def consume_callback(
    token: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
) -> JSONResponse:
    result = resume_callback(db, token=token, payload=payload)
    if result == "not_found":
        raise NotFoundError("unknown callback token")
    if result == "expired":
        raise ConflictError("callback token has expired")
    if result == "consumed":
        raise ConflictError("callback token has already been used")
    return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ok"})
