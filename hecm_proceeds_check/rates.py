from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Tuple

EIGHTH = Decimal("0.125")
TABLE_LOW = Decimal("3.000")
TABLE_HIGH = Decimal("18.875")
CUTOFF_DAYS = 183


def round_eighth(rate: Decimal) -> Decimal:
    """Round to the nearest 1/8 point, a tie going up (the declared half_up rule)."""
    return (rate / EIGHTH).quantize(Decimal(1), rounding=ROUND_HALF_UP) * EIGHTH


def on_grid(rate: Decimal) -> bool:
    return rate % EIGHTH == 0


def birthday(born: date, year: int) -> date:
    """The birthday in a year; 29 February falls on 1 March in a common year."""
    try:
        return date(year, born.month, born.day)
    except ValueError:
        return date(year, 3, 1)


def age_at(born: date, closing: date) -> Tuple[int, int, int]:
    """Return completed years, days to the next birthday, and the age the table uses."""
    years = closing.year - born.year
    if birthday(born, closing.year) > closing:
        years -= 1
    days = (birthday(born, born.year + years + 1) - closing).days
    return years, days, years + 1 if days < CUTOFF_DAYS else years
