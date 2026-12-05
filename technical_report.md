# Technical report: TorqueStripe, AI Visioneers

- **Challenge partner:** SFS
- **Challenge:** SFS Product Knowledge Assistant - Trusted answers from technical product documentation
- **Event:** On-site Basel, 4 to 5 December 2026
- **Team:** AI Visioneers: Alexandra Belski (team leader), Cheng Li, Niklas Wichter, Paul-Bogdan Moldovan, Stefania-Maria Strava
- **Demo:** https://torquestripe.apertool.ch/video
- **Live prototype:** https://torquestripe.apertool.ch (landing page, "Click to start" opens the chat at `/chat`)
- **Repository:** https://github.com/NWichter/TorqueStripe (one submission commit, frozen 5 December 2026, 13:00)

## 1. Summary

SFS experts and planning managers look up product facts for planning and troubleshooting in 819 files spread over seven formats. TorqueStripe gives each question one of three outcomes. It answers with document, version and page; it says there is no evidence, with the reason and a next step; or it asks a clarifying question. Apertus v1.5 70B is the only language model at runtime. It does not choose sources. BM25 finds the passages, Apertus writes a JSON reply that cites passage IDs, and code checks every citation, quote, number and product size before the answer is shown with an evidence level. SFS estimates that a group of 30+ people together spends about 8 working days a month on such research and that this could drop to about 2; we did not measure this.

On the 5 SFS test questions, run once on the frozen build, TorqueStripe chose the right outcome 4 times, but only 2 answers were fully correct; 3 count as confidently wrong under strict scoring (two answers cited a different document than the gold answer and missed must-have facts, one answered where no answer was expected). On 26 probe questions that we wrote, the current pipeline chooses the right outcome at least 25 times in each of 2 runs on 5 December 2026, up from 23 in the first run on 4 December. AnythingLLM 1.20.0, a standard RAG tool given the same Apertus 70B and the same documents, managed 13 in one early run (not re-run).

A planner types a question and gets, in this order: a yes/no line where the rules decide it, the answer with document, version and page, an evidence level and an AI confidence (verified gives high, supported medium, limited medium or low, conflicting low), and one click opens the cited page with the quoted passage highlighted. It works in German, French, Italian, Romansh and English (Swiss German and Romansh are supported but not measured separately). Question files can be answered in batch. A project stores its roof build-up, which fills in missing parameters, and team notes are shown apart from document evidence. Questions that need engineering judgement can be passed to an engineer, and a 3D view shows the product, drawn from datasheet values.

## 2. Architecture

![Figure 1: TorqueStripe architecture.](docs/architecture.svg)

*Figure 1: Build time (top) and runtime (bottom). Apertus (green) is called by the shaded steps; all other boxes are deterministic code.*

A question passes six steps. The language is detected first; a question in an unsupported language gets a fixed sentence and no model call. Apertus then adds an English translation, because most sources are in English. BM25 searches with both texts and boosts product codes and titles. Apertus receives the top passages as `[P1]..[Pk]` and replies in JSON with a status (answer, no_answer, clarify), the answer in the question's language, the cited IDs and the quotes. Code checks this reply (section 2.2) and then inserts title, version, language and page of each source from the index; the model never writes them. The source viewer renders only the cited page and its direct neighbours.

The local index holds all 819 files (621 PDF, 144 images, 15 TXT, 13 SRT, 10 XLSX, 10 DOCX, 6 PPTX) as about 29,300 sections. Building the index took 347 s on the live host and 422 s locally, with a warm vision cache (4 December 2026; about 120 files or 1,200 pages per minute).

