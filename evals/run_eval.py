"""Step 5: test the whole pipeline on the 40 sample claims and write a report.

  python -m evals.run_eval                   real test with Gemini (continues where it stopped)
  python -m evals.run_eval --test-mode       no AI: checks that this script works (expect 100%)
  python -m evals.run_eval --fresh --limit 5
"""
import argparse
import json
import time
from difflib import SequenceMatcher
from pathlib import Path

from app import normalize as n
from app.config import settings
from app.pipeline import process_claim

RESULTS = Path("evals/results")
DATES = {"incident_date", "report_date", "invoice_date", "fir_date"}
AMOUNTS = {"subtotal_inr", "gst_inr", "invoice_total_inr"}
CODES = {"policy_number", "invoice_number", "fir_number"}
LOOSE = {"vehicle_make_model", "incident_city", "garage_name", "police_station"}  # "Kumar Motors" = "Kumar Motors, Chennai"
DECISIONS = ["fast_track", "adjuster_review", "reject"]


def same(field: str, got, want) -> bool:
    """Is the AI's value the same as the answer key, ignoring harmless format differences?"""
    if field in DATES:
        return n.to_date(got) == n.to_date(want)
    if field in AMOUNTS:
        return n.amount(got) == n.amount(want)
    if field in CODES:
        return n.code(got) == n.code(want)
    if field == "vehicle_reg_number":
        return n.reg_number(got) == n.reg_number(want)
    if field == "phone":
        return n.phone(got) == n.phone(want)
    if field == "line_items":
        def amounts(items):
            return sorted(n.amount(i.get("amount_inr")) or 0 for i in items or [])
        return amounts(got) == amounts(want)
    a, b = n.text(got), n.text(want)
    if field == "description" and a and b:
        return SequenceMatcher(None, a, b).ratio() >= 0.85
    if field in LOOSE and a and b:
        return a in b or b in a
    return a == b


def score(truth: dict, r: dict) -> dict:
    return {
        "claim_id": truth["claim_id"], "scenario": truth["scenario"],
        "expected_decision": truth["expected_decision"], "decision": r["decision"],
        "expected_flags": sorted(truth["expected_flags"]), "flags": sorted(f["code"] for f in r["flags"]),
        "field_correct": {k: same(k, r["fields"].get(k), v) for k, v in truth["fields"].items()},
        "seconds": r["seconds"], "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"],
        "cost_inr": r["cost_inr"],
    }


