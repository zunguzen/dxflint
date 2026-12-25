"""Pure check/apply engine for the layer standard.

Works on a loaded ezdxf document: no printing, no file I/O. Reports are
lists of dicts (ready for --json, language-neutral).

v1 scope: modelspace and block definitions; Paper_Space layouts and
dimension geometry (*D) are not touched (proven ArchiTask behavior);
dxfdiff's DIFF_* layers are always ignored.
"""
from collections import Counter


def resolve_layer(name, layers_cfg):
    """Target layer for `name` per the "layers" section of a standard.

    Precedence: exact target name -> alias -> match rules in file order ->
    the unknown policy (to0 | keep | drop). Case-insensitive.
    Returns (target, rule) with rule in {'target','alias','match','unknown'};
    target=None for unknown action 'drop' (entities get deleted).
    """
    targets = layers_cfg.get('targets', {})
    upper = name.upper()
    for target_name, spec in targets.items():
        if target_name.upper() == upper:
            return target_name, 'target'
        for alias in spec.get('aliases', []):
            if alias.upper() == upper:
                return target_name, 'alias'
    for rule in layers_cfg.get('match', []):
        if rule['contains'].upper() in upper:
            if rule.get('keep'):
                return name, 'match'
            if 'to' in rule:
                return rule['to'], 'match'
    action = layers_cfg.get('unknown', {}).get('action', 'to0')
    if action == 'keep':
        return name, 'unknown'
    if action == 'drop':
        return None, 'unknown'
    return '0', 'unknown'


def iter_entities(doc):
    """Entities of the modelspace and block definitions (excluding
    Paper_Space and *D), with their current layer; DIFF_* layers skipped."""
    spaces = [doc.modelspace()]
    for block in doc.blocks:
        block_name = block.name
        if (block_name.startswith('*Model_Space')
                or block_name.startswith('*Paper_Space')
                or block_name.startswith('*D')):
            continue
        spaces.append(block)
    for space in spaces:
        for entity in space:
            layer = entity.dxf.layer
            if layer.upper().startswith('DIFF_'):
                continue
            yield entity, layer


def _resolve_all(doc, standard):
    """{(layer, target, rule): entity count}."""
    layers_cfg = standard.get('layers', {})
    counts = Counter()
    for _, layer in iter_entities(doc):
        target, rule = resolve_layer(layer, layers_cfg)
        counts[(layer, target, rule)] += 1
    return counts


def check_document(doc, standard):
    """Check the document: violations (layer != target) and warnings
    (layers that fell to the unknown policy)."""
    violations, warnings = [], []
    threshold = standard.get('layers', {}).get('unknown', {}).get('warn_threshold_pct')
    total = sum(_resolve_all(doc, standard).values()) or 1
    unknown_total = 0
    for (layer, target, rule), n in sorted(_resolve_all(doc, standard).items()):
        if rule == 'unknown':
            unknown_total += n
            action = standard.get('layers', {}).get('unknown', {}).get('action', 'to0')
            warnings.append({'kind': 'unknown_layer', 'layer': layer,
                             'entities': n, 'action': action})
        if target != layer and target is not None:
            violations.append({'kind': 'layer', 'layer': layer, 'target': target,
                               'entities': n, 'rule': rule})
    if threshold is not None and unknown_total * 100 >= threshold * total:
        warnings.append({'kind': 'unknown_summary',
                         'entities': unknown_total, 'pct': round(unknown_total * 100 / total, 1),
                         'threshold_pct': threshold})
    return {'violations': violations, 'warnings': warnings}


def _ensure_layer_def(doc, name, source_layer):
    """Create the layer definition if missing; color and linetype are
    inherited from the source layer so the look does not change."""
    if name == '0' or name in doc.layers:
        return
    try:
        src = doc.layers.get(source_layer)
        doc.layers.add(name, color=src.dxf.color, linetype=src.dxf.linetype)
    except Exception:
        doc.layers.add(name)


def apply_to_document(doc, standard):
    """Apply the standard to the document (in memory): move entities to
    target layers; unknown 'drop' deletes them. Returns the change report.
    Idempotent: a second run on its own output reports zero changes."""
    layers_cfg = standard.get('layers', {})
    changes, warnings = [], []
    by_layer = {}
    for entity, layer in iter_entities(doc):
        by_layer.setdefault(layer, []).append(entity)
    for layer, entities in sorted(by_layer.items()):
        target, rule = resolve_layer(layer, layers_cfg)
        if target is None:                       # unknown: drop
            for entity in entities:
                entity.destroy()
            changes.append({'kind': 'dropped', 'layer': layer,
                            'entities': len(entities), 'rule': rule})
            continue
        if target == layer:
            continue
        _ensure_layer_def(doc, target, layer)
        for entity in entities:
            entity.dxf.layer = target
        changes.append({'kind': 'layer', 'layer': layer, 'target': target,
                        'entities': len(entities), 'rule': rule})
        if rule == 'unknown':
            warnings.append({'kind': 'unknown_layer', 'layer': layer,
                             'entities': len(entities), 'action': 'to0'})
    return {'changes': changes, 'warnings': warnings}
