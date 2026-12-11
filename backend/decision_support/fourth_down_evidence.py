"""Read validated local artifacts; never train, download, or rank actions on request."""
import hashlib
import json
import math
import os
from pathlib import Path

from .fourth_down_model import FEATURES, SCHEMA, estimate


def validate_artifact(artifact, task):
    if artifact['schema'] != SCHEMA or artifact['task'] != task or artifact['features'] != FEATURES[task]:
        raise ValueError('Unsupported artifact schema or features')
    unsigned = {key: value for key, value in artifact.items() if key != 'model_id'}
    digest = hashlib.sha256(json.dumps(unsigned, sort_keys=True, allow_nan=False).encode()).hexdigest()[:12]
    if artifact['model_id'] != f'{task}-{digest}':
        raise ValueError('Artifact integrity check failed')
    if (artifact['training_seasons'] != [2020, 2021, 2022] or artifact['validation_seasons'] != [2023]
            or artifact['test_seasons'] != [2024] or artifact['training_n'] < 1000):
        raise ValueError('Unsupported evaluation splits')
    if len(artifact['coefficients']) != len(FEATURES[task]) or not all(
            type(x) in (int, float) and math.isfinite(x) for x in artifact['coefficients'] + [artifact['intercept']]):
        raise ValueError('Invalid model coefficients')
    for key in FEATURES[task]:
        low, high = artifact['ranges'][key]
        if not all(type(x) in (int, float) and math.isfinite(x) for x in [low, high]) or low > high:
            raise ValueError('Invalid feature ranges')
    for split in ('validation', 'test'):
        row = artifact['evaluation'][split]
        if not (row['n'] >= 200 and 0 < row['successes'] < row['n'] and
                0 <= row['brier'] < row['baseline_brier'] <= 1 and 0 <= row['ece'] <= .08):
            raise ValueError('Validation gates failed')
    if artifact['experimental_display_allowed'] is not True:
        raise ValueError('Experimental display is disabled')
    total = 0
    for row in artifact['support']:
        if (type(row['n']) is not int or type(row['successes']) is not int or
                not 0 <= row['successes'] <= row['n'] or row['n'] <= 0 or set(row['inputs']) != set(FEATURES[task])):
            raise ValueError('Invalid support counts')
        for key, value in row['inputs'].items():
            if type(value) not in (int, float) or not math.isfinite(value) or not artifact['ranges'][key][0] <= value <= artifact['ranges'][key][1]:
                raise ValueError('Invalid support inputs')
        total += row['n']
    if total != artifact['training_n']:
        raise ValueError('Support count does not match training sample')
    return artifact


def read_estimate(root, task, inputs):
    try:
        path = Path(root) / f'{task}_model.json'
        if path.stat().st_size > 4_000_000:
            raise ValueError('Artifact too large')
        artifact = validate_artifact(json.loads(path.read_text()), task)
        return estimate(artifact, inputs)
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return dict(status='unavailable', reason='No usable validated local artifact. Run the offline training command or review its evaluation report.')


def fourth_down_evidence(state, status, data_dir, *, basis='saved', model_dir=None):
    if status != 'active' or state['down'] != 4 or state['quarter_seconds_remaining'] <= 0:
        return None
    root = model_dir or os.environ.get('DIGITALOC_FOURTH_DOWN_MODEL_DIR') or Path(data_dir).parent / 'models' / 'decision_support' / 'fourth_down'
    distance = state['yardline_100'] + 17
    return dict(basis=basis, down=4, ydstogo=state['ydstogo'], yardline_100=state['yardline_100'],
                field_goal=read_estimate(root, 'field_goal', {'kick_distance': distance}),
                conversion=read_estimate(root, 'conversion', {'ydstogo': state['ydstogo'], 'yardline_100': state['yardline_100']}),
                kick_distance_assumption=f'Assumed {distance}-yard kick: field position plus 17 yards. Confirm actual kick distance and conditions.',
                interpretation='Historical attempted-action estimates, not an action ranking. A higher probability does not establish the better choice; punt value and subsequent possessions are not modeled.')
