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


# Entities that carry a text style reference (dxf.style)
STYLED_TYPES = {'TEXT', 'MTEXT', 'ATTRIB', 'ATTDEF'}


def resolve_style(name, styles_cfg):
    """Target style for a style reference: exact target name -> alias ->
    keep as-is (no unknown policy in v1: styles are not force-mapped).
    Returns (target, rule) with rule in {'target','alias','unknown'}."""
    for target, spec in styles_cfg.items():
        if target.upper() == name.upper():
            return target, 'target'
        for alias in spec.get('aliases', []):
            if alias.upper() == name.upper():
                return target, 'alias'
    return name, 'unknown'


def _style_refs(doc):
    """{style name: [entities]} within the iter scope."""
    refs = {}
    for entity, _ in iter_entities(doc):
        if entity.dxftype() in STYLED_TYPES:
            refs.setdefault(entity.dxf.style, []).append(entity)
    return refs


def _style_table_checks(doc, standard, violations):
    """Target styles must exist with the configured font (case-insensitive
    filename comparison)."""
    for target, spec in standard.get('text_styles', {}).items():
        font = spec.get('font')
        if font is None:
            continue
        if target not in doc.styles:
            violations.append({'kind': 'style_table', 'style': target,
                               'expected_font': font, 'actual_font': None})
            continue
        actual = doc.styles.get(target).dxf.font
        if (actual or '').lower() != font.lower():
            violations.append({'kind': 'style_table', 'style': target,
                               'expected_font': font, 'actual_font': actual})


def _drop_types(standard):
    return {t.upper() for t in standard.get('entities', {}).get('drop_types', [])}


def _layer_style_checks(doc, standard, violations):
    """Per-target color/lineweight on the layer table (BYLAYER entities
    render from the layer definition — the contract point)."""
    targets = standard.get('layers', {}).get('targets', {})
    for target_name, spec in targets.items():
        if target_name not in doc.layers:
            continue
        layer = doc.layers.get(target_name)
        if 'color' in spec and layer.dxf.color != spec['color']:
            violations.append({'kind': 'color', 'layer': target_name,
                               'actual': layer.dxf.color, 'expected': spec['color']})
        if 'lineweight' in spec and layer.dxf.lineweight != spec['lineweight']:
            violations.append({'kind': 'lineweight', 'layer': target_name,
                               'actual': layer.dxf.lineweight,
                               'expected': spec['lineweight']})


def _entity_override_warnings(doc, standard, warnings):
    """Entities with an explicit color (not BYLAYER) on a layer whose target
    fixes a color: the override beats the contract visually — reported,
    never silently overwritten by apply (v1 decision)."""
    targets = standard.get('layers', {}).get('targets', {})
    layers_cfg = standard.get('layers', {})
    overrides = Counter()
    for entity, layer in iter_entities(doc):
        if entity.dxf.get('color', 256) == 256:
            continue
        target, _ = resolve_layer(layer, layers_cfg)
        if 'color' in targets.get(target, {}):
            overrides[layer] += 1
    for layer, n in sorted(overrides.items()):
        warnings.append({'kind': 'entity_color_override', 'layer': layer,
                         'entities': n})


def check_document(doc, standard):
    """Check the document: violations (layer != target, wrong layer-table
    style) and warnings (unknown layers, explicit entity color overrides)."""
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
    _layer_style_checks(doc, standard, violations)
    _entity_override_warnings(doc, standard, warnings)
    # text styles: entity refs + the style table
    styles_cfg = standard.get('text_styles', {})
    if styles_cfg:
        for style, entities in sorted(_style_refs(doc).items()):
            target, rule = resolve_style(style, styles_cfg)
            if target != style:
                violations.append({'kind': 'style', 'style': style,
                                   'target': target, 'entities': len(entities),
                                   'rule': rule})
            elif rule == 'unknown':
                warnings.append({'kind': 'unknown_style', 'style': style,
                                 'entities': len(entities)})
        _style_table_checks(doc, standard, violations)
    # dropped entity types
    drop = _drop_types(standard)
    if drop:
        counts = Counter(e.dxftype() for e, _ in iter_entities(doc))
        for t, n in sorted(counts.items()):
            if t in drop:
                violations.append({'kind': 'entity_type', 'type': t, 'entities': n})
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


