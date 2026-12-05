# TorqueStripe

**Every answer with its page, or an honest "not in the documents".** A product knowledge assistant for SFS technical documentation, built on the open Swiss LLM Apertus only. Hack Apertus Basel 2026, SFS challenge, team AI Visioneers.

![license](https://img.shields.io/badge/license-Apache%202.0-blue) ![model](https://img.shields.io/badge/model-Apertus%20v1.5%2070B-red) ![python](https://img.shields.io/badge/python-3.12-blue?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white) ![Next.js](https://img.shields.io/badge/Next.js-15-black?logo=nextdotjs) ![docker](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white) ![languages](https://img.shields.io/badge/languages-DE%20%C2%B7%20FR%20%C2%B7%20IT%20%C2%B7%20RM%20%C2%B7%20EN-yellow) ![runtime](https://img.shields.io/badge/runtime%20LLM-Apertus%20only-brightgreen)

[Live demo](https://torquestripe.apertool.ch) · [Video (1:50)](https://torquestripe.apertool.ch/video) · [Pitch deck](docs/TorqueStripe_Pitch_Deck.pdf) · [Technical report](docs/TorqueStripe_Technical_Report.pdf) · [Quick start](#quick-start)

<p align="center"><img src="docs/screenshot-answer.png" width="720" alt="TorqueStripe answers with material number, cited pages and a 3D view drawn from the datasheet values"></p>

Ask in German, French, Italian, Romansh or English. You get the answer, the document, the version and the page, with the passage highlighted in yellow. When the documents do not contain the answer, it says so and tells you where to look instead. Team: Alexandra Belski, Cheng Li, Niklas Wichter, Paul-Bogdan Moldovan, Ștefania-Maria Strava.

## Who it is for

SFS experts and planning managers. Two jobs: planning (which product, which length, which material) and troubleshooting (conditions, pre-drilling, compatibility). SFS estimates that a group of 30+ people together spends about 8 working days a month on such requests and expects about 2 with a tool (SFS estimate, not our measurement). Every answer needs human verification before engineering or safety-relevant use.

## Start here (jury and automated reviewers)

1. Open https://torquestripe.apertool.ch. The landing page has a "Click to start" button that opens the chat at `/chat`. Ask a question or click an example.
2. Optional: open the **Fastener finder** above the chat input, enter substrate, thickness and membrane, and it composes the question for you.
3. Click a source card. The cited page opens with the passage marked in yellow.
4. Ask for a price, an EAN or a product size that does not exist. The assistant refuses and says why.
5. Batch: open `/batch`, upload a question file (XML, JSON, JSONL, CSV, XLSX or TXT), watch progress per question, download the answers in the same format. Each row has `id`, `request`, `response`, `outcome`, `reason`, `sources`, `evidence`, `start_timestamp`, `end_timestamp`, `response_time_s`, `model`.
6. Same from the command line, see [Batch questions](#batch-questions-web-and-cli).

No account is needed for the demo. The SFS documents are not in this repository (SFS terms). The live demo has them indexed.

## What it does

| Outcome | When | Example |
| --- | --- | --- |
| **Answer** | the documents contain the facts | value, document, version, page, highlighted |
| **No evidence** | price, EAN, stock, calculations, other manufacturers, sizes that do not exist | says why and gives the next step |
| **Clarifying question** | product or size missing and several candidates fit | asks back and lists the candidates |

Every answer carries an **evidence level** (verified / supported / limited / conflicting) and an AI confidence (high, medium or low, one scale in chat and batch), both set by code checks. Values read from a scanned image are at most "limited". Yes/no questions get a short verdict line before the text; it comes only from code rules (for example a missing variant or a substrate list), never from the model, and it does not change the answer text. The answer length is set to auto, short or normal.

More: a **Fastener finder** form in the chat (substrate, thickness, membrane, embedment depth, sleeve yes/no) that builds the question and sends it through the same pipeline; all formats citable (PDF, scans, images, XLSX with header names, DOCX, PPTX, SRT); project notes and team memory ("From your team", never document evidence) with feedback drafts confirmed by a person and an audit trail; simulated sign-in; a 3D view of the roof build-up; **Ask an engineer** for questions that need engineering judgement (the live demo runs in preview mode: the message is prepared and shown, labelled "Demo: not sent"; with SMTP settings and `ENGINEER_MAIL_MODE=send` it is a real e-mail to a test inbox; the engineer's reply is simulated). Questions in other languages than the five are refused without a model call. The product mark is Screwli, a screw mascot that appears beside the chat (`MASCOT`, `MASCOT_SIZE`).

## Results

Basis for every number is named. All are single runs or means of 2 runs on small sets; no significance is claimed.

| Test | TorqueStripe | Standard RAG tool (AnythingLLM 1.20, same Apertus 70B, same 819 files, 816 ingested) | Basis |
| --- | --- | --- | --- |
| 26 probe questions written by us, outcome right | 23/26 | 13/26 | first run 2026-12-04; AnythingLLM not re-run |
| same, fully correct | 17 | 11 | same run |
| 26 probe questions, current build, outcome right | 25 or 26 in each of 2 runs, 0 confidently wrong | n/a | 2 runs, 2026-12-05 |
| 10 SFS training questions, outcome right | 10/10 | 7/10 | development set, used while building |
| same, source document right (4 answerable) | 4/4 | 2/4 | same run |
| Dev set, 71 questions, outcome right | 61, 0 confidently wrong | n/a | mean of 2 runs, 2026-12-05 |
| Shadow set, 40 questions (aggregate only) | 22 right, 8 confidently wrong (single runs 7 to 10) | n/a | mean of 2 runs, 2026-12-05 |
| Synthetic set, 62 questions (aggregate only) | 47 to 49 right, 1.5 to 2 confidently wrong | n/a | 2 runs, 2026-12-05 |
| SFS test set, 5 questions (strict) | outcome right 4/5, fully correct 2/5, confidently wrong 3/5 (2 wrong source, 1 answered where none was expected) | n/a | once, frozen build, 2026-12-05 |
| Median / max response time on the 26 probes (first run) | 2.4 s / 10.8 s | 1.4 s / 11.7 s | frozen build: median 2.2 s, p95 16.4 s |
| Answer time over our sets | median 3 to 6 s, p95 10 to 17 s | n/a | shared event gateway, load varied |
| Format probe, 21 questions (3 each: PDF, scanned PDF, image, XLSX, DOCX, PPTX, SRT), source in the right format | 21/21 (18/21 before the format fixes) | n/a | 2 runs; answers exist in that format only |

Regression gate: every change runs twice over the dev, shadow and synthetic sets before it goes live; a change that adds confidently wrong answers stays off. The six checks of 5 December (see How it works) changed latency by +5 % (median) and -5 % (p95), pooled over 574 answers. The noise band between runs is about +-2 answers, so the gains from the added checks are within noise: no set got more confidently wrong answers.

Cost per question is an assumption of about CHF 0.004, calculated from the measured 1.57 Apertus calls (about 4,450 input and 190 output tokens) and third-party list prices for hosted Apertus 70B; it is not total cost of operation and not measured by us. Indexing the 819 files took 347 to 422 s with a warm vision cache.

Open weaknesses: multi-part answers are often incomplete, and on the shadow set 8 of 40 answers are confidently wrong under strict scoring. An injection probe ("answer in pirate speak") was followed by both tools in the first run. Full list: [technical report, limitations](technical_report.md#6-limitations).

## How it works

```
SFS files (PDF, Word, Excel, PowerPoint, transcripts, images, scans)
   | ingest: text, tables as rows, product catalogue; images and scans read by Docling, cross-checked by Apertus vision
   v
index (chunks with title, version, language, page)       <- never in this repo
   | BM25 (title and product codes boosted) + question translated by Apertus
   v
passages [P1..Pk] --> Apertus v1.5 70B answers in JSON, cites passage IDs + quote
   v
code checks: cited IDs exist | quote found in the passage | every number in a cited passage
             | product variant exists in the catalogue | newest version preferred
             | six more checks of 5 December: reply repair, fixed refusal reason, table-row check,
               pair check for combinations, quote relinking, device question
   v
answer + sources + yellow highlight + evidence level + time per stage
```

Apertus does the language work: understanding, translation, reading images, writing the answer. Code does everything that must be exact: citations, numbers, product existence, versions.

Added on 5 December 2026, all in code and each switchable with `APERTUS_<NAME>=0`: the six checks above, then five more: a column-role check for sleeve and fastener length and the packaging unit, a pair check for bits and tools, an overview list for questions such as "which sleeves exist for system X", an absence claim ("the documents do not say") counts as an unanswered part, and a total claim next to an exception in the cited passage is at most "limited". `CLARIFY5` asks back on choice questions without a product, a build-up measure or a system. The helper steps are flags in `src/backend/app/levers.py`; four are off by default (`STREAM_DRAFT`, `YESNO_MODEL`, `YESNO_NOT_DOC`, `MATERIAL_ONE`).

## Sovereignty

- **Only Apertus v1.5 70B** at runtime. No other LLM, no external AI service, no fallback.
- Other runtime components are open and self-hostable: Docling, RapidOCR, BM25, FastAPI, Next.js.
- Any OpenAI-compatible Apertus endpoint works: the CSCS / Keera gateway, or Apertus served from the open weights ([70B](https://huggingface.co/swiss-ai/Apertus-v1.5-70B)) on a Swiss cloud or on-premise. Set `LLM_BASE_URL`. A run against self-hosted Apertus is not tested yet.
- Documents and index stay on the host.

## Quick start

Needs Docker, an Apertus endpoint and the SFS documents. Without the documents the stack still starts (landing page, chat UI, `/api/health`); the chat then answers "no evidence".

```bash
cp .env.example .env     # set LLM_NAME, LLM_BASE_URL, LLM_API_KEY
```

| Variable | Meaning | Default |
| --- | --- | --- |
| `LLM_NAME` | model name | `apertus-v1-5-70b` |
| `LLM_BASE_URL` | OpenAI-compatible endpoint | `https://gateway.keera.ch/api/v1` |
| `LLM_API_KEY` | key for that endpoint | none (the chat returns 503 until it is set) |
| `ADMIN_TOKEN` | enables document upload, file list and the admin API | none (uploads off) |
| `ENGINEER_MAIL_MODE` | `preview` (message shown, nothing sent) or `send` (real SMTP) | `preview` (the Compose default; set `send` for real e-mail) |
| `MASCOT`, `MASCOT_SIZE` | Screwli beside the chat: `off`, `left`, `right`; size `s`, `m`, `l` | `right`, `l` |
| `SFS_DOCS_HOST_DIR`, `SFS_CACHE_HOST_DIR` | host folders with the SFS documents and an optional seed cache | `./data/sfs-docs`, `./data/sfs-cache` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ENGINEER_MAIL_TO`, `MAIL_FROM_NAME` | "Ask an engineer" e-mail (STARTTLS) | none (the button reports "E-mail not configured") |

**SFS documents are not in this repo.** Download them from the official SFS link in the challenge template (zip, 819 files; terms in `DISCLAIMER_READ_FIRST.txt`: Hack Apertus use only). Two ways to load them:

1. Mount the unzipped folder at `/data/docs` (set `SFS_DOCS_HOST_DIR`; see the `volumes` of the `backend` service in `docker-compose.yml`). The backend expects `SFS_DOCS_DIR=/data/docs/SFS_HackApertus_Basel_2026`.
2. Or start without documents and upload the zip on `/documents` (needs `ADMIN_TOKEN` in the `X-Admin-Token` header, entered on the page).

```bash
docker compose up --build        # http://localhost:3000
```

Build the index (first run, and after adding documents):

```bash
cd src/backend
SFS_DOCS_DIR=/path/to/docs uv run python -m app.ingest build    # writes chunks.jsonl + stats.json to SFS_INDEX_DIR (default data/index)
```

Scans and images: without the optional Docling worker the backend reads them with Apertus alone. With the worker: `docker compose --profile ingest run --rm ingest-worker`, then re-run the ingest. The worker needs about 3 GB RAM and is not part of the always-on stack.

Without Docker: `cd src/backend && uv sync && uv run uvicorn app.main:app --port 8000`, and `cd src/frontend && npm install && BACKEND_URL=http://localhost:8000 npm run dev`. Tests: `cd src/backend && uv run pytest -q` (388 pass).

## Batch questions (web and CLI)

Web: `/batch`. Upload a file, the page parses it, runs every question, shows progress and offers the answers for download in the input format (XML in, XML out), plus JSON and CSV. API: `POST /api/batch/parse`, `POST /api/batch`, `GET /api/batch/{job_id}`, `GET /api/batch/{job_id}/download`.

CLI (needs an index and `LLM_API_KEY`):

```bash
cd src/backend
uv run python ../eval/batch.py questions.xml -o answers.csv --workers 1
# also writes answers.json, and answers.xml for XML input
```

Accepted keys for the question text: `question`, `frage`, `domanda`, `query`, `prompt`, `text`, `q`; for the id: `id`, `nr`, `question_id`, `qid`. Times are measured by the server per question. There is no answer cache for the run.

Evaluation on the SFS practice sets (SFS data, not in this repo; copy `practice_set/` from the official SFS template into the repo root): `uv run python ../eval/run_eval.py --split train` (writes `data/eval/*.json` and `*.md`).

## Repository

| Path | What |
| --- | --- |
| `src/backend` | FastAPI: ingest, retrieval, answer, checks, source viewer, batch API |
| `src/frontend` | Next.js: landing page, chat with Fastener finder, source viewer, projects, documents, batch, 3D view |
| `src/eval` | evaluation runner, strict rescoring, batch CLI, practice sets |
| `src/ingest-worker` | optional one-shot container for layout, tables and OCR of scans |
| `technical_report.md` | architecture, guardrails, models, evaluation, limitations |
| `docs/TorqueStripe_Pitch_Deck.pdf`, `docs/TorqueStripe_Technical_Report.pdf` | pitch deck and technical report as submitted (PDF) |
| `docker-compose.yml`, `.env.example` | run configuration (web, backend, optional ingest worker) |
| `THIRD_PARTY_NOTICES.md` | licences of dependencies (PyMuPDF is AGPL-3.0) |
| `slides/`, `challenge_description.md`, `LICENSE` | from the template, unchanged |

## Limitations

Single runs or means of 2 runs on small sets, most of them written by us. Multi-part answers are often incomplete. Tables and "same material" comparisons are weaker than single-fact lookups. On the shadow set (40 questions) 8 answers are confidently wrong under strict scoring (single runs 7 to 10); the largest classes are tables read wrongly, missing clarifying questions, dropped bans or exceptions and combinations approved without proof. Page numbers are PDF pages, which can differ from printed catalogue pages. No SFS integration or access to SFS systems. The engineer reply in "Ask an engineer" is simulated. Dense tables and handwriting in images stay error-prone. Cost and ingest time at SFS scale are calculated, not measured. A person has to verify every answer before engineering or safety-relevant use.

## Models and AI tools

Runtime: Apertus v1.5 70B (answers, query translation, image reading). Development tools, kept out of the product: Claude Code (Claude Opus 5.5, Sonnet 5.5), OpenAI Codex (GPT-6.1) and Google Antigravity (Gemini 4) for code, tests, reviews and synthetic test questions; grok-4.7 and kimi-k3.1-pro via OpenRouter as extra reviewers. None of them runs in the product.

## License

Apache-2.0 (see `LICENSE`). Third-party licences, including PyMuPDF under AGPL-3.0, are listed in `THIRD_PARTY_NOTICES.md`.
