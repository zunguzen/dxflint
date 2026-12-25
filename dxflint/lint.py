"""Чистый движок проверки/применения стандарта по слоям.

Работает с загруженным документом ezdxf: без печати, без файлового
ввода-вывода. Отчёты — списки словарей (готовы к --json).

Область v1: модели и определения блоков; листы (Paper_Space) и
геометрия размеров (*D) не затрагиваются (наследие proven-кода
ArchiTask); DIFF-слои dxfdiff игнорируются всегда."""
from collections import Counter


def resolve_layer(name, layers_cfg):
    """Целевой слой для имени `name` по секции "layers" стандарта.

    Приоритет: точное имя цели -> псевдоним -> правила match по порядку ->
    политика unknown (to0 | keep | drop). Регистр не важен.
    Возвращает (target, rule): rule in {'target','alias','match','unknown'};
    target=None при unknown action 'drop' (объекты удаляются).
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
    """Объекты модели и определений блоков (кроме листов и *D),
    с их текущим слоем; DIFF-слои пропускаются."""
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
    """{(слой, цель, правило): количество объектов}."""
    layers_cfg = standard.get('layers', {})
    counts = Counter()
    for _, layer in iter_entities(doc):
        target, rule = resolve_layer(layer, layers_cfg)
        counts[(layer, target, rule)] += 1
    return counts


def check_document(doc, standard):
    """Проверить документ: нарушения (слой != цель) и предупреждения
    (слои, попавшие под политику unknown)."""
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
    """Создать определение слоя, если его нет; цвет и тип линии
    наследуются у исходного слоя, чтобы вид объектов не поменялся."""
    if name == '0' or name in doc.layers:
        return
    try:
        src = doc.layers.get(source_layer)
        doc.layers.add(name, color=src.dxf.color, linetype=src.dxf.linetype)
    except Exception:
        doc.layers.add(name)


def apply_to_document(doc, standard):
    """Применить стандарт к документу (в памяти): перенести объекты на
    целевые слои, unknown 'drop' — удалить объекты. Возвращает отчёт об
    изменениях. Идемпотентно: повтор на своём результате — ноль изменений."""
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
                # блоки могли ссылаться на объект — это нормально для v1:
                # удаляются только объекты, определения блоков остаются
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
