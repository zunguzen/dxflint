"""Slice 2: colors, lineweights, purge, entity overrides."""
import json

import ezdxf
import pytest

from conftest import make_doc

from dxflint import lint
from dxflint.standard import StandardError, load_standard


def write_standard(tmp_path, data):
    path = tmp_path / 'standard.json'
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    return path


STYLED = {'schema': 1, 'layers': {
    'targets': {'0': {'color': 3, 'lineweight': 25}},
    'match': [], 'unknown': {'action': 'to0'}}}


# --- validation ---

def test_bad_color(tmp_path):
    path = write_standard(tmp_path, {'schema': 1, 'layers': {
        'targets': {'0': {'color': 999}}}})
    with pytest.raises(StandardError, match='color'):
        load_standard(path)


def test_bad_lineweight(tmp_path):
    path = write_standard(tmp_path, {'schema': 1, 'layers': {
        'targets': {'0': {'lineweight': 26}}}})
    with pytest.raises(StandardError, match='lineweight'):
        load_standard(path)


def test_bad_purge_flag(tmp_path):
    path = write_standard(tmp_path, {'schema': 1, 'purge_unused': 'yes',
                                     'layers': {}})
    with pytest.raises(StandardError, match='purge_unused'):
        load_standard(path)


# --- check ---

def test_check_layer_style_violations():
    doc = make_doc({'0': 2})
    doc.layers.get('0').dxf.color = 7            # expected 3
    report = lint.check_document(doc, STYLED)
    kinds = {(v['kind'], v['layer']) for v in report['violations']}
    assert ('color', '0') in kinds
    assert ('lineweight', '0') in kinds           # default != 25


def test_check_entity_color_override_warning():
    doc = make_doc({'0': 3})
    msp = doc.modelspace()
    msp[0].dxf.color = 3                          # explicit override
    report = lint.check_document(doc, STYLED)
    assert report['warnings'] == [{'kind': 'entity_color_override',
                                   'layer': '0', 'entities': 1}]


def test_check_entity_override_ignored_without_target_color():
    doc = make_doc({'0': 3})
    doc.modelspace()[0].dxf.color = 3
    plain = {'layers': {'targets': {'0': {}}, 'unknown': {'action': 'to0'}}}
    assert lint.check_document(doc, plain)['warnings'] == []


# --- apply ---

def test_apply_sets_layer_styles():
    doc = make_doc({'КР': 2})
    report = lint.apply_to_document(doc, STYLED)
    kinds = {c['kind'] for c in report['changes']}
    assert {'layer', 'color', 'lineweight'} <= kinds
    assert doc.layers.get('0').dxf.color == 3
    assert doc.layers.get('0').dxf.lineweight == 25


def test_apply_styles_idempotent():
    doc = make_doc({'КР': 2})
    lint.apply_to_document(doc, STYLED)
    second = lint.apply_to_document(doc, STYLED)
    assert second['changes'] == []


def test_apply_does_not_overwrite_entity_color():
    doc = make_doc({'КР': 2})
    msp = doc.modelspace()
    msp[0].dxf.color = 3                          # explicit override stays
    report = lint.apply_to_document(doc, STYLED)
    assert msp[0].dxf.color == 3
    assert {'kind': 'entity_color_override', 'entities': 1} in [
        {k: v for k, v in w.items() if k in ('kind', 'entities')}
        for w in report['warnings']]


def test_purge_unused_layer_defs():
    standard = dict(STYLED)
    standard['purge_unused'] = True
    doc = make_doc({'КР': 2})                     # КР maps to 0
    report = lint.apply_to_document(doc, standard)
    purged = [c['layer'] for c in report['changes'] if c['kind'] == 'purge_layer']
    assert purged == ['КР']
    assert 'КР' not in doc.layers


def test_purge_keeps_used_and_kept_layers():
    standard = {'schema': 1, 'purge_unused': True, 'layers': {
        'targets': {'0': {}},
        'match': [{'contains': '_ОСИ', 'keep': True}],
        'unknown': {'action': 'to0'}}}
    doc = make_doc({'1_ОСИ': 2, 'АР_ВИД': 1})     # axes kept, АР_ВИД -> 0
    lint.apply_to_document(doc, standard)
    assert '1_ОСИ' in doc.layers                  # kept by match
    assert 'АР_ВИД' not in doc.layers             # moved and purged
    assert '0' in doc.layers
