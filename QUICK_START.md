# Quick Start

## Windows 11

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q
```

Ordinary tests should not require UCI network access. Cleveland tests use clearly labeled offline official-schema-shaped fixtures unless a real official source is explicitly supplied.

Do not run the full research experiment without explicit authorization.
