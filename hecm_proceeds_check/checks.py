from decimal import Decimal
from typing import List, Optional, Tuple

from .load import Quote
from .model import Finding, InputError, fail, fmt, rnd
from .rates import TABLE_HIGH, TABLE_LOW, age_at, on_grid, round_eighth
from .tables import Tables

IMIP_RATE = Decimal("0.02")
FEE_FLOOR = Decimal(2500)
FEE_CAP = Decimal(6000)
FEE_BREAK = Decimal(200000)
SIXTY = Decimal("0.60")
TEN = Decimal("0.10")
HALF = Decimal("0.50")
ANNUAL_MIP = Decimal("0.50")


def same(stated: Optional[Decimal], expected: Decimal, places: int) -> bool:
    return stated is not None and rnd(stated, places) == rnd(expected, places)


def mca_for(q: Quote, tables: Tables) -> Tuple[Decimal, Decimal, int]:
    year = q.case_date.year
    if year not in tables.limits:
        raise fail(q.path, "no limit row for case-number year %d" % year)
    limit = tables.limits[year][0]
    parts = [min(q.values), limit]
    if q.sales_price is not None:
        parts.append(q.sales_price)
    return min(parts), limit, year


def fee_cap(mca: Decimal) -> Decimal:
    raw = IMIP_RATE * min(mca, FEE_BREAK) + Decimal("0.01") * max(Decimal(0), mca - FEE_BREAK)
    return rnd(min(FEE_CAP, max(FEE_FLOOR, raw)), 2)


def check_mca(q: Quote, tables: Tables, mca: Decimal, limit: Decimal, year: int) -> List[Finding]:
    out: List[Finding] = []
    sales = "" if q.sales_price is None else ", sales price %s" % fmt(q.sales_price, 2)
    out.append(Finding(q.path, "mca-limit", "info", "expected MCA %s: lowest appraisal %s%s, limit %s for case-number year %d" % (
        fmt(mca, 2), fmt(min(q.values), 2), sales, fmt(limit, 2), year)))
    if q.stated.get("mca") is not None and not same(q.stated["mca"], mca, 2):
        out.append(Finding(q.path, "mca-limit", "error", "stated MCA %s, expected %s" % (fmt(q.stated["mca"], 2), fmt(mca, 2))))
    if not tables.limits[year][2]:
        out.append(Finding(q.path, "mca-limit", "warn", "the %d limit is marked unconfirmed (%s)" % (year, tables.limits[year][1])))
    if q.closing.year != year:
        out.append(Finding(q.path, "mca-limit", "warn", "case number year %d and closing year %d differ; the CFR text keys the limit to closing and the HUD letters to the case number date; this check uses %d" % (
            year, q.closing.year, year)))
    return out


def rate_for(q: Quote, rounded: bool) -> Decimal:
    raw = q.note_rate if q.rate_type == "fixed" else (q.index_rate or Decimal(0)) + (q.margin or Decimal(0))
    rate = round_eighth(raw) if rounded else raw
    if not on_grid(rate):
        raise fail(q.path, "expected rate %s is not a table column and rounding is off" % raw)
    if rate < TABLE_LOW:
        raise fail(q.path, "expected rate %s is below the 3.000 minimum of the factor table" % fmt(rate, 3))
    if rate > TABLE_HIGH:
        raise fail(q.path, "expected rate %s is above the 18.875 maximum of the factor table" % fmt(rate, 3))
    return rate


def factor_for(q: Quote, tables: Tables, age: int, rate: Decimal, completed: Optional[int] = None) -> Decimal:
    elig_age = age if completed is None else completed
    if elig_age < 62 and q.role == "borrower":
        raise fail(q.path, "a borrower must be at least 62 for the table (age %d)" % elig_age)
    key = (age, rate)
    if key not in tables.factors:
        raise fail(q.path, "factor row missing from the excerpt for age %d and rate %s" % (age, fmt(rate, 3)))
    return tables.factors[key]


def check_plf(q: Quote, tables: Tables, mca: Decimal) -> Tuple[List[Finding], Decimal]:
    out: List[Finding] = []
    rate = rate_for(q, q.round_rate)
    years, days, used = age_at(q.born, q.closing)
    factor = factor_for(q, tables, used, rate, years)
    pl = rnd(mca * factor, 2)
    out.append(Finding(q.path, "plf-lookup", "info", "expected rate %s, age %d (completed %d, next birthday in %d days), factor %s, principal limit %s" % (
        fmt(rate, 3), used, years, days, fmt(factor, 3), fmt(pl, 2))))
    st = q.stated
    if st.get("expected_rate") is not None and not same(st["expected_rate"], rate, 3):
        out.append(Finding(q.path, "plf-lookup", "error", "stated expected rate %s, expected %s" % (fmt(st["expected_rate"], 3), fmt(rate, 3))))
    bad_plf = st.get("plf") is not None and not same(st["plf"], factor, 3)
    if bad_plf:
        out.append(Finding(q.path, "plf-lookup", "error", "stated factor %s, expected %s" % (fmt(st["plf"], 3), fmt(factor, 3))))
    bad_pl = st.get("principal_limit") is not None and not same(st["principal_limit"], pl, 2)
    if bad_pl:
        out.append(Finding(q.path, "plf-lookup", "error", "stated principal limit %s, expected %s" % (fmt(st["principal_limit"], 2), fmt(pl, 2))))
    if bad_plf or bad_pl:
        out.extend(other_choices(q, tables, mca, rate, used, years, bad_plf, bad_pl))
    return out, pl


