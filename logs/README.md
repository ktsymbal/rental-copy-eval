# Eval logs

The `.eval` files in this directory are committed artifacts from `inspect-ai` runs. They contain the full per-sample message history, scorer outputs, and aggregated metrics — no API key is needed to read them.

## View results

```bash
uv run inspect view --log-dir logs
```

Opens the Inspect AI log viewer at `http://localhost:7575`. Alternatively, open any `.eval` file directly in the VS Code "Inspect AI" extension.

## Human-readable mirror

`canonical_run.json` is a JSON export of the canonical run for grep-able access without any tooling.
