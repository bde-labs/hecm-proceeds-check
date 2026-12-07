from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from .model import check_keys, fail, number, parse_date, read_json, whole

TOP_KEYS = ("case_number_date", "closing_date", "program", "rate_type", "appraised_values", "sales_price", "youngest",
            "index_rate", "margin", "note_rate", "round_expected_rate", "tie_rule", "mandatory_obligations",
            "origination_fee", "set_asides", "loc_balance", "loc_months", "stated")
YOUNGEST_KEYS = ("birth_date", "role")
MO_KEYS = ("other_closing_costs", "lien_payoff", "purchase_price_due")
SET_ASIDE_KEYS = ("lesa_beyond_year1", "servicing_fee")
STATED_KEYS = ("mca", "expected_rate", "plf", "principal_limit", "imip", "max_origination_fee",
               "initial_disbursement_limit", "loc_after_months")


class Quote:
    def __init__(self, path: str) -> None:
        self.path = path
        self.case_date = date(2000, 1, 1)
        self.closing = date(2000, 1, 1)
        self.program = "traditional"
        self.rate_type = "adjustable"
        self.values: List[Decimal] = []
        self.sales_price: Optional[Decimal] = None
        self.born = date(1950, 1, 1)
        self.role = "borrower"
        self.index_rate: Optional[Decimal] = None
        self.margin: Optional[Decimal] = None
        self.note_rate = Decimal(0)
        self.round_rate = False
        self.other_costs = Decimal(0)
        self.lien = Decimal(0)
        self.purchase_due = Decimal(0)
        self.fee = Decimal(0)
        self.lesa = Decimal(0)
        self.servicing = Decimal(0)
        self.loc_balance: Optional[Decimal] = None
        self.loc_months = 0
        self.stated: Dict[str, Optional[Decimal]] = {}


def maybe_number(path: str, value: Any, what: str) -> Optional[Decimal]:
    return None if value is None else number(path, value, what)


def parse_quote(path: str, obj: Any) -> Quote:
    data = check_keys(path, obj, TOP_KEYS, "the file")
    q = Quote(path)
    q.case_date = parse_date(path, data["case_number_date"], "case_number_date")
    q.closing = parse_date(path, data["closing_date"], "closing_date")
    if q.closing < q.case_date:
        raise fail(path, "closing_date is before case_number_date")
    if data["program"] not in ("traditional", "purchase"):
        raise fail(path, "unknown program")
    q.program = data["program"]
    if data["rate_type"] not in ("adjustable", "fixed"):
        raise fail(path, "rate_type must be adjustable or fixed")
    q.rate_type = data["rate_type"]
    vals = data["appraised_values"]
    if not isinstance(vals, list) or not 1 <= len(vals) <= 2:
        raise fail(path, "appraised_values must list one or two values")
    q.values = [number(path, v, "appraised value") for v in vals]
    q.sales_price = maybe_number(path, data["sales_price"], "sales_price")
    if (q.program == "purchase") != (q.sales_price is not None):
        raise fail(path, "sales_price is required for purchase and must be null otherwise")
    young = check_keys(path, data["youngest"], YOUNGEST_KEYS, "youngest")
    q.born = parse_date(path, young["birth_date"], "birth_date")
    if q.born > q.closing:
        raise fail(path, "birth_date is after closing_date")
    if young["role"] not in ("borrower", "eligible_nbs"):
        raise fail(path, "role must be borrower or eligible_nbs")
    q.role = young["role"]
    q.index_rate = maybe_number(path, data["index_rate"], "index_rate")
    q.margin = maybe_number(path, data["margin"], "margin")
    if (q.rate_type == "adjustable") != (q.index_rate is not None and q.margin is not None):
        raise fail(path, "index_rate and margin are required for adjustable and must be null for fixed")
    q.note_rate = number(path, data["note_rate"], "note_rate")
    if type(data["round_expected_rate"]) is not bool:
        raise fail(path, "round_expected_rate must be true or false")
    q.round_rate = data["round_expected_rate"]
    if data["tie_rule"] != "half_up":
        raise fail(path, "tie_rule must be half_up")
    mo = check_keys(path, data["mandatory_obligations"], MO_KEYS, "mandatory_obligations")
    q.other_costs = number(path, mo["other_closing_costs"], "other_closing_costs")
    q.lien = number(path, mo["lien_payoff"], "lien_payoff")
    q.purchase_due = number(path, mo["purchase_price_due"], "purchase_price_due")
    q.fee = number(path, data["origination_fee"], "origination_fee")
    sa = check_keys(path, data["set_asides"], SET_ASIDE_KEYS, "set_asides")
    q.lesa = number(path, sa["lesa_beyond_year1"], "lesa_beyond_year1")
    q.servicing = number(path, sa["servicing_fee"], "servicing_fee")
    q.loc_balance = maybe_number(path, data["loc_balance"], "loc_balance")
    if (q.loc_balance is None) != (data["loc_months"] is None):
        raise fail(path, "loc_balance and loc_months must both be set or both be null")
    if q.loc_balance is not None:
        q.loc_months = whole(path, data["loc_months"], "loc_months", 0, 360)
    if data["stated"] is not None:
        st = check_keys(path, data["stated"], STATED_KEYS, "stated")
        q.stated = {k: maybe_number(path, st[k], "stated " + k) for k in STATED_KEYS}
        if q.loc_balance is None and q.stated["loc_after_months"] is not None:
            raise fail(path, "stated loc_after_months needs loc_balance and loc_months")
    return q


def load_quote(path: str) -> Quote:
    return parse_quote(path, read_json(path))
