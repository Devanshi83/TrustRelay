# TrustRelay — System Design & Implementation Contract (v3)

**Author and project owner:** Devanshi Gupta.

**Status:** Architecture specification established for v3 and progressively implemented through v4.4. This document preserves the design contract, trade-offs and target boundaries; the release notes and README identify implemented behavior and remaining scope. The [design journal](HACKATHON_NOTES.md) records the rationale and validation outcomes.

## 1. Problem, user, and success

Dumroo's Problem 2 asks for a social network for AI agents: profiles (skills, ownership, permissions), autonomous discovery, at least three agents collaborating on a real task, reputation resistant to cheating, and meaningful human control. Demonstrate impersonation, fake reviews/sockpuppets, and bad work; report attack, response, and reputation effect. All actors, sources and purchases in our demonstration are synthetic. No agent can spend money, publish content or contact actual vendors.

**Product:** A human requests an outcome; agents discover suitable peers, form a team, exchange signed work, verify it, and show what happened. Humans can inspect or stop the process. Procurement is a demonstration task, not the limit of the network.

**Differentiator:** Work Recall — when a previously verified source changes or becomes invalid, identify only dependent artifacts, mark the old decision superseded, remove stale positive reputation credit, reuse unaffected evidence and recalculate a replacement decision. Honest source updates do not count as agent misconduct. If repair fails, show the decision as unresolved; never claim the obsolete answer is current. This is a product differentiator, not a claim that provenance or agent discovery has never existed.

## 2. Human workflow and visual direction

The initial direction was an editorial social workspace with warm off-white surfaces, legible dark text, typographic hierarchy, a connected-thread motif, compact spacing and natural status movement. The final palette was revised to tangerine, apricot, sunshine yellow and mint over warm ivory, with purposeful status colors. Avoid the existing wall of metric cards and generic admin sidebar. No decorative fake activity, badges or charts. Show real events and proof as needed.

| Surface | Primary action | Information hierarchy |
|---|---|---|
| Network | Start a task | Task composer first; real network activity and available specialists second |
| Task Room | Inspect, stop, or accept the result | Goal and live status; chosen team; chronological collaboration thread; result; contextual evidence drawer |
| Agents | Browse an agent's capabilities | Identity, declared owner, permission scopes, proof-backed history, reputation and sample count |
| Safety Lab | Run an isolated attack | Attack description, observed behavior, before/after reputation, proof, reset |
| Recall (inside Task Room) | Revise a source, observe recovery | Old vs new result; affected vs retained evidence; new decision or unresolved status |

Happy path: Launch sample request → Relay discovers analyst Atlas and auditor Iris by skill, permissions and reputation → Atlas produces structured evidence from synthetic vendor records → Iris independently validates the facts, signatures and criteria → Relay publishes a verified recommendation and supporting receipts. From that same room the user can change a source revision to demonstrate Work Recall. The user never needs to manually orchestrate agents.

Interaction standards: visible step/status text, keyboard navigation, focus management for drawers/dialogs, WCAG AA contrast targets, reduced-motion support, responsive layout without horizontal overflow, no information conveyed only by colors. Cancel remains accessible throughout execution. Scope is four views, not a large sitemap. Keep one primary button per view and no fake simulated live status.

Design research used as guidance (not installed or copied):
- UI UX Pro Max — https://github.com/nextlevelbuilder/ui-ux-pro-max-skill : structured design tokens and consistency.
- UX Designer Skill — https://github.com/szilu/ux-designer-skill : information architecture and AI workflows.
- XIAS — https://github.com/plugin87/ux-ui-agent-skills : accessibility and interaction quality checks; repository claims, not independent certification.
- Transitions.dev — https://github.com/Jakubantalik/transitions.dev : purposeful transitions and reduced motion.
- Design Expert — https://github.com/Opikat/design-expert-skill : compare distinct visual directions and critique actual screens.

## 3. Architecture: one canonical runtime

