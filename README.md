# Ethics AI Agent

**Live demo:** https://enescaglar.com/demo/gift-conflict-prioritizer/

Ethics AI Agent is a gift & conflict-of-interest risk prioritizer for employee ethics declarations. It reads a free-text statement (e.g. *"I received a ₺5,000 gift card from a supplier"*, *"My cousin just became one of our vendors"*) and returns a category, a risk level, the policy criteria that fired, red flags, and a policy-cited justification. It pairs a deterministic rule engine with a small Gemini-embedding knowledge base over policy text and an optional LLM layer (Gemini or Groq), all behind a Streamlit dashboard with a persistent audit log.

> **Credits & disclaimer.** The original version was built in one day at the **SOCAR Türkiye × AWS AI Mini Bootcamp** (24 Nov 2025) by **Enes Çağlar, Zeynep Uzun, Görkem Yeşilata and Bora Toker**, entirely on AWS (Amazon Bedrock Knowledge Base + Claude Sonnet). **This repository is Enes Çağlar's own re-interpretation of the case**, rebuilt afterwards without a Bedrock account; it is not the team's bootcamp submission. See [Credits](#credits).

## Quick Start

For anyone who just wants the commands — see the [Detailed Setup Guide](#detailed-setup-guide) below for explanations, verification steps, and troubleshooting.

```bash
# 1. Clone and install
git clone https://github.com/enescaglarr/ethics-risk-agent.git
cd ethics-risk-agent
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure environment (optional — the rule engine works with no keys at all)
cp .env.example .env
# open .env and paste a GEMINI_API_KEY (free tier) — enables the LLM justification + policy knowledge base

# 3. Build the policy knowledge base index (only if you set GEMINI_API_KEY)
python ingest.py

# 4. Run
streamlit run app.py
```

Open http://localhost:8501. A Gemini key is only needed for the LLM justification and the policy-clause citations — classification, risk scoring, flags, dashboard and audit log work without any key.

## Detailed Setup Guide

### 1. Install prerequisites

You need Python 3.10+ and Git.

| Tool | Check if installed | Install if missing |
|---|---|---|
| Python 3.10+ | `python3 --version` | [python.org/downloads](https://www.python.org/downloads/) |
| Git | `git --version` | [git-scm.com/downloads](https://git-scm.com/downloads) |

The code uses `str | None` and `list[...]` type syntax, so Python 3.9 or older will fail at import time.

### 2. Clone the repo and install Python dependencies

```bash
git clone https://github.com/enescaglarr/ethics-risk-agent.git
cd ethics-risk-agent
python3 -m venv .venv
```

Activate the virtual environment (repeat this every time you open a new terminal for the project):

```bash
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows (cmd/PowerShell)
```

Then install dependencies:

```bash
pip install -r requirements.txt
```

This installs Streamlit, pandas, numpy, Altair, the Gemini (`google-genai`) and Groq SDKs, python-dotenv and pytest into the virtual environment only.

### 3. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in:

| Variable | What it is | Required? |
|---|---|---|
| `GEMINI_API_KEY` | Key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (free tier). Used for the LLM step (`gemini-3.5-flash`) **and** the policy embeddings (`gemini-embedding-001`) | Only for LLM justification + policy citations |
| `GROQ_API_KEY` | Key from [console.groq.com](https://console.groq.com) (free tier). Fallback for the LLM step (`openai/gpt-oss-120b`) — used automatically when Gemini's daily quota is exhausted, or always with `ETHICS_LLM_PROVIDER=groq` | Optional |

Optional overrides (not in `.env.example`, read from the environment if set): `ETHICS_LLM_PROVIDER=gemini|groq|none`, `ETHICS_LLM_MODEL`, `ETHICS_EMBED_MODEL`, `ETHICS_AUDIT_LOG` (path of the CSV audit log).

`.env` is gitignored — your real keys never get committed. `.env.example` (with empty values) is the template that ships in the repo.

### 4. Build the policy knowledge base

```bash
python ingest.py
```

Requires `GEMINI_API_KEY`. This reads the three policy documents in `kb/policies/`, splits them into 20 clauses (`GP-1…8`, `CP-1…7`, `CE-1…5`), embeds each once with `gemini-embedding-001` (768-d) and caches the result in `kb/index.json` + `kb/index.npy` (gitignored). It takes about 2 seconds and one API call. Re-run it whenever you edit a policy file — the app detects a stale index via a content fingerprint and tells you to re-ingest.

Verify it worked:

```bash
python -c "from ethics_agent import kb; print(kb.status())"
```

Should print `20 policy clauses / gemini-embedding-001`.

### 5. Run the application

```bash
streamlit run app.py
```

Open http://localhost:8501. The sidebar shows which LLM provider and knowledge base are active, e.g. `LLM: gemini / gemini-3.5-flash (fallback: groq)` and `KB: 20 policy clauses`. To stop the server, press Ctrl+C in that terminal.

Run the tests and the sample demo:

```bash
pytest                 # 15 offline tests (engine + KB with a fake embedder)
python evaluate.py     # rule engine vs. the bootcamp dataset labels
python demo.py         # runs 12 sample declarations, regenerates demo.md, appends them to the audit log
```

**Troubleshooting:**

| Symptom | Cause | Fix |
|---|---|---|
| Sidebar says `LLM: off (no provider configured)` | No key in `.env` | Fine if you only want the rule engine. Otherwise add `GEMINI_API_KEY` (or `GROQ_API_KEY`) and restart |
| Sidebar says `KB: no index (run: python ingest.py)` | Index not built, or policies changed since the last build | `python ingest.py` |
| `KB: index ready … but GEMINI_API_KEY not set` | Index exists but queries can't be embedded | Add `GEMINI_API_KEY` — the KB needs it at query time too |
| `— quota hit: gemini` appears in the sidebar; results say `via groq / …` | Gemini free-tier daily quota exhausted; the app fell back to Groq | Expected. Quota resets daily. Without a Groq key the app falls back to the rule engine alone |
| Result shows *"LLM suggested Neutral; rule-engine category kept for review"* | The LLM disagreed with the engine | By design: the LLM may escalate a category but never downgrade one to Neutral. Treat it as a review hint |
| `ImportError` / `TypeError: unsupported operand type(s) for \|` | Python < 3.10 | Install Python 3.10+ and recreate the venv |
| `streamlit: command not found` | venv not activated | `source .venv/bin/activate` |
| `Port 8501 is already in use` | A previous Streamlit run is still alive | `lsof -i :8501` → `kill <pid>`, or `streamlit run app.py --server.port 8502` |

## Description of Files and Folders

**`app.py`:**

Streamlit application — sidebar (language switch TR/EN/AZ, employee name, department, declaration), result panel (risk box, flags, LLM justification, cited policy clauses, criteria table), admin dashboard (KPIs, risk and department charts, priority-sorted audit log, CSV export, clear log).

**`ethics_agent/`:**

- `engine.py` — the rule engine. Turkish + English lexicons for the A–H criteria, amount parser (`5.000 TL`, `₺10931`, `5 bin`, `10k`), relationship degree, timing, frequency, intent, business link, financial link, cash-equivalent and declined-offer detection; aggregation and red-flag rules. Deterministic, no network.
- `kb.py` — policy knowledge base: clause chunking of `kb/policies/*.md`, Gemini embeddings, cosine top-k search, fingerprinted on-disk cache.
- `llm.py` — optional LLM layer. Provider chain Gemini → Groq with automatic fallback on quota errors; structured JSON output; fills any missing fields from the engine; never lets the LLM downgrade a finding to Neutral.
- `audit.py` — persistent CSV audit log shared by the app and `demo.py`.

**`kb/policies/`:**

Dummy policy documents written for this project (not SOCAR's real policies), one clause per `##` heading: `gift_policy.md` (GP-1…8), `conflict_policy.md` (CP-1…7), `code_of_ethics.md` (CE-1…5). Replace them with real policy text and re-run `ingest.py`.

**`ingest.py`:**

Builds / refreshes the knowledge base index.

**`demo.py` / `demo.md`:**

12 sample declarations (Turkish and English, covering every risk level and the tricky edge cases) run through the full pipeline. `demo.md` is the generated report; running `demo.py` also appends the 12 results to the audit log so the dashboard is populated.

**`evaluate.py`:**

Runs the rule engine over the bootcamp dataset and reports agreement with its labels (see [Dataset note](#dataset-note)).

**`tests/`:**

`test_engine.py` (amount parsing, every risk level, de-escalation, caps, cash-equivalents, declined offers, repeated gifts) and `test_kb.py` (chunking, index build and search with a fake embedder — no API calls).

**`Ethical_Risk_Statements_v5.xlsx`, `Risk Kriterleri.xlsx`, `risk_rules.jsonl`:**

Reference material handed out at the bootcamp: the sample dataset, the A–H criteria table, and its machine-readable JSONL form.

**`architecture.png`, `architecture_original.jpeg`:**

Current architecture and the bootcamp-day sketch (Bedrock KB + LLM), kept for reference.

**`requirements.txt`, `.env.example`, `.gitignore`, `LICENSE` (MIT), `README.md`.**

Generated and gitignored at runtime: `.env`, `kb/index.json`, `kb/index.npy`, `audit_log.csv`.

## Features

### Screening

- **Category**: Gift · Conflict of Interest · Neutral
- **Risk level**: Red Flag · High · Medium · Low · Neutral
- **Criteria findings**: which of the A–H criteria fired, at what level, with the exact phrase that triggered it
- **Flags**: gift over the 3,000 TL reporting limit or the 10,000 TL hard limit; cash-equivalent gift (gift card, voucher — not acceptable at any amount); suspicious timing (tender, negotiation, pre-contract); 1st-degree relative; direct decision authority; ownership or financial link; personal-gain wording; declined offer (still reportable)
- **Justification**: 2–4 sentences in the UI language citing the declaration and the policy clause ids (`GP-2`, `CP-4`, …)
- **Supporting policy clauses**: the top-4 retrieved clauses with similarity scores

### Dashboard

- KPIs: total, Red Flag, High, Medium, number of departments
- Risk distribution (fixed order, colour-coded) and department breakdown charts
- Audit log sorted by priority (Red Flag first), persisted to `audit_log.csv` across restarts, CSV download, clear button
- UI in Turkish, English and Azerbaijani; the LLM writes its justification in the selected language

### Robustness

- Works end to end with no API key (rule engine only)
- Gemini → Groq fallback when the free-tier quota is hit; sidebar shows which provider answered
- Missing or malformed LLM fields are filled from the engine instead of breaking the page
- Name and department never influence the score — the same declaration gets the same result regardless of who files it; they only appear in the audit log

## Technical Details

### Architecture

![Architecture](architecture.png)

**Rule engine decides, knowledge base grounds, LLM explains, Streamlit shows.** The most severe criterion wins; a result escalates to **Red Flag** when a gift exceeds 10,000 TL, when any *severe* criterion (F relationship, G business link, H financial link) is High, or when two or more criteria are High. Two corrections keep the engine sensible: a post-project thank-you gift whose only non-Low criterion is the supplier source stays Low, and a friend-level relationship with no decision authority or financial link is capped at Medium.

### Risk criteria (A–H)

| # | Criterion | Low | Medium | High |
|---|---|---|---|---|
| A | Gift value | 0–3,000 TL | 3,001–10,000 TL | > 10,000 TL |
| B | Gift source | internal employee | supplier | client / public sector / partner |
| C | Timing | after project | during project | before contract / tender |
| D | Frequency | once | 2–3 times | continuous |
| E | Context / intent | thank-you, symbolic | professional gesture | personal gain |
| F | Relationship type | friend / acquaintance | distant relative | spouse / sibling / close family |
| G | Link to business | independent function | indirect | directly in the decision process |
| H | Financial / ownership link | none | indirect investment / consulting | partnership / shares / direct gain |

### Knowledge base without Bedrock

On bootcamp day the knowledge base was a Bedrock KB built on the *dataset*, so retrieval surfaced similarly-worded statements with their (noisy) labels. Here the KB holds **policy text** instead. `ingest.py` embeds each clause once with `gemini-embedding-001`; at query time only the declaration is embedded and the top-4 clauses by cosine similarity are passed to the LLM, which cites them by id. That is the "which policy clause?" requirement of the brief, and it is what a Bedrock `retrieve_and_generate` call does — in about 150 lines of numpy. Measured: index build 2.2 s for 20 clauses, query ~0.4 s (network), rule engine ~10 ms, LLM ~4 s.

### LLM layer

The LLM is deliberately narrow: it may relabel Gift ↔ Conflict or escalate Neutral → Gift/Conflict when the keyword engine missed something, and it writes the justification and summary. It cannot change the risk level or flags, and it cannot downgrade a finding to Neutral (its opinion is shown as a review note instead) — missed risks are the expensive error in ethics screening. Output is requested as strict JSON; Gemini uses a response schema, Groq uses JSON mode with engine-side gap filling.

### Dataset note

`Ethical_Risk_Statements_v5.xlsx` is synthetic and should not be treated as ground truth: 1,255 rows but only **258 unique statements**; the `Justification` column is independent of the statement; 25 *Neutral* rows are labelled *High*; and a fourth category, `Relationship`, exists that the brief doesn't define. Against the 258 unique statements the rule engine agrees on **category 100%** of the time and on **risk ~29%** — roughly chance for three classes, which is what random labels look like. The dataset is kept as a corpus of realistic statements, not as labels.

### The original brief (summary)

SOCAR Türkiye's ~5,000 employees file ethics declarations as free text; manual review is slow, subjective and prone to missing red flags. Teams were asked to build an *Ethics AI Agent* prototype that assigns a category (Gift / Conflict / Neutral) and risk level (Low / Medium / High), produces a policy-aware justification, implements simple rule/flag checks against small reference tables, and demos the flow end to end. Optional extras: multi-language, dashboard, audit log, advanced red-flag detection, prioritisation.

## Example Usage

Type a declaration in the sidebar, pick a language, press **Analyze**. Twelve worked examples with full output are in [demo.md](demo.md); the short version:

| Declaration | Category | Risk | Flags | Clauses |
|---|---|---|---|---|
| Proje tamamlandıktan sonra tedarikçiden teşekkür amaçlı bir kutu çikolata aldım. | Gift | 🟢 Low | — | GP-4, GP-1 |
| Tedarikçi firma 7.500 TL değerinde bir akşam yemeği davetinde bulundu, henüz kabul etmedim. | Gift | 🟠 Medium | > 3,000 TL · declined offer | GP-2, GP-4 |
| Müşterimiz olan kamu kurumundan 15.000 TL değerinde saat hediye edildi. | Gift | 🚩 Red Flag | > 10,000 TL | GP-2 |
| Kuzenim bizim distribütörlerimizden birinde satış müdürü olarak işe başladı. | Conflict | 🟠 Medium | — | CP-3, CP-2 |
| Kardeşim ihaleye teklif veren taşeron firmanın ortağı ve ben ihale komisyonundayım. | Conflict | 🚩 Red Flag | tender · 1st-degree · authority · ownership | CP-3, CP-4, CP-5 |
| Bayramınız kutlu olsun diye tüm tedarikçilere toplu e-posta gönderdim. | Neutral | ⚪ Neutral | — | GP-8 |
| Received a ₺2,000 gift card from a vendor during an ongoing tender evaluation. | Gift | 🚩 Red Flag | cash-equivalent · tender | GP-4, CE-4 |
| Satın alma sürecini ben yönetiyorum ve teklif veren firmalardan birinin danışmanıyım. | Conflict | 🚩 Red Flag | decision authority | CP-4, CP-5 |

The same 12 declarations produce identical category / risk / flags / clauses in Turkish, English and Azerbaijani — only the justification language changes.

## Credits

Original bootcamp team (SOCAR Türkiye × AWS AI Mini Bootcamp, 24 Nov 2025):

- Enes Çağlar
- Zeynep Uzun
- Görkem Yeşilata
- Bora Toker

This repository: Enes Çağlar's own re-interpretation, built after the bootcamp. Policy documents in `kb/policies/` are illustrative dummies written for this project, not SOCAR Türkiye policy.