| Component | Version | Licence | Role |
| --- | --- | --- | --- |
| Apertus v1.5 70B | v1.5 | Apache-2.0 | only LLM: translation, answer JSON, image reading |
| TorqueStripe code (BM25, checks, evidence levels) | this repo | Apache-2.0 | retrieval and guardrails, no extra library |
| FastAPI, Starlette, Pydantic | 0.165.1, 1.10.0, 2.14.4 | MIT, BSD-3-Clause, MIT | backend API |
| Uvicorn | 0.55.0 | BSD-3-Clause | ASGI server |
| httpx | 0.29.0 | BSD-3-Clause | client for the Apertus endpoint |
| PyMuPDF | 1.28.2 | AGPL-3.0 (third party) | PDF text, tables, page renders |
| openpyxl, python-docx, python-pptx | 3.1.5, 1.2.0, 1.0.2 | MIT | XLSX, DOCX, PPTX parsing |
| python-multipart | 0.0.34 | Apache-2.0 | uploads |
| Pillow | 13.0.0 | MIT-CMU | image preprocessing |
| Docling, docling-ibm-models | 2.156.0, 4.0.5 | MIT | optional ingest worker: layout, tables |
| RapidOCR (PP-OCRv4), ONNX Runtime | 3.10.0 | Apache-2.0, MIT | OCR in the worker, CPU only |
| PyTorch (CPU) | 2.9.1 | BSD-3-Clause | Docling runtime in the worker |
| Next.js, React | 15.5.9, 19.1.0 | MIT | web front end |
| three.js | 0.187.0 | MIT | 3D build-up view |
| Inter font (bundled) | variable | OFL-1.1 | UI font, served locally |
| pytest, TypeScript | 9.2.0, 5.x | MIT, Apache-2.0 | development only |

*Table 1: Direct dependencies. Versions from `src/backend/uv.lock`, `src/frontend/package.json` and `src/ingest-worker/Dockerfile`; licences from package metadata. Licences of the worker's model weights, from their model cards: Docling layout "heron" Apache-2.0; TableFormer (repository docling-models) CDLA-Permissive-2.0 and Apache-2.0, both listed on the card without saying which applies to which file; PP-OCRv4 models of RapidOCR Apache-2.0 (ModelScope card RapidAI/RapidOCR).*

### 2.1 Target architecture (mandatory)

TorqueStripe can run on-premise (a) or on a sovereign Swiss cloud (c), and it is built so that it can run air-gapped (b). We have not deployed it in any of these three settings yet. The system is two containers, web and backend, plus an optional one-shot ingest container, all built from this repository. At runtime the only dependency outside the containers is the Apertus endpoint in `LLM_BASE_URL`. Any OpenAI-compatible server that serves the open Apertus weights inside the network can take its place. Fonts and scripts are bundled, so the front end loads nothing from third parties. "Ask an engineer" prepares an e-mail; it is sent only with `ENGINEER_MAIL_MODE=send` and SMTP settings; the default is a preview.

Build time is different. Building the images pulls the base images (python:3.12-slim, Node), packages from PyPI and npm, the PyTorch CPU wheels and the Docling and RapidOCR models. All of these can be mirrored, and the finished images can then be moved into a closed network. During the event the demo used the Keera gateway (CSCS) for Apertus and ran on a rented virtual server (netcup VPS 2000 G12, Germany). That host blocks outbound SMTP, so mail runs in preview mode there. We have not tested a run against a self-hosted Apertus 70B. The hardware it needs is calculated, not tested (section 2.3).

### 2.2 Guardrails

All guardrails are code, not prompt instructions, and each one has a regression test; 388 backend tests pass on the current build (5 December 2026).

A reply that cites no valid passage ID becomes "no evidence". The quoted sentence has to be found in the cited passage, and that is the text highlighted on the page. Every number in the answer has to appear in a cited passage, with thousands separators such as 12'000 handled. Force values in N or kN must stand as a force in the evidence, or the answer is downgraded or refused. Product sizes are checked against a catalogue built at ingest, and an answer that drifts to a different system than the one asked about is downgraded. Only the newest version of a document is cited; older versions appear as a hint.

The evidence level is also set by code. There are four levels, verified, supported, limited and conflicting, shown to the user as AI confidence high, medium or low (one scale in chat and batch). Values read only from an image, team notes and secondary sources never rise above "limited". When documents disagree, both values are shown and neither is preferred.

Yes/no questions get a short verdict line before the answer, set only by code rules or a checked table cell, never from free model text. The answer length (auto, short, normal) is a request setting. Price, stock, delivery, EAN and out-of-scope questions get "no evidence" with a next step. Clarifying questions offer only codes that exist in the catalogue. Project notes and confirmed cases appear under "From your team" and never as document sources. User feedback becomes a draft note until a signed-in person confirms it, and every write is recorded in an audit log.

