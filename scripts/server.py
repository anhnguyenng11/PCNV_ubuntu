from __future__ import annotations

import cgi
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.features.knowledge_qa.ingest import ingest_uploaded_document
from app.features.knowledge_qa.rag import answer_knowledge_question
from app.features.knowledge_qa.vector_store import count_documents
from app.features.smart_assignment.document_ingest import ingest_assignment_upload
from app.features.smart_assignment.export import save_assignment_result
from app.features.smart_assignment.service import run_assignment_workflow_from_text
from app.shared.json_loader import load_department_profiles, load_people_profiles


load_dotenv(ROOT / ".env")

DEFAULT_HTML = ROOT / "web" / "foxai_dashboard2.html"
DEFAULT_CSS = ROOT / "web" / "foxai_dashboard2.css"


def get_required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to .env before running the server.")
    return value


def get_people_data(include_people: bool = True) -> dict[str, Any]:
    department_path = get_required_env("DEPARTMENT_PROFILE_PATH")
    people_path = get_required_env("PEOPLE_PROFILE_PATH")
    departments = load_department_profiles(department_path)
    people = load_people_profiles(people_path)
    data: dict[str, Any] = {"departments": departments, "total_people": len(people)}
    if include_people:
        data["people"] = people
    return data


def get_ocr_assignment(upload: dict[str, Any]) -> dict[str, Any]:
    file_name = upload.get("file_name") or ""
    file_bytes = upload.get("file_bytes") or b""
    if not file_bytes:
        raise ValueError("Vui lòng chọn văn bản .pdf hoặc .docx.")
    ingested = ingest_assignment_upload(file_name, file_bytes)
    selected_model = upload.get("model") or upload.get("provider")
    result = run_assignment_workflow_from_text(
        ingested["markdown_text"],
        ingested["markdown_file_name"],
        model=selected_model,
    )
    return {
        **result,
        "source_file": ingested["source_file"],
        "markdown_file_name": ingested["markdown_file_name"],
        **get_people_data(),
    }


