# System Architecture

## Main modules

- `src/data`: dataset registry/parsers/synthetic test data.
- `src/preprocessing/fold_safe.py`: fold-safe preprocessing.
- `src/feature_selection`: MI, fitness, and optimizers.
- `src/evaluation/nested_cv.py`: nested-CV protocol and legacy paths.
- `src/models/factory.py`: RF model factory.
- `src/reporting/analyze.py`: reporting.
- `experiments/run_experiments.py`: resumable experiment entry point.
- `src/preflight.py`, `src/splits.py`: preflight/split helpers.

## Current status

Legacy and protocol execution paths coexist. The protocol must remain explicit and should not be inferred from a configuration file alone.

## Important limitation

The protocol nested-CV/reporting stack is not fully proven and should not be described as ready for full experiments without targeted evidence.
