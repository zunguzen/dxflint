# dxflint — AGENTS.md

## Overview
- `dxflint`: a linter/formatter for CAD drawings. Two modes: `check` (validate a DXF
  against a declarative standard; report; exit 0/1 — CI-gateable) and `apply`
  (reconcile the drawing to the standard; batch; idempotent; non-destructive).
  The differentiator: **drift resilience** — the source vocabulary is adversarial
  (architect exports rename/split layers constantly), so targets accept alias lists
  and unknown layers produce warnings, never silent flattening.
- Audience: site harnesses (Archi_task is consumer #1) + the CAD community
  (batch standards enforcement / migration when paperwork standards drift).
- Language policy: **English only everywhere** — this is an open-source,
  universal library: names, schemas, docs, code, CLI messages, report text,
  tests. Non-ASCII appears only as *data* (layer names, aliases in standard
  files — real-world vocabulary, incl. test fixtures). All localization is
  the consumer's job (ArchiTask renders its own localized output from the
  language-neutral report data and `--json`).
- Stack: Python 3.9+, setuptools; runtime dep `ezdxf` only; dev dep `pytest`.
  Console script: `dxflint`. Distribution: `dxflint`. MIT.

## Commands
<!-- Windows PowerShell 5.1 friendly: no `&&`. -->
- Install (editable, with dev deps): `pip install -e ".[dev]"`
- Check (mirrors CI): `python -m pytest -q`
- Try it: `dxflint check <files...> -s <standard.json>` /
  `dxflint apply <files...> -s <standard.json> -o out/ --dry-run`

## Definition of done
- `python -m pytest -q` passes; report the exact command and result.
- Behaviour change: nearest test added or updated; no test weakened.
- CLI surface change: update `README.md`.
- Real drawings are tried locally in a sandbox but **never committed** — repo
  fixtures are synthetic (generated in tests via ezdxf).

## Profile and change tiers
- Profile: `solo-lean`. Small fix → tests → branch. Feature across modules → design
  doc in `docs/design/` first. Public API/CLI/schema changes = at least Medium
  (design doc + your approval); the standards-file schema is the public contract —
  treat every field as hard to remove once released.

## Architecture rules
- `dxflint/lint.py` (pure check/apply engine on loaded documents — no file I/O),
  `dxflint/standard.py` (schema load/validate), `dxflint/cli.py` (argparse +
  orchestration only). File reading/saving via ezdxf in one place.
- **Non-destructive**: `apply` writes to an output path; inputs are never modified.
  No `--in-place` without explicit approval.
- **Semantic-safety boundary**: `apply` restyles (layer, color, lineweight, style
  name, style table, purge) but never changes geometry, text heights or scales.
  Anything crossing that line is out of scope for v1 and needs its own ADR.
- Idempotency: a second `apply` on its own output must report zero changes.
- dxfdiff is a sibling, not a dependency; do not import between the two packages.

## Git, review, release
- Same flow as the sibling repos: `feature|fix|docs|chore/<name>` branches from
  `main`, short-lived, squash merges, CI green + owner review before merge.
- Release = PyPI upload of `dxflint` — never without the owner's explicit go.
  Name verified free on PyPI (2026-12-24); claim it on first upload.

## Known gotchas
- The standard (`-s`) is REQUIRED — no default, no silent fallback (the lesson from
  Archi_task's «без файла настроек» incident: silent defaults erased a contract layer).
- DXF layer/text-style matching is case-insensitive; keep it that way.
- Cyrillic layer names in fixtures: tests and sandbox runs use `-X utf8`.