def _apply_layer_styles(doc, standard, changes):
    """Enforce per-target color/lineweight on layer definitions (v1:
    entities keep BYLAYER; explicit entity overrides are reported only)."""
    targets = standard.get('layers', {}).get('targets', {})
    for target_name, spec in targets.items():
        if target_name not in doc.layers:
            continue
        layer = doc.layers.get(target_name)
        if 'color' in spec and layer.dxf.color != spec['color']:
            layer.dxf.color = spec['color']
            changes.append({'kind': 'color', 'layer': target_name,
                            'set': spec['color']})
        if 'lineweight' in spec and layer.dxf.lineweight != spec['lineweight']:
            layer.dxf.lineweight = spec['lineweight']
            changes.append({'kind': 'lineweight', 'layer': target_name,
                            'set': spec['lineweight']})


def _purge_unused_layer_defs(doc, standard, changes):
    """Remove layer definitions left without entities after the mapping.
    Kept: 0, DEFPOINTS, DIFF_*, targets, kept layers, and anything still
    referenced anywhere (incl. Paper_Space/*D blocks, which apply skips)."""
    layers_cfg = standard.get('layers', {})
    used = set()
    for block in doc.blocks:            # all blocks, incl. model and anonymous
        for entity in block:
            if entity.dxf.hasattr('layer'):
                used.add(entity.dxf.layer.upper())
    for layer in list(doc.layers):
        name = layer.dxf.name
        target, _ = resolve_layer(name, layers_cfg)
        if target == name:
            continue                  # targets, match-kept and unknown-keep stay
        upper = name.upper()
        if upper in ('0', 'DEFPOINTS') or upper.startswith('DIFF_'):
            continue
        if upper in used:
            continue
        try:
            doc.layers.remove(name)
            changes.append({'kind': 'purge_layer', 'layer': name})
        except Exception:
            pass


def _apply_text_styles(doc, standard, changes):
    """Rename entity style refs to targets and enforce the style table
    (create missing targets with the configured font; fix wrong fonts)."""
    styles_cfg = standard.get('text_styles', {})
    for style, entities in sorted(_style_refs(doc).items()):
        target, rule = resolve_style(style, styles_cfg)
        if target != style:
            for entity in entities:
                entity.dxf.style = target
            changes.append({'kind': 'style', 'style': style, 'target': target,
                            'entities': len(entities), 'rule': rule})
    for target, spec in styles_cfg.items():
        font = spec.get('font')
        if font is None:
            continue
        if target not in doc.styles:
            doc.styles.add(target, font=font)
            changes.append({'kind': 'style_table', 'style': target, 'set_font': font})
        else:
            entry = doc.styles.get(target)
            if (entry.dxf.font or '').lower() != font.lower():
                entry.dxf.font = font
                changes.append({'kind': 'style_table', 'style': target,
                                'set_font': font})


def _apply_drop_types(doc, standard, changes):
    drop = _drop_types(standard)
    if not drop:
        return
    doomed = [e for e, _ in iter_entities(doc) if e.dxftype() in drop]
    counts = Counter(e.dxftype() for e in doomed)
    for entity in doomed:
        entity.destroy()
    for t, n in sorted(counts.items()):
        changes.append({'kind': 'dropped_type', 'type': t, 'entities': n})


def _purge_unused_style_defs(doc, standard, changes):
    """Remove style definitions left unreferenced after the rename.
    Kept: targets and unknown styles (v1 keeps unmapped styles by design);
    references are counted everywhere, incl. Paper_Space blocks."""
    used = set()
    for block in doc.blocks:
        for entity in block:
            if entity.dxftype() in STYLED_TYPES:
                used.add(entity.dxf.style.upper())
    for entry in list(doc.styles):
        name = entry.dxf.name
        target, _ = resolve_style(name, standard.get('text_styles', {}))
        if target == name:
            continue
        if name.upper() in used:
            continue
        try:
            doc.styles.remove(name)
            changes.append({'kind': 'purge_style', 'style': name})
        except Exception:
            pass


def apply_to_document(doc, standard):
    """Apply the standard to the document (in memory): move entities to
    target layers, enforce target color/lineweight on layer definitions,
    optionally purge unused layer definitions; unknown 'drop' deletes
    entities. Returns the change report. Idempotent: a second run on its
    own output reports zero changes."""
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
    _apply_drop_types(doc, standard, changes)
    _apply_layer_styles(doc, standard, changes)
    _apply_text_styles(doc, standard, changes)
    _entity_override_warnings(doc, standard, warnings)
    if standard.get('purge_unused'):
        _purge_unused_layer_defs(doc, standard, changes)
        _purge_unused_style_defs(doc, standard, changes)
    return {'changes': changes, 'warnings': warnings}
