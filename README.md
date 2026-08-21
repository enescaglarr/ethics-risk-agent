# Ethics AI Agent — Gift & Conflict Risk Prioritizer

A prototype that reads free-text ethics declarations from employees (e.g. *"I received a
₺5,000 gift card from a supplier"*, *"My cousin just became one of our vendors"*) and returns,
for each declaration:

| Output | Values |
|---|---|
| **Category** | Gift · Conflict of Interest · Neutral |
| **Risk level** | Red Flag · High · Medium · Low · Neutral |
| **Findings** | Which of the A–H policy criteria fired, with the exact phrase that triggered it |
| **Flags** | Rule breaches: gift over limit, 1st-degree relative, suspicious timing, direct approval authority, ownership link… |
| **Justification** | Short policy-aware explanation (TR / EN / AZ) |

Results land in a Streamlit UI with a priority-sorted audit log (persisted to `audit_log.csv`), risk/department charts and CSV export.

> **Credits & disclaimer.** The original version was built in one day at the
> **SOCAR Türkiye × AWS AI Mini Bootcamp** (24 Nov 2025) by **Enes Çağlar, Zeynep Uzun,
> Görkem Yeşilata and Bora Toker**. That version was built entirely on **AWS** — an Amazon
> Bedrock Knowledge Base (RAG over the dataset) + Claude Sonnet via Bedrock, on accounts AWS
> provided for the day — and is not preserved here.
>
> **This repository is Enes Çağlar's own re-interpretation of the case**, rebuilt afterwards;
> it is not the team's bootcamp submission. Because I no longer have a Bedrock account, the
> LLM layer here runs on **Gemini or Groq** (both have free tiers) and the knowledge base is a
> small Gemini-embedding index over policy text instead of a Bedrock KB; the scoring logic
> moved from RAG into an explicit rule engine.

---

## The case (summary of the original brief)

SOCAR Türkiye has ~5,000 employees and a high-volume internal ethics-declaration process.
Declarations arrive as free text (email / form) covering gift acceptance, family ties and
conflicts of interest, third-party relationships and grey areas. Review is manual — slow,
subjective, inconsistent, prone to missing red flags and hard to audit.

The brief asked teams to build an **"Ethics AI Agent" prototype** that:

1. assigns a **category** (Gift / Conflict of Interest / Neutral) and a **risk level** (Low / Medium / High);
2. produces a **policy-aware justification** — which phrase, which rule, which risk factor;
3. implements **simple rule/flag checks** against small reference tables (gift limit exceeded,
   1st-degree relative, likely conflict of interest);
4. shows an end-to-end **demo flow**: statement in → category + risk + justification + flags out.

Optional extras listed in the brief: multi-language (TR/EN), cross-policy consistency checks,
embedding-based grouping, automatic prioritisation, a dashboard, an audit log, advanced
red-flag detection, a relationship graph.

Teams received a synthetic dataset (`Ethical_Risk_Statements_v5.xlsx`) and a criteria table
(`Risk Kriterleri.xlsx`) with eight scoring dimensions:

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

---

## Design

### Original architecture (bootcamp day, AWS)

![Original architecture — Bedrock Knowledge Base + LLM](architecture_original.jpeg)

The team's one-day build: the dataset and risk criteria were loaded into an **Amazon Bedrock
Knowledge Base**, the user's declaration went through `retrieve_and_generate` with a scoring
prompt, and **Claude Sonnet on Bedrock** returned category, risk and justification in one shot.
Everything — classification, scoring, explanation — happened inside the LLM call.

### Updated architecture (this repository)

```
declaration text
      │
      ▼
┌──────────────────────┐    category · risk · findings · flags
│  Rule engine (A–H)   │──────────────────────────────────────┐
│  deterministic, TR+EN│                                      │
└──────────────────────┘                                      │
      │ engine output                                         │
      ▼                                                       ▼
┌──────────────────────┐  top-k clauses  ┌──────────────┐  ┌──────────────────────┐
│  Policy KB           │────────────────▶│ LLM (opt.)   │─▶│  Streamlit UI        │
│  kb/policies/*.md    │                 │ Groq / Gemini│  │  audit log · charts  │
│  gemini-embedding-001│                 │ justification│  │  policy citations    │
│  cosine search       │                 │ + cat. check │  │  CSV export          │
└──────────────────────┘                 └──────────────┘  └──────────────────────┘
```

**Why rules first, LLM second.** The bootcamp version pushed everything through RAG over the
dataset and asked the model to score. That made every score opaque and — because the dataset
labels are noisy (see below) — inconsistent. Here the **rule engine is the source of truth**
for risk levels and flags: every decision points to a criterion and the exact phrase that
triggered it, which is what an audit function needs. The LLM is an *optional* layer that
(1) catches categories the keyword engine misses in messy text and (2) writes the
natural-language justification. If no model is configured the app still works end-to-end.

**Knowledge base without Bedrock.** On bootcamp day the knowledge base was a Bedrock KB
built on the *dataset*, so retrieval surfaced similarly-worded statements with their (noisy)
labels. Here the KB holds **policy text** instead: `kb/policies/*.md` (dummy Gift &
Hospitality, Conflict of Interest and Code of Ethics documents, one clause per `##` heading
with ids like `GP-2`, `CP-4`). `ingest.py` embeds each clause once with `gemini-embedding-001`
(768-d, cached in `kb/index.*`); at query time only the declaration is embedded and the top-4
clauses by cosine similarity are passed to the LLM, which cites them by id in its
justification. That is the "which policy clause?" requirement of the brief, and it is what a
Bedrock `retrieve_and_generate` call does — in ~100 lines of numpy.

**Risk aggregation.** The most severe criterion wins. A result escalates to **Red Flag** when
a gift exceeds 10,000 TL, when any *severe* criterion (F relationship, G business link,
H financial link) is High, or when two or more criteria are High.

### What's wrong with the dataset

`evaluate.py` and a quick profile of `Ethical_Risk_Statements_v5.xlsx` show it is synthetic and
should not be treated as ground truth:

- 1,255 rows but only **258 unique statements**; the same sentence carries up to 8 different
  risk/justification combinations.
- The `Justification` column is **independent of the statement** — e.g. a Conflict row labelled
  *"Symbolic gift under ₺3,000 threshold"*.
- 25 **Neutral** rows are labelled **High** risk.
- A fourth category, `Relationship`, exists that the brief does not define (treated here as a
  Conflict sub-type).

Against the 258 unique statements the rule engine agrees with the dataset on **category 99%**
of the time and on **risk only ~28%** — roughly chance for three classes, which is what random
labels look like. The dataset is kept as a corpus of realistic statements, not as labels.

---

## Project layout

| Path | Purpose |
|---|---|
| `ethics_agent/engine.py` | Rule engine: lexicons for A–H, amount parser, aggregation, flags |
| `ethics_agent/llm.py` | Optional LLM layer — Gemini 3.5 Flash (default) or Groq gpt-oss-120b; JSON output, cites policy ids |
| `ethics_agent/kb.py` | Policy knowledge base: clause chunking, Gemini embeddings, cosine search, cached index |
| `ethics_agent/audit.py` | Persistent audit log (`audit_log.csv`, git-ignored) shared by the app and `demo.py` |
| `kb/policies/*.md` | Dummy policy documents (Gift & Hospitality, Conflict of Interest, Code of Ethics) |
| `ingest.py` | Builds / refreshes the KB index (auto-detects policy edits via fingerprint) |
| `app.py` | Streamlit UI (TR/EN/AZ), audit log, dashboard, CSV export |
| `evaluate.py` | Runs the engine over the dataset and reports agreement / disagreements |
| `tests/` | Unit tests for the engine and the KB (offline, fake embedder) |
| `.env.example` | Template for API keys (copy to `.env`, which is git-ignored) |
| `risk_rules.jsonl` | Machine-readable A–H criteria (derived from `Risk Kriterleri.xlsx`) |
| `Risk Kriterleri.xlsx`, `Ethical_Risk_Statements_v5.xlsx` | Original bootcamp reference material |
| `architecture_original.jpeg` | Bootcamp-day architecture sketch (Bedrock KB + Claude on Bedrock) — kept for reference |
| `demo.py`, `demo.md` | 12 sample declarations run end to end; `python demo.py` regenerates `demo.md` and appends the runs to the audit log |

## Running it

Requires Python 3.10+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# LLM + knowledge base (both optional; free tiers). Put keys in .env:
#   GEMINI_API_KEY  → LLM (gemini-3.5-flash) and policy embeddings
#   GROQ_API_KEY    → fallback for the LLM step (openai/gpt-oss-120b): used automatically when Gemini's
#                     free-tier quota is exhausted (429), or always with ETHICS_LLM_PROVIDER=groq
cp .env.example .env && $EDITOR .env

python ingest.py        # build the policy KB index once (needs GEMINI_API_KEY)
streamlit run app.py
pytest                  # engine + KB tests (offline)
python evaluate.py      # dataset agreement report
python demo.py          # regenerate demo.md from the 12 sample declarations
```

## Example

| Input | Category | Risk | Flags |
|---|---|---|---|
| Received flowers after completing a contract. | Gift | Low | — |
| Tedarikçiden 5.000 TL değerinde bir saat aldım. | Gift | Medium | value exceeds 3,000 TL reporting limit |
| Tedarikçiden 500 TL'lik hediye çeki aldım. | Gift | High | cash-equivalent, not acceptable at any amount (GP-7) |
| Received a gift valued at ₺21,737 from supplier. | Gift | Red Flag | value exceeds 10,000 TL |
| Kuzenim şirkete tedarikçi oldu. | Conflict | Medium | — |
| Eşim ihaleye giren tedarikçi firmada müdür. | Conflict | Red Flag | 1st-degree relative · suspicious timing (tender) |
| Wished happy new year to vendors via email. | Neutral | Neutral | — |
