"""Who may read a case's hidden facts (teacher view) and who may not (student view).

A full case holds every hidden value, the true diagnosis and the cover lines: anyone who can open it can
read the answers. So /api/cases/{id} and /api/engine/ground_truth are teacher-only.

Teacher = a request carrying the header ``X-Teacher-Key`` equal to the ``VIP_TEACHER_KEY`` environment
variable; when that variable is not set (local development) only requests from this machine count.
"""

from __future__ import annotations

import hmac
import os

from fastapi import HTTPException, Request

LOCAL = {"127.0.0.1", "::1", "localhost", "testclient"}


def is_teacher(request: Request) -> bool:
    key = os.environ.get("VIP_TEACHER_KEY", "")
    if key:
        return hmac.compare_digest(request.headers.get("x-teacher-key", ""), key)
    return (request.client.host if request.client else "") in LOCAL


def require_teacher(request: Request) -> None:
    if not is_teacher(request):
        raise HTTPException(403, "teacher access only")
