from __future__ import annotations

import argparse
import hashlib
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--staging-root", required=True)
    parser.add_argument("--backup-root", required=True)
    parser.add_argument("--assignment", required=True)
    args = parser.parse_args()

    staging = Path(args.staging_root)
    backup_root = Path(args.backup_root)
    assignment = Path(args.assignment)
    if not staging.is_dir():
        raise SystemExit(f"Missing staging root: {staging}")
    if not assignment.is_file():
        raise SystemExit(f"Missing assignment: {assignment}")

    backup_root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = backup_root / f"colab2_results_{timestamp}.zip"
    staging_copy = backup_root / f".colab2_backup_{timestamp}"
    staging_copy.mkdir()
    shutil.copy2(assignment, staging_copy / "colab2_units.csv")

    try:
        shutil.copytree(staging, staging_copy / "worker_colab2", dirs_exist_ok=True)
        base = staging_copy
        shutil.make_archive(str(archive.with_suffix("")), "zip", root_dir=base)
    finally:
        shutil.rmtree(staging_copy)

    with zipfile.ZipFile(archive, "r") as bundle:
        bad_member = bundle.testzip()
        if bad_member:
            raise SystemExit(f"ZIP integrity failure: {bad_member}")

    print(f"COLAB2_BACKUP=PASS")
    print(f"archive={archive}")
    print(f"sha256={sha256(archive)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