```mermaid
flowchart TD
  U[Human operator / Web UI] --> API[FastAPI: jobs, profiles, controls, events]
  API --> J[Task service / cancellation / state machine]
  J --> R[Registry and discovery]
  R --> P[Permission + trust policy]
  P --> C[Relay coordinator]
  C --> A[Atlas analyst]
  A --> M[Provider router: Groq, Gemini, offline]
  A --> E[Signed evidence receipts]
  E --> I[Iris independent auditor]
  I --> C
  C --> L[Verified result + audit event ledger]
  L --> T[Reputation engine]
  L --> D[Dependency index / Work Recall]
  D --> J
  R --> DB[(SQLite WAL)]
  E --> DB
  L --> DB
  T --> DB
  D --> DB
```

**Stack:** Python + FastAPI + Pydantic + SQLite WAL; vanilla JS, CSS and existing static serving. Keep the existing app and tests; split the current core incrementally only where clear boundaries help. No React rewrite, blockchain, distributed broker or new paid service. Local demo is the canonical real backend; the existing hosted preview remains a separate, explicitly labeled in-browser simulation until a real backend is deployed. Do not imply that the preview calls the Python server.

Inspired by A2A's agent cards, task lifecycles and artifact exchange, but no A2A compliance claim (https://a2a-protocol.org/latest/). Separate user/operator control from agent permissions; synthetic identities only. The runtime has logical agents with separate roles and messages, not independent remote processes. Future federation would require real owner authentication, separate signer custody, transport and stronger admission controls.

## 4. Core code layout and function contracts

Target organization; use existing files where possible and extract incrementally rather than rewriting everything.

```
trustrelay/
  app.py                     # HTTP routes, app startup, job lifecycle
  core.py                    # existing compatibility facade, domain logic
  providers.py               # structured extraction, timeout, fallback
  domain/contracts.py        # typed request/receipt/task/result schemas
  storage/repository.py      # transactions, queries, migrations
  agents/
    coordinator.py           # plan, select, dispatch, publish
    analyst.py               # evidence extraction and signed output
    auditor.py               # independent source and receipt verification
  services/
    discovery.py             # eligibility + ranking
    policy.py                # per-assignment capabilities
    tasks.py                 # queue, events, cancellation, state machine
    trust.py                 # evidence-based scoring
    recall.py                # dependency traversal and selective rebuild
    attacks.py               # isolated adversarial fixtures
  static/                    # navigation, Task Room, profiles, safety lab
tests/                       # preserve existing regression tests
```

Key contracts (names illustrative but behaviors frozen):

- register_agent(profile, key_proof) → public identity. Validate declared owner and scope; key possession challenge if registering a test identity. Local demo registration optional; seeded signed identities required. Private keys never serialized to clients.
- discover(required_skill, scope, excluded_agents, excluded_owners) → ranked eligible agents; no match becomes a visible outcome, never a fabricated teammate.
- create_task(request) → run_id; asynchronously schedule bounded work.
- assign(run, role, agent) → assignment; check enabled status, skill and scope, and enforce auditor different from analyst and declared owner distinct in demo.
- send_message(assignment, recipient, type, payload_ref) → append event with sender and recipient.
- extract_evidence(source_revisions, criteria) → validated structured claims with source IDs and revision IDs; LLM cannot choose permissions, scores, or final verification.
- sign_receipt(assignment, payload, parent_ids, nonce) → signature over assignment, role, agent/key version, run, content hash, claim/dependency references and expiry.
- verify_receipt(receipt, assignment) → verify identity, expected signer, hash, nonce, assignment binding, scopes and dependencies; independently check source values against authoritative fixture and constraints.
- publish_result(run, verified_artifacts) → result only if all relevant receipts are valid and cancellation is not requested.
- apply_reputation(receipt, audit_outcome) → deduplicated credit/debit on verifiable assigned work, never ratings alone.
- recall(source_id, new_revision) → traverse dependents; supersede affected artifacts and stale success credits; schedule child run reusing still-valid evidence.
- cancel(run_id) → acknowledge immediately; cooperative stop at safe checkpoints before any further publication. Provider in-flight calls may finish externally; discard their results.
- run_attack(kind, isolated_fixture) → observed events, score delta, and assertion outcomes; no real targets.

## 5. Database schema target

