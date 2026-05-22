from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.features.smart_assignment.ingest import generate_department_profiles, generate_people_profiles, read_pcnv_files
from app.features.smart_assignment.validation import validate_profiles
from app.shared.json_loader import load_department_profiles, load_people_profiles


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate static department and people profiles from PCNV_*.md files.")
    parser.add_argument("--input-dir", required=True, help="Folder containing PCNV_*.md files.")
    parser.add_argument("--output-dir", required=True, help="Folder for generated profile JSON files.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing profile files.")
    parser.add_argument("--validate-only", action="store_true", help="Validate existing output files and exit.")
    return parser.parse_args()


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def validate_output_files(output_dir: Path) -> None:
    department_path = output_dir / "department_profile.json"
    people_path = output_dir / "people_profile.json"
    departments = load_department_profiles(department_path)
    people = load_people_profiles(people_path)
    validate_profiles(departments, people)
    print("Validating profile files...")
    print(f"Departments: {len(departments)}")
    print(f"People: {len(people)}")
    print("Validation passed.")


def main() -> None:
    args = parse_args()
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    department_path = output_dir / "department_profile.json"
    people_path = output_dir / "people_profile.json"

    if args.validate_only:
        validate_output_files(output_dir)
        return

    if (department_path.exists() or people_path.exists()) and not args.force:
        print("Profile files already exist.")
        print("Use --force only if PCNV source files changed and you want to regenerate profiles.")
        return

    markdown_text = read_pcnv_files(input_dir)
    departments = generate_department_profiles(markdown_text)
    people = generate_people_profiles(markdown_text, departments)
    validate_profiles(departments, people)

    save_json(department_path, departments)
    save_json(people_path, people)

    print(f"Generated {len(departments)} department profiles.")
    print(f"Generated {len(people)} people profiles.")
    print(f"Saved {department_path}")
    print(f"Saved {people_path}")
    print("Validation passed.")


if __name__ == "__main__":
    main()