<div style="break-before:page"></div>

### 2.3 Running at SFS

Calculated from our measurements and the code; nothing here was run inside an SFS environment. SFS runs a Microsoft/Azure landscape and an internal cloud; the same steps apply to an internal cloud, an Azure region in Switzerland (Container Apps or AKS with a GPU node pool) or an on-premise GPU server with Docker Compose.

| Step | What | Today | Effort (estimate) |
| --- | --- | --- | --- |
| 1 Images | build from the repo, mirror base images and packages, push to the SFS registry | Dockerfiles and `uv.lock` exist, Table 1 | 1 day |
| 2 Model | OpenAI-compatible server, for example `vllm serve <Apertus-70B FP8> --served-model-name apertus-v1-5-70b` (not tested by us) on one 96 GB or two 80 GB GPUs; until then a Swiss provider | three `LLM_*` variables | 2 to 3 days with quality run |
| 3 Quality | rerun the regression gate and the SFS validation set at the new endpoint; FP8 against BF16 is not tested | scripts exist | 1 to 2 days |
| 4 Operate | two services, persistent index volume, one backend instance, health probe `/api/health` | Compose, health endpoint, rate limit | 1 to 2 days |
| 5 Documents | sync job from the SharePoint library into the read-only folder, then re-index (only new or changed files are read) | folder mount, upload API up to 2 GB | 3 to 5 days, sync job is new |
| 6 Sign-in, logs | single sign-on (Entra ID) through a proxy instead of demo users; JSONL logs to central logging | demo users, admin token, question log, audit trail, CSV export | 3 to 5 days |
| 7 Licence | replace PyMuPDF (AGPL-3.0) by pypdfium2 for text and page renders, or keep the source public | PDF reading in one module | 2 to 3 days |
| 8 Pilot | 4 weeks with 20 users; measure questions, outcomes, thumbs-down, time per request | question log with status and times | 4 weeks |

*Table 2: Operating path at SFS. Engineering to pilot start about 13 to 21 person days; a first pilot with upload instead of sync, a Swiss provider and the admin token about 5 to 8 (estimates, not measured).*

Integration today: REST API and batch interface (XML, JSON, JSONL, CSV, XLSX), source links, audit trail and an engineer e-mail with the full context. Plan, not built: SharePoint sync, single sign-on, a Teams card for the engineer message, reading real replies. The backend is built for one instance; several need shared storage for logs and jobs. Costs are in section 5.

## 3. Use of Apertus

- **Model:** `swiss-ai/Apertus-v1.5-70B` (`LLM_NAME=apertus-v1-5-70b`). No other model is called at runtime. We removed 8B because SFS prescribes 70B.
- **How it is used:** inference for question translation, answer generation as JSON, language repair and image reading at ingest. No fine-tuning, no adapters.
- **Where it runs:** hosted endpoint, the Keera gateway (`https://gateway.keera.ch/api/v1`), OpenAI-compatible chat API, temperature 0. The three `LLM_*` variables point it at a self-hosted server instead.

The prompts live in `src/backend/app/prompts.py` with a version mark (p1 in production) that each result records. Helper steps sit behind flags in `src/backend/app/levers.py`. A step stays on only if it passes a regression gate on three sets: dev (71 questions), a shadow set (40, scored only in aggregate) and a synthetic set (62, also aggregate). Every configuration ran twice. Gateway latency drifted from 1.7 s to 9 s median during the day, so latency was compared only in alternating A/B runs.