def summarize(rows: list[dict]) -> str:
    if not rows:
        return "No results yet."
    k = len(rows)
    fields = list(rows[0]["field_correct"])
    field_ok = {f: sum(r["field_correct"][f] for r in rows) / k for f in fields}
    all_ok = sum(all(r["field_correct"].values()) for r in rows) / k
    cells_ok = sum(sum(r["field_correct"].values()) for r in rows) / (k * len(fields))
    decision_ok = sum(r["decision"] == r["expected_decision"] for r in rows) / k
    caught = sum(len(set(r["flags"]) & set(r["expected_flags"])) for r in rows)
    expected = sum(len(r["expected_flags"]) for r in rows)
    extra = sum(len(set(r["flags"]) - set(r["expected_flags"])) for r in rows)
    avg = lambda key: sum(r[key] for r in rows) / k  # noqa: E731
    # cost from the saved token counts and TODAY's prices in .env, so you can add prices after a run
    usd = (avg("input_tokens") * settings.price_input_per_1m + avg("output_tokens") * settings.price_output_per_1m) / 1e6
    priced = settings.price_input_per_1m or settings.price_output_per_1m
    cost = f"Rs {usd * settings.usd_to_inr:.2f}" if priced else "Rs 0 (free tier; add paid prices in .env to see the real cost)"

    lines = [f"# Test results: {k} sample claims", "", f"Model: `{settings.gemini_model}`", "",
             "| Measure | Result |", "| --- | --- |",
             f"| Fields read correctly | {cells_ok:.1%} |",
             f"| Claims with all 21 fields correct | {all_ok:.1%} |",
             f"| Correct recommendation | {decision_ok:.1%} |",
             f"| Problems caught (expected flags found) | {caught}/{expected} ({caught / max(expected, 1):.0%}) |",
             f"| False alarms (flags that should not be there) | {extra} |",
             f"| Average time per claim | {avg('seconds'):.1f} s |",
             f"| Average tokens per claim | {avg('input_tokens') + avg('output_tokens'):,.0f} |",
             f"| Average AI cost per claim | {cost} |", "",
             "## Recommendations (rows = answer key, columns = what the system said)", "",
             "| Answer key | " + " | ".join(DECISIONS) + " |", "| --- " * (len(DECISIONS) + 1) + "|"]
    for want in DECISIONS:
        counts = [sum(r["expected_decision"] == want and r["decision"] == got for r in rows) for got in DECISIONS]
        lines.append(f"| {want} | " + " | ".join(map(str, counts)) + " |")
    lines += ["", "## Field accuracy (weakest first)", "", "| Field | Correct |", "| --- | --- |"]
    lines += [f"| {f} | {ok:.0%} |" for f, ok in sorted(field_ok.items(), key=lambda x: x[1])]
    lines += ["", "## Claims with a wrong recommendation", ""]
    wrong = [r for r in rows if r["decision"] != r["expected_decision"]]
    lines += [f"- {r['claim_id']} ({r['scenario']}): said {r['decision']}, expected {r['expected_decision']}. "
              f"Flags {r['flags']}, expected {r['expected_flags']}" for r in wrong] or ["- None"]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-mode", action="store_true", help="no AI: use the answer key (checks this script)")
    ap.add_argument("--limit", type=int, default=0, help="only run this many claims")
    ap.add_argument("--sleep", type=float, default=10, help="seconds to wait between claims (free-tier limits)")
    ap.add_argument("--fresh", action="store_true", help="delete old results and start again")
    ap.add_argument("--with-note", action="store_true", help="also write the adjuster note (one more AI call)")
    args = ap.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / "results.jsonl"
    if args.fresh:
        out.unlink(missing_ok=True)
    old = [] if args.test_mode or not out.exists() else \
        [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
    done = {r["claim_id"] for r in old}

    folders = sorted(Path(settings.claims_dir).glob("CLM-*"))
    if not folders:
        raise SystemExit("No sample claims found. Run first:  python -m app.make_claims")
    todo = [f for f in folders if f.name not in done][: args.limit or None]
    print(f"{len(done)} claims already done. Running {len(todo)} now.")

    new, failed = [], 0
    for i, folder in enumerate(todo, start=1):
        truth = json.loads((folder / "ground_truth.json").read_text(encoding="utf-8"))
        documents = [(name, (folder / name).read_bytes()) for name in truth["documents"]]
        try:
            r = process_claim(documents, answer_key=truth["fields"] if args.test_mode else None,
                              write_note=args.with_note)
        except Exception as e:  # noqa: BLE001
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                print("Free-tier limit reached. Run the same command later: it continues from here.")
                break
            print(f"{folder.name}: ERROR {e}  (it will be tried again next run)")
            failed += 1
            continue
        row = score(truth, r)
        new.append(row)
        if not args.test_mode:
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        print(f"[{i}/{len(todo)}] {folder.name}: {row['decision']} (expected {row['expected_decision']}), "
              f"{sum(row['field_correct'].values())}/21 fields, {row['seconds']:.1f} s")
        if not args.test_mode and i < len(todo):
            time.sleep(args.sleep)

    report = summarize(old + new)
    print("\n" + report)
    if failed:
        print(f"{failed} claims failed. Run the same command again to retry them.")
    if not args.test_mode:
        (RESULTS / "summary.md").write_text(report, encoding="utf-8")
        print(f"Saved {RESULTS / 'summary.md'}")


if __name__ == "__main__":
    main()