def other_choices(
    q: Quote,
    tables: Tables,
    mca: Decimal,
    rate: Decimal,
    used: int,
    years: int,
    bad_plf: bool = True,
    bad_pl: bool = True,
) -> List[Finding]:
    out: List[Finding] = []
    seen = {(rate, used)}
    for rounded, rlabel in ((True, "rate rounded to 1/8"), (False, "rate not rounded")):
        try:
            alt_rate = rate_for(q, rounded)
        except InputError:
            continue
        for age, alabel in ((used, "the 183-day rule"), (years, "completed years")):
            factor = tables.factors.get((age, alt_rate))
            if (alt_rate, age) in seen or factor is None:
                continue
            seen.add((alt_rate, age))
            hit = (
                (bad_plf and same(q.stated.get("plf"), factor, 3))
                or (bad_pl and same(q.stated.get("principal_limit"), mca * factor, 2))
            )
            if hit:
                out.append(Finding(q.path, "plf-lookup", "info", "the stated figure matches %s at %s with age %d (%s)" % (
                    rlabel, fmt(alt_rate, 3), age, alabel)))
    return out


def check_upfront(q: Quote, mca: Decimal, pl: Decimal) -> Tuple[List[Finding], Decimal]:
    out: List[Finding] = []
    imip = rnd(IMIP_RATE * mca, 2)
    cap = fee_cap(mca)
    out.append(Finding(q.path, "upfront-costs", "info", "expected IMIP %s (2%% of MCA), origination fee cap %s" % (fmt(imip, 2), fmt(cap, 2))))
    st = q.stated.get("imip")
    if st is not None and not same(st, imip, 2):
        out.append(Finding(q.path, "upfront-costs", "error", "stated IMIP %s, expected %s" % (fmt(st, 2), fmt(imip, 2))))
        if same(st, IMIP_RATE * pl, 2):
            out.append(Finding(q.path, "upfront-costs", "info", "the stated IMIP is 2% of the principal limit; ML 2017-12 bases it on the MCA, although 24 CFR 206.105(c) still describes the older disbursement-based premium"))
    if q.fee > cap:
        out.append(Finding(q.path, "upfront-costs", "error", "origination fee %s exceeds the cap %s" % (fmt(q.fee, 2), fmt(cap, 2))))
    st = q.stated.get("max_origination_fee")
    if st is not None and not same(st, cap, 2):
        out.append(Finding(q.path, "upfront-costs", "error", "stated maximum origination fee %s, expected %s" % (fmt(st, 2), fmt(cap, 2))))
    return out, imip


def check_first_year(q: Quote, pl: Decimal, imip: Decimal) -> List[Finding]:
    out: List[Finding] = []
    mo = imip + q.fee + q.other_costs + q.lien + q.purchase_due
    idl = rnd(min(max(SIXTY * pl, mo + TEN * pl), pl - q.lesa - q.servicing), 2)
    out.append(Finding(q.path, "first-year-limit", "info", "mandatory obligations %s, expected initial disbursement limit %s" % (fmt(mo, 2), fmt(idl, 2))))
    if mo > HALF * pl:
        out.append(Finding(q.path, "first-year-limit", "info", "mandatory obligations exceed 50%% of the principal limit %s, so the 10%% rule governs" % fmt(pl, 2)))
    st = q.stated.get("initial_disbursement_limit")
    if st is not None and not same(st, idl, 2):
        out.append(Finding(q.path, "first-year-limit", "error", "stated initial disbursement limit %s, expected %s" % (fmt(st, 2), fmt(idl, 2))))
    return out


def loc_after(balance: Decimal, note_rate: Decimal, months: int) -> Decimal:
    return rnd(balance * (1 + (note_rate + ANNUAL_MIP) / 1200) ** months, 2)


def check_loc(q: Quote) -> List[Finding]:
    if q.loc_balance is None:
        return []
    out: List[Finding] = []
    value = loc_after(q.loc_balance, q.note_rate, q.loc_months)
    out.append(Finding(q.path, "loc-growth", "info", "expected line of credit %s after %d months at (note rate %s + 0.50) / 12 per month" % (
        fmt(value, 2), q.loc_months, fmt(q.note_rate, 3))))
    st = q.stated.get("loc_after_months")
    if st is not None and not same(st, value, 2):
        out.append(Finding(q.path, "loc-growth", "error", "stated line of credit %s, expected %s" % (fmt(st, 2), fmt(value, 2))))
    return out


def audit(q: Quote, tables: Tables) -> List[Finding]:
    mca, limit, year = mca_for(q, tables)
    out = check_mca(q, tables, mca, limit, year)
    plf, pl = check_plf(q, tables, mca)
    upfront, imip = check_upfront(q, mca, pl)
    return out + plf + upfront + check_first_year(q, pl, imip) + check_loc(q)
