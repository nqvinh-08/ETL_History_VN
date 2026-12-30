# Cairo fixture report

## Reproduction

Project `.venv312`:

```text
ModuleNotFoundError: No module named 'cairo'
```

System Python `/usr/bin/python3` can import cairo, but project dependencies (psycopg/dotenv) and pytest are not available in that interpreter.

System Cairo binding is for CPython 3.14 while `.venv312` is CPython 3.12.

## Tests requiring Cairo

- `tests/test_etl_pipeline.py`
- `tests/test_post_stage3_fixes.py`
- `tests/test_stage2_no_text_loss.py`

They use Cairo PDF surfaces to create fixture PDFs.

## Decision

No package/system environment was changed. Running the suites in project venv remains BLOCKED. A compatible Python 3.12 Cairo wheel/build or approved environment provisioning is required.
