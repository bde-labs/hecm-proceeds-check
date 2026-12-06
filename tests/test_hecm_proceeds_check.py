import contextlib
import io
import os
import unittest
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from hecm_proceeds_check.checks import audit, fee_cap, loc_after
from hecm_proceeds_check.cli import main
from hecm_proceeds_check.load import Quote, parse_quote
from hecm_proceeds_check.model import Finding, InputError, fmt
from hecm_proceeds_check.rates import age_at
from hecm_proceeds_check.tables import load_tables

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "samples")
TABLES = load_tables()


def base(**over: Any) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "case_number_date": "2026-03-02", "closing_date": "2026-06-10", "program": "traditional",
        "rate_type": "adjustable", "appraised_values": ["500000"], "sales_price": None,
        "youngest": {"birth_date": "1956-03-15", "role": "borrower"}, "index_rate": "4.20", "margin": "1.50",
        "note_rate": "6.00", "round_expected_rate": True, "tie_rule": "half_up",
        "mandatory_obligations": {"other_closing_costs": "4000", "lien_payoff": "50000", "purchase_price_due": "0"},
        "origination_fee": "6000", "set_asides": {"lesa_beyond_year1": "0", "servicing_fee": "0"},
        "loc_balance": None, "loc_months": None, "stated": None}
    data.update(over)
    return data


def quote(**over: Any) -> Quote:
    return parse_quote("t.json", base(**over))


def run(**over: Any) -> List[Finding]:
    return audit(quote(**over), TABLES)


def stated(**kw: Optional[str]) -> Dict[str, Optional[str]]:
    out: Dict[str, Optional[str]] = {"mca": None, "expected_rate": None, "plf": None, "principal_limit": None,
                                      "imip": None, "max_origination_fee": None,
                                      "initial_disbursement_limit": None, "loc_after_months": None}
    out.update(kw)
    return out


def has(found: List[Finding], check: str, severity: str, part: str) -> bool:
    return any(f.check == check and f.severity == severity and part in f.message for f in found)


def cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> str:
    return os.path.join(SAMPLES, name)


