"""Step 3 tests. Run from the project folder:  python -m pytest -q"""
import pytest

from app import make_claims
from app.policies import get_policy, paid_invoice_numbers
from app.rules import check_claim

POLICY = {"policy_number": "P-1", "holder_name": "Ananya Rao", "vehicle_reg": "KA01AB1234",
          "cover_type": "comprehensive", "idv_inr": 520000, "deductible_inr": 1000,
          "start_date": "2026-03-01", "end_date": "2027-02-28"}
PAID = {"SGA/2026/0388"}
LIMIT = 50000


def good_claim(**changes) -> dict:
    claim = {"policy_number": "P-1", "policyholder_name": "Ananya Rao", "vehicle_reg_number": "KA 01 AB 1234",
             "incident_date": "2026-11-02", "incident_type": "accident", "report_date": "2026-11-03",
             "invoice_number": "SGA/2026/4412", "invoice_date": "2026-11-06",
             "line_items": [{"item": "Front bumper", "amount_inr": 8000}, {"item": "Labour", "amount_inr": 2000}],
             "subtotal_inr": 10000, "gst_inr": 1800, "invoice_total_inr": 11800, "fir_number": None}
    claim.update(changes)
    return claim


def check(claim, policy=POLICY):
    return check_claim(claim, policy, PAID, LIMIT)


def codes(result) -> set[str]:
    return {f["code"] for f in result["flags"]}


def test_clean_claim_is_fast_tracked():
    r = check(good_claim())
    assert r["decision"] == "fast_track" and r["flags"] == [] and r["payable_inr"] == 10800


def test_expired_policy_is_rejected():
    r = check(good_claim(), dict(POLICY, end_date="2026-10-31"))
    assert r["decision"] == "reject" and codes(r) == {"POLICY_NOT_ACTIVE"} and r["payable_inr"] == 0


def test_third_party_policy_does_not_cover_own_damage():
    r = check(good_claim(), dict(POLICY, cover_type="third_party", idv_inr=0, deductible_inr=0))
    assert r["decision"] == "reject" and codes(r) == {"NOT_COVERED"}


def test_number_plate_format_does_not_matter_but_a_different_vehicle_does():
    assert check(good_claim(vehicle_reg_number="ka-01-ab-1234"))["flags"] == []
    r = check(good_claim(vehicle_reg_number="KA01AB1284"))
    assert r["decision"] == "adjuster_review" and codes(r) == {"VEHICLE_MISMATCH"}


def test_someone_else_filled_the_form():
    assert codes(check(good_claim(policyholder_name="Kiran Rao"))) == {"NAME_MISMATCH"}


def test_invoice_that_does_not_add_up():
    assert codes(check(good_claim(invoice_total_inr=16800))) == {"INVOICE_MATH"}


def test_invoice_already_paid_before():
    assert codes(check(good_claim(invoice_number="sga/2026/0388"))) == {"DUPLICATE_INVOICE"}


def test_invoice_dated_before_the_incident():
    assert codes(check(good_claim(invoice_date="2026-10-20"))) == {"INVOICE_BEFORE_INCIDENT"}


def test_claim_reported_late():
    assert codes(check(good_claim(report_date="2026-12-20"))) == {"LATE_REPORT"}


def test_theft_without_police_report():
    r = check(good_claim(incident_type="theft", invoice_number=None, invoice_date=None, line_items=[],
                         subtotal_inr=None, gst_inr=None, invoice_total_inr=None))
    assert codes(r) == {"THEFT_CLAIM", "MISSING_FIR", "ABOVE_AUTO_LIMIT"} and r["payable_inr"] == 519000


def test_big_claim_goes_to_a_person():
    items = [{"item": "Airbag module", "amount_inr": 50000}, {"item": "Labour", "amount_inr": 10000}]
    r = check(good_claim(line_items=items, subtotal_inr=60000, gst_inr=10800, invoice_total_inr=70800))
    assert codes(r) == {"ABOVE_AUTO_LIMIT"} and r["payable_inr"] == 69800


def test_unknown_policy_goes_to_a_person():
    r = check(good_claim(policy_number="P-99999"), policy=None)
    assert r["decision"] == "adjuster_review" and codes(r) == {"POLICY_NOT_FOUND"}


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    db = folder / "policies.db"
    return make_claims.build(out_dir=folder / "claims", db_path=db), db


def test_answer_key_agrees_with_the_rules(sample):
    """For all 40 sample claims, the rules on the TRUE fields give the expected decision and flags."""
    claims, db = sample
    assert len(claims) == 40
    for c in claims:
        r = check_claim(c["fields"], get_policy(c["fields"]["policy_number"], db), paid_invoice_numbers(db), LIMIT)
        assert r["decision"] == c["expected_decision"], c["claim_id"]
        assert codes(r) == set(c["expected_flags"]), c["claim_id"]
