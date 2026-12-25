"""CLI: dxflint check / apply.

check — validate files against the standard, changing nothing.
apply — reconcile files to the standard: inputs are never touched,
results go to the -o directory (or report-only with --dry-run).

Machine contract: --json — stdout carries only the report (diagnostics
to stderr); exit codes: 0 — ok, 1 — violations/changes, 2 — read or
standard errors.
"""
import argparse
import json
import sys
from pathlib import Path

import ezdxf

from dxflint import __version__
from dxflint import lint
from dxflint.standard import StandardError, load_standard


def _collect_files(paths):
    """Explicit .dxf paths (directories — with the batch slice)."""
    files = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            files.extend(sorted(path.glob('*.dxf')))
        else:
            files.append(path)
    return files


def _load(path):
    try:
        return ezdxf.readfile(str(path))
    except Exception as e:
        raise StandardError(f'failed to read {path}: {e}') from e


def _print_report(items, label):
    for it in items:
        if it['kind'] == 'layer':
            print(f"  {it['layer']}: {it['entities']} entities -> {it['target']} ({it['rule']})")
        elif it['kind'] == 'dropped':
            print(f"  {it['layer']}: {it['entities']} entities dropped (unknown: drop)")
        elif it['kind'] == 'color':
            if 'expected' in it:
                print(f"  {it['layer']}: layer color {it['actual']} != {it['expected']}")
            else:
                print(f"  {it['layer']}: layer color set to {it['set']}")
        elif it['kind'] == 'lineweight':
            if 'expected' in it:
                print(f"  {it['layer']}: lineweight {it['actual']} != {it['expected']}")
            else:
                print(f"  {it['layer']}: lineweight set to {it['set']}")
        elif it['kind'] == 'purge_layer':
            print(f"  {it['layer']}: unused layer definition removed")
        elif it['kind'] == 'style':
            print(f"  {it['style']}: {it['entities']} text refs -> {it['target']} ({it['rule']})")
        elif it['kind'] == 'style_table':
            if 'set_font' in it:
                print(f"  {it['style']}: style font set to {it['set_font']}")
            else:
                actual = it['actual_font'] or 'missing'
                print(f"  {it['style']}: style font {actual} != {it['expected_font']}")
        elif it['kind'] == 'purge_style':
            print(f"  {it['style']}: unused style definition removed")
        elif it['kind'] == 'unknown_style':
            print(f"  WARNING: unknown text style {it['style']} ({it['entities']} entities)")
        elif it['kind'] == 'entity_type':
            print(f"  {it['type']}: {it['entities']} entities of a dropped type")
        elif it['kind'] == 'dropped_type':
            print(f"  {it['type']}: {it['entities']} entities removed (drop_types)")
        elif it['kind'] == 'unknown_layer':
            print(f"  WARNING: unknown layer {it['layer']} "
                  f"({it['entities']} entities, action: {it['action']})")
        elif it['kind'] == 'entity_color_override':
            print(f"  WARNING: {it['entities']} entities on {it['layer']} carry an "
                  f"explicit color (BYLAYER expected) — apply does not overwrite it")
        elif it['kind'] == 'unknown_summary':
            print(f"  WARNING: {it['entities']} entities ({it['pct']}%) on unknown layers "
                  f"— threshold {it['threshold_pct']}% exceeded")
    if items:
        print(f'  {label}: {len(items)}')


def cmd_check(args):
    standard = load_standard(args.standard)
    results, exit_code = [], 0
    for path in _collect_files(args.files):
        doc = _load(path)
        report = lint.check_document(doc, standard)
        compliant = not report['violations']
        results.append({'file': path.name, 'compliant': compliant, **report})
        if not compliant:
            exit_code = 1
        if not args.json:
            print(f"{path.name}: {'compliant' if compliant else 'VIOLATIONS'}")
            _print_report(report['violations'], 'violations')
            _print_report(report['warnings'], 'warnings')
    if args.json:
        print(json.dumps({'files': results}, ensure_ascii=False, indent=2))
    return exit_code


def cmd_apply(args):
    standard = load_standard(args.standard)
    results, exit_code = [], 0
    for path in _collect_files(args.files):
        doc = _load(path)
        report = lint.apply_to_document(doc, standard)
        changed = bool(report['changes'])
        entry = {'file': path.name, 'changed': changed, **report}
        if not args.dry_run and changed:
            out_dir = Path(args.out)
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / path.name
            doc.saveas(str(out_path))
            entry['output'] = str(out_path)
        results.append(entry)
        if changed:
            exit_code = 1
        if not args.json:
            status = 'changes applied' if changed else 'already compliant'
            out_note = ''
            if changed and not args.dry_run:
                out_note = f" -> {entry.get('output')}"
            print(f"{path.name}: {status}{out_note}")
            _print_report(report['changes'], 'changes')
            _print_report(report['warnings'], 'warnings')
    if args.json:
        print(json.dumps({'files': results}, ensure_ascii=False, indent=2))
    return exit_code


def build_parser():
    p = argparse.ArgumentParser(
        prog='dxflint',
        description='Linter/formatter for CAD drawings: check and reconcile '
                    'against a declarative standard')
    p.add_argument('--version', action='version', version=f'dxflint {__version__}')
    sub = p.add_subparsers(dest='command', required=True)

    sp = sub.add_parser('check', help='check files against the standard')
    sp.add_argument('files', nargs='+', help='.dxf files')
    sp.add_argument('-s', '--standard', required=True, help='standard file (JSON)')
    sp.add_argument('--json', action='store_true', help='machine-readable output')
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser('apply', help='reconcile files to the standard')
    sp.add_argument('files', nargs='+', help='.dxf files')
    sp.add_argument('-s', '--standard', required=True, help='standard file (JSON)')
    sp.add_argument('-o', '--out', required=True, help='output directory')
    sp.add_argument('--dry-run', action='store_true',
                    help='report only, write nothing')
    sp.add_argument('--json', action='store_true', help='machine-readable output')
    sp.set_defaults(func=cmd_apply)
    return p


def main(argv=None):
    # Pipes/redirects on Windows default to cp1251 — output carrying
    # non-ASCII layer names must be UTF-8 without printing tracebacks.
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, ValueError):
        pass
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except StandardError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
