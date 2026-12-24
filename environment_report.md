# Environment report

Generated: 2026-12-21T13:33:53 (container local time; project timezone Asia/Dhaka)

## Hardware / OS

- OS: Linux-6.18.44-fc-v3140-x86_64-with-glibc2.39
- CPU cores: 2
- RAM: 8.4 GB
- GPU: none (CPU-only execution)
- Free disk: 63 GB
- Python: 3.13.18 (project venv `.venv`)
- Git: git version 2.43.0

## Key packages

- numpy: 2.5.5
- pandas: 3.1.2
- sklearn: 1.10.0
- scipy: 1.18.1
- shap: 0.54.1
- xgboost: 3.4.1
- joblib: 1.6.0
- statsmodels: 0.15.0
- matplotlib: 3.11.2

Full pinned list: `requirements.lock.txt`; direct dependencies: `requirements.txt`.

## Network access

- PyPI: reachable (packages installed).
- archive.ics.uci.edu: **refused by proxy (HTTP 403)** -> blocker B1.
- api.crossref.org from shell: refused (HTTP 403). Literature metadata verified through the WebSearch/WebFetch tools instead, which are recorded in literature/search_log.md.

## Deviation from spec

Spec section 9 targets Windows 11 + PowerShell. This run uses Linux (decision D001). Windows equivalents of every command are listed in README.md.
