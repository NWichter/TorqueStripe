# Third-party notices

TorqueStripe's own code is licensed under Apache-2.0 (see `LICENSE`). The components below are third-party software with their own licences. Versions are the locked ones (`src/backend/uv.lock`, `src/frontend/package-lock.json`, `src/ingest-worker/Dockerfile`); licences come from the package metadata.

## Notable licences

- **PyMuPDF 1.28.2 (AGPL-3.0)**: used by the backend for PDF text, tables and page renders. It is not covered by our Apache-2.0 licence. A network service built on it must offer its users the corresponding source under the AGPL; this repository is that source. Replace PyMuPDF to remove this obligation.
- **LGPL-3.0 (libvips, via the optional `@img/sharp-*` binaries of Next.js)**: dynamically linked image binaries used by the Next.js image optimiser; unmodified.
- **Apertus v1.5 70B** (model, not distributed here): Apache-2.0, https://huggingface.co/swiss-ai/Apertus-v1.5-70B
- **Inter** font (bundled in `src/frontend/app/fonts`): SIL Open Font License 1.1.
- **SFS documents** are not part of this repository and not licensed to it; they are for Hack Apertus use only (see the SFS disclaimer in the challenge download).

## Backend (Python, runtime dependencies incl. transitive)

| Package | Version | Licence |
| --- | --- | --- |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| click | 8.5.1 | BSD-3-Clause |
| et_xmlfile | 2.0.0 | MIT |
| fastapi | 0.165.1 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.21 | BSD-3-Clause |
| lxml | 6.2.1 | BSD-3-Clause |
| openpyxl | 3.1.5 | MIT |
| opentelemetry-api | 1.45.3 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| pymupdf | 1.28.2 | AGPL-3.0 |
| python-docx | 1.2.0 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| python-pptx | 1.0.2 | MIT |
| PyYAML | 6.0.4 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| uvicorn | 0.55.0 | BSD-3-Clause |
| watchfiles | 1.3.0 | MIT |
| websockets | 17.4 | BSD-3-Clause |
| xlsxwriter | 3.3.5 | BSD-2-Clause |

## Frontend (npm, incl. transitive)

| Package | Version | Licence | Dev only |
| --- | --- | --- | --- |
| @dimforge/rapier3d-compat | 0.12.0 | Apache-2.0 | yes |
| @emnapi/runtime | 1.11.3 | MIT | no |
| @img/colour | 1.1.0 | MIT | no |
| @img/sharp-darwin-arm64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-darwin-x64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-libvips-darwin-arm64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-darwin-x64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linux-arm | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linux-arm64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linux-ppc64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linux-riscv64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linux-s390x | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linux-x64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linuxmusl-arm64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-libvips-linuxmusl-x64 | 1.2.4 | LGPL-3.0-or-later | no |
| @img/sharp-linux-arm | 0.34.5 | Apache-2.0 | no |
| @img/sharp-linux-arm64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-linux-ppc64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-linux-riscv64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-linux-s390x | 0.34.5 | Apache-2.0 | no |
| @img/sharp-linux-x64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-linuxmusl-arm64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-linuxmusl-x64 | 0.34.5 | Apache-2.0 | no |
| @img/sharp-wasm32 | 0.34.5 | Apache-2.0 AND LGPL-3.0-or-later AND MIT | no |
| @img/sharp-win32-arm64 | 0.34.5 | Apache-2.0 AND LGPL-3.0-or-later | no |
| @img/sharp-win32-ia32 | 0.34.5 | Apache-2.0 AND LGPL-3.0-or-later | no |
| @img/sharp-win32-x64 | 0.34.5 | Apache-2.0 AND LGPL-3.0-or-later | no |
| @next/env | 15.5.29 | MIT | no |
| @next/swc-darwin-arm64 | 15.5.29 | MIT | no |
| @next/swc-darwin-x64 | 15.5.29 | MIT | no |
| @next/swc-linux-arm64-gnu | 15.5.29 | MIT | no |
| @next/swc-linux-arm64-musl | 15.5.29 | MIT | no |
| @next/swc-linux-x64-gnu | 15.5.29 | MIT | no |
| @next/swc-linux-x64-musl | 15.5.29 | MIT | no |
| @next/swc-win32-arm64-msvc | 15.5.29 | MIT | no |
| @next/swc-win32-x64-msvc | 15.5.29 | MIT | no |
| @swc/helpers | 0.5.15 | Apache-2.0 | no |
| @tweenjs/tween.js | 23.1.3 | MIT | yes |
| @types/node | 22.20.7 | MIT | yes |
| @types/react | 19.3.3 | MIT | yes |
| @types/react-dom | 19.3.0 | MIT | yes |
| @types/stats.js | 0.17.4 | MIT | yes |
| @types/three | 0.187.0 | MIT | yes |
| @types/webxr | 0.5.24 | MIT | yes |
| caniuse-lite | 1.0.30001829 | CC-BY-4.0 | no |
| client-only | 0.0.1 | MIT | no |
| csstype | 3.2.4 | MIT | yes |
| detect-libc | 2.1.2 | Apache-2.0 | no |
| fflate | 0.8.3 | MIT | yes |
| meshoptimizer | 1.1.1 | MIT | yes |
| nanoid | 3.3.20 | MIT | no |
| next | 15.5.29 | MIT | no |
| picocolors | 1.1.1 | ISC | no |
| postcss | 8.4.31 | MIT | no |
| react | 19.1.0 | MIT | no |
| react-dom | 19.1.0 | MIT | no |
| scheduler | 0.26.0 | MIT | no |
| semver | 7.8.6 | ISC | no |
| sharp | 0.34.5 | Apache-2.0 | no |
| source-map-js | 1.3.0 | BSD-3-Clause | no |
| styled-jsx | 5.1.6 | MIT | no |
| three | 0.187.0 | MIT | no |
| tslib | 2.9.1 | 0BSD | no |
| typescript | 5.9.3 | Apache-2.0 | yes |
| undici-types | 6.21.0 | MIT | yes |

## Optional ingest worker (`src/ingest-worker/Dockerfile`)

| Package | Version | Licence |
| --- | --- | --- |
| torch, torchvision (CPU) | 2.9.1, 0.24.1 | BSD-3-Clause |
| docling | 2.156.0 | MIT |
| docling-core | 2.109.0 | MIT |
| docling-ibm-models | 4.0.5 | MIT |
| rapidocr | 3.10.0 | Apache-2.0 |
| onnxruntime | latest at build | MIT |
| PyMuPDF, Pillow | latest at build | AGPL-3.0, MIT-CMU |

Model weights downloaded at image build (Docling layout and TableFormer, RapidOCR PP-OCRv4) carry their own licences; the worker is optional and not needed to run the stack. Base images: `python:3.12-slim`, `node:22-alpine`.
