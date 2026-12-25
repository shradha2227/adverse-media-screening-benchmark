"""Upload the AMSB dataset to Hugging Face as a public dataset repository.

Uploads, in one commit, to https://huggingface.co/datasets/Shradha2227/adverse-media-screening-benchmark :
  data/cases_main.jsonl    -> cases_main.jsonl
  data/cases_gemini.jsonl  -> cases_gemini.jsonl
  hf_dataset_card.md       -> README.md   (the dataset card)

Authentication: log in once in your own terminal with `hf auth login`. This script never reads, asks for or
prints the token; huggingface_hub picks up the saved login by itself.

Usage (from the project folder):
  python src/upload_hf.py --dry-run   # checks the files and shows what would be uploaded; no network calls
  python src/upload_hf.py             # creates the repo if needed (public) and uploads
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_ID = "Shradha2227/adverse-media-screening-benchmark"  # Hugging Face username (capital S), not the GitHub one
FILES = [  # (local path, path in the dataset repo)
    (ROOT / "data" / "cases_main.jsonl", "cases_main.jsonl"),
    (ROOT / "data" / "cases_gemini.jsonl", "cases_gemini.jsonl"),
    (ROOT / "hf_dataset_card.md", "README.md"),
]
EXPECTED_CASES = {"cases_main.jsonl": 120, "cases_gemini.jsonl": 30}


def check_files():
    """Stop with a clear message if a file is missing or does not look right."""
    problems = []
    for local, target in FILES:
        if not local.exists():
            problems.append(f"missing: {local.relative_to(ROOT)}")
            continue
        if target in EXPECTED_CASES:
            lines = [l for l in local.read_text(encoding="utf-8").splitlines() if l.strip()]
            try:
                [json.loads(l) for l in lines]
            except json.JSONDecodeError as e:
                problems.append(f"{local.name}: invalid JSON ({e})")
            if len(lines) != EXPECTED_CASES[target]:
                problems.append(f"{local.name}: {len(lines)} cases, expected {EXPECTED_CASES[target]}")
        if target == "README.md":
            text = local.read_text(encoding="utf-8")
            if not text.startswith("---") or "license: cc-by-4.0" not in text.split("---")[1]:
                problems.append("hf_dataset_card.md: YAML header with 'license: cc-by-4.0' not found")
    if problems:
        sys.exit("Not uploading:\n  " + "\n  ".join(problems))


def show_plan():
    print(f"Target: https://huggingface.co/datasets/{REPO_ID}  (public dataset repo)")
    for local, target in FILES:
        data = local.read_bytes()
        print(f"  {str(local.relative_to(ROOT)):<26} -> {target:<20} {len(data):>8,} bytes  "
              f"sha256 {hashlib.sha256(data).hexdigest()[:12]}")


def upload():
    from huggingface_hub import CommitOperationAdd, HfApi  # imported here so --dry-run needs no network

    api = HfApi()  # uses the login saved by `hf auth login`; the token is never handled here
    api.create_repo(repo_id=REPO_ID, repo_type="dataset", private=False, exist_ok=True)
    ops = [CommitOperationAdd(path_in_repo=target, path_or_fileobj=str(local)) for local, target in FILES]
    info = api.create_commit(repo_id=REPO_ID, repo_type="dataset", operations=ops,
                             commit_message="Upload AMSB dataset (150 cases) and dataset card")
    print(f"Uploaded. Commit: {info.commit_url}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="check files and show the plan; upload nothing")
    args = p.parse_args()

    check_files()
    show_plan()
    if args.dry_run:
        print("Dry run: all files checked. Nothing was uploaded and no network calls were made.")
        return
    upload()


if __name__ == "__main__":
    main()
