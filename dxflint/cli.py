"""CLI: dxflint check / apply.

check — проверить файлы против стандарта, ничего не меняя.
apply — привести файлы к стандарту: входные файлы не трогаются,
результат пишется в каталог -o (или только отчёт при --dry-run).

Машиный контракт: --json — только результат в stdout (диагностика
в stderr); коды выхода: 0 — ок, 1 — нарушения/изменения, 2 — ошибки
чтения/стандарта."""
import argparse
import json
import sys
from pathlib import Path

import ezdxf

from dxflint import __version__
from dxflint import lint
from dxflint.standard import StandardError, load_standard


def _collect_files(paths):
    """Явные пути к .dxf (каталоги — на срезе батчей; здесь — файлы)."""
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
        raise StandardError(f'не удалось прочитать {path}: {e}') from e


def _print_report(items, label):
    for it in items:
        if it['kind'] == 'layer':
            print(f"  {it['layer']}: {it['entities']} объектов -> {it['target']} ({it['rule']})")
        elif it['kind'] == 'dropped':
            print(f"  {it['layer']}: {it['entities']} объектов удалены (unknown: drop)")
        elif it['kind'] == 'unknown_layer':
            print(f"  ВНИМАНИЕ: неизвестный слой {it['layer']} "
                  f"({it['entities']} объектов, действие: {it['action']})")
        elif it['kind'] == 'unknown_summary':
            print(f"  ВНИМАНИЕ: {it['entities']} объектов ({it['pct']}%) на неизвестных слоях "
                  f"— порог {it['threshold_pct']}% превышен")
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
            print(f"{path.name}: {'соответствует стандарту' if compliant else 'НАРУШЕНИЯ'}")
            _print_report(report['violations'], 'нарушений')
            _print_report(report['warnings'], 'предупреждений')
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
            status = 'изменения применены' if changed else 'уже соответствует'
            out_note = ''
            if changed and not args.dry_run:
                out_note = f" -> {entry.get('output')}"
            print(f"{path.name}: {status}{out_note}")
            _print_report(report['changes'], 'изменений')
            _print_report(report['warnings'], 'предупреждений')
    if args.json:
        print(json.dumps({'files': results}, ensure_ascii=False, indent=2))
    return exit_code


def build_parser():
    p = argparse.ArgumentParser(
        prog='dxflint',
        description='Линтер/форматтер для CAD-чертежей: проверка и приведение '
                    'к декларативному стандарту')
    p.add_argument('--version', action='version', version=f'dxflint {__version__}')
    sub = p.add_subparsers(dest='command', required=True)

    sp = sub.add_parser('check', help='проверить файлы против стандарта')
    sp.add_argument('files', nargs='+', help='файлы .dxf')
    sp.add_argument('-s', '--standard', required=True, help='файл стандарта (JSON)')
    sp.add_argument('--json', action='store_true', help='машиночитаемый вывод')
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser('apply', help='привести файлы к стандарту')
    sp.add_argument('files', nargs='+', help='файлы .dxf')
    sp.add_argument('-s', '--standard', required=True, help='файл стандарта (JSON)')
    sp.add_argument('-o', '--out', required=True, help='каталог для результатов')
    sp.add_argument('--dry-run', action='store_true',
                    help='только отчёт, ничего не записывать')
    sp.add_argument('--json', action='store_true', help='машиночитаемый вывод')
    sp.set_defaults(func=cmd_apply)
    return p


def main(argv=None):
    # Пайпы/редиректы на Windows по умолчанию в cp1251 — вывод с кириллицей
    # (имена слоёв стандарта) должен быть UTF-8 и без трейсбеков печати.
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, ValueError):
        pass
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except StandardError as e:
        print(f'ОШИБКА: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
