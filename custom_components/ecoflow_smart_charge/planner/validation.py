"""Strict scalar/time predicates shared by the pure core."""

from datetime import datetime
from math import isfinite
from typing import TypeGuard


def number(value: object) -> TypeGuard[float]:
    return isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value)


def aware(value: object) -> TypeGuard[datetime]:
    return (
        isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None
    )
