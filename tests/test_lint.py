"""Layer resolution and the check/apply engine (pure functions)."""
from conftest import make_doc

from dxflint import lint


L = {'targets': {'сантех_оборудование': {'aliases': ['ВК', 'НВК']},
                 '0': {'aliases': ['КР']}},
     'match': [{'contains': '_ОСИ', 'keep': True}],
     'unknown': {'action': 'to0'}}


def test_exact_target_wins():
    assert lint.resolve_layer('сантех_оборудование', L) == ('сантех_оборудование', 'target')


def test_alias():
    assert lint.resolve_layer('ВК', L) == ('сантех_оборудование', 'alias')
    assert lint.resolve_layer('НВК', L) == ('сантех_оборудование', 'alias')


def test_case_insensitive():
    assert lint.resolve_layer('вк', L) == ('сантех_оборудование', 'alias')
    assert lint.resolve_layer('кр', L) == ('0', 'alias')


def test_match_rule():
    assert lint.resolve_layer('1_ОСИ', L) == ('1_ОСИ', 'match')


def test_unknown_to0():
    assert lint.resolve_layer('АР_ВИД', L) == ('0', 'unknown')


def test_unknown_keep():
    cfg = {'unknown': {'action': 'keep'}}
    assert lint.resolve_layer('АР_ВИД', cfg) == ('АР_ВИД', 'unknown')


def test_unknown_drop():
    cfg = {'unknown': {'action': 'drop'}}
    assert lint.resolve_layer('АР_ВИД', cfg) == (None, 'unknown')


def test_match_to():
    cfg = {'match': [{'contains': 'АР_', 'to': '0'}]}
    assert lint.resolve_layer('АР_Окна', cfg) == ('0', 'match')


def test_check_reports_by_layer(standard):
    doc = make_doc({'КР': 5, 'ВК': 3, '1_ОСИ': 2})
    report = lint.check_document(doc, standard)
    layers = {v['layer']: v for v in report['violations']}
    assert layers['КР'] == {'kind': 'layer', 'layer': 'КР', 'target': '0',
                            'entities': 5, 'rule': 'alias'}
    assert layers['ВК']['target'] == 'сантех_оборудование'
    assert '1_ОСИ' not in layers
    # КР and ВК arrived via explicit aliases — they are NOT unknown layers
    assert report['warnings'] == []


def test_check_unknown_warning(standard):
    doc = make_doc({'КР': 5, 'АР_ВИД': 1})
    report = lint.check_document(doc, standard)
    unknown = [w for w in report['warnings'] if w['kind'] == 'unknown_layer']
    assert {w['layer'] for w in unknown} == {'АР_ВИД'}
    layers = {v['layer']: v for v in report['violations']}
    assert layers['АР_ВИД']['target'] == '0'


def test_check_compliant(standard):
    doc = make_doc({'сантех_оборудование': 3, '0': 4, '1_ОСИ': 1})
    report = lint.check_document(doc, standard)
    assert report['violations'] == []


def test_apply_moves_layers(standard):
    doc = make_doc({'КР': 5, 'ВК': 3})
    report = lint.apply_to_document(doc, standard)
    layers = {c['layer']: c for c in report['changes']}
    assert layers['КР']['target'] == '0'
    assert layers['ВК']['target'] == 'сантех_оборудование'
    counts = {}
    for entity in doc.modelspace():
        counts.setdefault(entity.dxf.layer, 0)
        counts[entity.dxf.layer] += 1
    assert counts == {'0': 5, 'сантех_оборудование': 3}
    assert 'сантех_оборудование' in doc.layers     # definition created


def test_apply_is_idempotent(standard):
    doc = make_doc({'КР': 5, 'ВК': 3, 'АР_ВИД': 1})
    lint.apply_to_document(doc, standard)
    second = lint.apply_to_document(doc, standard)
    assert second['changes'] == []


def test_apply_unknown_drop():
    standard = {'layers': {'unknown': {'action': 'drop'},
                            'targets': {'0': {}}, 'match': []}}
    doc = make_doc({'АР_ВИД': 4, '0': 2})
    report = lint.apply_to_document(doc, standard)
    assert report['changes'] == [{'kind': 'dropped', 'layer': 'АР_ВИД',
                                  'entities': 4, 'rule': 'unknown'}]
    assert len(list(doc.modelspace())) == 2


def test_diff_layers_ignored():
    doc = make_doc({'0': 2})
    doc.modelspace().add_line((0, 0), (1, 1), dxfattribs={'layer': 'DIFF_ADDED'})
    report = lint.check_document(doc, {'targets': {}})
    assert report['violations'] == []
