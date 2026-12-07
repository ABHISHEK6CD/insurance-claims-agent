"""Step 6: the demo app.  Run from the project folder:  streamlit run app/ui.py"""
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets "streamlit run" find the app package

from app.config import settings  # noqa: E402
from app.pipeline import LABELS, check_fields, process_claim, simple_note  # noqa: E402

st.set_page_config(page_title="DemoSure Claims Assistant", page_icon="🚗", layout="wide")
st.title("DemoSure Claims Assistant")
st.caption("Reads motor claim documents, checks the policy rules and recommends the next step. "
           "Sample data only: DemoSure and every person in it are made up.")

BOX = {"fast_track": st.success, "adjuster_review": st.warning, "reject": st.error}
ss = st.session_state
ss.setdefault("round", 0)


def cell(value):
    """A table cell back to a field value: empty means null."""
    return None if pd.isna(value) or not str(value).strip() else str(value).strip()


def rupees(x: float) -> str:
    """Indian style: 2,94,000 -> 'Rs 2.94 lakh'"""
    if abs(x) >= 1e7:
        return f"Rs {x / 1e7:.2f} crore"
    if abs(x) >= 1e5:
        return f"Rs {x / 1e5:.2f} lakh"
    return f"Rs {x:,.0f}"


tab_claim, tab_case, tab_tests = st.tabs(["Process a claim", "Business case", "Test results"])

with tab_claim:
    source = st.radio("Documents", ["Sample claim", "Upload files"], horizontal=True)
    documents, truth = [], None
    if source == "Sample claim":
        folders = sorted(Path(settings.claims_dir).glob("CLM-*"))
        if folders:
            folder = Path(settings.claims_dir) / st.selectbox("Claim", [f.name for f in folders])
            truth = json.loads((folder / "ground_truth.json").read_text(encoding="utf-8"))
            documents = [(name, (folder / name).read_bytes()) for name in truth["documents"]]
        else:
            st.warning("No sample claims yet. Run:  python -m app.make_claims")
    else:
        files = st.file_uploader("Claim form, garage invoice, police report (JPG, PNG or PDF)",
                                 type=["jpg", "jpeg", "png", "pdf"], accept_multiple_files=True)
        documents = [(f.name, f.getvalue()) for f in files or []]

    for col, (name, data) in zip(st.columns(max(len(documents), 1)), documents):
        if name.lower().endswith(".pdf"):
            col.download_button(f"📄 {name}", data, file_name=name)
        else:
            col.image(data, caption=name)

    test_mode = st.toggle("Test mode: skip the AI and use the answer key", disabled=truth is None)
    key = (truth["claim_id"] if truth else "") + "|".join(name for name, _ in documents)
    if st.button("Process claim", type="primary", disabled=not documents):
        with st.spinner("Reading the documents and checking the rules..."):
            try:
                ss.result = process_claim(documents, answer_key=truth["fields"] if test_mode and truth else None)
                ss.result_key = key
            except Exception as e:  # noqa: BLE001  (show the reason on screen, not a stack trace)
                st.error(f"Could not process this claim: {e}")

    r = ss.get("result") if ss.get("result_key") == key else None
    if r:
        BOX[r["decision"]](f"**{LABELS[r['decision']]}**  ·  Payable: Rs {r['payable_inr']:,}")
        m1, m2, m3 = st.columns(3)
        m1.metric("Flags", len(r["flags"]))
        m2.metric("Time", f"{r['seconds']:.1f} s")
        m3.metric("AI cost", f"Rs {r['cost_inr']:.2f}")
        for f in r["flags"]:
            st.write(("🔴 " if f["severity"] == "reject" else "🟡 ") + f"**{f['code']}**: {f['message']}")
        st.info(r["note"].replace("\n", "  \n"))  # Markdown joins single line breaks: keep each line of the note

        st.subheader("What the AI read (a person can correct it)")
        scalar = {k: v for k, v in r["fields"].items() if k != "line_items"}
        table = pd.DataFrame({"field": list(scalar), "value": ["" if v is None else str(v) for v in scalar.values()]})
        left, right = st.columns([3, 2])
        edited = left.data_editor(table, disabled=["field"], hide_index=True, key=f"fields{ss.round}")
        items = right.data_editor(pd.DataFrame(r["fields"].get("line_items") or [], columns=["item", "amount_inr"]),
                                  num_rows="dynamic", hide_index=True, key=f"items{ss.round}")
        if st.button("Re-check with my corrections"):
            fields = {row.field: cell(row.value) for row in edited.itertuples()}
            fields["line_items"] = items.dropna(how="all").to_dict("records")
            checked = check_fields(fields)
            ss.result = {**r, **checked, "fields": fields, "note": simple_note(fields, checked)}
            ss.round += 1
            st.rerun()

        if truth:
            with st.expander("Answer key (sample claims only)"):
                st.write(f"Expected: **{LABELS[truth['expected_decision']]}**. "
                         f"Flags: {', '.join(truth['expected_flags']) or 'none'}. Scenario: {truth['scenario']}.")

with tab_case:
    st.subheader("What could this save a client?")
    st.caption("Example numbers only. In a real deal, ask the client for theirs during discovery.")
    a, b = st.columns(2)
    claims = a.number_input("Motor claims per month", min_value=100, value=2000, step=100)
    manual = a.number_input("Minutes a person spends on intake and checks, per claim", min_value=1, value=25)
    cost_hour = a.number_input("Cost of that person per hour (Rs)", min_value=100, value=600, step=50)
    fast = b.slider("Claims that can be fast-tracked (%)", 0, 100, 40, help="Use the share from your test results")
    spot = b.number_input("Minutes to spot-check a fast-tracked claim", min_value=0, value=3)
    saved = b.slider("Time saved on claims that still go to a person (%)", 0, 100, 40,
                     help="The fields are already filled in and the problems are already listed")
    ai_cost = b.number_input("AI cost per claim (Rs)", min_value=0.0, value=1.0, step=0.5)

    hours_now = claims * manual / 60
    hours_after = claims * (fast / 100 * spot + (1 - fast / 100) * manual * (1 - saved / 100)) / 60
    net = (hours_now - hours_after) * cost_hour - claims * ai_cost
    m1, m2, m3 = st.columns(3)
    m1.metric("Staff hours saved per month", f"{hours_now - hours_after:,.0f}")
    m2.metric("Net saving per month", rupees(net))
    m3.metric("Net saving per year", rupees(net * 12))
    st.bar_chart(pd.DataFrame({"Staff hours per month": [hours_now, hours_after]},
                              index=["Today", "With the assistant"]))
    st.write(f"Customers also win: about {claims * fast // 100:,} claims a month get a recommendation in seconds "
             "instead of waiting in a queue, which helps the insurer meet IRDAI's claim timelines.")

with tab_tests:
    summary = Path("evals/results/summary.md")
    if summary.exists():
        st.markdown(summary.read_text(encoding="utf-8"))
    else:
        st.info("No test results yet. Run:  python -m evals.run_eval")
