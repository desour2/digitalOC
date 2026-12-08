"""Auditable offline preparation of historical kicking/conversion observations."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

COLUMNS = ['game_id', 'play_id', 'season', 'qtr', 'down', 'ydstogo', 'yardline_100',
           'play_type', 'penalty', 'qb_kneel', 'qb_spike', 'field_goal_attempt',
           'field_goal_result', 'kick_distance', 'fourth_down_converted',
           'fourth_down_failed', 'interception', 'fumble_lost']
TEXT = {'game_id', 'play_type', 'field_goal_result'}
SCHEMA = 'fourth-down-observations-1'


def prepare(raw):
    missing = set(COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f'Missing source columns: {sorted(missing)}')
    frame = raw[COLUMNS].copy()
    for col in set(COLUMNS) - TEXT:
        frame[col] = pd.to_numeric(frame[col], errors='coerce')
    for col in TEXT:
        frame[col] = frame[col].astype('string').str.strip()
    valid_id = (frame.game_id.str.match(r'^20\d{2}_\d{2}_[A-Z]+_[A-Z]+$', na=False)
                & frame.play_id.notna() & (frame.play_id >= 0) & (frame.play_id % 1 == 0)
                & frame.season.between(2020, 2024)
                & (frame.game_id.str[:4] == frame.season.astype('Int64').astype('string')))
    if not valid_id.all():
        raise ValueError('Invalid game/play identifiers or season; repair source before training')
    distinct = frame.drop_duplicates()
    if distinct.duplicated(['game_id', 'play_id']).any():
        raise ValueError('Conflicting duplicate game/play records')
    duplicates = len(frame) - len(distinct)
    frame = distinct
    common = (frame.qtr.between(1, 4) & (frame.qtr % 1 == 0) & frame.penalty.eq(0)
              & frame.qb_kneel.eq(0) & frame.qb_spike.eq(0)
              & frame.yardline_100.between(1, 99) & (frame.yardline_100 % 1 == 0))
    fg_candidate = frame.field_goal_attempt.eq(1) & frame.play_type.eq('field_goal')
    fg_valid = (common & fg_candidate & frame.field_goal_result.isin(['made', 'missed', 'blocked'])
                & frame.kick_distance.between(18, 75) & (frame.kick_distance % 1 == 0))
    fourth_candidate = frame.down.eq(4) & frame.play_type.isin(['run', 'pass'])
    fourth_valid = (common & fourth_candidate & frame.ydstogo.between(1, 99)
                    & (frame.ydstogo % 1 == 0) & (frame.ydstogo <= frame.yardline_100)
                    & frame.fourth_down_converted.isin([0, 1]) & frame.fourth_down_failed.isin([0, 1])
                    & ((frame.fourth_down_converted + frame.fourth_down_failed) == 1)
                    & frame.interception.isin([0, 1]) & frame.fumble_lost.isin([0, 1])
                    & ~((frame.interception.eq(1) | frame.fumble_lost.eq(1)) & frame.fourth_down_converted.eq(1)))
    identities = ['game_id', 'play_id', 'season']
    fg = frame.loc[fg_valid, identities + ['kick_distance']].copy()
    fg['success'] = frame.loc[fg_valid, 'field_goal_result'].eq('made').astype(int)
    fourth = frame.loc[fourth_valid, identities + ['ydstogo', 'yardline_100']].copy()
    fourth['success'] = frame.loc[fourth_valid, 'fourth_down_converted'].astype(int)
    report = dict(schema=SCHEMA, input_rows=len(raw), duplicate_rows_removed=duplicates,
                  unique_rows=len(frame),
                  field_goal=dict(candidates=int(fg_candidate.sum()), excluded=int((fg_candidate & ~fg_valid).sum()), retained=len(fg)),
                  conversion=dict(candidates=int(fourth_candidate.sum()), excluded=int((fourth_candidate & ~fourth_valid).sum()), retained=len(fourth)))
    for name, data in [('field_goal', fg), ('conversion', fourth)]:
        report[name]['seasons'] = {str(int(year)): dict(rows=len(group), successes=int(group.success.sum()))
                                   for year, group in data.groupby('season')}
    return {'field_goal': fg, 'conversion': fourth}, report


def load_sources(root):
    paths = sorted(Path(root).glob('pbp_20[0-9][0-9]_[01].csv'))
    paths = [p for p in paths if 2020 <= int(p.name.split('_')[1]) <= 2024]
    if not paths:
        raise ValueError('No raw 2020–2024 play-by-play shards found')
    frames, sources = [], []
    for path in paths:
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        data = pd.read_csv(path, usecols=COLUMNS, low_memory=False)
        frames.append(data)
        sources.append(dict(file=path.name, sha256=digest.hexdigest(), rows=len(data)))
    datasets, report = prepare(pd.concat(frames, ignore_index=True))
    report['sources'] = sources
    report['source_note'] = 'Local nflverse-format files; hashes identify inputs, not independent upstream certification.'
    return datasets, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path('backend/data'))
    parser.add_argument('--output-dir', type=Path, default=Path('backend/models/decision_support/fourth_down'))
    args = parser.parse_args()
    datasets, report = load_sources(args.data_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in datasets.items():
        data.to_csv(args.output_dir / f'{name}.csv', index=False)
    (args.output_dir / 'source_audit.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({name: report[name] for name in datasets}, indent=2))


if __name__ == '__main__':
    main()
