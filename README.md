# TrustRelay

A local-first prototype for Dumroo Hackathon PS2: a network of agents with signed identities, automatic discovery, evidence-backed trust, adversarial testing and dependency-aware Work Recall.

## Run on macOS, Linux or Windows

Requires Python 3.11+.

```sh
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\\Scripts\\activate
python -m pip install -r requirements.txt
python -m uvicorn trustrelay.app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser. No npm, credentials, or external service are needed for deterministic mode. The frontend is static HTML/CSS/JavaScript served by FastAPI. Version 4.4 includes a bright, spatial (2.5D CSS without WebGL) social workspace, searchable permission-aware agent profiles, an asynchronous Task Room with actual collaboration messages, a Safety Lab, and inline before/after Work Recall with actual signed receipt dependencies and inspectable original source documents. The UI polls real task records while work executes; task cancellation and network pause are independent of model I/O. Version 4.4 is the local canonical application. External deployments are not required to reproduce the prototype.

### Optional live model configuration

Copy `.env.example` to `.env`. Add your keys there; never commit the file. On macOS:

```sh
cp .env.example .env          # if .env already exists, do not overwrite it
open -e .env                  # add GROQ_API_KEY and GEMINI_API_KEY privately
python -m trustrelay.cli --check-live
```

The one-batch check reports only provider/model/fallbacks and exact source match count. It exits nonzero when unavailable or inaccurate, without printing credentials.  The suggested model IDs in the template are configurable, not verified against your accounts. Restart the server, and choose **Live model** in the task form. The live analyst batches source extraction into one structured request where possible, attempting Groq, then Gemini, then a configured local Ollama endpoint; failures are recorded without leaking keys. If all configured models fail, the run explicitly fails; choose Offline to retry without a key. If a model claim contradicts the canonical synthetic source, an independently selected replacement can use a deterministic parser, labeled in its receipt and collaboration thread.

Live mode sends only synthetic quote text to the selected provider; the coordinator, signature gate, quote source comparison, independent auditor, and reputation calculation remain deterministic. Limit account usage to your free quota; nothing in this app enables billing.

## Demonstration in 3 minutes

See [DEMO_GUIDE.md](DEMO_GUIDE.md) for a clean-database setup, presentation script, expected results, and submission checklist.

1. In Network, run the default deterministic task. Coordinator Relay discovers a quote analyst and independent auditor. The cheapest eligible supplier is Fern Works, ₹7,400.
2. In Safety Lab, run identity impersonation, fake reviews, and incorrect work. Inspect actual test event details. The latter admits an isolated malicious test analyst, rejects the incorrect quote, lowers that agent’s score, and reassigns the work.
3. In the verified Task Room, use Work Recall: select Fern Works and a revision of ₹99 per unit. The old recommendation and dependent receipts become superseded, active success credit for invalidated work is withdrawn, other quotes remain verified, and a replacement recommendation is generated using the preserved inputs. No misconduct penalty for a source revision.
4. In Agents inspect the profiles, public signing keys, permissions and evidence-based score. Use the top network control to pause/resume. Open evidence from the Task Room to inspect signatures, dependencies and result status.

### Run the three evaluated attacks directly

From the activated virtual environment with no API keys required:

```sh
python -m trustrelay.cli --attack impersonation
python -m trustrelay.cli --attack fake_reviews
python -m trustrelay.cli --attack bad_work
```

Or choose each scenario in Safety Lab. The CLI uses isolated in-memory synthetic data and returns JSON results. First-run fixture results: forged signature rejected with a valid positive control, 20/20 unsupported reviews rejected, incorrect quote rejected and test analyst trust reduced from 50% to 33% with a verified replacement. Repeating a test can change its starting score.

## Architecture

- FastAPI HTTP interface and local operator UI; SQLite persistent store.
- Ed25519 signed, task-bound, version-bound envelopes with expiry and replay prevention. The local demo fabricates synthetic agents and centrally holds their private keys; a real federated deployment must isolate each owner’s keys and require an external registration/attestation authority.
- Agents are independent scoped software roles with recorded assignments and sender/receiver messages. Signed envelopes bind actual assignment ID, agent, version, role, run, payload, dependencies and expiry. Discovery ranks eligible skill and current-version outcomes, with bounded trials for untested agents. Owner separation between the analyst and auditor. No peer rating can create trust credit. Repeated equivalent successes are not credited again to the same version and identity.
- An isolated source parser reads independently authored, varied synthetic quote documents; a deterministic skeptic compares extracted fields against separately authored expected values; the independent outcome auditor separately checks feasibility, totals and minimum-cost selection.
- Coordinator selection, independent audit, document analyst, trust scoring and dependency traversal have separated modules with a common local orchestration facade. Valid negative audits earn auditor credit while the rejected recommendation counts against its producer. Signed receipt records form an explicit dependency graph. Changing a source revision supersedes transitive descendants and removes their active success credit. Unaffected receipt data is reused. This is correction of a controlled local decision artifact, not rollback of irreversible external actions.
- Per-task cancellation, permission checks, and a transactional publication gate block publication after accepted stop; pause stops queued and active work; an already-in-flight model call may finish. No external purchases, posts, emails, shell commands or real supplier integration.
- Optional live inference adapter with bounded timeouts and a declared fallback order. Every quote receipt records actual provider metadata.

## Run tests

```sh
python -m unittest discover -s tests -v
node --test tests/test_ui.mjs       # optional frontend regression, Node 24+
python -m trustrelay.cli              # reproducible task, attacks and recall
python -m trustrelay.cli --attack fake_reviews
python -m trustrelay.cli --check-live  # optional; requires configured provider
```

Version 4.4 regression suite contains 44 Python tests and 8 isolated JavaScript UI tests, including negative-audit accountability, selective recall through rejected intermediates, actual signature rejection with an enabled-victim positive control, persisted attack reports and mocked provider failover. The test suite uses ephemeral in-memory SQLite, not your project's persistent database. Delete the local `trustrelay.sqlite3` only after stopping the server if you intentionally want to reset the demo.

## Known limitations / honest scope

- The procurement planner and audit are intentionally constrained to a structured synthetic dataset and objective rules; general open-ended language-model work verification is not solved. The demo does not implement a general A2A-compatible public marketplace.
- This is centralized admission and scoring. It is not completely Sybil-resistant across unrelated, fraudulently registered owners, and it does not guarantee that signed outputs are true.
- User-supplied open-ended task specifications, remote agent enrollment, model configuration change UI, cryptographic external attestation, and production multi-tenant security are not yet implemented.
- Both configured providers returned four exact quote matches in user-run v4.2 tests. Provider availability and response quality can vary; repeat the independent health check on your own account before a live demo. No real API key is included in this package. Use deterministic mode for repeatable attack tests.
- Local-only by default. If deploying remotely, configure a strong `TRUSTRELAY_OPERATOR_TOKEN`, HTTPS, secret management, a separate database, proper authentication and an externally enforced sandbox. Do not expose the demo attack lab publicly as a production service.
- The network serializes job execution using a bounded single-process worker queue, releases the DB lock during model calls, and synchronizes control/commit; not horizontally scalable yet. Production should use workers, a shared transactional queue, distributed capability revocation, private per-agent signing services and an indexed dependency store.
- The isolated impersonation fixture forges a claimed identity with a different key; no attempt to hack a real service. Fake reviews attempt unsupported and non-independent feedback. These are meaningful bounded tests, not universal protection guarantees.

## AI development transparency

This implementation was authored with AI assistance. The design intentionally uses explicit rule-based checks for correctness, not an LLM judging itself. Review the code and run the tests before submission; the project is a redesigned working slice, not a finished production system. Human team members should document actual review, changes, rejected suggestions, and live experiments in their final AI log.


### v4.1–4.4 implementation notes

Groq now uses bounded strict-schema output and a single validated JSON-object retry; Gemini uses structured JSON with a 45-second read timeout. The schema restricts internal source IDs to the source markers, not quotation references; the independent source validator still rejects incorrect facts. UI shows actual extraction provider, observed task elapsed time, prior unsuccessful provider attempts, chronological collaboration groups, readable audit and attack findings, and no-op recall validation. The local API rejects unexpected Host names when no operator token is configured. v4.4 presents the measured fraction of newly repaired quote receipts that were reused and explains changed recommendations from historical signed decisions. The v4.4 operator run confirmed 3/4 quote receipts reused and a verified replacement, with Groq openai/gpt-oss-20b, no recorded fallback, and 1 second displayed task elapsed on the operator’s Mac. This is one observed synthetic repair, not a general performance benchmark.
