from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.features.knowledge_qa.ingest import ingest_uploaded_document


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest files into the static Knowledge QA vector store.")
    parser.add_argument("paths", nargs="+", help="PDF/DOCX/TXT/MD files to ingest.")
    parser.add_argument("--replace-existing", action="store_true", help="Replace existing vectors for the same file hash.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    for raw_path in args.paths:
        path = Path(raw_path)
        result = ingest_uploaded_document(
            file_name=path.name,
            file_bytes=path.read_bytes(),
            replace_existing=args.replace_existing,
        )
        print(f"Ingested {result['file_name']}: {result['chunk_count']} chunks")


if __name__ == "__main__":
    main()
