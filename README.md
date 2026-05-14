# Operational Intelligence Score (OI Score)

> **An open diagnostic for how well a business has encoded its operational intelligence into systems AI can actually use.**

Most AI projects fail because the models are intelligent but **clueless about the specific business**. The OI Score measures, for a given company, how much of its operational intelligence — its decisions, rules, owners, processes, exceptions — is captured in retrievable, consistent form versus locked inside people's heads.

It is the kind of tool you can run on your own company in 5 minutes and read the report with a winced face.

---

## Status

🚧 **v0.x — early development.** Rubric is being co-authored by [Ctrl Shift](https://ctrlshift.now). Engine is in scaffolding.

The rubric (`rubric/v0.1.yaml`) is the most important artifact in this repo. The code is in service of it.

---

## What it does

Given a company URL (and optionally a folder of SOPs / docs / Notion export), the OI Score:

1. **Ingests** public pages and any user-provided documents.
2. **Extracts** decisions, policies, owners, processes, thresholds, and named exceptions into a typed structure.
3. **Assembles** a **Context Graph** — entities and how they reference, contradict, or omit each other.
4. **Judges** the graph against a published [rubric](rubric/v0.1.yaml) with an LLM at fixed temperature, with multi-pass voting for determinism.
5. **Reports** a 0–100 score, sub-scores per dimension, and a named list of operational gaps grounded in your own source material.

The score is the hook. The named gaps are the catch.

## What it is *not*

- Not a SaaS. No accounts, no billing.
- Not a trained model. No proprietary scoring magic — the [rubric is the spec](rubric/v0.1.yaml).
- Not industry-specific. Horizontal by design.
- Not a pretty PDF tool. Outputs Markdown + a graph image. Pretty rendering is downstream.

---

## Quick start

```bash
pip install -e .
python -m oi_score.ingest https://example.com --out runs/example
```

This will fetch a curated set of public pages and produce a `corpus.jsonl` of clean text blocks under `runs/example/`. That's stage 1 of the pipeline. Subsequent stages are wired in `oi_score/pipeline.py`.

See [`docs/architecture.md`](docs/architecture.md) for the full pipeline walk-through in plain English.

---

## Repository layout

```
rubric/                  # The published scoring rubric (YAML). The most important file in this repo.
oi_score/                # Python package: ingestion, extraction, graph, judging, report.
docs/                    # Architecture, methodology, design notes.
prototype/examples/      # Example runs against known companies (starting with ctrlshift.now).
tests/                   # Determinism and extraction tests.
```

---

## Why this exists

This tool exists to make one claim verifiable: *most companies score below 30/100, and they should be terrified of that.* When AI agents are wrong about your business, they were never given the chance to be right. The OI Score makes that gap measurable and addressable.

If your company scores below the median, [Ctrl Shift](https://ctrlshift.now) fixes that for a living.

---

## License

MIT. See [LICENSE](LICENSE).
