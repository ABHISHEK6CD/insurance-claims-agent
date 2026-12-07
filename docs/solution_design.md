# Solution design: AI claims intake assistant (pilot)

## 1. Problem
Motor claims below Rs 50,000 are many but simple. Today a person spends about [X] minutes per claim
checking documents, and customers wait about [Y] days for a decision.

_[X] and [Y] come from the client in discovery. The business case uses 25 minutes per claim as an example._

## 2. Pilot scope
- In: own-damage motor claims for private cars and two-wheelers, payable up to Rs 50,000.
- Later (phase 2): damage estimates from photos, cashless garage claims, other lines of insurance.

## 3. How it works
1. Documents arrive (app, WhatsApp or email).
2. Gemini reads all documents together and fills 21 fields in a fixed format.
3. A rules engine checks policy, cover, vehicle, invoice maths, duplicates, dates and limits.
4. Result: fast-track, adjuster review or recommend reject, with the reason for every flag.
5. Gemini writes a short note for the adjuster. It cannot change the decision.
6. Everything is logged: documents, fields, rules fired, decision, and who confirmed it.

## 4. People stay in control
- Every reject and every claim above the limit goes to a person.
- A person can correct any field, and the rules run again at once.
- A sample of fast-tracked claims is checked every week.

## 5. Data and privacy
- Use a paid, enterprise AI service with a data agreement. Never a free tier for customer data.
- Send the AI only what each step needs (the note never sees phone numbers or emails).
- Mask personal details in logs and test sets.
- Follow India's DPDP Act: notice, consent, purpose limits, security, breach reporting, deletion.
- Choose a data location that meets the client's policy.

## 6. Integration
- A small API service: send documents, get back fields, flags, decision and note.
- Results go into the claims system's work queue.
- Policy and paid-invoice lookups through the core system's API.

## 7. Accuracy and monitoring
- Before go-live: test on 200 to 500 past claims with known outcomes.
- Every week: field accuracy, agreement with adjusters, dangerous mistakes (target: zero), time and cost.
- Every rule change or model change is tested on the same claims before release.

## 8. Rollout (6 to 8 weeks)
| Weeks | Phase | What happens |
| --- | --- | --- |
| 1-2 | Shadow | The assistant runs; adjusters work as usual; we compare results |
| 3-5 | Assisted | Adjusters see the assistant's fields and flags; they still decide |
| 6-8 | Fast-track | Clean claims below the limit are fast-tracked, with weekly spot checks |

## 9. Risks
| Risk | What we do |
| --- | --- |
| The AI misreads a number | Maths and cross-checks catch most; fast-track only below the limit; weekly audit |
| Edited or fake invoices | Duplicate check and garage checks now; document tamper checks in phase 2 |
| AI service is down | Claims fall back to the manual queue; nothing is lost |
| Unfair rejects | No automatic rejects: a person confirms every one |

## 10. Cost
- AI cost per claim in our test: Rs [W] (from evals/results/summary.md at paid prices).
- Savings: see the Business case tab (example: Rs 2.94 lakh a month at 2,000 claims).
