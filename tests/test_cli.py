"""CLI: коды выхода, --json, необратимость входов, dry-run."""
import json

import ezdxf
import pytest

from conftest import make_doc

from dxflint.cli import main


@pytest.fixture
def dxf_file(tmp_path):
    doc = make_doc({'КР': 5, 'ВК': 3, '1_ОСИ': 1})
    path = tmp_path / 'plan.dxf'
    doc.saveas(str(path))
    return path


def test_check_violations_exit_1(dxf_file, standard_file):
    assert main(['check', str(dxf_file), '-s', str(standard_file)]) == 1


def test_check_compliant_exit_0(tmp_path, standard_file):
    doc = make_doc({'сантех_оборудование': 3, '0': 2})
    path = tmp_path / 'ok.dxf'
    doc.saveas(str(path))
    assert main(['check', str(path), '-s', str(standard_file)]) == 0


def test_check_json_parse_safe(dxf_file, standard_file, capsys):
    code = main(['check', str(dxf_file), '-s', str(standard_file), '--json'])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert code == 1
    assert data['files'][0]['file'] == 'plan.dxf'
    assert not data['files'][0]['compliant']
    assert any(v['layer'] == 'ВК' for v in data['files'][0]['violations'])


def test_missing_standard_exit_2(dxf_file, tmp_path):
    assert main(['check', str(dxf_file), '-s', str(tmp_path / 'nope.json')]) == 2


def test_unreadable_dxf_exit_2(tmp_path, standard_file):
    bad = tmp_path / 'bad.dxf'
    bad.write_text('not a dxf', encoding='utf-8')
    assert main(['check', str(bad), '-s', str(standard_file)]) == 2


def test_apply_writes_output_not_input(dxf_file, standard_file, tmp_path):
    before = dxf_file.read_bytes()
    out = tmp_path / 'out'
    code = main(['apply', str(dxf_file), '-s', str(standard_file), '-o', str(out)])
    assert code == 1                       # были изменения
    assert dxf_file.read_bytes() == before                    # вход не тронут
    result = out / 'plan.dxf'
    assert result.exists()
    doc = ezdxf.readfile(str(result))
    layers = {e.dxf.layer for e in doc.modelspace()}
    assert layers == {'0', 'сантех_оборудование', '1_ОСИ'}


def test_apply_dry_run_writes_nothing(dxf_file, standard_file, tmp_path):
    out = tmp_path / 'out'
    code = main(['apply', str(dxf_file), '-s', str(standard_file),
                 '-o', str(out), '--dry-run'])
    assert code == 1
    assert not out.exists() or not list(out.iterdir())


def test_apply_idempotent_exit_0(dxf_file, standard_file, tmp_path):
    out = tmp_path / 'out'
    main(['apply', str(dxf_file), '-s', str(standard_file), '-o', str(out)])
    code = main(['apply', str(out / 'plan.dxf'), '-s', str(standard_file),
                 '-o', str(out / 'again')])
    assert code == 0
    assert not (out / 'again' / 'plan.dxf').exists()   # менять нечего — и не писали


def test_apply_compliant_input_no_output(dxf_file, standard_file, tmp_path):
    out = tmp_path / 'out'
    main(['apply', str(dxf_file), '-s', str(standard_file), '-o', str(out)])
    # второй прогон уже соответствует: exit 0, файл не перезаписывался
    code = main(['check', str(out / 'plan.dxf'), '-s', str(standard_file)])
    assert code == 0
