"""Step 4: one claim, from documents to recommendation.

Try it:  python -m app.pipeline CLM-001               (uses Gemini)
         python -m app.pipeline CLM-001 --test-mode   (no AI: uses the answer key)
"""
import json
import sys
import time
from pathlib import Path

from app import extract
from app.config import settings
from app.policies import get_policy, paid_invoice_numbers
from app.rules import check_claim

LABELS = {"fast_track": "Fast-track: approve and pay", "adjuster_review": "Send to an adjuster",
          "reject": "Recommend reject (a person confirms)"}


def check_fields(fields: dict) -> dict:
    """Run the policy and fraud rules on extracted (or corrected) fields."""
    policy = get_policy(fields.get("policy_number"))
    return {"policy": policy, **check_claim(fields, policy, paid_invoice_numbers(), settings.auto_approve_limit)}


def simple_note(fields: dict, result: dict) -> str:
    """A note made without AI. Used in test mode and after a person corrects a field."""
    lines = [f"{fields.get('policyholder_name')} | {fields.get('vehicle_reg_number')} | "
             f"{fields.get('incident_type')} on {fields.get('incident_date')} in {fields.get('incident_city')}",
             f"{LABELS[result['decision']]} | Payable: Rs {result['payable_inr']:,}"]
    return "\n".join(lines + ([f"- {f['message']}" for f in result["flags"]] or ["- No problems found"]))


def process_claim(documents: list[tuple[str, bytes]], answer_key: dict | None = None, write_note: bool = True) -> dict:
    """documents: [(file name, file bytes)]. answer_key: test mode, which skips the AI and uses these fields."""
    start = time.perf_counter()
    if answer_key is None:
        fields, used = extract.extract_fields(documents)
    else:
        fields, used = answer_key, {"input_tokens": 0, "output_tokens": 0, "cost_inr": 0.0}
    result = check_fields(fields)
    if write_note and answer_key is None:
        note, note_used = extract.write_note(fields, result)
        for key in ("input_tokens", "output_tokens", "cost_inr"):
            used[key] += note_used[key]
    else:
        note = simple_note(fields, result)
    return {"fields": fields, **result, "note": note, "seconds": time.perf_counter() - start,
            "input_tokens": used["input_tokens"], "output_tokens": used["output_tokens"],
            "cost_inr": used["cost_inr"]}


if __name__ == "__main__":
    claim_id = next((a for a in sys.argv[1:] if not a.startswith("--")), "CLM-001")
    folder = Path(settings.claims_dir) / claim_id
    truth = json.loads((folder / "ground_truth.json").read_text(encoding="utf-8"))
    docs = [(name, (folder / name).read_bytes()) for name in truth["documents"]]
    r = process_claim(docs, answer_key=truth["fields"] if "--test-mode" in sys.argv else None)
    print(f"{LABELS[r['decision']]} | payable Rs {r['payable_inr']:,}")
    for f in r["flags"]:
        print(f"  [{f['severity']}] {f['code']}: {f['message']}")
    print("\n" + r["note"])
    print(f"\n{r['seconds']:.1f} s | Rs {r['cost_inr']:.3f}"
          f" | answer key: {truth['expected_decision']} {truth['expected_flags']}")
