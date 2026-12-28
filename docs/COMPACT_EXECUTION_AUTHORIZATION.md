# Compact Production Execution Authorization

The compact runner's `run()` boundary is fail-closed before dataset loading,
split generation, output creation, or fold execution. The nested outer-fold
boundary also derives compact identity from validated runtime context and
approved settings instead of relying only on caller-supplied marker fields.
Direct calls that omit the marker cannot reach preprocessing or model execution.

**Status: PROTECTED; production execution remains disabled.** The checked-in
YAML remains unauthorized and no production unit may run until a separate
explicit production decision is made.

The gate requires both:

1. `execution.full_main_experiment_authorized` to be an explicit YAML boolean
   set to `true` in the configuration used for that run; and
2. A fresh, one-use `ProductionAuthorization` capability issued only after
   explicit confirmation. The gate consumes that capability and creates an
   internal permit limited to the five sequential outer folds of that run.

On the compact runner path, the checked-in configuration keeps this value
`false`. Missing, non-boolean, or false values are rejected. Reading a config
file never creates an authorization capability. The independent nested
outer-fold check also rejects compact calls that omit or invalidate the marker
or lack a valid run-scoped permit.

## CLI

The `--execute` path requires `--confirm-full-experiment`. The CLI translates
that explicit confirmation into a capability and passes it to the same
execution-boundary gate used by the programmatic API. Both the CLI flag and an
authorized YAML copy are required.

## Python API

Programmatic callers must explicitly issue and pass a fresh capability:

```python
from experiments.run_diabetes_compact import run
from src.execution.production_authorization import (
    FULL_EXPERIMENT_CONFIRMATION_PHRASE,
    issue_production_authorization,
)

authorization = issue_production_authorization(
    FULL_EXPERIMENT_CONFIRMATION_PHRASE,
    source="python_api",
)
run("production", authorized_config_path, authorization=authorization)
```

The phrase is an explicit-approval input, not a secret. The capability is
one-use and is not accepted for diagnostic execution. Reusing it for a
restart is rejected; obtain a new explicit confirmation for every production
run.
There is no compact resume/restart entry point. Unsupported modes such as
`resume` fail before the runner can start a unit.

Diagnostic and synthetic validation workflows do not require production
authorization, but they cannot use a production capability or initiate the
production path.
