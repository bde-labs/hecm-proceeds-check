import os
from decimal import Decimal
from typing import Any, Dict, Tuple

from .model import DIGITS, InputError, check_keys, fail, number, read_json


def _table_root() -> str:
    parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.isfile(os.path.join(parent, "limits.json")):
        return parent
    return os.path.dirname(os.path.abspath(__file__))


ROOT = _table_root()
LIMIT_KEYS = ("mca", "source", "confirmed")
Limit = Tuple[Decimal, str, bool]


class Tables:
    def __init__(self) -> None:
        self.limits: Dict[int, Limit] = {}
        self.factors: Dict[Tuple[int, Decimal], Decimal] = {}


def read_limits(path: str, tables: Tables) -> None:
    raw = read_json(path)
    if not isinstance(raw, dict) or not raw:
        raise fail(path, "must be an object of year rows")
    for key, row in raw.items():
        if len(key) != 4 or any(ch not in DIGITS for ch in key):
            raise fail(path, "year keys must be four digits")
        item = check_keys(path, row, LIMIT_KEYS, "limit row " + key)
        source, confirmed = item["source"], item["confirmed"]
        if not isinstance(source, str) or not 1 <= len(source) <= 200 or not source.isprintable() or not source.isascii():
            raise fail(path, "source must be short printable ASCII text")
        if type(confirmed) is not bool:
            raise fail(path, "confirmed must be true or false")
        tables.limits[int(key)] = (number(path, item["mca"], "mca"), source, confirmed)


def read_factors(path: str, tables: Tables) -> None:
    try:
        with open(path, "rb") as handle:
            text = handle.read(1000001).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise fail(path, "cannot read file")
    lines = text.split(chr(10))
    if lines[0] != "age,rate,factor":
        raise fail(path, "first line must be age,rate,factor")
    for line in lines[1:]:
        if line == "":
            continue
        parts = line.split(",")
        if len(parts) != 3 or not parts[0].isdigit() or len(parts[0]) > 3:
            raise fail(path, "bad row: " + line[:40])
        key = (int(parts[0]), number(path, parts[1], "rate"))
        if key in tables.factors:
            raise fail(path, "duplicate row for age %d rate %s" % (key[0], key[1]))
        tables.factors[key] = number(path, parts[2], "factor")


def load_tables(root: str = ROOT) -> Tables:
    tables = Tables()
    read_limits(os.path.join(root, "limits.json"), tables)
    read_factors(os.path.join(root, "plf_excerpt.csv"), tables)
    return tables
