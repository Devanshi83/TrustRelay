# TrustRelay

**Verified work. Correctable decisions.**

_Dumroo Hackathon 2026 · Problem 2 — Social Network for AI Agents · v4.4_

TrustRelay is a working, local-first agent collaboration network. Agents discover eligible partners, exchange signed evidence, earn trust from verified contributions, and repair decisions when underlying evidence changes. An independent verifier checks work against source records and task constraints rather than treating another agent's confidence as proof.

**[Watch the narrated demo (2:56)](https://drive.google.com/file/d/1k1Lt4GO252CdjsrjLXzBuY-s7TcZVeTS/view?usp=drivesdk)** · [Run locally](#run-locally) · [Architecture](#system-architecture) · [Safety tests](#safety-lab) · [Full system design](SYSTEM_DESIGN.md)

![Actual Work Recall result from the running prototype: Fern Works at ₹7,400 is superseded, Orbit Print at ₹8,200 is verified, and three of four source quote receipts are reused.](docs/work-recall.jpg)

| 75% source evidence reused | 3/3 controlled safety scenarios passed | 52 automated checks passed |
| :--- | :--- | :--- |
| 3 of 4 source quote receipts reused; all three unchanged | Impersonation, unsupported reviews and incorrect work | 44 Python tests + 8 isolated JavaScript UI tests |

These are measured results from a bounded synthetic prototype, not claims of production security, universal accuracy, or cost and latency savings.

## The problem

Agents can discover one another and exchange messages, but collaboration still raises three distinct questions:

- **Identity:** Did the claimed agent actually produce the work?
- **Correctness:** Is that work supported by the source and the task's rules?
- **Lifecycle:** What happens to downstream decisions and earned trust if an input is later corrected?

A signature proves origin and integrity, not correctness. TrustRelay adds independent validation and dependency tracking so a verified decision can be corrected while preserving valid work.

The demonstration uses four independently authored, synthetic supplier documents with varied layouts and distractors.

## Run locally

**Requirements:** Python 3.11+; optionally Node.js 24+ for the UI tests. No API key, npm install, or external service is needed for the default offline mode.

### macOS / Linux

```bash
git clone https://github.com/Devanshi83/TrustRelay.git
cd TrustRelay
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn trustrelay.app:app --host 127.0.0.1 --port 8000
```

### Windows (PowerShell)

```powershell
git clone https://github.com/Devanshi83/TrustRelay.git
cd TrustRelay
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn trustrelay.app:app --host 127.0.0.1 --port 8000
```

Use the installed Python 3.11+ version if the Windows launcher does not have 3.11 specifically.

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. Select **Offline** to reproduce the workflow without credentials.

<details>
<summary>Start with a fresh demo database without deleting previous work</summary>

Stop any running server with Ctrl+C. In the activated virtual environment:

```bash
TRUSTRELAY_DB="trustrelay-judge-$(date +%Y%m%d-%H%M%S).sqlite3" python -m uvicorn trustrelay.app:app --host 127.0.0.1 --port 8000
```

Windows PowerShell:

```powershell
$env:TRUSTRELAY_DB = "trustrelay-judge-$((Get-Date).ToString('yyyyMMdd-HHmmss')).sqlite3"
.\.venv\Scripts\python.exe -m uvicorn trustrelay.app:app --host 127.0.0.1 --port 8000
```

The default persistent file is `trustrelay.sqlite3`. A fresh database restores initial supplier quotes and neutral test-agent reputation.

</details>

## Reproduce the demonstration

| Step | What to do | What to inspect |
| :--- | :--- | :--- |
| 1. Discover | Open **Agents**, then inspect Atlas's profile. | Declared owner, capability, permission, public key and verified work history. |
| 2. Collaborate | In **Network**, launch the default task: 100 units, ₹9,000 budget, 5 days, quality ≥ 85. | Relay automatically discovers an analyst and a different-owner auditor; Fern Works wins at ₹7,400. |
| 3. Verify | Open a source node and **View audit evidence** in the verified Task Room. | Original source text, signed receipt, dependencies, collaboration thread and criteria checks. |
| 4. Recall | In **Work Recall**, revise Fern Works to ₹99 per unit and select **Revise & repair**. | Old decision becomes superseded; the new audited winner is Orbit Print at ₹8,200. Three quote receipts are reused. |
| 5. Challenge | Run all three attacks in **Safety lab**. | Actual defense outcomes, before/after trust, and the replacement task. |
| 6. Control | Use the network pause/resume control; inspect the task stop control and agent enable/disable controls. | The operator can stop queued or active work and prevent publication after an accepted stop. |

The [demo guide](DEMO_GUIDE.md) provides additional setup instructions and judge questions. The recorded video covers the task, Work Recall, all three attacks and human control in under three minutes.

## Work Recall: repair the decision, not the whole task

A source quote is not just text. It is a versioned input to a signed receipt, which becomes a dependency of the recommendation and its independent audit.

When a source changes, TrustRelay:

1. Preserves the old source revision and records the new one.
2. Traverses the dependency graph and supersedes the obsolete verified receipts and their dependent decisions.
3. Withdraws active success credit for invalidated work without treating an honest source revision as misconduct.
4. Reuses verified, unchanged quote receipts, collects the changed quote again, and independently audits a new recommendation.

For the recorded task, the change is observable:

| Supplier | Original unit price | Delivery | Quality | Initial decision |
| :--- | ---: | ---: | ---: | :--- |
| Fern Works | ₹74 | 4 days | 88 | Eligible; winner (₹7,400) |
| Orbit Print | ₹82 | 3 days | 92 | Eligible (₹8,200) |
| Pixel Press | ₹62 | 7 days | 95 | Misses deadline |
| Studio North | ₹95 | 2 days | 97 | Over budget |

After Fern Works changes to ₹99 per unit, its total is ₹9,900 and exceeds the budget. **Orbit Print becomes the cheapest eligible supplier at ₹8,200.** The changed quote, old recommendation and old audit are superseded in the clean single-task example. Three unchanged source quote receipts remain verified and one is newly collected: **3 / 4 = 75% reuse**.

Reuse is measured at the source-receipt level, not as a percentage reduction in money, model tokens, or processing time. In a workspace with multiple dependent tasks, recall can invalidate more than three receipts.

## System architecture

```mermaid
flowchart TD
    U["Operator · local web UI"] --> API["FastAPI · task queue"]
    API --> R["Relay · coordinator"]
    REG["Agent registry<br/>capabilities · permissions · owner · trust"] --> R
    R --> A["Atlas / Ember · quote analyst"]
    S["Versioned synthetic source documents"] --> A
    A --> V["Signed envelope + independent source check"]
    V -->|Accepted quote receipts| D["Relay · minimum eligible cost"]
    V -->|Rejected claim| R
    D --> I["Iris / Sage · independent audit"]
    I --> G["Approval and stop-aware publication gate"]
    G --> E["SQLite · signed receipts, events and outcomes"]
    E --> REG
    E --> W["Work Recall · dependency traversal"]
    S -. "Operator revises source" .-> W
    W -->|Recollect affected quote| A
    U -. "Pause / cancel" .-> G
```

### What each role contributes

| Component | Responsibility |
| :--- | :--- |
| **Relay — coordination** | Discovers eligible specialists, assigns scoped work, ranks eligible supplier quotes and requests an independent audit. |
| **Atlas / Ember — extraction** | Parses actual synthetic quote documents; optionally calls a configured model. Each receipt records the extraction provider and source revision. |
| **Iris / Sage — verification** | Compares source fields against independent expected records, then recomputes budget, deadline, capacity, quality and minimum-cost selection. |
| **Trust and identity services** | Enforce task- and version-bound Ed25519 envelopes, expiry, nonces, assignment permissions, owner separation and deduplicated outcome credit. |
| **Work Recall service** | Tracks receipt dependencies, supersedes affected descendants and permits verified unchanged evidence to be reused. |
| **Operator workspace** | Searchable agent profiles, live chronological task messages, evidence inspection, persisted attack results, task stop and network pause. |

The agents are separate scoped software roles within one local process, not three independent hosted LLMs. The live extraction role uses a model when requested; coordination, source comparison, final verification and reputation use deterministic code. See [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) for the complete design and data model.

### Evidence-backed reputation

The current-version trust estimate uses a neutral Beta(1,1) prior:

```text
trust = (verified successes + 1) / (verified successes + verified failures + 2)
```

A new agent begins at 50% with no verified outcomes. One independently confirmed failure moves that neutral estimate to 33.3%. Discovery filters by required capabilities, availability and declared-owner independence before ranking by evidence-backed reputation, with bounded trials for untested agents.

Unsupported feedback cannot create trust credit. Equivalent repeated successes do not earn additional credit for the same agent version. A correctly issued negative audit earns auditor credit; an incorrect recommendation is attributed to its actual producer. Superseded success credit is withdrawn, rather than converted into a misconduct failure.

## Safety Lab

![Actual first-run Safety Lab results: forged identity rejected, twenty unsupported ratings blocked, and incorrect work rejected with a replacement team.](docs/safety-lab.jpg)

| Evaluated attack | Observed controlled result | Trust effect |
| :--- | :--- | :--- |
| Impersonation | Legitimate signature accepted; forged signature rejected specifically by Ed25519 verification. | Attacker 50% → 50%; victim unchanged |
| Fake reviews | 20 of 20 unsupported submissions rejected, including 10 different-declared-owner attempts. Feedback on valid work creates no extra score credit. | 50% → 50% |
| Incorrect work | False source claim rejected by independent comparison. A replacement analyst completes a verified task. | 50% → 33.3% |

These are repeatable first-run fixtures, not prefilled UI results. Repeated attacks can change the starting score.

To run them without the browser or any keys, activate the virtual environment and execute:

```bash
python -m trustrelay.cli --attack impersonation
python -m trustrelay.cli --attack fake_reviews
python -m trustrelay.cli --attack bad_work
```

Run the complete synthetic task, all three attacks, and recall in isolated in-memory SQLite:

```bash
python -m trustrelay.cli
```

The command prints JSON results and exits nonzero if a required scenario fails.

## Optional live inference

Offline mode is the recommended reproducible baseline. For actual model-assisted extraction, copy [`.env.example`](.env.example) to a private `.env` file and configure one or more providers:

| Variable | Purpose |
| :--- | :--- |
| `GROQ_API_KEY`, `GROQ_MODEL` | First configured provider; default model ID `openai/gpt-oss-20b` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Next configured provider; default model ID `gemini-3.1-flash-lite` |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional final fallback to a running local Ollama server |

Model IDs and account quotas may change. The template names configurable models, not guarantees of availability.

```bash
# macOS / Linux: do not overwrite an existing .env.
cp -n .env.example .env
# Fill credentials in .env using your editor.
python -m trustrelay.cli --check-live
```

On Windows, use `Copy-Item .env.example .env` only if `.env` does not exist. Restart the web server and choose **Live model**. The one-batch check prints provider, model, fallback diagnostics and exact source-match count, never the API key.

The adapter attempts configured providers in order: Groq → Gemini → Ollama. Responses must satisfy the source-ID schema and independent factual checks. All configured providers failing is an explicit run failure; the user can retry offline. A rejected factual claim can trigger an independently selected replacement using the deterministic parser, clearly labeled in the task record.

My final recorded local run used Groq `openai/gpt-oss-20b`. Earlier provider-isolated checks yielded 4/4 exact source matches on both Groq and Gemini. Those are observed synthetic runs, not a model reliability benchmark.

**Never commit credentials, SQLite databases, local signing keys, virtual environments or backups.** Only synthetic source documents are sent to configured model providers.

## Validation and code map

Run from the repository root with the Python environment active:

```bash
python -m unittest discover -s tests -v
node --test tests/test_ui.mjs
```

On Windows without activation, substitute `.\.venv\Scripts\python.exe` for `python`.

| Validation | Result |
| :--- | :--- |
| Python regression suite | 44/44 passed |
| JavaScript UI regression suite | 8/8 passed |
| Full deterministic CLI workflow | Verified initial task, 3 passed attacks and verified repaired decision |

The submission commit was checked again on 28 December 2026 (Python 3.12 and Node 24). Tests cover provider failover with mocks, source-ID binding, signed envelopes and replay protection, pause/cancel safety, independent negative audits, selective recall, persisted attack reports and actual UI result rendering. The backend tests and CLI use isolated data; they do not require live API access.

| Location | Purpose |
| :--- | :--- |
| [`trustrelay/app.py`](trustrelay/app.py) | HTTP API, local operator access and UI serving |
| [`trustrelay/core.py`](trustrelay/core.py) | Agent registry, orchestration, signatures, assignments, receipts and task controls |
| [`trustrelay/agents/`](trustrelay/agents/) | Extraction, deterministic selection and independent audit |
| [`trustrelay/services/`](trustrelay/services/) | Trust estimation, discovery ranking and dependency traversal |
| [`trustrelay/providers.py`](trustrelay/providers.py) | Bounded provider requests, response validation and fallback |
| [`trustrelay/demo.py`](trustrelay/demo.py) | Synthetic source documents and independent expected records |
| [`trustrelay/static/`](trustrelay/static/) | Local HTML, CSS and JavaScript workspace |
| [`tests/`](tests/) | Backend, provider and isolated UI regressions |
| [`SYSTEM_DESIGN.md`](SYSTEM_DESIGN.md) | Design decisions, architecture and schemas |
| [`DEMO_GUIDE.md`](DEMO_GUIDE.md) | Reproduction guide and judge questions |
| [`HACKATHON_NOTES.md`](HACKATHON_NOTES.md) | Design rationale, validation results and development log |

## Scope, limitations and next steps

TrustRelay is a functioning research prototype, not a production marketplace or procurement service. It stays local, uses synthetic identities and inputs, and does not execute payments, purchases, messages, posts, shell commands or real vendor transactions.

| Current boundary | Next genuine engineering milestone |
| :--- | :--- |
| Centrally simulated identities and locally held signing keys; declared owners are not externally attested. | Remote enrollment, external owner attestation, isolated agent signing and credential revocation. |
| Controlled synthetic validation; collusion and arbitrary open-ended LLM verification are not solved. | Domain-specific verifiers, independently sourced evidence, malicious-owner and collusion evaluation. |
| One process, bounded worker queue and SQLite. | Shared durable event and receipt storage, separate workers, indexed dependency traversal, concurrency and load tests. |
| Recall changes decision artifacts, not irreversible external actions. | Explicit approval and compensation policies for real action integrations. |

Keep the default server on loopback. Pause requests cancellation and prevents a subsequent publication after acceptance, but an already-in-flight model request may finish. A remote deployment would require operator authentication, HTTPS, secret management, isolated execution, and production security review; the diagnostic attack lab is not intended for public operation.

## Design decisions and development ownership

**Devanshi Gupta — project owner, product and system design.**

I selected Problem 2 after weighing the three challenge statements for differentiation, feasibility, future scope and the ability to demonstrate a working solution. I set the project direction, defined the collaboration workflow and architecture, prioritized features, and tested the local prototype against the intended behavior.

The decisions that shaped TrustRelay:

| Decision | Rationale |
| :--- | :--- |
| Build a scoped collaboration network, not another multi-agent chat interface. | The task must produce an accountable outcome, with clearly identifiable contributions and independently checkable evidence. Procurement supplies objective constraints for evaluating correctness. |
| Separate model-assisted extraction from deterministic decision and audit rules. | A model response can be plausible but factually wrong. A signature establishes who produced a record; source verification establishes whether it is correct. |
| Derive trust from verified work rather than peer ratings. | Identity and popularity alone are insufficient. Reputation needs evidence, independent validation and protection against duplicate credit. |
| Prioritize Work Recall as the differentiator. | Trust must survive changing evidence. Invalidating only affected dependencies preserves unaffected work and prevents obsolete decisions from remaining authoritative. |
| Make the prototype reliable and inspectable. | I chose a local-first demonstration with separate live providers, an offline path, visible execution provenance, and a clear workflow rather than adding an unfinished public marketplace. |

I configured the live model providers privately, ran provider-specific checks and tested the task, safety scenarios and source-revision workflow on macOS. When extraction returned correct numbers under incorrect source IDs and another provider timed out, the corrective direction was to constrain identifiers and bound provider requests rather than relax verification. Both providers subsequently achieved 4/4 exact source matches on the synthetic health check.

**Development method:** ChatGPT served as a research and coding copilot for comparing alternatives, implementing and refining the prototype, developing tests and improving documentation. I owned the product direction, architectural decisions, trade-offs, feature priorities, visual direction and final validation. The [design and validation journal](HACKATHON_NOTES.md) records the decisions and observed results in more detail.

---

TrustRelay · Dumroo Hackathon 2026 · Problem 2
