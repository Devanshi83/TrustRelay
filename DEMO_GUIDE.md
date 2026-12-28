# TrustRelay — judge demonstration (v4.4)

## 30-second setup (already configured laptop)

Stop the older server with Ctrl+C. From the existing project directory with the virtual environment active:

```bash
python -m unittest discover -s tests -q
TRUSTRELAY_DB="trustrelay-judge-$(date +%Y%m%d-%H%M%S).sqlite3" python -m uvicorn trustrelay.app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. The new database is deliberate: it creates a clean, repeatable demo without deleting existing work. No API credentials are included in the submission. Live-mode configuration is optional and private; offline mode works with no model keys.

## 3-minute walkthrough

| Time | Show | Say |
|---|---|---|
| 0:00–0:25 | Network homepage | "When AI agents work together, signed identity alone cannot establish whether the work is correct. TrustRelay makes collaboration inspectable, verifies work independently and corrects downstream decisions when evidence changes." |
| 0:25–1:05 | Launch default Live model task | "Relay selects an available specialist and independent verifier based on scope and verified work. The live model extracts four independent synthetic source documents; a deterministic verifier checks source fields and constraints. The model actually used and fallback attempts are recorded." |
| 1:05–1:30 | Task Room: Fern Works, ₹7,400 | "The cheapest eligible supplier meets the 5-day and quality-85 constraints. Each signed receipt is linked to its actual dependencies. Here's the independent audit, source checks, and proof." |
| 1:30–2:10 | Work Recall: revise Fern Works from ₹74 to ₹99 | "The evidence changed. TrustRelay retracts the obsolete decision and its dependent evidence, not all work. It reuses three unaffected quotes and obtains just one new quote: 75% of the input quote evidence is reused (not a claim of 75% monetary or latency savings). The new correct result is Orbit Print at ₹8,200." |
| 2:10–2:45 | Safety Lab: three test scenarios | "A legitimate signature passes but a forged identity fails. Twenty unsupported ratings cannot create reputation credit. Incorrect work is rejected, the producer loses credit and a replacement specialist is selected. These are controlled tests, not a guarantee against all possible attacks." |
| 2:45–3:00 | Return to evidence flow | "Our differentiator is dependency-aware Work Recall: instead of treating verified work as permanently trustworthy, we manage its lifecycle. This is a working local prototype; independent external agent enrollment and general-purpose verification are future work." |

Live network calls can take longer than the suggested times. If internet, quota or provider outages block the demonstration, select Offline and launch a fresh task; explicitly explain the deterministic extraction fallback. Don't claim offline work used an LLM. If the source was already revised, use a fresh demo DB (above), or manually revert Fern's price to ₹74 and show the real state.

## Expected verification in a clean workspace

- Initial default task: Fern Works (₹74 × 100 = ₹7,400). Orbit Print is eligible at ₹8,200. Pixel Press fails the delivery constraint; Studio North is over budget.
- After source revision to ₹99: prior decision and audit and the changed quote become superseded. Three quote receipts are reused; one quote is newly extracted. Orbit Print wins at ₹8,200.
- Recall across several existing verified tasks may supersede more than three receipts, because the dependency traversal is global to the local workspace.
- Safety fixture on fresh database, first run: positive-control signature success, forged signature rejected; 20/20 unsupported reviews rejected including 10 different-owner attempts; first bad-work fixture moves Mirror from neutral 50% to 33% with a verified replacement run. Repeating the fixture can change Mirror's baseline.
- Local backend tests: 44 automated Python checks passed (includes mocked provider requests, not live external calls); 8 isolated JavaScript interface checks passed. The user independently tested both live providers with 4/4 exact source matches in v4.2 and supplied screenshots of a completed backend task and all three passed Safety Lab reports. The v4.3 interface on the operator’s Mac showed the expected verified repair from Fern Works ₹7,400 to Orbit Print ₹8,200, with 3 superseded receipts, 3 preserved quote receipts and 1 newly collected quote. The exact provider for that v4.3 repair was not visible. The subsequent v4.4 operator run on macOS confirmed Groq openai/gpt-oss-20b, no recorded provider fallback, 1 second displayed elapsed time, 3 of 4 source receipts reused, and approved independent audit.

## Submission checklist

- Source repository or ZIP: use only clean source, README, system design, demo guide, tests, AI assistance notes. Exclude .env, API keys, local SQLite databases, private signing keys, virtual environments and backups.
- Confirm the organizer's actual required items and submission format; add team details and the actual repository link if required.
- Record a short live demonstration with source evidence and recall before/after; hide browser API-key tabs and any credentials.
- State which provider actually ran, using the Task Room execution summary. Do not imply that all three roles are LLMs: the extraction role can use models; selection, verification and decisions are deterministic scoped roles.
- Be transparent: this is a constrained synthetic local prototype, centralized admission and locally managed agent identities. No public federated marketplace, live procurement transactions, or real-world comprehensive abuse resistance.

## Judge questions — concise answers

- **Why a network instead of a chatbot?** Separate scoped identities, task discovery and independent verification make participants accountable for their work. Agents exchange signed, dependency-linked artifacts; the system updates trust based on validated outcomes.
- **What is distinctive here?** Work Recall makes verification a lifecycle. When one source changes, the affected quote and dependent recommendation/audit are invalidated, their active credit is withdrawn, independent verification reruns, and unchanged quotes remain reusable. We do not claim this is the first dependency-aware system ever.
- **Is it live AI?** Live models extract facts from synthetic documents; the coordinator and independent verifier use deterministic checks. We show the actual provider, not just the requested mode.
- **Does the signature prove that a claim is true?** No. It establishes origin and integrity; source and policy checks establish whether the claim satisfies this task.
- **What have we measured?** One local before/after demonstration retains 3 of 4 quote receipts, changes the recommendation from ₹7,400 to ₹8,200 and preserves old history; synthetic safety experiments block 20 of 20 unsupported review attempts and reject the forged signature and incorrect quote. 44 backend regression tests and 8 isolated frontend tests pass in development. No production-scale reliability, cost or latency savings are claimed.
- **How does this scale?** Next steps: remote identity registration, owner-isolated signing, shared durable event/receipt store, permission-scoped worker adapters, indexed dependency traversal, objective verifiers for more domains, and load testing. These are roadmap items, not features already shipped.
