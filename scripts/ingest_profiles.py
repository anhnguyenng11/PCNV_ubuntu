"""
Profile ingest CLI for the department-only smart-assignment workflow.

Default flow:
    PDF files in data/cache/profile/raw
    -> Mistral OCR
    -> Markdown files in data/cache/profile/markdown
    -> extracted department JSON files in data/cache/profile/extracted
    -> runtime data/cache/profiles/department_profile.json

Legacy people-profile generation only runs behind --legacy-generate-people.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.features.smart_assignment.ingest import (
    PROFILE_EXTRACTED_DIR,
    PROFILE_MARKDOWN_DIR,
    PROFILE_RAW_DIR,
    RUNTIME_DEPARTMENT_PROFILE_PATH,
    build_runtime_department_profile,
    extract_department_profiles_from_markdown,
    ocr_profile_pdfs_to_markdown,
)
from app.features.smart_assignment.validation import validate_department_profiles
from app.shared.json_loader import load_department_profiles


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Profile ingest for the department-only smart-assignment workflow. "
            "Reads PDFs from data/cache/profile/raw, OCRs them with Mistral, "
            "extracts department profiles with the LLM, and writes the runtime "
            "department_profile.json."
        )
    )
    parser.add_argument("--input-dir", default=PROFILE_RAW_DIR, help="Folder containing PDF profile files.")
    parser.add_argument("--markdown-dir", default=PROFILE_MARKDOWN_DIR, help="Folder for OCR Markdown output.")
    parser.add_argument("--extracted-dir", default=PROFILE_EXTRACTED_DIR, help="Folder for extracted department JSON.")
    parser.add_argument(
        "--runtime-output",
        default=RUNTIME_DEPARTMENT_PROFILE_PATH,
        help="Path to the runtime department_profile.json.",
    )
    parser.add_argument("--force-ocr", action="store_true", help="Regenerate Markdown from PDF even if it exists.")
    parser.add_argument("--force-extract", action="store_true", help="Regenerate extracted JSON even if it exists.")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the existing runtime department_profile.json and exit.",
    )
    parser.add_argument(
        "--legacy-generate-people",
        action="store_true",
        help="Also run the legacy people-profile extractor (inactive in the new app).",
    )
    parser.add_argument(
        "--legacy-pcnv-dir",
        default="data/input/pcnv",
        help="Folder of PCNV_*.md files used only by --legacy-generate-people.",
    )
    parser.add_argument(
        "--legacy-people-output",
        default="data/cache/profiles/people_profile.json",
        help="Output path used only by --legacy-generate-people.",
    )
    return parser.parse_args()


def run_validate_only(runtime_output: Path) -> None:
    if not runtime_output.exists():
        raise FileNotFoundError(
            f"Runtime department profile not found at {runtime_output}. Run ingest first."
        )
    departments = load_department_profiles(runtime_output)
    validate_department_profiles(departments)
    print(f"Validated {len(departments)} department profiles at {runtime_output}.")


def run_active_ingest(args: argparse.Namespace) -> None:
    raw_dir = Path(args.input_dir)
    markdown_dir = Path(args.markdown_dir)
    extracted_dir = Path(args.extracted_dir)
    runtime_output = Path(args.runtime_output)

    print(f"[ingest] raw PDF dir: {raw_dir}")
    print(f"[ingest] markdown dir: {markdown_dir}")
    print(f"[ingest] extracted dir: {extracted_dir}")
    print(f"[ingest] runtime output: {runtime_output}")

    markdown_paths = ocr_profile_pdfs_to_markdown(raw_dir, markdown_dir, force_ocr=args.force_ocr)
    extracted_path = extract_department_profiles_from_markdown(
        markdown_paths,
        extracted_dir,
        force_extract=args.force_extract,
    )
    build_runtime_department_profile(extracted_path, runtime_output)
    print("[ingest] done.")


def run_legacy_people_generation(args: argparse.Namespace) -> None:
    from app.features.smart_assignment.legacy_people_assignment.agents import (
        legacy_generate_people_profiles,
    )
    import json as _json

    pcnv_dir = Path(args.legacy_pcnv_dir)
    people_output = Path(args.legacy_people_output)
    if not pcnv_dir.exists():
        raise FileNotFoundError(f"Legacy PCNV directory not found: {pcnv_dir}")

    md_files = sorted(pcnv_dir.glob("PCNV_*.md"))
    if not md_files:
        raise FileNotFoundError(f"No PCNV_*.md files found in {pcnv_dir}")
    markdown_text = "\n\n".join(path.read_text(encoding="utf-8") for path in md_files)

    runtime_output = Path(args.runtime_output)
    departments = load_department_profiles(runtime_output) if runtime_output.exists() else []
    people = legacy_generate_people_profiles(markdown_text, departments)
    people_output.parent.mkdir(parents=True, exist_ok=True)
    people_output.write_text(_json.dumps(people, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[legacy] wrote {len(people)} people -> {people_output}")


def main() -> None:
    args = parse_args()

    if args.validate_only:
        run_validate_only(Path(args.runtime_output))
        return

    run_active_ingest(args)

    if args.legacy_generate_people:
        print("[legacy] --legacy-generate-people enabled.")
        run_legacy_people_generation(args)


if __name__ == "__main__":
    main()
