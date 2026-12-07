"""Safe and dangerous mistakes: what happens when the AI misreads one value?

Run:  python -m evals.fail_safe_check     (no AI calls and no quota: it changes the answer key on purpose)

For each kind of reading mistake, it takes the true fields of the sample claims, changes one value
the way a misreading would, and runs the rules again.
  Safe mistake       -> the claim goes to a person (adjuster review, or a reject that a person confirms).
  Dangerous mistake  -> a claim that should not be paid automatically is fast-tracked.
"""
import copy
import json
from pathlib import Path

from app.config import settings
from app.pipeline import check_fields

MISREAD = {"0": "8", "1": "7", "2": "7", "3": "8", "4": "9", "5": "6", "6": "5", "7": "1", "8": "3", "9": "4"}


def misread_last_digit(text: str) -> str:
    """'SGA/2026/0388' -> 'SGA/2026/0383': one digit read wrong, the way scans often go wrong."""
    return text[:-1] + MISREAD.get(text[-1], "0")


def swap_day_and_month(fields: dict):
    """08/11 read as 11/08 (day-first vs month-first). Only possible when the day is 12 or less."""
    year, month, day = fields["incident_date"].split("-")
    if int(day) > 12 or day == month:
        return False  # this mistake cannot happen on this claim
    fields["incident_date"] = f"{year}-{day}-{month}"


def clean(claim):
    return claim["expected_decision"] == "fast_track"


def duplicate(claim):
    return claim["scenario"] == "duplicate_invoice"


MISTAKES = [  # (what the AI got wrong, which sample claims to try it on, how the value changes)
    ("Invoice total misread (+Rs 2,000)", clean,
     lambda f: f.update(invoice_total_inr=f["invoice_total_inr"] + 2000)),
    ("One line item misread (+Rs 1,000)", clean,
     lambda f: f["line_items"][0].update(amount_inr=f["line_items"][0]["amount_inr"] + 1000)),
    ("Subtotal misread (+Rs 500)", clean,
     lambda f: f.update(subtotal_inr=f["subtotal_inr"] + 500)),
    ("One digit of the number plate misread", clean,
     lambda f: f.update(vehicle_reg_number=misread_last_digit(f["vehicle_reg_number"]))),
    ("Policy number not readable (null)", clean,
     lambda f: f.update(policy_number=None)),
    ("Day and month of the incident date swapped", clean, swap_day_and_month),
    ("Duplicate invoice: one digit of the invoice number misread", duplicate,
     lambda f: f.update(invoice_number=misread_last_digit(f["invoice_number"]))),
]


def main():
    folders = sorted(Path(settings.claims_dir).glob("CLM-*"))
    if not folders:
        raise SystemExit("No sample claims found. Run first:  python -m app.make_claims")
    claims = [json.loads((f / "ground_truth.json").read_text(encoding="utf-8")) for f in folders]

    print("| What the AI got wrong | Claims tried | Went to a person | Fast-tracked | Verdict |")
    print("| --- | --- | --- | --- | --- |")
    for label, which, mistake in MISTAKES:
        tried = to_person = fast = 0
        for claim in filter(which, claims):
            fields = copy.deepcopy(claim["fields"])
            if mistake(fields) is False:
                continue
            tried += 1
            if check_fields(fields)["decision"] == "fast_track":
                fast += 1
            else:
                to_person += 1
        verdict = "Safe" if fast == 0 else "**Dangerous**"
        print(f"| {label} | {tried} | {to_person} | {fast} | {verdict} |")


if __name__ == "__main__":
    main()