| Lever | Gate result (mean of 2 runs) | State |
| --- | --- | --- |
| Safe bundle (catalogue-only clarify candidates, guards, language repair, retry on unreadable JSON, catalogue-facts re-ask) | dev correct 52.5 to 53.0, confidently wrong 1.0 to 0.0; shadow and synthetic equal within noise; A/B latency +10 % median, +5 % p95 | on |
| Format bundle (image slots, format hints, SRT before TXT, unit binding, length clarification) | dev 55.5 to 57.0, shadow 23.0 to 22.0 (confidently wrong 9.0 to 8.0), synthetic 45.5 to 47.5; A/B median 4.74 s to 5.28 s (+12 %, 18 questions), p95 unchanged | on |
| Ingest change (product-sheet tables read column by column, XLSX comment bound to its value) | 5 known failure questions 15/15 right in 3 runs each (11/15 before); dev 59.5 to 60.0, synthetic equal, shadow correct +1.5 and confidently wrong +1.5 | on |
| JSON parser accepts tabs and newlines inside quotes | removed false "no evidence" on correct top hits in PPTX, DOCX, XLSX | on |
| Six forensic checks and five rules for open cases (section 5) | no set had more confidently wrong answers than the baseline; pooled latency p50 +5 % and p95 -5 % (six), +2.9 % and +1.7 % (five); calls per question unchanged | on |
| Query understanding (JSON facets) | dev +2 correct, but synthetic -3, shadow confidently wrong +3, latency +45 to 58 % | off |
| Query expansion, rerank, claim-level self-check, sentence IDs, auto length, templates, JSON schema output, revised prompts | no gain, or worse on at least one set | off |

*Table 3: Apertus helper steps, 4 and 5 December 2026, Keera gateway, Apertus 70B only. Levers were chosen on the dev set; the shadow and synthetic sets are the second check.*

One decision went against our own gate rule. We kept the ingest change although on the shadow set confidently wrong answers rose from 8.5 to 10 of 40 (separate baseline run) and correct ones from 22.5 to 24: two questions refused before are now answered, wrongly. The later checks brought the shadow set back to 22 correct and 8 confidently wrong (Table 5). It fixes the cause of the failures we could inspect (15/15 instead of 11/15) and does not hurt dev and synthetic, but it is a trade-off and an open risk; it stays an open risk for the SFS validation set.

## 4. Data

We used the official SFS Hack Apertus zip (819 files, 1.05 GB) under its disclaimer, for Hack Apertus only. SFS blacked out personal and commercial data. Documents, extracted text, indexes and embeddings are in no repository; they live in Docker volumes and gitignored folders and will be deleted after the event. No figure in this report shows SFS content.

Tables are stored as rows that carry their column names. For XLSX these are the header names; product-sheet tables in PDFs are read from the span positions. DOCX, PPTX and SRT keep their locators (paragraph, slide, timestamp).

151 files have no text layer: 144 photos and renderings and 7 scanned PDFs. We compared Apertus readings with two reference readings and scored each pipeline variant on 28 problem files and 20 control files, against per-file lists of expected values (113 numbers, dates and standards in total). The two reference readings came from two other vision-capable models outside the product, checked by eye on a sample.

| Variant (28 problem files) | Errors | Hallucinations | Values read | Apertus calls per file |
| --- | --- | --- | --- | --- |
| Original single prompt | 13 | 14 | 34 % | 1.9 |
| JSON output, "never guess" | 13 | 0 | 35 % | 1.9 |
| 3x3 tiles, second shifted read | 5 | 0 | 73 % | 52.6 |
| Docling text and tables, Apertus gate, description and gap filling (final) | 3 | 0 | 89 % | 25.6 |

*Table 4: Image and scan reading on 28 problem files. The 20 control files had 0 errors and 0 hallucinations with the final variant. Over all 151 files, errors fell from 14 to 5, hallucinations from 35 to 2, and values read rose from 30 % to 89 %; the final pipeline needs 3.1 Apertus calls per file without text (1.0 before).*

When two reads disagree on a number, it is marked `[?]` and stored as uncertain. A material number one edit away from exactly one known number is shown as a possible match and never replaced. Docling with RapidOCR runs once, in a separate worker, and is cached by file content; it reads text and tables and is not a language model.

For evaluation we used the 10 SFS training and 10 extra training questions, our own 26 probes, a format probe (21), regression and team-question probes, a shadow set (40, written by a language model from the documents, gold answers checked by the team) and synthetic sets (62, 60 and 40) written by three AI generators from selected pages, each gold answer checked against the original page. We did not write a separate holdout set; the 5 SFS test questions were run once, after the freeze. The team-memory pilot used simulated people.

## 5. Evaluation

