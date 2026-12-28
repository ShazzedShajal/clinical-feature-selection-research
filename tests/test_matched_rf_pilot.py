import json

import pandas as pd

from experiments.run_matched_rf_pilot import (
    make_candidate_splits,
    read_integer_array_field,
    read_outer_training_data,
)


def test_read_integer_array_field_reads_saved_training_indices(tmp_path):
    source = tmp_path / "fold.json"
    source.write_text(
        json.dumps({"test_index": [2], "train_index": [0, 1, 3]}),
        encoding="utf-8",
    )

    assert read_integer_array_field(source, "train_index") == [0, 1, 3]


def test_outer_training_loader_does_not_parse_excluded_rows(tmp_path):
    source = tmp_path / "patients.csv"
    source.write_text(
        "Age,Symptom,class\n"
        "30,Yes,Positive\n"
        "not-an-age,No,Negative\n"
        "40,No,Negative\n",
        encoding="utf-8",
    )

    X, y, row_ids = read_outer_training_data(source, [0, 2])

    assert row_ids == [0, 2]
    assert X["Age"].tolist() == [30, 40]
    assert y.tolist() == [1, 0]


def test_candidate_validation_partitions_are_reproducible_and_paired():
    X = pd.DataFrame({
        "Age": [20, 21, 22, 23, 24, 25, 26, 27],
        "Symptom": ["No", "Yes", "No", "Yes", "No", "Yes", "No", "Yes"],
    })
    y = [0, 1, 0, 1, 0, 1, 0, 1]

    first = make_candidate_splits(X, y, 2026)
    repeated = make_candidate_splits(X, y, 2026)

    assert len(first) == len(repeated) == 2
    for (train_a, validation_a), (train_b, validation_b) in zip(first, repeated):
        assert train_a.tolist() == train_b.tolist()
        assert validation_a.tolist() == validation_b.tolist()
