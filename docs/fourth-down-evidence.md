# Fourth-down evidence: baseline contract

These baselines estimate observed outcomes among historical attempted actions. They do not estimate the causal benefit of calling a play, account for selection into attempts, compare expected possession value, or recommend kicking versus going for it.

## Sources and labels

Use local raw `backend/data/pbp_YYYY_[01].csv` shards for 2020–2024, acquired by the project's nflreadpy play-by-play workflow. Record each file's SHA-256 and counts; local files are not independently certified against current upstream downloads. Use the [nflverse play-by-play dictionary](https://raw.githubusercontent.com/nflverse/nflreadr/main/data-raw/dictionary_pbp.csv) to interpret columns. Do not use cleaned files that omit identifiers or outcome labels.

Deduplicate by game and play ID and fail on conflicting retained fields. Reject missing identifiers and malformed input. Restrict to regulation, non-penalty plays with valid decision-time inputs. Exclude kneels, spikes, and non-play rows. Field goals include made, missed, and blocked attempts; success is made. Fourth-down run/pass success is the recorded fourth-down conversion indicator, with the complementary failed indicator checked. Exclude turnovers from successes, but retain them as failures when labels agree. Exclude missing or contradictory labels and report counts.

## Features and evaluation (fixed before fitting)

- Field goal: kick distance only. No kicker, weather, stadium, protection or snap-quality adjustment.
- Fourth down: yards to go and distance to the goal line only. No named play, alignment, team strength or defensive-look adjustment.
- Fit logistic regression on 2020–2022; evaluate separately on 2023 validation and untouched 2024 test. Do not tune against test performance or refit on test records.
- Compare Brier score and log loss with a constant training-set success-rate baseline. Report equal-width reliability bins and expected calibration error (ECE).
- Require at least 1,000 training observations and 200 observations in each evaluation season, both outcome classes in every split, lower Brier score than the constant baseline in both evaluation splits, and ECE at most 0.08 in both splits.
- Report input ranges, split sample sizes, source hashes, target definition and limitations. Passing these gates only permits experimental retrospective display, not a claim of current-season or team-specific validation.
- At inference require inputs inside training ranges and at least 50 nearby training examples (kick distance within 5 yards; conversion distance within 1 yard and field position within 10 yards). Show that count and their observed rate with a Wilson interval; that interval describes the local observed rate, not uncertainty of the fitted prediction.
- Never substitute made-field-goal probability for conversion probability or rank these actions solely by their probabilities. Punt value, ensuing possessions, clock, score and win probability remain unmodeled.

## Availability and reproducibility

Generated datasets and model artifacts belong under ignored `backend/models/decision_support/`. Commit code, tests and aggregate evaluation reports, not large datasets or pickled models. Missing, failed, unsupported, stale-schema or non-finite artifacts must return unavailable. No external download or training should run during an assistant request. Historical seasons and omitted factors must accompany every displayed estimate. No verified concept labels are required for these aggregate baselines; concept-level estimates remain a separate task.
