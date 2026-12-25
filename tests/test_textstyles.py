"""Slice 3: text styles (aliases + style table) and entities.drop_types."""
import json

import pytest

from conftest import make_doc

from dxflint import lint
from dxflint.standard import StandardError, load_standard


def write_standard(tmp_path, data):
    path = tmp_path / 'standard.json'
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    return path


STYLED = {'schema': 1, 'text_styles': {
    'STANDARD': {'font': 'isocp.shx', 'aliases': ['样式1']}}}


def make_text_doc(styles_entities):
    """{style name: number of TEXT entities}; creates style defs as needed."""
    doc = make_doc({'0': 1})
    msp = doc.modelspace()
    for style, n in styles_entities.items():
        if style not in doc.styles:
            doc.styles.add(style, font='whatever.shx')
        for i in range(n):
            msp.add_text(f'text {i}', dxfattribs={'style': style})
    return doc


# --- validation ---

def test_bad_style_aliases(tmp_path):
    path = write_standard(tmp_path, {'schema': 1,
                                     'text_styles': {'X': {'aliases': 'nope'}}})
    with pytest.raises(StandardError, match='aliases'):
        load_standard(path)


def test_bad_style_font(tmp_path):
    path = write_standard(tmp_path, {'schema': 1,
                                     'text_styles': {'X': {'font': 42}}})
    with pytest.raises(StandardError, match='font'):
        load_standard(path)


def test_bad_drop_types(tmp_path):
    path = write_standard(tmp_path, {'schema': 1,
                                     'entities': {'drop_types': 'MTEXT'}})
    with pytest.raises(StandardError, match='drop_types'):
        load_standard(path)


# --- resolution ---

def test_resolve_style():
    cfg = STYLED['text_styles']
    assert lint.resolve_style('STANDARD', cfg) == ('STANDARD', 'target')
    assert lint.resolve_style('样式1', cfg) == ('STANDARD', 'alias')
    assert lint.resolve_style('standard', cfg) == ('STANDARD', 'target')  # case
    assert lint.resolve_style('Other', cfg) == ('Other', 'unknown')       # kept


# --- check ---

def test_check_style_rename_violation():
    doc = make_text_doc({'样式1': 3})
    report = lint.check_document(doc, STYLED)
    style_v = [v for v in report['violations'] if v['kind'] == 'style']
    assert style_v == [{'kind': 'style', 'style': '样式1', 'target': 'STANDARD',
                        'entities': 3, 'rule': 'alias'}]


def test_check_unknown_style_warning():
    doc = make_text_doc({'样式1': 1, 'Other': 2})
    report = lint.check_document(doc, STYLED)
    unknown = [w for w in report['warnings'] if w['kind'] == 'unknown_style']
    assert unknown == [{'kind': 'unknown_style', 'style': 'Other', 'entities': 2}]


def test_check_style_table_font():
    doc = make_text_doc({'样式1': 1})            # STANDARD exists, default font
    report = lint.check_document(doc, STYLED)
    table = [v for v in report['violations'] if v['kind'] == 'style_table']
    assert len(table) == 1
    assert table[0]['style'] == 'STANDARD'
    assert table[0]['expected_font'] == 'isocp.shx'


def test_check_style_table_missing():
    doc = make_text_doc({})                       # remove STANDARD? it exists by default
    doc.styles.remove('Standard') if 'Standard' in doc.styles else None
    report = lint.check_document(doc, STYLED)
    table = [v for v in report['violations'] if v['kind'] == 'style_table']
    assert table and table[0]['actual_font'] is None


def test_check_drop_types():
    doc = make_doc({'0': 2})
    doc.modelspace().add_mtext('note', dxfattribs={'layer': '0'})
    standard = {'schema': 1, 'entities': {'drop_types': ['MTEXT']}}
    report = lint.check_document(doc, standard)
    assert ({'kind': 'entity_type', 'type': 'MTEXT', 'entities': 1}
            in report['violations'])


# --- apply ---

def test_apply_renames_style_refs():
    doc = make_text_doc({'样式1': 3})
    report = lint.apply_to_document(doc, STYLED)
    assert {'kind': 'style', 'style': '样式1', 'target': 'STANDARD',
            'entities': 3, 'rule': 'alias'} in report['changes']
    assert all(e.dxf.style == 'STANDARD' for e in doc.modelspace()
               if e.dxftype() == 'TEXT')


def test_apply_creates_and_fixes_style_defs():
    doc = make_text_doc({})                       # STANDARD exists with default font
    report = lint.apply_to_document(doc, STYLED)
    fonts = [c for c in report['changes'] if c['kind'] == 'style_table']
    assert fonts == [{'kind': 'style_table', 'style': 'STANDARD',
                      'set_font': 'isocp.shx'}]
    assert doc.styles.get('STANDARD').dxf.font == 'isocp.shx'


def test_apply_styles_idempotent():
    doc = make_text_doc({'样式1': 2})
    lint.apply_to_document(doc, STYLED)
    second = lint.apply_to_document(doc, STYLED)
    assert second['changes'] == []


def test_apply_purges_unused_style_defs():
    standard = {'schema': 1, 'purge_unused': True, 'text_styles': STYLED['text_styles']}
    doc = make_text_doc({'样式1': 2})
    report = lint.apply_to_document(doc, standard)
    purged = [c for c in report['changes'] if c['kind'] == 'purge_style']
    assert [c['style'] for c in purged] == ['样式1']
    assert '样式1' not in [s.dxf.name for s in doc.styles]


def test_apply_drop_types_removes_entities():
    doc = make_doc({'0': 2})
    doc.modelspace().add_mtext('note', dxfattribs={'layer': '0'})
    standard = {'schema': 1, 'entities': {'drop_types': ['MTEXT']}}
    report = lint.apply_to_document(doc, standard)
    assert report['changes'] == [{'kind': 'dropped_type', 'type': 'MTEXT',
                                  'entities': 1}]
    assert all(e.dxftype() != 'MTEXT' for e in doc.modelspace())
    second = lint.apply_to_document(doc, standard)
    assert second['changes'] == []                 # idempotent
