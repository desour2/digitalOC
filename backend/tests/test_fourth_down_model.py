import unittest
import pandas as pd
from backend.decision_support.fourth_down_model import estimate, fit_baseline, metrics, SCHEMA


class FourthDownModelTests(unittest.TestCase):
    def artifact(self):
        return dict(schema=SCHEMA, task='field_goal', experimental_display_allowed=True,
                    features=['kick_distance'], coefficients=[-.1], intercept=5,
                    ranges={'kick_distance': [20, 60]}, support=[{'inputs': {'kick_distance': 37}, 'n': 100, 'successes': 80}],
                    model_id='test-only', training_seasons=[2020, 2021, 2022], test_seasons=[2024], limitations='Test fixture')

    def test_probability_support_and_nonfinite_inputs(self):
        result = estimate(self.artifact(), {'kick_distance': 37})
        self.assertEqual(result['status'], 'experimental')
        self.assertGreater(result['probability'], .5)
        self.assertEqual(result['observed_rate'], .8)
        self.assertLess(result['observed_rate_interval'][0], .8)
        for distance in [float('nan'), float('inf'), True, 10, 55]:
            self.assertEqual(estimate(self.artifact(), {'kick_distance': distance})['status'], 'unavailable')
        self.assertEqual(estimate({**self.artifact(), 'experimental_display_allowed': False}, {'kick_distance': 37})['status'], 'unavailable')

    def test_metrics_match_known_forecasts(self):
        result = metrics([0, 1], [.25, .75], .5)
        self.assertEqual(result['brier'], .0625)
        self.assertEqual(result['baseline_brier'], .25)
        self.assertEqual(result['ece'], .25)

    def test_training_refuses_insufficient_time_splits(self):
        frame = pd.DataFrame({'season': [2020, 2024], 'kick_distance': [30, 40], 'success': [0, 1]})
        with self.assertRaisesRegex(ValueError, 'Insufficient'):
            fit_baseline(frame, 'field_goal', {})

    def test_test_labels_cannot_change_fitted_coefficients(self):
        import numpy as np
        rng = np.random.default_rng(5)
        years = np.repeat([2020, 2021, 2022, 2023, 2024], [400, 400, 400, 250, 250])
        distance = rng.integers(20, 61, len(years))
        frame = pd.DataFrame({'season': years, 'kick_distance': distance,
                              'success': (rng.random(len(years)) < 1/(1+np.exp((distance-50)/10))).astype(int)})
        first = fit_baseline(frame, 'field_goal', {})
        frame.loc[frame.season == 2024, 'success'] = 1-frame.loc[frame.season == 2024, 'success']
        second = fit_baseline(frame, 'field_goal', {})
        self.assertEqual(first['coefficients'], second['coefficients'])
        self.assertEqual(first['intercept'], second['intercept'])
        self.assertEqual(first['training_n'], 1200)
        self.assertNotEqual(first['evaluation']['test'], second['evaluation']['test'])

    def test_conversion_requires_distance_and_field_support(self):
        artifact = {**self.artifact(), 'task': 'conversion', 'features': ['ydstogo', 'yardline_100'],
                    'coefficients': [-.2, .001], 'intercept': 1,
                    'ranges': {'ydstogo': [1, 20], 'yardline_100': [1, 99]},
                    'support': [{'inputs': {'ydstogo': 3, 'yardline_100': 20}, 'n': 70, 'successes': 35}]}
        result = estimate(artifact, {'ydstogo': 3, 'yardline_100': 25})
        self.assertEqual(result['status'], 'experimental')
        self.assertEqual(result['support_window'], {'ydstogo': 1, 'yardline_100': 10})
        self.assertEqual(estimate(artifact, {'ydstogo': 10, 'yardline_100': 25})['status'], 'unavailable')
        self.assertEqual(estimate(artifact, {'ydstogo': 3})['status'], 'unavailable')
