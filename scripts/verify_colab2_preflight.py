from __future__ import annotations

import argparse
import hashlib
import subprocess
from pathlib import Path

import pandas as pd


EXPECTED_COMMIT = "80c18d47c5177d3d84d2866cfc8b35aefd09545e"
ASSIGNMENT_SHA256 = "1e8750d2e0c9ed94ff3f01302e0b2d3d4bcf8c8bea0c85c6321697a190b4e586"
DIABETES_SHA256 = "7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137"
CLEVELAND_SHA256 = "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8"
RUNNING_UNIT = "primary|early_diabetes_uci_529|0|2|0.95"
COLUMNS = ["experiment", "dataset", "repeat", "fold", "alpha"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/content/Clinical_Feature_Selection_Research")
    args = parser.parse_args()
    root = Path(args.root)

    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if commit != EXPECTED_COMMIT:
        raise SystemExit(f"Commit mismatch: {commit}")

    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    if status.strip():
        raise SystemExit(
            "Working tree is dirty; restore a clean committed checkout before preflight:\n"
            + status.rstrip()
        )

    files = {
        "assignment": root / "colab2_units.csv",
        "diabetes": root / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv",
        "cleveland": root / "data" / "raw" / "Heart_Disease" / "processed.cleveland.data",
    }
    for name, path in files.items():
        if not path.is_file():
            raise SystemExit(f"Missing required uploaded file: {path}")

    if sha256(files["assignment"]) != ASSIGNMENT_SHA256:
        raise SystemExit("Assignment SHA-256 mismatch")
    if sha256(files["diabetes"]) != DIABETES_SHA256:
        raise SystemExit("Diabetes dataset SHA-256 mismatch")
    if sha256(files["cleveland"]) != CLEVELAND_SHA256:
        raise SystemExit("Cleveland dataset SHA-256 mismatch")

    assignment = pd.read_csv(files["assignment"])
    manifest = pd.read_csv(root / "experiments" / "expected_unit_manifest.csv")
    if list(assignment.columns) != COLUMNS:
        raise SystemExit("Assignment columns do not match the canonical manifest")
    if len(assignment) != 36:
        raise SystemExit("Assignment must contain exactly 36 units")
    if assignment.duplicated(COLUMNS).any():
        raise SystemExit("Duplicate unit identity in assignment")

    assigned_ids = assignment[COLUMNS].astype(str).agg("|".join, axis=1)
    if RUNNING_UNIT in set(assigned_ids):
        raise SystemExit("Colab 1 running Unit 2 is duplicated in Colab 2 assignment")
    if (
        (assignment["dataset"] == "early_diabetes_uci_529")
        & (assignment["repeat"] == 0)
        & (assignment["fold"] == 0)
    ).any():
        raise SystemExit("Excluded Diabetes repeat-0/fold-0 unit is present")

    eligible = manifest[
        ~(
            (manifest["dataset"] == "early_diabetes_uci_529")
            & (manifest["repeat"] == 0)
            & (manifest["fold"] == 0)
        )
    ]
    eligible_ids = eligible[COLUMNS].astype(str).agg("|".join, axis=1)
    if set(assigned_ids) != set(eligible_ids) - {RUNNING_UNIT}:
        raise SystemExit("Assignment is not the exact eligible 36-unit set")

    primary = assignment.loc[assignment["experiment"] == "primary"]
    sensitivity = assignment.loc[assignment["experiment"] == "sens_alpha"]
    if set(primary["alpha"].astype(float)) != {0.95}:
        raise SystemExit("Primary alpha assignment mismatch")
    if set(sensitivity["alpha"].astype(float)) != {0.90, 0.98}:
        raise SystemExit("Sensitivity alpha assignment mismatch")

    print("COLAB2_PREFLIGHT=PASS")
    print(f"commit={commit}")
    print(f"assignment_sha256={ASSIGNMENT_SHA256}")
    print(f"assignment_units={len(assignment)}")
    print(f"diabetes_sha256={DIABETES_SHA256}")
    print(f"cleveland_sha256={CLEVELAND_SHA256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