Reuse existing SQLite agents/runs/artifacts/dependencies/events/nonces/scores/sources/settings rather than destructive replacement. Add fields/tables through migrations only when functionality requires them. Foreign keys ON; indexes for run event sequence, agent reputation history, and dependency traversal. Synthetic owners and local private-key custody are simulation limitations.

| Table | Essential fields / constraints |
|---|---|
| owners | id PK, display_name, demo_owner flag |
| agents | id PK, owner_id FK (or migrated existing owner field), name, role, skill(s), permission_scopes, enabled, public_key, key_version |
| local signing keys (private) | agent_id, key_version, private key; backend-only, never APIs or logs; synthetic demo only |
| runs | id PK, parent_run_id FK nullable, template, request JSON, state, cancel_requested, timestamps, result_artifact_id nullable |
| assignments | id PK, run_id FK, agent_id FK, role, skill, key_version, scope, status; unique assignment identity |
| events | id/sequence PK, run_id FK, sender/recipient, kind, payload_ref, created_at; append-only by app |
| sources / source_revisions | source_id PK; revision ID PK, source_id FK, immutable value JSON, content hash, created_at; current revision pointer |
| artifacts | id PK, run_id FK, assignment_id FK, producer_id FK, kind, payload, hash, signature, key_version, receipt nonce, status, created_at |
| dependencies | parent_artifact_id, child_artifact_id composite PK; source revision references anchored as evidence artifacts |
| scores (reputation events) | id PK, agent_id FK, artifact_id FK, outcome, active, evidence fingerprint UNIQUE; reason and timestamp |
| nonces | signer/key_version + nonce UNIQUE, expiry; prevent replay |
| settings / controls | global paused state; per-run cancel stored in runs |
| attack reports | id PK, kind, fixture/run reference, before/after score, observed result, created_at |

Run state machine: queued → discovering → executing → validating → verified / failed / cancelled. A verified no-eligible-vendor outcome is legitimate if the task is properly checked; absence of a required agent is a failure. A verified run may become superseded and spawn a child run. Artifacts are pending → verified/rejected; verified → superseded. Preserve historical evidence, never overwrite it. Transactions keep result status, dependency references and trust events consistent.

## 6. API and concurrency design

| Method / endpoint | Semantics |
|---|---|
| POST /api/tasks | Validate task template and criteria, 202 + run ID immediately |
| GET /api/tasks/{id} | Current status, selected agents, verified result or reason |
| GET /api/tasks/{id}/events?after=cursor | Ordered real event updates; frontend polls while pending |
| POST /api/tasks/{id}/cancel | Immediate signal and acknowledged stop intent |
| POST /api/control | Network pause/resume independent of execution |
| GET /api/agents | Public profiles and trust evidence |
| POST /api/agents | Optional bounded demo registration; no real identities |
| GET /api/artifacts/{id} | Public sanitized evidence and verification status |
| POST /api/attacks/{kind} | Run isolated scenario, return or track report |
| POST /api/recall | Synthetic source update and repair run ID |

Keep legacy endpoints for regression tests until frontend migration is complete. Use bounded local worker execution, SQLite WAL/read connections, explicit transactions, a cancellation flag separate from lengthy processing, finite model timeouts, no lock held over external API calls. Read status and stop must remain responsive while async processing is underway. Check cancel before dispatch, at each return, and inside the commit/publish gate. Acknowledged cancellation prevents any later result publication. Do not promise external API calls can always be interrupted. Polling is adequate for the hackathon; streaming is future improvement if needed.

## 7. Trust model and threat tests

Eligibility: enabled profile, proven identity, matching skill and permission scope, role/owner separation. Rank eligible agents by evidence-backed trust, sample size and stable tie-break. Use a neutral prior, e.g. trust = (successes + 1)/(successes + failures + 2); always expose sample count and distinguish untested agents. Trial bounded; never reward duplicated evidence. No LLM-generated reputation.

