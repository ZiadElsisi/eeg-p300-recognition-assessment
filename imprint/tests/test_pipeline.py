import numpy as np

from imprint.config import load_config
from imprint.core import EventLabel, StimulusEvent
from imprint.data.synthetic import (
    P300ResponseProfile,
    SyntheticDataSource,
)
from imprint.analysis.pipeline import ParticipantAnalysisPipeline


def test_pipeline_measures_synthetic_recording():
    config = load_config(
        overrides={
            "filtering": {
                "filter_order": 4,
            },
            "session": {
                "picture_duration_ms": 1500,
            },
        }
    )

    events = (
        StimulusEvent(
            participant_id="P001",
            trial_id="trial-001",
            block_id="block-001",
            label=EventLabel.PROBE,
            onset_time_s=2.0,
            sample_index=500,
        ),
        StimulusEvent(
            participant_id="P001",
            trial_id="trial-002",
            block_id="block-001",
            label=EventLabel.IRRELEVANCE,
            onset_time_s=5.0,
            sample_index=1250,
        ),
        StimulusEvent(
            participant_id="P001",
            trial_id="trial-003",
            block_id="block-001",
            label=EventLabel.TARGET,
            onset_time_s=8.0,
            sample_index=2000,
        ),
    )

    source = SyntheticDataSource(
        config,
        participant_id="P001",
        events=events,
        seed=42,
        p300_profile=P300ResponseProfile(
            10.0,
            2.0,
            12.0,
        ),
    )

    recording = source.load()

    pipeline = ParticipantAnalysisPipeline(config)
    result = pipeline.measure(recording)

    assert len(result.measurements) == 3
    assert len(result.exclusions) == 0

    for measurement in result.measurements:
        assert measurement.participant_id == "P001"
        assert np.isfinite(measurement.p300_amplitude_v)

    assert {
        measurement.event_type
        for measurement in result.measurements
    } == {
        EventLabel.PROBE,
        EventLabel.IRRELEVANCE,
        EventLabel.TARGET,
    }