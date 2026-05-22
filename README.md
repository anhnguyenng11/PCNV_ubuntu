# PCNV — Department-Only Smart Assignment

This project assigns work to **departments only**. Each main task is routed
either to one responsible department or to every loaded department, and is then
decomposed into department-level subtasks. The active runtime never assigns a
subtask to a person.

The previous people-assignment logic is preserved under
[`app/features/smart_assignment/legacy_people_assignment/`](app/features/smart_assignment/legacy_people_assignment/)
for reference, but the active app does not import it.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set keys for the providers you use:

- OpenAI: `OPENAI_API_KEY`
- Gemini: `GEMINI_API_KEY`
- Qwen3 OpenAI-compatible server: `QWEN3_BASE_URL`, `QWEN3_API_KEY`, `QWEN3_MODEL`
- Mistral OCR (required for profile ingest): `MISTRAL_API_KEY`

## Profile Ingest (PDF -> Markdown -> JSON)

The active profile ingest pipeline reads PDF files and runs Mistral OCR to
produce Markdown, then extracts department profiles from that Markdown.

Source/output folders:

```text
data/cache/profile/raw                            <- PDF profile files (one PDF per department)
data/cache/profile/markdown                       <- OCR Markdown output (one .md per PDF)
data/cache/profile/extracted/department_profile.json  <- combined extracted JSON (all departments)
data/cache/profiles/department_profile.json       <- runtime profile (validated copy)
```

Run the default ingest:

```bash
python scripts/ingest_profiles.py
```

Useful flags:

```bash
# Override folders
python scripts/ingest_profiles.py \
  --input-dir data/cache/profile/raw \
  --markdown-dir data/cache/profile/markdown \
  --extracted-dir data/cache/profile/extracted

# Force re-OCR or re-extract
python scripts/ingest_profiles.py --force-ocr
python scripts/ingest_profiles.py --force-extract

# Validate an existing runtime profile and exit
python scripts/ingest_profiles.py --validate-only

# Legacy people-profile generation (NOT used by the active app)
python scripts/ingest_profiles.py --legacy-generate-people
```

The runtime department profile uses the new schema:

```json
{
  "department_id": "dept_<stable_hash>",
  "department_name": "string",
  "department_function": "string",
  "department_responsibilities": ["string"],
  "department_keywords": ["string"]
}
```

Old fields such as `responsibilities`, `keywords`, `people`, `person_id`,
`person_name`, and `assigned_person` are rejected during ingest and at runtime.

## Run Qdrant (for Hỏi đáp / Kho tri thức)

```bash
docker run -p 6333:6333 \
  -v /home/ubuntu/PCNV/data/qdrant:/qdrant/storage \
  qdrant/qdrant
```

Required `.env` values:

```text
QDRANT_URL=http://127.0.0.1:6333
QDRANT_API_KEY=
QDRANT_DOCS_COLLECTION=gov_docs
QDRANT_CHUNKS_COLLECTION=gov_chunks
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_EMBEDDING_DIMENSIONS=1536
MISTRAL_API_KEY=
MISTRAL_OCR_MODEL=mistral-ocr-latest
KNOWLEDGE_LLM_PROVIDER=openai
KNOWLEDGE_OPENAI_MODEL=gpt-5.4-mini
KNOWLEDGE_GEMINI_MODEL=gemini-3-flash-preview
KNOWLEDGE_QWEN_MODEL=qwen3-32b
```

## Run the HTML Dashboard

```bash
source .venv/bin/activate
python scripts/server.py
```

Open:

```text
http://127.0.0.1:8765
```

The dashboard connects these tabs to the backend:

- `Hỏi đáp thông minh` (knowledge QA)
- `Giao việc thông minh` (department-only smart assignment)

### Giao Việc Thông Minh (department-only)

- `Từ tài liệu OCR` accepts `.pdf` or `.docx`. Uploaded files are OCR'd to
  Markdown before being fed to the workflow.
- Uploaded originals: `data/input/smart_assignment/raw/`. OCR Markdown:
  `data/input/smart_assignment/markdown/`.
- Each main task is routed to exactly one department, or expanded to one
  assignment per loaded department when the task targets all departments.
- Each generated assignment shows the assigned department and exactly two
  department-level subtasks. The UI no longer shows or edits person assignments.
- The right-hand panel lists loaded departments and shows `Tổng bộ phận`.
- `AI Phân công tự động` only renders results. Use `Lưu` to write
  `data/output/<source_file>_<document_id>.json` and `.md`.

### Active runtime backend endpoints

```text
GET  /api/departments      <- { departments: [...], total_departments: N }
POST /api/assign-ocr       <- runs the workflow, returns the same shape + assignment payload
POST /api/save-assignment  <- writes JSON + Markdown export
```

There is no `/api/people-summary` in the active app. The legacy people-assignment
logic only lives behind explicit imports in `legacy_people_assignment/`.

## Tests

```bash
python -m pytest tests
```
