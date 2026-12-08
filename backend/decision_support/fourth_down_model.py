"""Offline, time-separated historical baselines; never an action recommendation."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from .fourth_down_data import load_sources

SCHEMA = 'fourth-down-baseline-1'
FEATURES = {'field_goal': ['kick_distance'], 'conversion': ['ydstogo', 'yardline_100']}
SUPPORT_WINDOWS = {'field_goal': {'kick_distance': 5}, 'conversion': {'ydstogo': 1, 'yardline_100': 10}}
LIMITATIONS = ('Historical attempted actions only; selection bias remains. No kicker, weather, team, '
               'play-design, defense, clock, score or win-probability adjustment. Not a recommendation '
               'to kick or go for it. Validated retrospectively through 2024, not for the current season.')


def probabilities(frame, features, coefficients, intercept):
    scores = frame[features].to_numpy(dtype=float) @ np.asarray(coefficients) + intercept
    return 1 / (1 + np.exp(-np.clip(scores, -35, 35)))


def metrics(y, p, baseline):
    y, p = np.asarray(y, dtype=float), np.asarray(p, dtype=float)
    if not len(y) or not np.isfinite(p).all():
        raise ValueError('Cannot evaluate missing or non-finite predictions')
    reliability = []
    indices = np.minimum((p * 10).astype(int), 9)
    for bucket in range(10):
        keep = indices == bucket
        if keep.any():
            reliability.append(dict(lower=bucket / 10, upper=(bucket + 1) / 10,
                                    n=int(keep.sum()), mean_prediction=float(p[keep].mean()), observed=float(y[keep].mean())))
    clipped = np.clip(p, 1e-12, 1-1e-12)
    base = float(np.clip(baseline, 1e-12, 1-1e-12))
    return dict(n=len(y), successes=int(y.sum()), brier=float(np.mean((p-y)**2)),
                baseline_brier=float(np.mean((baseline-y)**2)),
                log_loss=float(-np.mean(y*np.log(clipped)+(1-y)*np.log(1-clipped))),
                baseline_log_loss=float(-np.mean(y*np.log(base)+(1-y)*np.log(1-base))),
                ece=sum(row['n'] * abs(row['mean_prediction']-row['observed']) for row in reliability)/len(y),
                reliability=reliability)


def fit_baseline(frame, task, audit):
    features = FEATURES[task]
    splits = {'train': frame[frame.season.between(2020, 2022)],
              'validation': frame[frame.season == 2023], 'test': frame[frame.season == 2024]}
    for name, subset in splits.items():
        if len(subset) < (1000 if name == 'train' else 200) or subset.success.nunique() != 2:
            raise ValueError(f'Insufficient {name} observations or outcome classes')
    train = splits['train']
    scaler = StandardScaler().fit(train[features])
    model = LogisticRegression(C=1.0, max_iter=1000, random_state=0).fit(scaler.transform(train[features]), train.success)
    coefficients = (model.coef_[0] / scaler.scale_).tolist()
    intercept = float(model.intercept_[0] - np.dot(model.coef_[0], scaler.mean_ / scaler.scale_))
    baseline = float(train.success.mean())
    evaluations = {name: metrics(subset.success, probabilities(subset, features, coefficients, intercept), baseline)
                   for name, subset in splits.items() if name != 'train'}
    passed = all(row['brier'] < row['baseline_brier'] and row['ece'] <= .08 for row in evaluations.values())
    support = []
    for values, group in train.groupby(features):
        if not isinstance(values, tuple):
            values = (values,)
        support.append(dict(inputs=dict(zip(features, map(float, values))), n=len(group), successes=int(group.success.sum())))
    artifact = dict(schema=SCHEMA, task=task, features=features, coefficients=coefficients, intercept=intercept,
                    training_n=len(train), training_success_rate=baseline, training_seasons=[2020, 2021, 2022],
                    validation_seasons=[2023], test_seasons=[2024], evaluation=evaluations,
                    experimental_display_allowed=passed,
                    ranges={key: [float(train[key].min()), float(train[key].max())] for key in features},
                    support=support, source_audit=audit, limitations=LIMITATIONS)
    digest = hashlib.sha256(json.dumps(artifact, sort_keys=True, allow_nan=False).encode()).hexdigest()[:12]
    artifact['model_id'] = f'{task}-{digest}'
    return artifact


def estimate(artifact, inputs):
    if artifact.get('schema') != SCHEMA or not artifact.get('experimental_display_allowed'):
        return dict(status='unavailable', reason='The historical baseline has not passed its validation gates.')
    features = artifact['features']
    if set(inputs) != set(features) or any(type(inputs[key]) not in (float, int) or not math.isfinite(inputs[key]) for key in features):
        return dict(status='unavailable', reason='Provide finite numeric inputs for every model feature.')
    if any(not artifact['ranges'][key][0] <= inputs[key] <= artifact['ranges'][key][1] for key in features):
        return dict(status='unavailable', reason='Inputs are outside historical training ranges.')
    # Local empirical support is not a confidence interval for the fitted model.
    windows = SUPPORT_WINDOWS[artifact['task']]
    neighbors = [row for row in artifact['support'] if all(abs(row['inputs'][key] - inputs[key]) <= windows[key] for key in features)]
    n = sum(row['n'] for row in neighbors)
    if n < 50:
        return dict(status='unavailable', reason='Fewer than 50 nearby historical training attempts.')
    observed = sum(row['successes'] for row in neighbors) / n
    z = 1.96
    center = (observed + z*z/(2*n)) / (1+z*z/n)
    width = z*math.sqrt(observed*(1-observed)/n + z*z/(4*n*n)) / (1+z*z/n)
    score = artifact['intercept'] + sum(coef*inputs[key] for key, coef in zip(features, artifact['coefficients']))
    return dict(status='experimental', probability=1/(1+math.exp(-max(-35, min(35, score)))),
                model_id=artifact['model_id'], task=artifact['task'], inputs=inputs,
                support_n=n, observed_rate=observed, observed_rate_interval=[center-width, center+width],
                support_window=windows,
                training_seasons=artifact['training_seasons'], test_seasons=artifact['test_seasons'],
                limitations=artifact['limitations'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', choices=list(FEATURES), required=True)
    parser.add_argument('--data-dir', type=Path, default=Path('backend/data'))
    parser.add_argument('--output-dir', type=Path, default=Path('backend/models/decision_support/fourth_down'))
    args = parser.parse_args()
    datasets, audit = load_sources(args.data_dir)
    artifact = fit_baseline(datasets[args.task], args.task, audit)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / f'{args.task}_model.json').write_text(json.dumps(artifact, indent=2, allow_nan=False)+'\n')
    report = {key: value for key, value in artifact.items() if key not in ('support', 'coefficients', 'intercept')}
    (args.output_dir / f'{args.task}_evaluation.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    print(json.dumps(dict(model_id=artifact['model_id'], passed=artifact['experimental_display_allowed'],
                          evaluation=artifact['evaluation']), indent=2))


if __name__ == '__main__':
    main()
