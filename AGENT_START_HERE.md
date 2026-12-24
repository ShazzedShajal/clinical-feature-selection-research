# AGENT START HERE

## Mandatory first reads

1. This file.
2. [README.md](README.md).
3. [PROJECT_STATUS.md](PROJECT_STATUS.md).
4. [docs/research/methodology.md](docs/research/methodology.md).
5. [docs/technical/system_architecture.md](docs/technical/system_architecture.md).
6. [docs/handover/AI_AGENT_HANDOVER.md](docs/handover/AI_AGENT_HANDOVER.md).
7. The latest `PHASE_3_*_*.md` verification report.

Do not assume previous AI claims are correct. Verify important statements against source code, configuration, tests, and reports.

## Hard execution boundary

Do not run the full primary/sensitivity real-data experiment or real optimizer searches unless the user explicitly authorizes that phase.

Synthetic tests, unit tests, split/preflight checks, and mocked/limited integration checks are allowed within the normal implementation workflow.

## Starting a continuation session

Use [SESSION_CONTINUATION_PROMPT.md](docs/handover/SESSION_CONTINUATION_PROMPT.md) and inspect:

- `git` status if the workspace becomes a Git repository;
- `configs/protocol_config.yaml`;
- `src/evaluation/nested_cv.py`;
- `src/feature_selection/fitness.py`;
- `src/feature_selection/optimizers.py`;
- `experiments/run_experiments.py`;
- `test_report.md`;
- the latest phase report.