class HecmTests(unittest.TestCase):
    def test_mca_2026_limit_and_two_appraisals(self) -> None:
        self.assertTrue(has(run(appraised_values=["1500000"]), "mca-limit", "info", "expected MCA 1249125.00"))
        self.assertTrue(has(run(appraised_values=["510000", "500000"]), "mca-limit", "info", "expected MCA 500000.00"))
        found = run(appraised_values=["1500000"], stated=stated(mca="1500000"))
        self.assertTrue(has(found, "mca-limit", "error", "stated MCA 1500000.00, expected 1249125.00"))

    def test_mca_2027_unconfirmed_warns(self) -> None:
        found = run(appraised_values=["1500000"], case_number_date="2027-01-15", closing_date="2027-03-01")
        self.assertTrue(has(found, "mca-limit", "info", "expected MCA 1283100.00"))
        self.assertTrue(has(found, "mca-limit", "warn", "unconfirmed"))

    def test_case_number_vs_closing_year_warns(self) -> None:
        found = run(case_number_date="2026-12-20", closing_date="2027-02-10")
        self.assertTrue(has(found, "mca-limit", "warn", "case number year 2026 and closing year 2027 differ"))
        self.assertFalse(has(run(), "mca-limit", "warn", "differ"))

    def test_plf_age70_rate_5_75(self) -> None:
        found = run(stated=stated(expected_rate="5.750", plf="0.427", principal_limit="213500"))
        self.assertTrue(has(found, "plf-lookup", "info", "expected rate 5.750, age 70"))
        self.assertTrue(has(found, "plf-lookup", "info", "factor 0.427, principal limit 213500.00"))
        self.assertEqual(len([f for f in found if f.severity == "error"]), 0)
        self.assertTrue(has(run(stated=stated(plf="0.433")), "plf-lookup", "error", "stated factor 0.433"))

    def test_rounding_off_rejects_off_grid_rate(self) -> None:
        with self.assertRaises(InputError) as caught:
            run(round_expected_rate=False)
        self.assertIn("5.70 is not a table column", str(caught.exception))
        self.assertTrue(has(run(round_expected_rate=False, margin="1.55"), "plf-lookup", "info", "expected rate 5.750"))

    def test_183_day_age_rule(self) -> None:
        born = date(1956, 12, 1)
        self.assertEqual(age_at(born, date(2026, 6, 1)), (69, 183, 69))
        self.assertEqual(age_at(born, date(2026, 6, 2)), (69, 182, 70))
        self.assertEqual(age_at(born, date(2026, 12, 1)), (70, 365, 70))
        found = run(youngest={"birth_date": "1956-12-01", "role": "borrower"}, stated=stated(plf="0.422"))
        self.assertTrue(has(found, "plf-lookup", "error", "stated factor 0.422, expected 0.427"))
        self.assertTrue(has(found, "plf-lookup", "info", "age 69 (completed years)"))

    def test_alternative_principal_limit_checked_when_plf_also_stated(self) -> None:
        found = run(
            youngest={"birth_date": "1956-12-01", "role": "borrower"},
            stated=stated(plf="0.427", principal_limit="211000"),
        )
        self.assertFalse(has(found, "plf-lookup", "error", "stated factor"))
        self.assertTrue(has(found, "plf-lookup", "error", "stated principal limit 211000.00, expected 213500.00"))
        self.assertTrue(has(found, "plf-lookup", "info", "age 69 (completed years)"))
        both_wrong = run(
            youngest={"birth_date": "1956-12-01", "role": "borrower"},
            stated=stated(plf="0.422", principal_limit="211000"),
        )
        matches = [f for f in both_wrong if f.check == "plf-lookup" and f.severity == "info" and "age 69 (completed years)" in f.message]
        self.assertEqual(len(matches), 1)

    def test_borrower_under_62_rejected_even_when_rounded_table_age_is_62(self) -> None:
        with self.assertRaises(InputError) as caught:
            run(youngest={"birth_date": "1964-12-01", "role": "borrower"})
        self.assertIn("at least 62", str(caught.exception))
        self.assertIn("age 61", str(caught.exception))
        # An eligible non-borrowing spouse under 62 may still look up the rounded table age.
        nbs = run(youngest={"birth_date": "1964-12-01", "role": "eligible_nbs"})
        self.assertTrue(has(nbs, "plf-lookup", "info", "age 62 (completed 61"))
        self.assertTrue(has(nbs, "plf-lookup", "info", "principal limit 185000.00"))
        # A borrower who has completed age 62 on closing day is accepted.
        ok = run(youngest={"birth_date": "1964-06-10", "role": "borrower"})
        self.assertTrue(has(ok, "plf-lookup", "info", "age 62 (completed 62"))
        self.assertTrue(has(ok, "plf-lookup", "info", "principal limit 185000.00"))

    def test_origination_fee_cap_edges(self) -> None:
        expected = {"100000": "2500.00", "150000": "3000.00", "300000": "5000.00", "400000": "6000.00", "1249125": "6000.00"}
        for mca, cap in expected.items():
            self.assertEqual(fmt(fee_cap(Decimal(mca)), 2), cap)
        self.assertTrue(has(run(origination_fee="6001"), "upfront-costs", "error", "exceeds the cap 6000.00"))

    def test_imip_two_percent_of_mca_not_pl(self) -> None:
        self.assertTrue(has(run(), "upfront-costs", "info", "expected IMIP 10000.00"))
        found = run(stated=stated(imip="4270"))
        self.assertTrue(has(found, "upfront-costs", "error", "stated IMIP 4270.00, expected 10000.00"))
        self.assertTrue(has(found, "upfront-costs", "info", "2% of the principal limit"))

    def test_idl_sixty_percent(self) -> None:
        found = run(stated=stated(initial_disbursement_limit="128100"))
        self.assertTrue(has(found, "first-year-limit", "info", "mandatory obligations 70000.00, expected initial disbursement limit 128100.00"))
        self.assertEqual(len([f for f in found if f.severity == "error"]), 0)
        self.assertFalse(has(found, "first-year-limit", "info", "10% rule"))

    def test_idl_ten_percent_rule(self) -> None:
        mo = {"other_closing_costs": "4000", "lien_payoff": "120000", "purchase_price_due": "0"}
        found = run(mandatory_obligations=mo)
        self.assertTrue(has(found, "first-year-limit", "info", "mandatory obligations 140000.00, expected initial disbursement limit 161350.00"))
        self.assertTrue(has(found, "first-year-limit", "info", "10% rule governs"))
        self.assertTrue(has(run(mandatory_obligations=mo, stated=stated(initial_disbursement_limit="128100")), "first-year-limit", "error", "expected 161350.00"))

    def test_loc_growth_12_months(self) -> None:
        self.assertEqual(fmt(loc_after(Decimal("100000"), Decimal("6.00"), 12), 2), "106697.19")
        found = run(loc_balance="100000", loc_months=12, stated=stated(loc_after_months="106697.18"))
        self.assertTrue(has(found, "loc-growth", "error", "stated line of credit 106697.18, expected 106697.19"))

    def test_rate_below_table_exit_2(self) -> None:
        with self.assertRaises(InputError) as caught:
            run(rate_type="fixed", index_rate=None, margin=None, note_rate="2.75", round_expected_rate=False)
        self.assertIn("below the 3.000 minimum", str(caught.exception))
        code, out, err = cli([sample("bad_rate.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("below the 3.000 minimum", err)

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = cli([sample("ok_arm_traditional.json"), sample("ok_fixed_purchase.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("files: 2, errors: 0, warnings: 0", out)
        self.assertEqual(cli([])[0], 2)

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = cli([sample("bad_quote.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("files: 1, errors: 8, warnings: 1", out)


if __name__ == "__main__":
    unittest.main()
