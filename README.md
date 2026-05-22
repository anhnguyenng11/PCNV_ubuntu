# Agentic Task Assignment

This project implements the workflow described in `AGENTIC_TASK_ASSIGNMENT_SYSTEM_INSTRUCTIONS.md`.

It reads a Markdown task document, extracts main tasks, assigns each task to one department from static JSON profiles, and decomposes each task into exactly 2 subtasks assigned to people from the selected department.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set the key for the provider you want to use. The example file already includes the default server port, UI files, and profile JSON paths.

- OpenAI: set `OPENAI_API_KEY`
- Gemini: set `GEMINI_API_KEY`
- Qwen3 OpenAI-compatible server: set `QWEN3_BASE_URL`, `QWEN3_API_KEY`, and `QWEN3_MODEL`
- Mistral OCR: set `MISTRAL_API_KEY` if you want scanned PDF/image OCR.

## Run Qdrant

`Hỏi đáp thông minh` uses Qdrant for `Kho tri thức`.

Preferred for production: run Qdrant privately and leave `QDRANT_API_KEY` empty:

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

For Qwen3, set:

```text
QWEN3_BASE_URL=http://<host>:8005/v1
QWEN3_API_KEY=<your key>
QWEN3_MODEL=qwen3-32b
```

`QDRANT_API_KEY` is only needed for Qdrant Cloud or a remote Qdrant instance with authentication enabled.

## One-Time Ingest

Place `PCNV_*.md` files in:

```text
data/input/pcnv/
```

Generate profile JSON:

```bash
python scripts/ingest_profiles.py --input-dir data/input/pcnv --output-dir data/cache/profiles
```

Validate existing profile JSON:

```bash
python scripts/ingest_profiles.py --input-dir data/input/pcnv --output-dir data/cache/profiles --validate-only
```

## Run HTML Dashboard

The provided `web/foxai_dashboard2.html` dashboard connects these tabs to the backend:

- `Hỏi đáp thông minh`
- `Giao việc thông minh`

### Hỏi Đáp Thông Minh / Kho Tri Thức

In `Hỏi đáp thông minh`:

- Click `Kho tri thức`.
- Upload `.pdf`, `.docx`, `.txt`, or `.md`.
- Optional: enter a document title.
- Optional: enable overwrite if the same document already exists.
- The backend stores the original file in `data/input/knowledge/raw/`.
- OCR/extracted markdown is written to `data/input/knowledge/markdown/`.
- Raw OCR JSON payloads and chunk cache are stored in `data/cache/knowledge/`.
- Qdrant stores document vectors in `gov_docs` and chunk vectors in `gov_chunks`.

Query flow:

```text
question -> search gov_docs -> search gov_chunks -> answer with sources
```

You can also ingest from the command line:

```bash
source .venv/bin/activate
python scripts/ingest_knowledge.py path/to/document.pdf --replace-existing
```

### Giao Việc Thông Minh

In that tab:

- `Từ tài liệu OCR` calls the real assignment workflow.
- The OCR tab accepts `.pdf` or `.docx` uploads. The backend OCRs the file to Markdown before feeding it to the AI.
- Uploaded originals are stored in `data/input/smart_assignment/raw/` and the OCR'd Markdown in `data/input/smart_assignment/markdown/`.
- `Hạn chót` and `Ước tính` are removed.
- `Tổng quan nhân lực` shows only the total number of people from `people_profile.json`.
- Each generated subtask is shown as a separate assignment card.
- Each `Phân công cho` select contains all people from the matched department.
- The AI-suggested person is marked with `(AI đề xuất)` inside the select.
- If a user changes the AI-suggested person, the card shows `Cấp trên sửa`.
- `Danh sách nhân sự` shows all people from all departments.
- Person cards show role and department.
- The assignment list shows a spinner and is disabled while AI processing is running.
- Selecting a different `.pdf`/`.docx` file clears the previous assignment result on screen.
- The subtask badge displays priority only when the backend returns one.
- `AI Phân công tự động` only displays the generated assignment; it does not write output files.
- `Lưu` writes the active tab's assignment result to `data/output/<source_file>_<document_id>.json` and `data/output/<source_file>_<document_id>.md`.

Run:

```bash
source .venv/bin/activate
python scripts/server.py
```

Open:

```text
http://127.0.0.1:8765
```
