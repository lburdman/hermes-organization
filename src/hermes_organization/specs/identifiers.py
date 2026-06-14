from __future__ import annotations

import re
from datetime import date


SLUG_RE = re.compile(r"[^a-z0-9]+")
SPEC_ID_RE = re.compile(r"^SPEC-\d{8}-\d{3}-[a-z0-9]+(?:-[a-z0-9]+)*$")
REQUIREMENT_ID_RE = re.compile(r"^REQ-\d{3}$")
ACCEPTANCE_ID_RE = re.compile(r"^AC-\d{3}$")


def normalize_slug(text: str, max_length: int = 48) -> str:
    slug = SLUG_RE.sub("-", text.lower()).strip("-")
    slug = re.sub(r"-+", "-", slug)
    return slug[:max_length].strip("-") or "spec"


def build_spec_id(created_on: date, sequence: int, title: str) -> str:
    slug = normalize_slug(title, max_length=40)
    return f"SPEC-{created_on:%Y%m%d}-{sequence:03d}-{slug}"


def is_valid_spec_id(spec_id: str) -> bool:
    return bool(SPEC_ID_RE.match(spec_id))


def is_valid_requirement_id(req_id: str) -> bool:
    return bool(REQUIREMENT_ID_RE.match(req_id))


def is_valid_acceptance_id(ac_id: str) -> bool:
    return bool(ACCEPTANCE_ID_RE.match(ac_id))
