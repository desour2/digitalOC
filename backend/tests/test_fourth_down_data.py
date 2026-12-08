import unittest
import pandas as pd
from backend.decision_support.fourth_down_data import prepare


def row(**changes):
    base = dict(game_id='2024_01_KC_BUF', play_id=1, season=2024, qtr=2, down=4,
                ydstogo=3, yardline_100=20, play_type='field_goal', penalty=0, qb_kneel=0,
                qb_spike=0, field_goal_attempt=1, field_goal_result='made', kick_distance=37,
                fourth_down_converted=0, fourth_down_failed=0, interception=0, fumble_lost=0)
    return {**base, **changes}


class FourthDownDataTests(unittest.TestCase):
    def test_deduplication_and_labels(self):
        data, report = prepare(pd.DataFrame([row(), row(), row(play_id=2, field_goal_result='blocked'),
            row(play_id=3, play_type='pass', field_goal_attempt=0, fourth_down_converted=1),
            row(play_id=4, play_type='pass', field_goal_attempt=0, fourth_down_failed=1, interception=1)]))
        self.assertEqual(report['duplicate_rows_removed'], 1)
        self.assertEqual(data['field_goal'].success.tolist(), [1, 0])
        self.assertEqual(data['conversion'].success.tolist(), [1, 0])
        self.assertNotIn('fourth_down_converted', data['conversion'].columns)

    def test_conflicts_and_bad_identifiers_fail(self):
        for rows in [[row(), row(field_goal_result='missed')], [row(game_id=None)], [row(season=2023)]]:
            with self.assertRaises(ValueError):
                prepare(pd.DataFrame(rows))

    def test_penalties_unknown_and_contradictory_outcomes_are_excluded(self):
        rows = [row(penalty=1), row(play_id=2, field_goal_result=None), row(play_id=3, kick_distance=float('inf')),
                row(play_id=4, play_type='run', field_goal_attempt=0, fourth_down_converted=1, fourth_down_failed=1),
                row(play_id=5, play_type='pass', field_goal_attempt=0, fourth_down_converted=1, interception=1)]
        data, report = prepare(pd.DataFrame(rows))
        self.assertTrue(all(frame.empty for frame in data.values()))
        self.assertEqual(report['field_goal']['excluded'], 3)
        self.assertEqual(report['conversion']['excluded'], 2)
