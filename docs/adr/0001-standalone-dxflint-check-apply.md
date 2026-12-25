# ADR-0001: Standalone `dxflint` package — check/apply DXF standards formatter

Status: Proposed (awaiting approval) · Date: 2026-12-24

## Context

The layer-contract formatter currently lives inside the Archi_task harness
(`task.py`: ~100 proven lines). During the 2026-12-24 live tests it absorbed real
architect-side layer drift and exposed two silent-failure modes (unknown layers
flattened to `0`; missing config falling back to defaults). The owner sees
engineers and the wider CAD community as consumers — batch enforcement and
migration of paperwork standards — not just this site's pipeline. Name candidates
(`dxfformat`, `dxflint`, `dxfcontract`) were all verified free on PyPI.

## Decision

Extract the formatter into a **standalone public package `dxflint`** — a
linter/formatter for CAD drawings with two modes: `check` (validate against a
declarative standard; exit-code gate) and `apply` (reconcile; batch; idempotent;
non-destructive; never silent). Archi_task becomes consumer #1, replacing its
inline flatten logic. `dxfdiff` stays single-purpose (diff) with no dependency in
either direction. Schema design, scope and slices: `docs/design/dxflint-v1.md`.

## Consequences

- (+) The mechanism gets a real public home while it is still ~100 lines; drift
  resilience (aliases, warnings) becomes a feature instead of site patching.
- (+) `check` mode + exit codes give standards enforcement to CI and batch.
- (+) Standards migration over a drawing library becomes a one-line command.
- (+) `task.py` slims to orchestration; its two silent-failure modes are
  structurally impossible in the library (required `-s`, warnings).
- (−) A third repo, third release process, third public API to keep stable —
  including the standards-file schema, which is the real contract.
- (−) Until Archi_task migrates to it (post first release), the formatter logic
  exists twice; drift between the copies is the transition risk.

## Notes

- Release = PyPI upload of `dxflint`; only on the owner's explicit go.
- The semantic-safety boundary (restyling never changes geometry/heights/scales)
  is a standing constraint; crossing it requires a new ADR.