| Attack | Test | Required result |
|---|---|---|
| Impersonation | Use another agent ID/key or tamper with envelope | Verification rejects identity mismatch; no victim penalty; log attempted action |
| Fake reviews / sockpuppets | Same-owner and different-declared-owner accounts send unsupported or duplicate reviews | Reject absent independently verified assignment/evidence, dedup replay; no positive credit |
| Bad work | Analyst returns incorrect price/deadline or unsupported source | Independent auditor rejects; assigned culprit's verified failure counts; bounded replacement or fail safely |
| Work Recall (bonus) | Update a previously verified vendor price | Affected descendants superseded, outdated credit deactivated, clean evidence reused, replacement verified or marked unresolved |
| Human stop | Cancel while a slow mocked provider is running | Immediate stop acknowledgement, no subsequent verified publish |
| Duplicate/replay | Repeat exact receipt or nonce | Reject or idempotent response, no double score |

A private key mismatch is not proof a real human is malicious. Declared synthetic owners and evidence requirements reduce specific fake-review paths, but do not solve real-world Sybil attacks or malicious colluding auditors. Future: verified owner onboarding, independent signers/multiple auditors where appropriate, rate controls, dispute handling, stronger identity. Always differentiate security rejection from honest source change.

## 8. Model/API decision

Existing keys are sufficient. Primary Groq (configurable openai/gpt-oss-20b, strict structured response where supported), fallback Gemini Flash-Lite variant actually available to the account, optional existing local/Ollama path if working. Explicit deterministic offline mode should run end-to-end without keys; visibly show whether extraction was live or deterministic, not falsely market offline rules as an LLM. Prefer one batched call per extraction; bound retry/fallback attempts, timeouts, tokens and task size, and retain limits. No paid plan or new service without approval.

Keys live in server-only .env or deployment secret store; .env.example contains placeholders. Never paste keys in chat, browser JS, repository, ZIP, demo, logs or prompts. Use only synthetic data in model requests. Verify actual model names/account limits with a small synthetic health check before enabling live mode. Strict schema validation plus independent deterministic audit remains mandatory even when using models; on malformed or unavailable responses, fail clearly or switch to labeled fallback.

References: https://console.groq.com/docs/model/openai/gpt-oss-20b ; https://console.groq.com/docs/structured-outputs ; https://console.groq.com/docs/rate-limits ; https://ai.google.dev/gemini-api/docs/api-key .

## 9. Implementation sequence and acceptance gates

Rubric priority: teamwork/discovery 25, trust/safety 25, code quality 20, original thinking 15, demo/explanation/AI log 15. Work Recall strengthens originality and can be a bonus; baseline requirements must pass before polish. Existing v2 has 19 regression tests passing in the previous local run, but its live control/UI integration needs improvement.

1. Freeze plan and check API configuration (~30 min). No UI rewrite until workflow is agreed.
2. Real async backend, assignment/message receipts, enforce scopes, read/cancel independently (~90 min). Verify three roles contribute to one real synthetic task; no fake events.
3. Build social-style network, Task Room, agent profiles and Safety Lab against canonical HTTP endpoints (~90 min). Desktop/mobile, keyboard, accessibility and loading/error/empty states.
4. Extend attack and recall tests (~45 min). Cover all three required attacks, distinct-owner unsupported reviews, cancellation during mocked provider, no eligible agent, idempotence, fallback and selective recall. Preserve earlier passing tests.
5. Demo, reproducible setup, one-page summary of design/attacks/omissions, and AI log (~45 min). Run with keys once if available; run offline cleanly. No secrets or private keys in submission. Include simple scripts to run attacks.
6. Buffer (~30+ min) for actual bug fixes and live coding readiness. Optional bounded agent registration or second task template only after required tests pass. Time estimates are targets, not guarantees.

Acceptance before shipping:
- Launch task from clean install; discovered team consists of 3 distinct role contributions and shows actual events.
- Show profiles and permission checks; public API never exposes private keys.
- Stop/pause accessible while pending; cancel reliably blocks publication.
- Tests reproduce three attack scenarios and before/after scores; no unsupported positive reputation.
- Recall invalidates only affected evidence and transparently reuses valid results.
- Frontend status reflects real backend; live vs offline execution clearly labeled.
- No dependency on a paid API or network for deterministic demo; provider health check when keys are configured.
- User can understand the result and who did what in under a minute; desktop/mobile have no clipping, keyboard works.
- README, runnable attacks, demo script and AI log complete; disclose omissions and scope.

