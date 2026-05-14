# OI Score — Architecture (plain English)

This document is the conceptual walk-through. It assumes no prior context. If something here is unclear, that's a bug in this doc — open an issue.

---

## The one-paragraph version

The OI Score takes a company's public website plus any documents the user provides, **extracts** the operational facts buried inside (decisions, policies, owners, thresholds, processes), **assembles** them into a graph where contradictions and gaps are visible, and **judges** that graph against a published rubric using an LLM at a fixed temperature. The output is a score, a per-dimension breakdown, and a list of named gaps cited back to the user's own source text.

---

## The pipeline, stage by stage

```
  ┌────────────┐    ┌─────────────┐    ┌──────────────┐    ┌────────────┐    ┌──────────┐
  │ 1. Ingest  │ -> │ 2. Extract  │ -> │ 3. Assemble  │ -> │ 4. Judge   │ -> │ 5. Report│
  │ web + docs │    │ NER + LLM   │    │ Context Graph│    │ LLM × N     │    │ md + png │
  └────────────┘    └─────────────┘    └──────────────┘    └────────────┘    └──────────┘
```

### Stage 1 — Ingest

**Goal:** turn "a URL and/or a folder of files" into a flat list of clean text blocks.

**What we do:**
- For a URL: fetch a **curated set of paths** (`/`, `/about`, `/services`, `/pricing`, `/careers`, `/faq`, `/help`, `/blog`, `/docs`) plus anything in `sitemap.xml`, capped at N pages, depth 2, same-domain only.
- For each page, use `trafilatura` to extract the main content (strips nav, footer, cookie banners).
- For uploaded files: `pypdf` for PDFs, plain text for `.md` / `.txt`, `python-docx` for `.docx`.

**Output:** `corpus.jsonl`, one record per text block:
```json
{"source": "https://example.com/about", "section": "Our values", "text": "We refund any order under $50 within 14 days...", "block_id": "a1b2"}
```

**Why this matters:** every downstream stage cites the `block_id`. The final report can show the user the exact paragraph that triggered each finding. Nothing is invented.

---

### Stage 2 — Extract

**Goal:** turn unstructured prose into typed JSON facts.

This is the **hybrid** part of the pipeline.

**Pass A — Cheap atoms (deterministic).**
- `spaCy` Named Entity Recognition for people, organizations, money amounts, dates, percentages, locations.
- Regex for shape-detectable values: `$\d+`, `\d+%`, `within \d+ days`, `at least \d+`.
- Output: a list of typed "atoms" each pointing back to a `block_id` and character span.

**Pass B — Structured LLM extraction.**
For each text block, we call an LLM with a **fixed prompt** asking it to fill in a Pydantic schema:

```python
class Decision(BaseModel):
    name: str
    owner: str | None
    trigger: str
    action: str
    threshold_value: float | None
    threshold_unit: str | None
    source_quote: str
```

Modern LLM APIs (Anthropic, OpenAI) support **structured output mode** — they will only return JSON matching your schema. The model does the **interpretation**; the output is strictly typed.

Same idea for `Policy`, `Process`, `Role`, `Exception`.

**Determinism:** temperature=0, prompt versioned, model name pinned, output cached by hash of (block_text + prompt_version + model). Same input ⇒ same output.

**Output:** `extractions.jsonl`, one record per extracted fact, each citing its source block.

---

### Stage 3 — Assemble (the Context Graph)

**Goal:** merge all the extracted facts across all blocks into a single graph where you can *see* gaps and contradictions.

**This is pure code, no LLM.**

- **Nodes:** unique entities. A decision named "Refund Eligibility" mentioned in 4 blocks becomes one node with 4 source citations.
- **Deduplication:** by name match + embedding similarity threshold (so "Refund Policy" and "Refund Rules" collapse to one node).
- **Edges:**
  - `references` — decision X invokes policy Y
  - `owns` — role R owns process P
  - `contradicts` — two source blocks state different thresholds/owners/conditions for the same node
  - `dangling` — referenced by name but never defined (e.g., "see escalation procedure" with no escalation procedure anywhere)

**Storage:** a single JSON file per run. We do **not** need Neo4j or any graph database for v1. The graph is small (hundreds of nodes, not millions).

