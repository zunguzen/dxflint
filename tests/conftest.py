"""Shared fixtures: synthetic drawings and standard files.

Cyrillic layer names here are DATA on purpose: the real-world case from
ArchiTask (the 2026-12-24 layer-drift test) and unicode coverage for a
universal library.
"""
import json

import ezdxf
import pytest


STANDARD = {
    'schema': 1,
    'layers': {
        'targets': {
            'сантех_оборудование': {'aliases': ['ВК', 'НВК']},
            '0': {'aliases': ['КР']},
        },
        'match': [{'contains': '_ОСИ', 'keep': True}],
        'unknown': {'action': 'to0', 'warn_threshold_pct': 5},
    },
}


@pytest.fixture
def standard_file(tmp_path):
    path = tmp_path / 'standard.json'
    path.write_text(json.dumps(STANDARD, ensure_ascii=False), encoding='utf-8')
    return path


@pytest.fixture
def standard():
    return json.loads(json.dumps(STANDARD, ensure_ascii=False))


def make_doc(layer_counts):
    """Synthetic drawing: {layer: number of LINE entities}."""
    doc = ezdxf.new('R2010')
    msp = doc.modelspace()
    for layer, n in layer_counts.items():
        if layer != '0' and layer not in doc.layers:
            doc.layers.add(layer)
        for i in range(n):
            msp.add_line((i, 0), (i, 10), dxfattribs={'layer': layer})
    return doc


@pytest.fixture
def doc():
    """A raw architect export: the live 2026-12-24 case vocabulary."""
    return make_doc({'КР': 5, 'ВК': 3, 'АР_Окна': 2, '1_ОСИ': 2, 'АР_ВИД': 1})
