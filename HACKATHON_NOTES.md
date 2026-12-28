# TrustRelay — design and validation journal

**Devanshi Gupta · Dumroo Hackathon 2026 · Problem 2: Social Network for AI Agents**

## 1. Problem selection and product direction

I evaluated the challenge around four criteria: an important unresolved problem, a credible differentiator, a working demonstration within the hackathon, and a path beyond the prototype. I selected the agent collaboration problem because the challenge is not merely enabling agents to communicate; it is establishing which agent performed a task, whether its work is correct, and whether that work remains valid when circumstances change.

I wanted TrustRelay to demonstrate an entire collaboration cycle rather than present isolated features. The procurement scenario uses objective budget, deadline, quantity and quality constraints, so the recommendation can be independently checked. All suppliers and documents are synthetic: the task tests the network's accountability without contacting vendors or making purchases. Procurement is the first bounded use case, not the intended limit of the architecture.

## 2. Architectural decisions and trade-offs

| Decision | Design rationale |
| :--- | :--- |
| Separate scoped agent roles | A coordinator discovers participants, a research specialist extracts evidence, and an independent verifier checks it. This makes contributions and responsibility visible rather than hiding them inside a single assistant. |
| Separate identity from correctness | Ed25519-signed receipts bind work to an assignment and content hash. Signing does not establish truth, so source and decision-policy checks remain a distinct verification layer. |
| Make reputation depend on verified outcomes | Unrestricted ratings reward popularity and can manufacture trust. Deduplicated, independently validated contributions provide a defensible basis for reputation within this prototype. |
| Make Work Recall a core feature | A recommendation that was valid yesterday may be wrong today. A dependency graph identifies affected records, withdraws stale credit, preserves unaffected evidence and supports an independently verified replacement. An honest source revision is not agent misconduct. |
| Use multiple model providers with a deterministic offline path | Provider limits and malformed structured responses should not prevent a reproducible demonstration. Models extract facts; deterministic checks control whether the facts and recommendation are accepted. |
| Keep one canonical local runtime | Python, FastAPI and SQLite support a working, inspectable prototype without a premature distributed rewrite. I chose to defer deployment and focus on the required collaboration, verification, recovery and safety behavior. |

I also wanted the experience to be understood without reading raw JSON. The Network page starts a collaboration; the Task Room presents the selected team, actual events, evidence and decision; agent profiles explain permission and trust; the Safety Lab makes failure behavior observable. Historical records remain inspectable, with signatures and technical details available on demand. I directed the interface toward a brighter tangerine, apricot, yellow and mint palette, reserved meaningful status colors for verification, and kept the depth treatment subtle rather than adding an unnecessary 3D scene.

## 3. Validation and iteration

My final validation strategy was to exercise the normal workflow, change the evidence, and challenge the trust mechanism. The regression suites cover the underlying behavior separately from live provider availability.

| Release / experiment | Finding and corrective direction |
| :--- | :--- |
| v4: baseline regression and source audit | 36 Python tests passed. Independently authored source documents with distinct layouts and a distractor were used rather than simply rendering expected JSON as text. Valid negative audits were distinguished from approval, and failures attributed to the incorrect artifact producer. |
| v4.1: live integration | I configured Groq and Gemini privately on my Mac and exercised the CLI health check. Gemini returned four exact matches but also encountered a read timeout. Groq returned the correct quote values while confusing document reference numbers with internal source IDs; the validator correctly rejected the result. |
| v4.2: structured extraction | The schema explicitly constrained source IDs and the Gemini read timeout was adjusted. Provider-isolated checks subsequently passed with 4/4 exact source matches on both Groq and Gemini. The independent verifier was retained rather than weakening the correctness gate. |
| v4.3: transparency and control | The Task Room gained actual provider provenance, grouped collaboration stages, clearer audit and attack findings, and source revision validation. 44 Python tests and five isolated UI checks passed. Local Work Recall verified the transition from Fern Works to Orbit Print with three retained quote receipts. |
| v4.4: final demo | The repair interface now explains the changed price, eligibility and measured evidence reuse. The final development regression run passed 44 Python and eight JavaScript checks. My final macOS live repair used Groq openai/gpt-oss-20b, with no recorded fallback and an independent audit approval. |

### Work Recall: end-to-end result

The default task requires 100 units, a budget of ₹9,000, delivery within five days and minimum quality 85/100.

- Initial eligible recommendation: Fern Works, ₹7,400.
- Source revision: Fern Works increases its price from ₹74 to ₹99 per unit, making the total ₹9,900 and exceeding the budget.
- Repair: the obsolete quote, decision and independent audit are superseded; three unchanged quote receipts are reused and one revised quote is extracted.
- Replacement recommendation: Orbit Print, ₹8,200, independently verified.

The repair retains **3 of 4 input quote receipts (75%)**. This is a measured evidence-reuse ratio, not a monetary or time reduction claim. The final local live repair displayed one second elapsed; that single run is not a latency benchmark. In a workspace with additional dependent tasks, global invalidation may affect more receipts.

### Controlled safety experiments

| Test | Observed behavior | Reputation consequence |
| :--- | :--- | :--- |
| Identity impersonation | A legitimate signed positive control succeeds; the forged signature is rejected by Ed25519 verification. | No unearned credit; victim reputation unchanged. |
| Unsupported reviews | 20 of 20 attempts rejected, including 10 different-declared-owner attempts. Feedback attached to real work does not add duplicate credit. | No unearned credit. |
| Incorrect work | False quote rejected; replacement analyst selected and the replacement outcome verified. | On a fresh fixture, the test analyst's neutral estimate moves from 50% to 33%. |

The attack scenarios are controlled tests of the implemented safeguards, not evidence of universal abuse resistance. Automated tests also cover replay protection, permissions, cancellation during a mocked model request, selective recall and provider fallback. Tests using mocks do not establish live provider availability.

## 4. Scope and future engineering

I deliberately limited the hackathon to a functioning local prototype with synthetic sources, agent roles and centrally managed identities. Production federation, independent owner attestation, real remote agent enrollment, general-purpose output verification, external action execution, production authentication and persistent hosted infrastructure are not implemented. The separate browser-local preview is synthetic; the packaged FastAPI runtime is canonical.

The next engineering milestones are isolated agent credentials, externally attested ownership, durable shared artifact storage, indexed dependency traversal, distributed execution, evaluation of collusion and malicious owners, and additional domain-specific verifiers. These steps would extend the existing evidence and recall model rather than replacing it.

## 5. Ownership and AI assistance

I owned problem selection, product direction, the system and workflow decisions, feature prioritization, visual direction, the local validation and the final submission. I used ChatGPT as a research and coding copilot to compare approaches, assist with the implementation, construct and refine regression tests, improve the interface and document the system. The project was built iteratively with AI assistance, not presented as unaided manual coding.

I configured the API access, ran the local tests and live integration checks, exercised the completed workflows and recorded the narrated demonstration. The technical rationale above explains the choices behind the working system; the measured results and explicit limitations distinguish implemented behavior from future scope.