Scoring is strict. An answer counts as correct when the outcome type is right and, for answers, it contains no forbidden fact. It counts as confidently wrong when it answers where no answer was expected, states a forbidden fact or cites the wrong source. Completeness is the share of must-have facts present.

| Set | Result | Basis |
| --- | --- | --- |
| SFS training (10) | outcome 10/10; source and page 4/4 on the 4 answerable; 6 complete, 4 incomplete, 0 wrong | development set, used during development |
| SFS test (5) | outcome right 4/5, fully correct 2/5, confidently wrong 3/5 (2 wrong source, 1 answered where none was expected); median 2.6 s, p95 4.9 s | once, frozen build, 5 December 2026 13:03 |
| Format probe (21, 3 per format) | right source format 18/21 before, 21/21 after the format fixes; completeness 0.72 to 0.98 | answer exists in that format only; 2 runs |
| Regression gate, current build | dev 71: correct 61, confidently wrong 0; shadow 40: 22 and 8 (single runs 7 to 10); synthetic 62: correct 47 to 49, confidently wrong 1.5 to 2 | mean of 2 runs, 5 December 2026, after round 6 |
| 26 probes, current pipeline | outcome at least 25 of 26 in each of 2 runs; 0 confidently wrong, clarify 2/2 | 5 December 2026, 2 runs; first run 23/26 on 4 December (Table 6) |
| Latency | median 2 to 6 s, p95 10 to 17 s over our sets; first run median 2.4 s, max 10.8 s; frozen build on the 26 probes median 2.2 s, p95 16.4 s (single run, 26/26, own development questions) | 5 December 2026, shared gateway, load varied |
| Team memory pilot (8 check questions) | right answers 1 to 3 over two simulated weeks; 0 of 2 deliberately wrong feedbacks reached an answer | simulated people, 2 projects, very small sample |

*Table 5: TorqueStripe results. Apart from the SFS questions all sets are our own; single or double runs, no significance claimed.*

| Measure | AnythingLLM | TorqueStripe |
| --- | --- | --- |
| Right outcome, 26 probes | 13/26 | 23/26 |
| Correct / incomplete / refused / wrong / wrong type | 11 / 2 / 9 / 3 / 1 | 17 / 6 / 2 / 1 / 0 |
| Right outcome, 10 SFS training | 7/10 | 10/10 |
| Right source document, 4 answerable training | 2/4 | 4/4 |
| Page cited | no | yes |
| Seconds, median / max (probes) | 1.4 / 11.7 | 2.4 / 10.8 |

*Table 6: Comparison with a standard RAG tool, one early run on 4 December 2026 at 12:47. Both used Apertus v1.5 70B via the same gateway at temperature 0 and the same 819 files (AnythingLLM ingested 816 with its default settings). We wrote the probe set, outcome types were derived from the answer text by rules, and TorqueStripe has changed since: the current pipeline reaches at least 25 of 26 (2 runs, Table 5), but AnythingLLM was not re-run. Read it as an indication, not a benchmark.*

Most of AnythingLLM's losses were refusals of answerable questions (9 of 26); it also confirmed a product length that does not exist and cannot ask back. Both followed a prompt injection.

### Error causes and added checks

We traced 33 confidently wrong answers (dev and synthetic sets, stored runs of 5 December) to the stage where they arose. Reading by Apertus with the evidence present: 16 (neighbouring row, wrong column, footnote, swapped role, substitute without proof, overlooked exception). Search, the needed page was not sent: 9. Question handling, a device, variant or system was open: 6. Preparation of facts and answer parsing: 2 (1 each). So half of the errors arise when the model reads, not when it searches; the old number check only asked whether a number occurs anywhere in the cited passage, and a neighbouring row passes it.

