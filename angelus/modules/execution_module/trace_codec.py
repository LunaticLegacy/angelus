"""Version-locked trace content media types and canonical JSON encoding."""
from __future__ import annotations

import hashlib
import json

JSON = "application/json"
TEXT = "text/plain;charset=utf-8"
MAX_CONTENT = 128 * 1024 * 1024
REQUEST_NODE_DOMAIN = b"angelus.trace.request-node.v1\0"


def request_node_id(section: str, parent_id: str | None, content_id: str) -> str:
    """Return the content-addressed identity of one request-prefix node."""
    raw = (
        REQUEST_NODE_DOMAIN
        + section.encode("ascii")
        + b"\0"
        + (parent_id or "").encode("ascii")
        + b"\0"
        + content_id.encode("ascii")
    )
    return hashlib.sha256(raw).hexdigest()


def canonical(value: object) -> bytes:
    """Encode compact UTF-8 JSON with ordered arrays and sorted object keys.

    NaN, infinity and unsupported Python objects raise instead of being silently
    stringified. Encoding is shared by content hashes and event fingerprints.
    """
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