def save_ocr_assignment(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if not payload:
        raise ValueError("Không có dữ liệu phân công để lưu.")
    output_dir = Path(os.getenv("OUTPUT_DIR", str(ROOT / "data/output")))
    paths = save_assignment_result(payload, output_dir)
    return {
        "ok": True,
        "json_path": str(Path(paths["json_path"]).relative_to(ROOT)),
        "markdown_path": str(Path(paths["markdown_path"]).relative_to(ROOT)),
    }


def query_knowledge(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if not payload:
        raise ValueError("Question is required.")
    return answer_knowledge_question(
        str(payload.get("question", "")),
        history=payload.get("history") if isinstance(payload.get("history"), list) else None,
        model=payload.get("model"),
        provider=payload.get("provider"),
    )


def get_knowledge_summary() -> dict[str, Any]:
    return {"document_count": count_documents()}


def knowledge_document_count_or_zero() -> int:
    try:
        return count_documents()
    except Exception:
        return 0


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/foxai_dashboard2.html"):
            self.send_html()
            return
        if self.path.startswith("/foxai_dashboard2.css"):
            self.send_css()
            return
        if self.path.startswith("/api/people-summary"):
            self.send_json(get_people_data(include_people=True))
            return
        if self.path.startswith("/api/knowledge/summary"):
            try:
                self.send_json(get_knowledge_summary())
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=500)
            return
        self.send_error(404, "Not found")

    def do_POST(self) -> None:
        if self.path.startswith("/api/assign-ocr"):
            try:
                upload = self.read_assignment_upload()
                self.send_json(get_ocr_assignment(upload))
            except ValueError as exc:
                self.send_json({"error": str(exc)}, status=400)
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=500)
            return
        if self.path.startswith("/api/save-assignment"):
            try:
                self.send_json(save_ocr_assignment(self.read_json_body()))
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=500)
            return
        if self.path.startswith("/api/knowledge/query"):
            try:
                self.send_json(query_knowledge(self.read_json_body()))
            except ValueError as exc:
                self.send_json({"error": str(exc)}, status=400)
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=500)
            return
        if self.path.startswith("/api/knowledge/upload"):
            try:
                upload = self.read_multipart_upload()
                result = ingest_uploaded_document(**upload)
                self.send_json({"ok": True, **result, **get_knowledge_summary()})
            except ValueError as exc:
                self.send_json({"ok": False, "error": str(exc)}, status=400)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, status=500)
            return
        self.send_error(404, "Not found")

    def read_json_body(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        if content_length <= 0:
            return {}
        raw_body = self.rfile.read(content_length).decode("utf-8")
        if not raw_body:
            return {}
        data = json.loads(raw_body)
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")
        return data

    def _read_form(self) -> cgi.FieldStorage:
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            raise ValueError("Request must be multipart/form-data.")
        return cgi.FieldStorage(
            fp=self.rfile,
            headers=self.headers,
            environ={
                "REQUEST_METHOD": "POST",
                "CONTENT_TYPE": content_type,
                "CONTENT_LENGTH": self.headers.get("Content-Length", "0"),
            },
        )

    def _read_uploaded_file(self, form: cgi.FieldStorage) -> tuple[str, bytes]:
        if "file" not in form:
            raise ValueError("No file selected.")
        file_item = form["file"]
        if isinstance(file_item, list):
            file_item = file_item[0]
        file_name = Path(file_item.filename or "uploaded").name
        file_bytes = file_item.file.read()
        return file_name, file_bytes

    def read_multipart_upload(self) -> dict[str, Any]:
        form = self._read_form()
        file_name, file_bytes = self._read_uploaded_file(form)
        title = str(form.getvalue("title") or "").strip() or None
        replace_raw = str(form.getvalue("replace_existing") or "").strip().lower()
        replace_existing = replace_raw in {"1", "true", "yes", "on"}
        return {
            "file_name": file_name,
            "file_bytes": file_bytes,
            "title": title,
            "replace_existing": replace_existing,
        }

    def read_assignment_upload(self) -> dict[str, Any]:
        form = self._read_form()
        file_name, file_bytes = self._read_uploaded_file(form)
        provider = str(form.getvalue("provider") or "").strip() or None
        model = str(form.getvalue("model") or "").strip() or None
        return {
            "file_name": file_name,
            "file_bytes": file_bytes,
            "provider": provider,
            "model": model,
        }

    def send_html(self) -> None:
        html_path = Path(os.getenv("UI_HTML_PATH", str(DEFAULT_HTML)))
        if not html_path.exists():
            self.send_error(404, f"HTML file not found: {html_path}")
            return
        document_count = knowledge_document_count_or_zero()
        html = html_path.read_text(encoding="utf-8")
        html = html.replace(
            '<span id="knowledge-doc-count" class="kb-count">0 tài liệu</span>',
            f'<span id="knowledge-doc-count" class="kb-count">{document_count} tài liệu</span>',
        )
        html = html.replace(
            "Hiện có 0 tài liệu trong kho tri thức.",
            f"Hiện có {document_count} tài liệu trong kho tri thức.",
        )
        html = html.replace(
            "let knowledgeDocumentCount=0;",
            f"let knowledgeDocumentCount={document_count};",
        )
        content = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def send_css(self) -> None:
        css_path = Path(os.getenv("UI_CSS_PATH", str(DEFAULT_CSS)))
        if not css_path.exists():
            self.send_error(404, f"CSS file not found: {css_path}")
            return
        content = css_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/css; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, data: dict[str, Any], status: int = 200) -> None:
        content = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: Any) -> None:
        print(format % args)


def main() -> None:
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), AppHandler)
    print(f"Server running at http://{host}:{port}")
    print("Open this URL to use the HTML dashboard with the OCR assignment backend.")
    server.serve_forever()


if __name__ == "__main__":
    main()