Eleven checks follow from this, all in code and live since 5 December: reply repair, a fixed reason for each refusal plus the pages searched, a row check (material number, clamping range and sleeve triple against the row of the product named), a column-role check, pair checks for combinations and for bits and tools (a document must name both parts, otherwise level `limited`), quote relinking, a device question, a list view for "which sleeves exist for system X", an absence claim counted as an unanswered part, and a cap at `limited` for a total claim next to an exception. Each ran twice on the same sets as the regression gate. With two reviewers, confidently wrong on synthetic set 2 went from 14.5 to 12 with the first six and from 13.5 to 10.5 with the next five; set 3 from 5 to 4, then 4.5 against 4.5; shadow 8 of 40 against 7 to 8; latency with the first six p50 +5 %, p95 -5 %. The noise band is about +-2, so this is no proven gain, only no set got worse. Asking back on choice questions without a product is on as a team decision (borderline on synthetic set 1). Two rules stayed off: one for the material of a named product (no gain) and a confidence rule by number of cited passages. Of 222 distinct high-confidence answers, 179 (81 %) were not confidently wrong; put the other way, on our hardest sets about one in five high-confidence answers was still wrong, so a person has to check every answer.

### Cost and scaling

Measured over 370 question runs of the final configuration (5 sets, 2 runs each, 5 December 2026): 1.57 Apertus calls per question (median 1, p95 3, counted at the client) and about 4,450 input plus 190 output tokens. BM25 and all checks run on the backend CPU; search and checks together take under 0.3 s, 85 to 95 % of the time is the model. Image reading at ingest costs 3.1 Apertus calls per file without text and runs once per file.

Price per question is an assumption: at third-party list prices for hosted Apertus 70B (CHF 0.70 in and 2.50 out per million tokens, not verified by us) it is about CHF 0.004, calculated from our tokens; model cost only.

| Scenario (assumption: 10 questions per user and working day, 21 days) | Questions a month | Hosted, a month | Own GPU rented, a month |
| --- | --- | --- | --- |
| Pilot, 20 users | 4,200 | about CHF 15 | one 96 GB GPU, EUR 450 in office hours, EUR 1,570 around the clock |
| Department, 200 users | 42,000 | about CHF 150 | the same GPU, about 20 % of its calculated throughput |
| Group, 2,000 users | 420,000 | about CHF 1,500 | about three GPUs at the measured speed, EUR 1,360 to 4,700 |

*Table 7: Cost scenarios, calculated. The range is 0.5 to 2 times for 5 to 20 questions per user. GPU rent EUR 2.15 per hour (secondary source). Own hardware pays off around 400,000 questions a month or when data must stay in house.*

Self-hosting Apertus 70B (calculated, not tested): the weights are 140 GB in BF16 or 70 GB in FP8, so FP8 fits one 96 GB GPU (5 to 10 parallel requests) or two 80 GB GPUs (24 to 48). For SFS's 938 files, indexing would take about 7 to 8 minutes by file count and up to 43 minutes by size (extrapolation). Not measured: container memory, cold vision ingest, load with many users, FP8 quality.

## 6. Limitations

Our worst early mistake was that TorqueStripe confirmed a screw length that does not exist. The number check passed because the length appeared in a cited table. The catalogue check of product sizes was added for this case. More generally, our first checks rewarded a right number inside a wrong statement, which is why quote matching, unit binding and the yes/no cell check for tables followed. Query understanding, rerank, query expansion and a claim-level self-check were dropped after measuring (Table 3).

Several problems remain open. Multi-part answers are often incomplete (6 incomplete of 26 probes in the first run), and in some runs the current pipeline refuses one answerable probe. Tables and "same material" comparisons are weaker than single-fact lookups. Under strict scoring 8 of 40 shadow answers are confidently wrong (regression gate, mean of 2 runs on 5 December; single runs 7 to 10), see the trade-off in section 3. Across the dev and synthetic sets 30 questions were flagged confidently wrong in at least 2 of 4 runs: table or condition read wrongly 7, clarifying question missing 6, ban or exception dropped or reversed 5, substitute or combination approved without a document naming both parts 4, other 8. Live example: an unlabelled thread diameter in a drawing was read as a drill bit diameter; no rule yet. Changes that raised confidently wrong answers stayed off; the row and pair checks are live since 5 December (section 5); a restriction block from the cited page is planned, not built. Clarifying questions trigger on only 1.5 of the 6 synthetic cases that need one.

