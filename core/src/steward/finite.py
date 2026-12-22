# SPDX-License-Identifier: AGPL-3.0-or-later
"""NaN and the infinities in JSON: Python writes them, PostgreSQL refuses them, and one such
number would take the whole write with it."""

import json
import logging
import math
from typing import Any

log = logging.getLogger(__name__)


def is_finite(value: Any) -> bool:
    """No NaN and no infinity anywhere in a value made of JSON types."""
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(is_finite(v) for v in value.values())
    if isinstance(value, list | tuple):
        return all(is_finite(v) for v in value)
    return True


def _cleaned(value: Any) -> Any:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _cleaned(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_cleaned(v) for v in value]
    return value


def dumps(value: Any) -> str:
    """JSON for the database: a number it cannot keep becomes null, with a warning."""
    if not is_finite(value):
        log.warning("NaN or infinity in a JSON value, null written instead", stack_info=True)
        value = _cleaned(value)
    return json.dumps(value, allow_nan=False)
