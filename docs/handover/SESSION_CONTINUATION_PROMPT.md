# Session Continuation Prompt

You are continuing the Clinical Feature Selection Research project.

1. Read `AGENT_START_HERE.md`, `README.md`, `PROJECT_STATUS.md`, `docs/research/methodology.md`, `docs/technical/system_architecture.md`, and `docs/handover/AI_AGENT_HANDOVER.md`.
2. Read the latest verification report and `test_report.md`.
3. Inspect source code and tests before editing.
4. Do not assume historical reports prove current code.
5. Preserve two-dataset scope and locked methodology.
6. Do not run full real-data optimization or sensitivity experiments.
7. Update documentation and tests after substantial changes.

## Phase 3.14 handover

The protocol runner has corrected wrapper/hybrid eligibility and hybrid
inner-optimizer selection. Validate the approved configuration with:

`python experiments/run_experiments.py --exp primary --validate-config`

Do not start the full experiment; read the latest Phase 3.14 reports and
PROJECT_STATUS.md for remaining blockers and authorization state.
