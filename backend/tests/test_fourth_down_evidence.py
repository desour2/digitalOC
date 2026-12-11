import hashlib
import json
import tempfile
from pathlib import Path
import unittest

from backend.decision_support.fourth_down_evidence import fourth_down_evidence, read_estimate
from backend.decision_support.fourth_down_model import SCHEMA
from backend.decision_support.game import DEFAULT_STATE


def fixture():
    artifact = dict(schema=SCHEMA, task='field_goal', features=['kick_distance'], coefficients=[-.1], intercept=5,
                    experimental_display_allowed=True, training_n=1000, training_seasons=[2020, 2021, 2022],
                    validation_seasons=[2023], test_seasons=[2024], ranges={'kick_distance': [30, 45]},
                    support=[{'inputs': {'kick_distance': 37}, 'n': 1000, 'successes': 800}], limitations='Fixture only',
                    evaluation={split: dict(n=250, successes=150, brier=.2, baseline_brier=.25, ece=.03) for split in ['validation', 'test']})
    return sign(artifact)


def sign(artifact):
    unsigned = {key: value for key, value in artifact.items() if key != 'model_id'}
    artifact['model_id'] = 'field_goal-' + hashlib.sha256(json.dumps(unsigned, sort_keys=True, allow_nan=False).encode()).hexdigest()[:12]
    return artifact


class FourthDownEvidenceTests(unittest.TestCase):
    def test_missing_corrupt_and_failed_models_do_not_expose_estimates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'field_goal_model.json'
            self.assertEqual(read_estimate(root, 'field_goal', {'kick_distance': 37})['status'], 'unavailable')
            for content in ['{', json.dumps({**fixture(), 'intercept': 999}),
                            json.dumps(sign({**fixture(), 'experimental_display_allowed': False})),
                            json.dumps(sign({**fixture(), 'training_n': 9999}))]:
                path.write_text(content)
                self.assertEqual(read_estimate(root, 'field_goal', {'kick_distance': 37})['status'], 'unavailable')
            path.write_text(json.dumps(fixture()))
            self.assertEqual(read_estimate(root, 'field_goal', {'kick_distance': 37})['status'], 'experimental')

    def test_only_active_fourth_down_and_explicit_kick_assumption(self):
        with tempfile.TemporaryDirectory() as folder:
            state = {**DEFAULT_STATE, 'down': 4, 'ydstogo': 3, 'yardline_100': 20}
            value = fourth_down_evidence(state, 'active', folder, model_dir=folder, basis='hypothetical')
            self.assertEqual(value['basis'], 'hypothetical')
            self.assertIn('37-yard', value['kick_distance_assumption'])
            self.assertEqual(value['conversion']['status'], 'unavailable')
            self.assertIsNone(fourth_down_evidence({**state, 'down': 3}, 'active', folder))
            self.assertIsNone(fourth_down_evidence(state, 'awaiting_drive', folder))
