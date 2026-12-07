"""Step 3: DemoSure's claim rules. Plain Python, so every decision can be explained and tested.

The AI only reads the documents. These rules decide:
  any "reject" flag  -> reject (a person confirms before the customer is told)
  any "review" flag  -> adjuster_review
  no flags           -> fast_track
"""
from dataclasses import asdict, dataclass

from app import normalize as n

LATE_REPORT_DAYS = 30


@dataclass
class Flag:
    code: str
    severity: str  # "reject" or "review"
    message: str


def check_claim(claim: dict, policy: dict | None, paid_invoices: set[str], auto_limit: int) -> dict:
    flags: list[Flag] = []

    def flag(code: str, severity: str, message: str):
        flags.append(Flag(code, severity, message))

    incident = n.to_date(claim.get("incident_date"))
    reported = n.to_date(claim.get("report_date"))
    loss_type = n.text(claim.get("incident_type"))
    total = n.amount(claim.get("invoice_total_inr"))

    missing = [f for f in ("policy_number", "incident_date", "incident_type") if not claim.get(f)]
    if missing:
        flag("MISSING_DETAILS", "review", f"Could not read: {', '.join(missing)}")

    # 1. Policy checks
    if policy is None:
        flag("POLICY_NOT_FOUND", "review", f"No policy found for '{claim.get('policy_number')}'")
        return _result(flags, payable=0)

    start, end = n.to_date(policy["start_date"]), n.to_date(policy["end_date"])
    if incident and not start <= incident <= end:
        flag("POLICY_NOT_ACTIVE", "reject", f"Incident on {incident} is outside the policy period {start} to {end}")

    if policy["cover_type"] != "comprehensive":
        flag("NOT_COVERED", "reject", "Third-party-only policy: damage to your own vehicle and theft are not covered")

    if n.reg_number(claim.get("vehicle_reg_number")) != n.reg_number(policy["vehicle_reg"]):
        flag("VEHICLE_MISMATCH", "review",
             f"Vehicle {claim.get('vehicle_reg_number')} is not the insured vehicle {policy['vehicle_reg']}")

    if n.text(claim.get("policyholder_name")) != n.text(policy["holder_name"]):
        flag("NAME_MISMATCH", "review",
             f"Name on the form '{claim.get('policyholder_name')}' is not the policyholder '{policy['holder_name']}'")

    if incident and reported and (reported - incident).days > LATE_REPORT_DAYS:
        flag("LATE_REPORT", "review",
             f"Reported {(reported - incident).days} days after the incident (limit {LATE_REPORT_DAYS})")

    # 2. Document checks
    if loss_type == "theft":
        flag("THEFT_CLAIM", "review", "Theft claims always go to an investigator")
        if not claim.get("fir_number"):
            flag("MISSING_FIR", "review", "Theft claim without a police report (FIR)")
    elif total is None:
        flag("MISSING_INVOICE", "review", "No garage invoice found")
    else:
        items = sum(n.amount(i.get("amount_inr")) or 0 for i in claim.get("line_items") or [])
        subtotal, gst = n.amount(claim.get("subtotal_inr")), n.amount(claim.get("gst_inr"))
        if subtotal is None or gst is None or abs(items - subtotal) > 2 or abs(subtotal + gst - total) > 2:
            flag("INVOICE_MATH", "review",
                 f"Invoice does not add up: items {items:,}, subtotal {subtotal}, GST {gst}, total {total:,}")
        invoice_date = n.to_date(claim.get("invoice_date"))
        if incident and invoice_date and invoice_date < incident:
            flag("INVOICE_BEFORE_INCIDENT", "review", f"Invoice dated {invoice_date}, before the incident on {incident}")
        invoice_number = n.code(claim.get("invoice_number"))
        if invoice_number and invoice_number in paid_invoices:
            flag("DUPLICATE_INVOICE", "review", f"Invoice {invoice_number} was already paid in an earlier claim")

    # 3. Money checks (skipped when a reject rule already fired)
    payable = 0
    if not any(f.severity == "reject" for f in flags):
        claimed = policy["idv_inr"] if loss_type == "theft" else (total or 0)
        if claimed > policy["idv_inr"]:
            flag("ABOVE_IDV", "review", f"Claimed Rs {claimed:,} is more than the IDV of Rs {policy['idv_inr']:,}")
        payable = max(0, min(claimed, policy["idv_inr"]) - policy["deductible_inr"])
        if payable > auto_limit:
            flag("ABOVE_AUTO_LIMIT", "review", f"Payable Rs {payable:,} is above the Rs {auto_limit:,} fast-track limit")

    return _result(flags, payable)


def _result(flags: list[Flag], payable: int) -> dict:
    if any(f.severity == "reject" for f in flags):
        decision = "reject"
    elif flags:
        decision = "adjuster_review"
    else:
        decision = "fast_track"
    return {"decision": decision, "payable_inr": payable, "flags": [asdict(f) for f in flags]}
