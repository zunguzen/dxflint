"""Загрузка и валидация файла стандарта (standard.json).

Стандарт обязателен: нет файла / битый JSON / не та схема — громкая
ошибка, никаких молчаливых значений по умолчанию (урок инцидента
«без файла настроек», 2026-12-24)."""
import json
from pathlib import Path

SCHEMA_VERSION = 1

_ACTIONS = ('to0', 'keep', 'drop')


class StandardError(Exception):
    """Файл стандарта отсутствует или некорректен."""


def load_standard(path):
    """Прочитать и проверить стандарт. Возвращает словарь.
    Любая проблема — StandardError с внятным сообщением."""
    path = Path(path)
    if not path.exists():
        raise StandardError(f'файл стандарта не найден: {path}')
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except ValueError as e:
        raise StandardError(f'битый JSON в {path}: {e}') from e
    if not isinstance(data, dict):
        raise StandardError(f'{path}: стандарт должен быть JSON-объектом')
    if data.get('schema') != SCHEMA_VERSION:
        raise StandardError(
            f"{path}: неподдерживаемая схема {data.get('schema')!r} "
            f"(ожидается {SCHEMA_VERSION})")
    layers = data.get('layers')
    if layers is None:
        raise StandardError(f'{path}: нет секции "layers"')
    if not isinstance(layers, dict):
        raise StandardError(f'{path}: секция "layers" должна быть объектом')
    targets = layers.get('targets', {})
    if not isinstance(targets, dict) or not all(isinstance(v, dict) for v in targets.values()):
        raise StandardError(f'{path}: "layers.targets" должен отображать имя -> объект')
    for name, spec in targets.items():
        if not isinstance(spec.get('aliases', []), list):
            raise StandardError(f'{path}: aliases у слоя {name!r} должны быть списком')
    match = layers.get('match', [])
    if not isinstance(match, list):
        raise StandardError(f'{path}: "layers.match" должен быть списком правил')
    for rule in match:
        if 'contains' not in rule or ('keep' not in rule and 'to' not in rule):
            raise StandardError(
                f'{path}: правило match должно быть {{"contains": ..., "keep"/"to": ...}}')
    unknown = layers.get('unknown', {})
    if not isinstance(unknown, dict):
        raise StandardError(f'{path}: "layers.unknown" должен быть объектом')
    if unknown.get('action', 'to0') not in _ACTIONS:
        raise StandardError(
            f"{path}: unknown.action должен быть одним из {', '.join(_ACTIONS)}")
    return data
