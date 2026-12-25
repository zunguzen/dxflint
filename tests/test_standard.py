"""Loading and validation of the standard file."""
import json

import pytest

from dxflint.standard import StandardError, load_standard


def test_load_valid(standard_file):
    data = load_standard(standard_file)
    assert data['schema'] == 1
    assert 'сантех_оборудование' in data['layers']['targets']


def test_missing_file(tmp_path):
    with pytest.raises(StandardError, match='not found'):
        load_standard(tmp_path / 'nope.json')


def test_malformed_json(tmp_path):
    path = tmp_path / 'bad.json'
    path.write_text('{oops', encoding='utf-8')
    with pytest.raises(StandardError, match='malformed JSON'):
        load_standard(path)


def test_wrong_schema(tmp_path):
    path = tmp_path / 'schema.json'
    path.write_text(json.dumps({'schema': 99, 'layers': {}}), encoding='utf-8')
    with pytest.raises(StandardError, match='schema'):
        load_standard(path)


def test_no_layers_section(tmp_path):
    path = tmp_path / 'nolayers.json'
    path.write_text(json.dumps({'schema': 1}), encoding='utf-8')
    with pytest.raises(StandardError, match='layers'):
        load_standard(path)


def test_bad_unknown_action(tmp_path):
    data = {'schema': 1, 'layers': {'unknown': {'action': 'explode'}}}
    path = tmp_path / 'action.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    with pytest.raises(StandardError, match='unknown.action'):
        load_standard(path)


def test_utf8_bom(standard, tmp_path):
    path = tmp_path / 'bom.json'
    path.write_text(json.dumps(standard, ensure_ascii=False), encoding='utf-8-sig')
    assert load_standard(path)['schema'] == 1
