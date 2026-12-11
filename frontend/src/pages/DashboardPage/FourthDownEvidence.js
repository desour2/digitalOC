import React from 'react';

const percent = value => `${(value * 100).toFixed(1)}%`;

export default function FourthDownEvidence({evidence}) {
    if (!evidence) return null;
    return <section className="oc-fourth-evidence" aria-label="Historical fourth-down estimates">
        <strong>Historical fourth-down estimates · experimental</strong>
        <p>{evidence.basis === 'hypothetical' ? 'Hypothetical' : 'Saved'} fourth-and-{evidence.ydstogo} · {evidence.yardline_100} yards to the goal line</p>
        <p>{evidence.kick_distance_assumption}</p>
        <div className="oc-plan-columns">{[['field_goal', 'Field-goal make estimate'], ['conversion', 'Fourth-down conversion estimate']].map(([key, label]) => {
            const result = evidence[key];
            return <div key={key} className="oc-plan-group"><strong>{label}</strong>
                {result?.status === 'experimental' ? <>
                    <p><strong>{percent(result.probability)}</strong> · historical baseline</p>
                    <p>Nearby training attempts: {result.support_n}. Observed success rate: {percent(result.observed_rate)}.</p>
                    <details><summary>Sample and validation details</summary>
                        <p>Observed-rate 95% Wilson interval: {result.observed_rate_interval.map(percent).join('–')}. This is not a confidence interval for the model prediction.</p>
                        <p>Training: {result.training_seasons.join(', ')}. Held-out test: {result.test_seasons.join(', ')}. Not validated for the current season.</p>
                        <p>Nearby means {Object.entries(result.support_window).map(([name, value]) => `${name === 'kick_distance' ? 'kick distance' : name === 'ydstogo' ? 'yards to go' : 'field position'} within ${value} yards`).join(' and ')}.</p>
                        <p>Model: {result.model_id}</p>
                    </details>
                    <p>{result.limitations}</p>
                </> : <p>Unavailable: {result?.reason || 'No validated estimate for this situation.'}</p>}
            </div>;
        })}</div>
        <p>{evidence.interpretation}</p>
    </section>;
}
