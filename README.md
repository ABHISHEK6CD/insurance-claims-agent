# AI Claims Intake Assistant for Motor Insurance (Client Demo)

An AI assistant that reads the documents of a motor insurance claim (a scanned claim form, a garage
invoice PDF and, for theft, a police report), pulls out 21 details with **Gemini**, checks them against
**15 policy and fraud rules**, and recommends **fast-track**, **adjuster review** or **reject**, with a
reason for every flag.

It is built like a real Solutions Engineer engagement for a made-up insurer, *DemoSure General
Insurance*: discovery questions, a solution design, a tested demo, a business case and a 5-minute demo.
All data is synthetic.

**5-minute demo video:** [YouTube link]

![Fast-track claim](docs/screenshots/green.png)

## The project in one minute

| | |
| --- | --- |
| **The problem** | Small motor claims (up to Rs 50,000) are many but simple, yet a person still checks every document by hand, and customers wait in a queue. |
| **What it does** | Reads the documents in seconds, checks the policy and fraud rules, and sends each claim to the right place: pay now, check by a person, or recommend reject. |
| **The key idea** | **The AI reads and explains; the rules decide.** Every decision points to a named rule, and a person confirms every reject. |
| **Proof** | Tested on 40 labelled claims: **[X]%** of fields read correctly, **[Y]%** correct recommendations, about **[Z] s** and **Rs [W]** per claim. |
| **Value** | With example numbers (2,000 claims a month): about **493 staff hours** and **Rs 2.94 lakh** saved per month. |

**What it shows for Solutions Engineer roles**

| Skill | Where to see it |
| --- | --- |
| Discovery: find the client's real problem before building | [docs/discovery_questions.md](docs/discovery_questions.md) |
| A working demo on realistic documents | [app/ui.py](app/ui.py) and the screenshots below |
| Proof: accuracy, time and cost numbers | [evals/results/summary.md](evals/results/summary.md) |
| Turning a demo into rupees saved | The Business case tab in the app |
| Fitting the client's systems, privacy rules and teams | [docs/solution_design.md](docs/solution_design.md) |
| Presenting to non-technical buyers | [docs/demo_script.md](docs/demo_script.md) and the video |

## Why this matters
- In India, motor claims up to Rs 50,000 can be assessed with app-based AI methods, without a registered surveyor (IRDAI).
- Insurers must decide a claim within 7 days of the survey report.
- Insurers that rebuilt claims around AI saw 35% higher productivity (Bain).

## Results on 40 labelled sample claims

| Measure | Result |
| --- | --- |
| Fields read correctly (40 claims x 21 fields) | [X]% |
| Correct recommendation | [Y]% |
| Problems caught | [A] of 35 |
| False alarms (flags that should not be there) | [B] |
| Time per claim | [Z] s |
| AI cost per claim (paid prices) | Rs [W] |

Model: `gemini-3.6-flash`. The cost uses Google's standard paid price from January 2027 ($1.50 input and
$7.50 output per 1 million tokens) at Rs 92.90 per US dollar. Full report:
[evals/results/summary.md](evals/results/summary.md).

## Screenshots

| Fast-track (green) | Adjuster review (yellow) | Recommend reject (red) | Business case |
| --- | --- | --- | --- |
| ![Fast-track](docs/screenshots/green.png) | ![Duplicate invoice](docs/screenshots/yellow.png) | ![Expired policy](docs/screenshots/red.png) | ![Business case](docs/screenshots/business_case.png) |

## How it works, step by step

Follow one claim from start to finish.

```mermaid
flowchart LR
    D["Claim documents<br/>claim form (scan)<br/>garage invoice (PDF)<br/>police report (theft)"] --> G["1. Gemini reads<br/>one call per claim<br/>21 fields, null if not found"]
    G --> R["2. Rules decide<br/>plain Python, not AI<br/>15 rules + policy DB"]
    R --> N["3. Gemini explains<br/>short adjuster note<br/>cannot change the decision"]
    R --> F["Fast-track<br/>no flags, payable up to Rs 50,000"]
    R --> A["Adjuster review<br/>any warning flag"]
    R --> X["Recommend reject<br/>a person confirms first"]
```

