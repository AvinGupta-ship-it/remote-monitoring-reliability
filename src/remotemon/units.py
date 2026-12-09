"""Unit handling at the configuration boundary (Section 2.2 of the project manual).

Configuration values may be written as quantities with units (for example
``"72 hour"`` or ``"8.22e-7 1/hour"``). They are converted to the internal
convention (hours and per-hour rates) with :mod:`pint` when the configuration is
parsed; numerical kernels operate on plain floats in those units.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import pint


@lru_cache(maxsize=1)
def registry() -> pint.UnitRegistry:
    """Return the shared unit registry."""
    ureg = pint.UnitRegistry()
    ureg.define("demand = [demand]")
    return ureg


def to_hours(value: Any) -> float:
    """Convert a duration (number in hours, or a string with units) to hours."""
    if isinstance(value, bool):
        raise TypeError("boolean is not a duration")
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        q = registry().Quantity(value)
        if q.dimensionless:
            return float(q.magnitude)
        return float(q.to("hour").magnitude)
    raise TypeError(f"cannot interpret {value!r} as a duration")


def to_per_hour(value: Any) -> float:
    """Convert a rate (number per hour, or a string with units) to per hour."""
    if isinstance(value, bool):
        raise TypeError("boolean is not a rate")
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        q = registry().Quantity(value)
        if q.dimensionless:
            return float(q.magnitude)
        return float(q.to("1/hour").magnitude)
    raise TypeError(f"cannot interpret {value!r} as a rate")


def to_dimensionless(value: Any) -> float:
    """Convert a dimensionless quantity (probability, fraction) to a float."""
    if isinstance(value, bool):
        raise TypeError("boolean is not a quantity")
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        q = registry().Quantity(value)
        if not q.dimensionless:
            raise ValueError(f"{value!r} is not dimensionless")
        return float(q.magnitude)
    raise TypeError(f"cannot interpret {value!r} as a number")


HOURS_PER_DAY = 24.0
HOURS_PER_YEAR = 8760.0
