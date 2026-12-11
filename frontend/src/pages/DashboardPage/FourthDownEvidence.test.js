import React from 'react';
import {render, screen} from '@testing-library/react';
import FourthDownEvidence from './FourthDownEvidence';

const result = {status: 'experimental', probability: .7, support_n: 100, observed_rate: .68,
    observed_rate_interval: [.58, .77], training_seasons: [2020, 2021, 2022], test_seasons: [2024],
    support_window: {ydstogo: 1, yardline_100: 10}, model_id: 'test-model', limitations: 'No team adjustment.'};

test('historical estimates expose scope and distinguish observed uncertainty', () => {
    render(<FourthDownEvidence evidence={{basis: 'hypothetical', ydstogo: 3, yardline_100: 8,
        kick_distance_assumption: 'Assumed 25-yard kick.', conversion: result,
        field_goal: {status: 'unavailable', reason: 'Insufficient support.'}, interpretation: 'Not an action ranking.'}}/>);
    expect(screen.getByText(/Hypothetical fourth-and-3/)).toBeVisible();
    expect(screen.getByText('70.0%')).toBeVisible();
    expect(screen.getByText(/Insufficient support/)).toBeVisible();
    expect(screen.getByText(/not a confidence interval for the model prediction/)).toBeInTheDocument();
    expect(screen.getByText('Not an action ranking.')).toBeVisible();
    expect(screen.getByText(/Not validated for the current season/)).toBeInTheDocument();
});

test('no evidence creates no probability panel', () => {
    render(<FourthDownEvidence evidence={null}/>);
    expect(screen.queryByRole('region')).not.toBeInTheDocument();
});