**The contradictions and dangling edges are the gold.** Those are auto-detected operational gaps with zero LLM judgment required.

---

### Stage 4 — Judge

**Goal:** score the graph against the rubric.

The [rubric](../rubric/v0.1.yaml) defines N dimensions (Decision Clarity, Rule Consistency, Owner Attribution, etc.). Each dimension specifies what a 1, 3, and 5 look like, and how much weight it carries.

For each dimension:
1. Pull the relevant slice of the graph (e.g., for *Owner Attribution*, all process and decision nodes plus their `owns` edges).
2. Render a **fixed prompt template** with that slice plus the rubric definition.
3. Call the LLM at temperature 0, three times (multi-pass voting).
4. Take the majority sub-score. Capture the model's narrative + the node IDs it cited as evidence.

**Output:** `judgment.json` — per-dimension `{sub_score, evidence_node_ids, narrative}`.

**Why an LLM and not a formula?** Because the judgment is "does this body of operational signal feel coherent enough that AI built on top of it would be useful?" That's a semantic judgment, not arithmetic. The LLM is well-suited for it provided we ground its inputs (graph slices, not raw text) and pin its parameters.

---

### Stage 5 — Report

**Goal:** turn `judgment.json` + `graph.json` into something a human shares.

- `report.md` — narrative report: overall score, per-dimension breakdown, top 5–10 named gaps each with source citation, top 1 generated drop-in fix (a context card the user can paste into ChatGPT today).
- `graph.png` — visual graph with gap nodes highlighted in red. The screenshot people share.
- `score-card.json` — machine-readable for the (future) web UI and leaderboard.

Every run is reproducible: report header includes rubric version, model name, prompt versions, and a content hash.

---

## Determinism design (the Factory.ai problem)

LLMs are non-deterministic by default. We make this engine deterministic on the same input by:

1. **Temperature = 0** for all extraction and judging calls.
2. **Pinned model name** in the rubric version (e.g., `claude-3.7-sonnet-20250120`). Bumping the model bumps the rubric version.
3. **Prompt versioning** — every prompt template lives in `oi_score/prompts/` with a version suffix.
4. **Content-hash cache** — `(model + prompt_version + input_text) → output` cached on disk. Re-running on the same corpus skips the LLM entirely.
5. **Multi-pass voting** — for the judging stage, run 3× and take the majority sub-score to absorb any residual variance.
6. **Version stamps in the report** — so two reports with the same stamps are guaranteed equivalent. Factory.ai's reported variance under this scheme: <0.6%. We aim for the same.

---

## What we deliberately are *not* doing in v1

- **No graph database.** JSON file is enough.
- **No vector database as primary storage.** Embeddings only for dedup similarity; cached.
- **No agentic framework** (LangGraph, CrewAI). Linear pipeline. Easier to debug, fully deterministic.
- **No fine-tuned model.** We have no labeled data and don't need one.
- **No fancy PDF rendering.** Markdown report is the v1 output.
- **No multi-tenant infra.** Single-machine CLI. The web wrapper comes later in `diagnostic-web-app`.

---

## How the rubric is the moat

Anyone can read this architecture doc and re-implement the pipeline. They cannot easily replicate the rubric — that's our opinion on what operational intelligence *is*, distilled from Ctrl Shift's client work and Evan's operations background. When other firms adopt the rubric, they implicitly endorse Ctrl Shift as the category author.

The rubric is published openly precisely *because* it is the moat. Defining the category beats owning the algorithm.

---

## File layout in this repo

```
oi_score/
  __init__.py
  cli.py              # entrypoint: `oi-score audit <url>`
  ingest.py           # Stage 1
  extract.py          # Stage 2 (NER + structured LLM)
  graph.py            # Stage 3 (assembly, contradiction detection)
  judge.py            # Stage 4 (rubric scoring)
  report.py           # Stage 5 (markdown + png)
  cache.py            # content-hash cache
  schemas.py          # Pydantic models for Decision, Policy, etc.
  prompts/
    extract_decisions_v1.txt
    judge_decision_clarity_v1.txt
    ...
rubric/
  v0.1.yaml
```
