# Open-source licence, third-party content and trademark inventory

Status: Draft (added 2026-12-11)
Checklist items covered: LEG-10, LEG-11
Owner role: Engineering lead (with Legal for copyleft and trademark items)

Regulatory and licence references are pointers, not legal advice. Python licences below are the commonly published licences, not read from installed package metadata (the project venv could not be queried). Every Python row is marked **verify** until a licence scan runs.

## 1. Python backend (direct dependencies)

Sources: `platform_svc/requirements.txt`, `deployment/docker/requirements-runtime.txt`. Versions are lower bounds only (`>=`); the runtime file notes exact pins are still a TODO (line 3).

| Package | Spec | Licence (commonly published) | Copyleft | Shipped in image | Check |
|---|---|---|---|---|---|
| fastapi | >=0.115 | MIT | No | Yes | verify |
| uvicorn[standard] | >=0.30 | BSD-3-Clause (extras: httptools MIT, websockets BSD-3, watchfiles MIT, python-dotenv BSD-3, PyYAML MIT, uvloop MIT/Apache-2.0) | No | Yes | verify |
| python-multipart | >=0.0.9 | Apache-2.0 | No | Yes | verify |
| sqlalchemy | >=2.0 | MIT | No | Yes | verify |
| pydantic | >=2.7 | MIT | No | Yes | verify |
| jsonschema | >=4.22 | MIT | No | Yes | verify |
| httpx | >=0.27 | BSD-3-Clause | No | Yes | verify |
| openpyxl | >=3.1 | MIT | No | Yes | verify |
| boto3 | >=1.34 | Apache-2.0 | No | Yes | verify |
| google-auth | >=2.30 | Apache-2.0 | No | Yes | verify |
| pandas | >=2.2 (pulls numpy BSD-3, python-dateutil Apache-2.0/BSD, pytz MIT, tzdata Apache-2.0) | BSD-3-Clause | No | Yes | verify |
| psycopg[binary] | >=3.2 (cloud only) | **LGPL-3.0**; binary wheel bundles libpq (PostgreSQL licence) and OpenSSL | **Weak copyleft** | Yes | Legal review (dynamic use, unmodified; keep notice) |
| certifi (transitive of httpx) | - | **MPL-2.0** | **Weak copyleft (file level)** | Yes | Legal review (unmodified use) |
| pytest | >=8.0 | MIT | No | No (tests only) | verify |

## 2. Frontend

Source: `frontend_svc/package.json`; licences read from `frontend_svc/package-lock.json` (110 packages).

| Scope | Packages | Licences in lockfile |
|---|---|---|
| Runtime bundle (shipped to browsers) | react 18.3.1, react-dom 18.3.1, scheduler 0.23.2, loose-envify 1.4.0, js-tokens 4.0.0 | All MIT |
| Build only (not shipped) | vite ^5.4.11, @vitejs/plugin-react ^4.3.4 and transitive | 102 MIT total; ISC (electron-to-chromium, lru-cache, picocolors, semver, yallist); Apache-2.0 (baseline-browser-mapping); BSD-3-Clause (source-map-js); **CC-BY-4.0 (caniuse-lite, data only, build time; attribution)** |

No GPL or AGPL licence in the lockfile.

## 3. Container base images

| Image | Use | Note |
|---|---|---|
| `python:3.12-slim-bookworm` | API runtime (`*/Dockerfile`) | Debian packages include GPL/LGPL components (for example bash, coreutils, glibc). Distributing the image to a client would need OS notices; Legal to confirm policy |
| `node:20-bookworm-slim` | Frontend build stage only | Not shipped |
| `nginx:1.27-alpine` | Frontend runtime | nginx BSD-2-Clause; Alpine BusyBox GPL-2.0. Same note as above |

## 4. Domain SLM (planned, not shipped)

Source: `finetuningLangModel_svc/requirements-train.txt`, `finetuningLangModel_svc/config/base_models.json`.

| Item | Licence | Note |
|---|---|---|
| torch, transformers, peft, trl, datasets, accelerate, bitsandbytes | BSD-3 / Apache-2.0 / MIT (commonly published) | verify |
| Base model `qwen3_4b_instruct` (selected) | Apache-2.0 (per config) | verify model card |
| `smollm3_3b` (runner up), `phi4_mini_instruct` | Apache-2.0, MIT (per config) | verify |
| `llama32_3b_instruct`, `gemma3_4b_it` | Llama 3.2 Community Licence; Gemma Terms of Use | Config already marks "legal review needed" |

## 5. Third-party content, fonts and brand names

| Item | Location | Source / owner | Commercial use cleared? |
|---|---|---|---|
| Media Strategy & Optimization Playbook v2 (41 slides) | `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx` | Challenge material (`doc/inputs/README.md` section 1) | Unknown, to confirm |
| CH031 synthetic DV360 pack | `doc/data/CH031_DV360_Synthetic_Datasets.zip`; copy in `localOnly/general/inputs` | Challenge material; README states every advertiser, ID and number is fictional | Unknown, to confirm |
| Challenge statement PDF | `platform_svc/doc/NXT24 2026 Detailed Challenge Statements India.pdf` | Challenge organiser | Internal reference only |
| Dentsu PowerPoint template (Aptos font) | `platform_svc/doc/Dentsu-PowerPoint-V4-Aptos.potx` | Dentsu brand template; Aptos is a Microsoft font | Internal brand use; font licence via Microsoft 365, verify |
| UI fonts | `frontend_svc/src/styles/app.css` line 28 | System fonts only ("Segoe UI", system-ui, Roboto, Helvetica, Arial); no web font bundled | Yes (no font shipped) |
| Favicon | `frontend_svc/public/favicon.svg` | Not verified | Not verified |
| Demo tenant names **Nike** and **Target** | `platform_svc/config/environments.json`; `platform_svc/config/seed_users.json` (usernames `nike.*`, `target.*`) | Real brand names used as illustrative tenants; the data under them is the fictional CH031 pack | **No permission note on file.** Banner says "Synthetic demo data" (`frontend_svc/src/App.jsx` line 39) but does not say brand names are illustrative or that there is no affiliation |

**Draft illustrative-use line (LEG-11):** "Demo only. Brand names are used as illustrative environment labels; all data is synthetic and not provided by or connected to those brands."

## 6. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | No automated licence scan in CI (`.github/workflows/*.yml` has an image vulnerability scan step, no licence scan) | LEG-10 Partially complete |
| 2 | Python versions not pinned; licences not read from metadata | LEG-10 Partially complete |
| 3 | psycopg (LGPL-3.0), certifi (MPL-2.0), OS packages in images need a Legal decision | LEG-10 open |
| 4 | Playbook and dataset pack licence for commercial use unknown | LEG-10 open |
| 5 | No permission or illustrative-use note for Nike and Target; no banner screenshot on file | LEG-11 Partially complete |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Legal (OSS and trademark) | | | |
| Engineering lead | | | |
