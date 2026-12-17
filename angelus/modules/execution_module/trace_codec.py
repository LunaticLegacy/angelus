"""Version-locked trace content media types and canonical JSON encoding."""
from __future__ import annotations

import json

JSON = "application/json"
TEXT = "text/plain;charset=utf-8"
MAX_CONTENT = 128 * 1024 * 1024


def canonical(value: object) -> bytes:
    """Encode compact UTF-8 JSON with ordered arrays and sorted object keys.

    NaN, infinity and unsupported Python objects raise instead of being silently
    stringified. Encoding is shared by content hashes and event fingerprints.
    """
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
