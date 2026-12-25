# dxflint v1 — check/apply formatter for DXF standards

Status: **Draft — awaiting approval** (2026-12-24)
Predecessor discussions: Archi_task `docs/design/publish-pipeline.md` (formatter
stage + live layer-drift tests of 2026-12-24), dxfdiff's library/harness split.

## Problem

Every organisation exchanging CAD drawings has a "paperwork standard" — fixed layer
names, colors, lineweights, text styles the receiving side depends on. Every sender
exports with their own vocabulary, which **drifts over time** (renames, splits, new
sub-layers). Today reconciliation is manual (Archicad translator fiddling) or silent
(a script maps everything to `0`, destroying the contract). Nothing exists that:

1. declares the standard as data,
2. *checks* drawings against it (report, CI-gate),
3. *applies* it (reconcile, batch, idempotent, non-destructive),
4. absorbs sender-side drift (aliases, warnings) instead of silently eroding.

Proven need (live, 2026-12-24): a real export renamed a 935-entity contract layer
(`Сантех_оборудование` → `ВК`) with geometry byte-identical; a naive flatten moved
all of it to `0` silently. Also live: running without a config silently applied
defaults and erased the contract layer («без файла настроек»).

## Goals

- `dxflint check` — validate, report violations by category, exit 0/1 (CI gate).
- `dxflint apply` — reconcile to the standard; batch over files/dirs; idempotent;
  non-destructive (writes to `-o`); `--dry-run`; `--json` report.
- Drift resilience: alias lists per target; unknown-layer warnings with thresholds.
- Restyling scope: layers, entity color, lineweight, text-style names, style table,
  purge of unused table entries, dropping configured entity types.
- Standards file as the single declarative artifact (versioned schema).

## Non-goals (v1)

- Geometry, text heights, scale changes — the **semantic-safety boundary**: `apply`
  may restyle but never visibly change the drawing. Anything crossing it needs its
  own ADR.
- `--in-place` (input modification) — parked, needs explicit approval.
- DWG I/O (ODA conversion stays a harness concern, as in dxfdiff).
- Fuzzy/semantic matching of layer names (aliases are explicit lists).

## Alternatives considered

- **A. Module inside `dxfdiff`** — rejected: dxfdiff is deliberately single-purpose
  (diff); a formatter muddies its identity and grows its public API forever.
- **C. Module inside Archi_task, extract later** — rejected by the owner: engineers
  and the community are expected consumers (batch standards enforcement/migration),
  so the public commitment is intended, not speculative.
- **B. Standalone package `dxflint`** — chosen; name verified free on PyPI
  (2026-12-24, 404 on all candidates). See `docs/adr/0001-…`.

## Chosen design

### Identity

A linter/formatter for CAD drawings: `check` + `apply` over a required standard
file. `apply` is idempotent; both are batch-capable and non-destructive.

### The standard file (schema v1)

JSON, one file, required (missing/malformed = hard error — never silent defaults):

```json
{
  "schema": 1,
  "layers": {
    "targets": {
      "сантех_оборудование": {"aliases": ["ВК", "НВК", "АР_Сантех"], "color": 3, "lineweight": 25},
      "0": {"aliases": ["КР", "АР_Окна", "АР_Двери", "АР_ВИД", "АР_ПОМ", "АР_ОТД"]}
    },
    "match": [{"contains": "_ОСИ", "keep": true}],
    "unknown": {"action": "to0", "warn_threshold_pct": 5}
  },
  "text_styles": {
    "STANDARD": {"font": "isocp.shx", "aliases": ["样式1", "Archicad"]}
  },
  "lineweight_default": 25,
  "entities": {"drop_types": ["MTEXT"]},
  "purge_unused": true
}
```

- Layer matching precedence (case-insensitive, deterministic, first match wins):
  exact target name → alias list → `match` rules in file order → `unknown` policy.
- **Canonical spelling (found in slice 1, 2026-12-25):** targets fix the exact
  spelling — a layer differing only in case is resolved but reported by `check`,
  and `apply` normalizes it to the standard's spelling (linter semantics,
  consistent with case-insensitive resolution).
- `unknown.action`: `to0` | `keep` | `drop`. Warnings always list unmapped layers
  with entity counts; `warn_threshold_pct` upgrades to a loud summary.
- Colors/lineweights per target: set on **target layers** and applied to entities
  that land there (BYLAYER stays BYLAYER — explicit per-entity overrides are
  *reported* by `check`, not silently overwritten by v1 `apply`).
- Text styles: name aliases (rename entity style refs), style-table enforcement
  (target styles exist, with the configured font). Entity heights untouched.

### CLI

```
dxflint check FILES... -s STANDARD.json [--json]
dxflint apply FILES... -s STANDARD.json -o OUT_DIR [--dry-run] [--json]
dxflint --version
```

- `FILES` = files and/or directories (recursed for `.dxf`).
- `check`: exit 0 = compliant, 1 = violations found (parse errors = 2).
- `apply`: exit 0 = ok, 1 = failures; writes `<OUT_DIR>/<name>.dxf`; input md5
  must not change (tested).
- Report (text + `--json`): per file, per category changes
  (`layer_rename`, `color`, `lineweight`, `style_rename`, `style_table`, `purge`,
  `dropped_entity`) and warnings (`unknown_layer`, `entity_override`).

### Module layout

- `dxflint/standard.py` — load + validate the standard (schema version check).
- `dxflint/lint.py` — pure engine: `check(doc, standard) -> Report`,
  `apply(doc, standard) -> Report` on loaded documents; no file I/O.
- `dxflint/cli.py` — argparse, file discovery, ezdxf load/save, exit codes.

## Slices

1. [x] Skeleton: pyproject, package, CLI with `check`/`apply` on one file; layer
       engine with aliases + `match` + `unknown` (the proven ~100 lines from
       Archi_task `task.py`, generalized); synthetic-fixture tests.
2. [x] Colors + lineweights per target; `purge_unused`; warnings (unknown layers,
       threshold, overrides); report format (text + JSON).
3. [x] Text styles (aliases + style table); `entities.drop_types`.
4. [x] Batch: directories, `-o`, `--dry-run`; idempotency + non-destructiveness (landed with slice 1)
       tests; exit codes.
5. [ ] README + PyPI readiness (PEP 639 metadata, build, `twine check`) — upload
       only on the owner's explicit go.

## Acceptance checks

- The 2026-12-24 live case, reproduced as a synthetic fixture: source with
  `ВК`/`КР`/`АР_*` vocabulary + a standard with the alias line → `check` reports
  the violations; `apply` produces the contract output; warnings name `ВК`.
- Idempotency: `apply(apply(x))` reports zero changes.
- Non-destructive: input file md5 unchanged after `apply`.
- Batch: a directory of N files in one command; exit code gates a trivial script.
- Real-drawing sandbox (local, not committed): `example.dxf` through `check` +
  `apply` with the site standard — timing reported, sub-5 s expected at 5 260
  entities.

## Open questions (defaults marked ◇ — say otherwise to override)

- ◇ Text styles in v1 scope (slice 3) vs deferred — default: in.
- ◇ No `--in-place` in v1 — default: none.
- ◇ Standard file format: JSON (Cyrillic-friendly, no new deps) — default: JSON.
- Repo home on GitHub: create `zunguzen/dxflint` (public, matching the community
  intent) — pending owner's go; local work starts regardless.
