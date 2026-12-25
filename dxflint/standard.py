"""Loading and validation of the standard file (standard.json).

The standard is REQUIRED: missing file / malformed JSON / wrong schema —
a loud error, never silent defaults (the «config file missing» incident
lesson, 2026-12-24).
"""
import json
from pathlib import Path

SCHEMA_VERSION = 1

_ACTIONS = ('to0', 'keep', 'drop')


class StandardError(Exception):
    """The standard file is missing or invalid."""


def load_standard(path):
    """Read and validate the standard. Returns a dict.
    Any problem raises StandardError with a clear message."""
    path = Path(path)
    if not path.exists():
        raise StandardError(f'standard file not found: {path}')
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except ValueError as e:
        raise StandardError(f'malformed JSON in {path}: {e}') from e
    if not isinstance(data, dict):
        raise StandardError(f'{path}: the standard must be a JSON object')
    if data.get('schema') != SCHEMA_VERSION:
        raise StandardError(
            f'{path}: unsupported schema {data.get("schema")!r} '
            f'(expected {SCHEMA_VERSION})')
    layers = data.get('layers')
    if layers is None:
        raise StandardError(f'{path}: missing "layers" section')
    if not isinstance(layers, dict):
        raise StandardError(f'{path}: "layers" must be an object')
    targets = layers.get('targets', {})
    if not isinstance(targets, dict) or not all(isinstance(v, dict) for v in targets.values()):
        raise StandardError(f'{path}: "layers.targets" must map name -> object')
    for name, spec in targets.items():
        if not isinstance(spec.get('aliases', []), list):
            raise StandardError(f'{path}: aliases of layer {name!r} must be a list')
    match = layers.get('match', [])
    if not isinstance(match, list):
        raise StandardError(f'{path}: "layers.match" must be a list of rules')
    for rule in match:
        if 'contains' not in rule or ('keep' not in rule and 'to' not in rule):
            raise StandardError(
                f'{path}: a match rule must be {{"contains": ..., "keep"/"to": ...}}')
    unknown = layers.get('unknown', {})
    if not isinstance(unknown, dict):
        raise StandardError(f'{path}: "layers.unknown" must be an object')
    if unknown.get('action', 'to0') not in _ACTIONS:
        raise StandardError(
            f"{path}: unknown.action must be one of {', '.join(_ACTIONS)}")
    return data