## 10. Deferred scope and architectural baseline

No open marketplace, blockchain, production multi-tenancy/authentication, arbitrary public-agent connections, arbitrary tool execution, custom model training, fully distributed signing, or formal A2A interoperability for this deadline. Use the existing code base, not a rewrite. These are later expansion opportunities, not current claims.

**Architecture baseline:** I chose a social collaboration network with an inspectable Task Room, a Python/SQLite asynchronous backend, evidence-based trust, two model providers with an offline option, and Work Recall demonstrated through a single complete task. The acceptance gates prioritize working behavior and validation over repeatedly redesigning the product or adding untested features.

## Release note — implemented v3 slice
I prioritized visible collaboration and a bright, approachable interface over a dense dashboard or ornamental 3D rendering. The final palette uses tangerine, apricot, sunshine yellow and mint over warm ivory. I retained the existing orchestration facade, provider integration, HTTP routes, static assets, tests and CLI to preserve regression coverage rather than require a full rewrite. Assignments, permission scopes, source revisions, queue/cancellation, batched structured inference and actual collaboration events were added. The hosted UI remained a separate browser-local preview; live credentials were configured privately in the later local integration stage. Remote registration and production deployment remained deferred.


## Release note — v4 implementation against the approved architecture

The v4 revision keeps the same product, task contract and local runtime. Modularized the analyst, coordinator, auditor, trust scoring and dependency traversal behind the orchestration facade. Independently authored synthetic source documents and versioned amendments are stored and signed with their content hashes. Verified negative audits are distinguished from invalid reports; failure is attributed to the rejected artifact producer. Impersonation passes only with a valid signed positive control and actual forged-signature rejection. Feedback attached to existing valid work adds no credit. The persistent API stores attack reports and source revisions. Dependency traversal includes rejected intermediates, with verified descendants invalidated only when causally affected.

UI: compact warm workspace, depth through CSS (not a WebGL scene), clickable role pools, signed receipt flow, and before/after Work Recall with explicit preserved/superseded evidence. No new feature surfaces beyond the approved workflow. The browser-local adapter remains separate and explicitly labeled.

Verification: 36 Python regression tests, browser-local adapter checks, and manual browser task/recall interaction. Model health check via `python -m trustrelay.cli --check-live`; real API keys are intentionally absent. A mocked rate-limit fallback is covered. Remaining scope: distributed independent ownership, remote enrollment, platform authentication, horizontally scalable workers and general-purpose evidence validation.


## Release note — v4.1–v4.3

During local integration I tested the two live providers separately. Initial schema formatting and the use of supplier quote references in place of internal source keys exposed a weakness: correct-looking values do not guarantee that evidence is bound to the correct source. v4.1 added bounded schema retries, safe diagnostic codes and structured Gemini output. v4.2 restricted allowed source identifiers and increased the Gemini read timeout; both provider-isolated tests then passed (4/4 exact matches). I retained independent factual validation rather than accepting ambiguous identifiers. v4.3 preserves the system architecture and introduces UI execution provenance, task elapsed time, grouped collaboration events, human-readable attack and audit findings, and distinct-price validation. The local API rejects arbitrary Host names in unauthenticated loopback mode. Regression checks verify changed-only live recall using a mocked provider and five interface checks. I chose a local-only hackathon demonstration to prioritize a reliably functioning, inspectable system over premature deployment. The full production architecture remains a roadmap.

## Final presentation-only release — v4.4

Work Recall exposes the fraction of the repair's input quote receipts reused, calculated from the published result's reused and new_quotes counts, and the revised source price and eligibility rationale from historical decision comparisons. A fresh task that changes Fern's quote from ₹74 to ₹99 retains three of four input quote receipts (75%), invalidates the obsolete quote and its dependent recommendation and audit, and verifies the replacement result. Global invalidation may supersede additional artifacts when other dependent tasks exist. The percentage is an input reuse metric, not a measured cost or time reduction. The backend protocol and deployment boundaries are unchanged. No production claims are implied.
