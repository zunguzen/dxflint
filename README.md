# dxflint

A linter/formatter for CAD drawings: check DXF files against a declarative
**standard** (layers, colors, lineweights, text styles) and reconcile them —
batch-capable, idempotent, non-destructive.

```console
dxflint check *.dxf -s standard.json     # report violations, change nothing
dxflint apply *.dxf -s standard.json -o out/   # reconcile, inputs untouched
```

The differentiator: **drift resilience** — the source vocabulary is adversarial
(architect exports rename/split layers constantly), so targets accept alias
lists and unknown layers produce warnings, never silent flattening.

## The standard (v1, slice 1: layers)

```json
{
  "schema": 1,
  "layers": {
    "targets": {
      "Сантех_оборудование": {"aliases": ["ВК", "НВК", "АР_Сантех"]},
      "0": {}
    },
    "match": [{"contains": "_ОСИ", "keep": true}],
    "unknown": {"action": "to0", "warn_threshold_pct": 5}
  }
}
```

- Matching (case-insensitive, deterministic): exact target name → alias list →
  `match` rules in file order → the `unknown` policy.
- **Targets fix the canonical spelling**: a layer that differs only in case is
  resolved but reported, and `apply` normalizes it to the standard's spelling.
- `unknown.action`: `to0` (default) | `keep` | `drop`; warnings always name
  unmapped layers with entity counts; `warn_threshold_pct` adds a loud summary.
- Scope: modelspace + block definitions; Paper_Space layouts and `*D`
  dimension geometry are not touched; `DIFF_*` layers (dxfdiff) are ignored.

## Machine contract

- `--json` on both commands: stdout carries only the report (parse-safe;
  diagnostics go to stderr); UTF-8 output.
- Exit codes: `check` — 0 compliant / 1 violations / 2 read or standard errors;
  `apply` — 0 nothing to change / 1 changed (or failures) / 2 errors.
- `apply` never modifies inputs: results go to `-o OUT_DIR`;
  `--dry-run` reports without writing. Idempotent: a second `apply` on its own
  output reports zero changes.

## Status

Slices 1–3 implemented (layer engine with aliases and unknown policies,
colors/lineweights, purge, text styles, drop_types) — 56 tests, verified on a
real 1.7 MB drawing (check ~1 s, apply ~1.3 s). Packaging release-ready:
`build` + `twine check` PASSED, wheel smoke-tested from a clean venv; PyPI
upload pending the owner's go. See `docs/design/dxflint-v1.md` and the ADR.

Related: [dxfdiff](https://github.com/zunguzen/dxfdiff) (diff engine,
independent); ArchiTask (private) is consumer #1.

## Development

```console
pip install -e ".[dev]"
python -m pytest -q
```

MIT.