**Step 1. The documents arrive.** The customer sends a scanned claim form (image), a garage invoice
(PDF) and, for a theft, a police report (FIR, image). In this demo they come from 40 sample claims made
by [app/make_claims.py](app/make_claims.py), or you can upload your own files in the app.

**Step 2. Gemini reads all the documents in one call** ([app/extract.py](app/extract.py)). It fills a
fixed form of 21 fields: policy number, name, phone, email, vehicle number, make and model, incident
date, type and city, what happened, report date, garage, invoice number and date, invoice lines,
subtotal, GST, total, and the FIR number, police station and date. The answer comes back as JSON in a
fixed shape (Gemini's *structured output*), and Python checks it against the form with Pydantic. Three
rules for the AI:
- If a value is not in the documents, answer `null`. Never guess.
- Copy what is printed. Do not fix mistakes and do not do maths: if a garage's total is wrong, the rules must see it.
- Read everything in one call: it is cheaper, and the model sees the form and the invoice side by side.

**Step 3. Look up the policy** ([app/policies.py](app/policies.py)). Find the policy in the insurer's
database (SQLite here, the core system's API in real life) and get the list of invoices that were
already paid in earlier claims.

**Step 4. The rules decide** ([app/rules.py](app/rules.py)). Plain Python, not AI: 15 named rules (table
below). The same claim always gets the same answer, an auditor can see exactly why, and the rules are
covered by ordinary unit tests ([tests/test_rules.py](tests/test_rules.py)).

**Step 5. The recommendation.**
- No flags, and a payable amount up to Rs 50,000: **Fast-track** (approve and pay).
- Any warning flag: **Adjuster review** (a person checks the claim).
- An expired policy, or a loss the policy does not cover: **Recommend reject** (a person confirms before the customer is told).

Money: payable = the smaller of (invoice total, IDV) minus the deductible. For a theft, the claim is the full IDV.

**Step 6. Gemini writes a short note for the adjuster** ([app/extract.py](app/extract.py)). It gets the
decision as a fact and is told not to change it, so even a bad note cannot change who gets paid. It
never sees the phone number or email, because the note does not need them (send only what is needed).

**Step 7. A person stays in control** ([app/ui.py](app/ui.py)). The app shows the decision (green,
yellow or red), every flag with its reason, the note and all 21 fields. A person can correct any field
and click **Re-check with my corrections**: the rules run again at once, with no AI call.

**Step 8. Measure it** ([evals/run_eval.py](evals/run_eval.py)). Every sample claim has an answer key,
so the script compares every field, decision and flag with it, and records the time, tokens and cost of
each claim.

### The 15 rules

| Rule | What it checks | Result |
| --- | --- | --- |
| MISSING_DETAILS | Policy number, incident date or loss type could not be read | Review |
| POLICY_NOT_FOUND | No policy has this number | Review |
| POLICY_NOT_ACTIVE | The incident is outside the policy dates | Reject |
| NOT_COVERED | Third-party-only policy: own damage and theft are not covered | Reject |
| VEHICLE_MISMATCH | The number plate is not the insured vehicle (spaces and dashes ignored) | Review |
| NAME_MISMATCH | The name on the form is not the policyholder | Review |
| LATE_REPORT | Reported more than 30 days after the incident | Review |
| THEFT_CLAIM | Every theft goes to an investigator | Review |
| MISSING_FIR | Theft claim without a police report | Review |
| MISSING_INVOICE | Damage claim without a garage invoice | Review |
| INVOICE_MATH | Items do not add up to the subtotal, or subtotal + GST is not the total (Rs 2 allowed for rounding) | Review |
| INVOICE_BEFORE_INCIDENT | The bill is dated before the incident | Review |
| DUPLICATE_INVOICE | This invoice number was already paid in an earlier claim | Review |
| ABOVE_IDV | The claim is more than the vehicle's insured value | Review |
| ABOVE_AUTO_LIMIT | The payable amount is above Rs 50,000 | Review |

Two choices worth explaining: "reject" means *recommend* reject, because refusing a claim affects a real
customer, so a person always confirms it. And a late report is a warning, not a reject: the customer may
have had a good reason, so a person decides.

### The 40 sample claims

Every claim has a scanned-looking claim form (JPG), a garage invoice (PDF) or a police report (JPG), and
a `ground_truth.json` answer key. Problems are planted on purpose so the test knows the right answer.
Every document is marked *SAMPLE - NOT A REAL DOCUMENT*.

| Scenario | Claims | What is planted | Right answer |
| --- | --- | --- | --- |
| Clean (accident, flood, fire) | 11 | Nothing wrong | Fast-track |
| Above the auto limit | 5 | Big repair bill, payable above Rs 50,000 | Adjuster review |
| Theft with police report | 2 | Theft, FIR included | Adjuster review |
| Theft without police report | 2 | Theft, FIR missing | Adjuster review |
| Policy expired | 3 | Incident after the policy ended | Reject |
| Third-party policy only | 3 | Own-damage claim on a policy that does not cover it | Reject |
| Vehicle mismatch | 3 | One digit of the number plate is different | Adjuster review |
| Name mismatch | 1 | Someone else filled in the form | Adjuster review |
| Invoice maths wrong | 3 | Items, subtotal and total do not add up | Adjuster review |
| Duplicate invoice | 3 | Invoice number was already paid before | Adjuster review |
| Invoice before incident | 2 | Bill dated before the accident | Adjuster review |
| Late report | 2 | Reported 35 to 60 days after the incident | Adjuster review |

Total: 11 fast-track, 23 adjuster review, 6 reject.

### Mistakes are designed to fail safe (and the one that is not)

A *safe* mistake sends a claim to a person: it costs a few minutes. A *dangerous* mistake lets a claim
be paid with no one looking. [evals/fail_safe_check.py](evals/fail_safe_check.py) changes one value in
the answer key, the way a misreading would, and runs the rules again (no AI calls):

| What the AI got wrong | Claims tried | Went to a person | Fast-tracked | Verdict |
| --- | --- | --- | --- | --- |
| Invoice total misread (+Rs 2,000) | 11 | 11 | 0 | Safe |
| One line item misread (+Rs 1,000) | 11 | 11 | 0 | Safe |
| Subtotal misread (+Rs 500) | 11 | 11 | 0 | Safe |
| One digit of the number plate misread | 11 | 11 | 0 | Safe |
| Policy number not readable (null) | 11 | 11 | 0 | Safe |
| Day and month of the incident date swapped | 3 | 3 | 0 | Safe |
| Duplicate invoice: one digit of the invoice number misread | 3 | 0 | 3 | **Dangerous** |

The rules cross-check each other: a misread amount breaks the invoice maths, and a misread plate no
longer matches the policy, so the claim goes to a person. A misread invoice number is different: it can
hide a duplicate. That is why the evaluation measures every field, why fast-track stays limited to
Rs 50,000, and why a smarter duplicate check is the first item in *Next steps*.

## Business case (example numbers)

The Business case tab turns the demo into rupees:

- Hours today = claims x minutes per claim / 60
- Hours with the assistant = claims x (fast-track share x spot-check minutes + the rest x minutes x (1 - time saved)) / 60
- Net saving = hours saved x cost per hour - claims x AI cost per claim

With example inputs (2,000 claims a month, 25 minutes each, Rs 600 an hour, 40% fast-tracked, a 3-minute
spot check, 40% time saved on the rest, Rs 1 of AI per claim), it shows about **493 staff hours** and
**Rs 2.94 lakh** saved per month, or **Rs 35.28 lakh** a year. These are example numbers: in a real
deal, the inputs come from the client during discovery.

## Run it yourself

You need Python 3.12 and a Gemini API key (free from [Google AI Studio](https://aistudio.google.com/apikey)).

```bash
git clone https://github.com/YOUR-USERNAME/insurance-claims-agent.git
cd insurance-claims-agent
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # then paste your Gemini API key into .env
python -m app.make_claims         # 40 sample claims and the policy database (in data/)
python -m pytest -q               # 13 tests
python -m evals.run_eval          # accuracy, time and cost report (uses Gemini)
streamlit run app/ui.py           # demo app at http://localhost:8501
```

**No API key yet?** Everything except the AI reading works without one:

```bash
python -m app.pipeline CLM-004 --test-mode   # one claim, using the answer key instead of the AI
python -m evals.run_eval --test-mode         # checks the scoring script (expect 100%)
python -m evals.fail_safe_check              # safe vs dangerous mistakes
```

In the app, switch on **Test mode** to click through every screen without using any AI quota.

Useful options: `python -m app.extract CLM-004` shows the 21 fields Gemini reads from one claim;
`python -m evals.run_eval --fresh --limit 5` runs a quick 5-claim test. The full evaluation waits
10 seconds between claims to stay inside free-tier limits, and if a limit is reached it stops and
continues from the same place next time.

## Project structure

```
insurance-claims-agent/
├── app/
│   ├── config.py           settings from .env (model, fast-track limit, prices)
│   ├── normalize.py        cleans values before comparing ("KA 01 AB-1234" -> "KA01AB1234")
│   ├── policies.py         the fake insurer's policy database (SQLite) and paid invoices
│   ├── make_claims.py      makes the 40 sample claims: scanned forms, invoice PDFs, FIRs, answer keys
│   ├── extract.py          Gemini: reads the documents into 21 fields, writes the adjuster note
│   ├── rules.py            the 15 rules that decide
│   ├── pipeline.py         one claim from documents to recommendation
│   └── ui.py               the Streamlit demo app (claim, business case, test results)
├── evals/
│   ├── run_eval.py         accuracy, time and cost on the 40 labelled claims
│   ├── fail_safe_check.py  what happens when the AI misreads one value
│   └── results/summary.md  the latest test report
├── tests/test_rules.py     13 tests for the rules
├── docs/                   client pack and screenshots
├── .env.example            settings template: copy to .env and add your key
└── requirements.txt
```

## Design choices

- **The AI reads and explains; the rules decide.** Decisions must be explainable and the same every time, so they come from plain Python rules, not from the model.
- **Null beats guessing.** Every field must be answered, and the answer is `null` when the value is not in the documents.
- **Recommend, do not refuse.** No claim is rejected automatically: a person confirms every reject.
- **Send only what is needed.** The adjuster note never sees phone numbers or emails (data minimisation).
- **Google's own Gemini SDK, no agent framework.** This is a fixed pipeline, not a free-roaming agent, so `google-genai` is all it needs.
- **Measure before you demo.** Every claim has an answer key, so accuracy is a number, not an opinion.

## Privacy
- All data here is made up. Never send real customer documents to a free AI tier: on the unpaid Gemini API, Google may use what you send to improve its products.
- A real pilot would use a paid, enterprise AI service with a data agreement, masked logs and the duties of India's DPDP Act (see the solution design).

## Client pack
- [Discovery questions](docs/discovery_questions.md): what to ask in the first call
- [Solution design](docs/solution_design.md): how it fits the client's systems, privacy rules and teams, and a 6 to 8 week rollout
- [Demo script](docs/demo_script.md): the 5-minute demo, minute by minute, and answers to pushback

## Limits and next steps
- Synthetic data only. A real pilot needs 200 to 500 masked past claims with their final decisions.
- The duplicate check needs an exact invoice number, so one misread digit can hide a duplicate (see above). Next: also match the same garage with the same amount or a near-identical number.
- Then: damage estimates from photos, document tamper checks and regional-language claim forms.

## Words to know

| Word | Meaning |
| --- | --- |
| IDV | Insured declared value: the most the insurer pays for the vehicle |
| Deductible | The part of every claim the customer pays |
| Comprehensive / third party | Covers your own vehicle too / covers only damage you cause to others |
| FIR | First Information Report: the police report needed for a theft |
| Adjuster | The insurer's employee who checks and decides a claim |
| Surveyor | A licensed person who inspects the damage and estimates the loss |
| Fast-track | Approve and pay without a manual check (here: no flags and up to Rs 50,000) |
| Structured output | The AI must answer in a fixed JSON shape, so code can check it |
| Shadow mode | The system runs beside the people, but its results are not used yet |

_DemoSure General Insurance and every person in this project are made up._