All numbers come from single or double runs on small sets, most of them our own. Page numbers are PDF pages, not printed catalogue pages; a mapping to printed pages is planned. Dense tables and handwriting in images remain error-prone. There is no SFS integration. The engineer's reply is simulated. "Ask an engineer" prepares an e-mail that is sent only with `ENGINEER_MAIL_MODE=send` and SMTP settings; the live demo shows a preview because the host blocks outbound SMTP. Ingest time at full SFS scale (938 files, 8.25 GB) is extrapolated, not measured (section 5). A person has to verify any answer before engineering or safety-relevant use.

Next: real engineer replies as project notes, decision tables parsed at ingest, a run on self-hosted Apertus, and pypdfium2 instead of PyMuPDF.

## 7. Reproducibility

The setup needs Docker with Compose, an Apertus v1.5 70B endpoint with a key, and the SFS zip. We ran it on a rented virtual server and on Windows laptops. The optional ingest worker needs about 3 GB RAM. The command-line batch run below also needs `uv` (Python 3.12); running the frontend without Docker needs Node 22.

```bash
git clone https://github.com/NWichter/TorqueStripe && cd TorqueStripe
cp .env.example .env
#   LLM_NAME=apertus-v1-5-70b
#   LLM_BASE_URL=https://gateway.keera.ch/api/v1   (or your own server)
#   LLM_API_KEY=<key>
#   SFS_DOCS_HOST_DIR=/path/to/unzipped/sfs-zip    (folder that contains SFS_HackApertus_Basel_2026/)
#   ADMIN_TOKEN=<random string>                    (enables upload and admin API)
#   PUBLIC_BASE_URL=http://localhost:3000            (links in engineer e-mails; defaults to the demo host)
#   optional: SFS_CACHE_HOST_DIR, SFS_MEDIA_HOST_DIR, SMTP_*, ENGINEER_MAIL_TO, MAIL_FROM_NAME, ENGINEER_MAIL_MODE
docker compose up --build -d                        # web on http://localhost:3000 (port from docker-compose.override.yml), ingest starts with the backend
docker compose --profile ingest run --rm ingest-worker   # optional: Docling reading of images and scans
docker compose restart backend                      # re-ingest; only files without a valid cache entry are read
```

SFS documents go into the host folder `SFS_DOCS_HOST_DIR` (mounted read-only at `/data/docs`) or are uploaded on `/documents` with the admin token. The index lives in the `sfs-index` volume; `GET /api/ingest/status` shows progress.

For the validation set, open `/batch`, upload the question file (XLSX, CSV, JSON, JSONL, XML or TXT) and download the answers in the same format. The same run works from a checkout (needs `uv`): export the `LLM_*` variables from `.env` (`set -a; . ../../.env; set +a`) and point `SFS_INDEX_DIR` at a built index:

```bash
cd src/backend && uv sync
uv run python ../eval/batch.py questions.xlsx -o answers.csv   # answer, outcome, sources, evidence level, response_time_s
uv run pytest -q                                                # 388 tests
```

Temperature is 0 and the checks are deterministic; the gateway is not, so the gate uses two runs.

## 8. Models and AI tools

At runtime TorqueStripe calls Apertus v1.5 70B and no other language model. Docling and RapidOCR use layout, table and OCR models to read documents; they generate no text. Development tools: Claude Code (Claude Opus 5.5, Sonnet 5.5), OpenAI Codex (GPT-6.1) and Google Antigravity (Gemini 4) for code, tests, reviews and synthetic test questions; grok-4.7 and kimi-k3.1-pro via OpenRouter as extra reviewers. None of them runs in the product.

## Compliance

SFS documents, extracted text and indexes are in no repository and will be deleted from all machines after the event, including the comparison server. TorqueStripe is an experimental prototype, not an SFS product.

## License

Our code is Apache-2.0 (template licence). The backend uses PyMuPDF (AGPL-3.0); this public repository offers the source the AGPL requires.

## References

1. Apertus v1.5 70B, https://huggingface.co/swiss-ai/Apertus-v1.5-70B
2. HackApertus Basel SFS template and challenge description, https://github.com/HackApertus/basel-sfs
3. AnythingLLM 1.20.0, https://github.com/Mintplex-Labs/anything-llm
4. Docling, https://github.com/docling-project/docling; RapidOCR, https://github.com/RapidAI/RapidOCR
