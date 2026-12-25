# dxflint

A linter/formatter for CAD drawings: check DXF files against a declarative
**standard** (layers, colors, lineweights, text styles) and reconcile them to it —
batch-capable, idempotent, non-destructive.

```console
dxflint check *.dxf -s стандарт.json     # report violations, change nothing
dxflint apply *.dxf -s стандарт.json -o out/   # reconcile, inputs untouched
```

Status: **design phase** — see `docs/design/dxflint-v1.md` and `docs/adr/0001-…md`.
No code exists yet; both documents await approval before implementation.

Related: [dxfdiff](https://github.com/zunguzen/dxfdiff) (diff engine, independent —
no dependency either way) consumes nothing from here; Archi_task (private) will be
consumer #1.
