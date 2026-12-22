"""Tests for the provisional event-locked synthetic P300 component."""

from collections import Counter
import ast
import inspect

import numpy as np
import pytest

from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, StimulusEvent
from imprint.data.synthetic import P300ResponseProfile, SyntheticDataSource, generate_p300_component
from imprint.data.synthetic.p300_generation import response_support_duration_s
from imprint.data.synthetic.randomness import RNGPlan
from imprint.data.synthetic.schedule import generate_event_schedule
from imprint.evaluation import (
    Participant,
    ParticipantCohort,
    ParticipantCondition,
    generate_recordings_for_cohort,
    response_profile_for_condition,
)


def make_channels(config):
    return tuple(
        [ChannelInfo(name, ChannelRole.BRAIN, "V") for name in config.signal.brain_channels]
        + [ChannelInfo(name, ChannelRole.EYE, "V") for name in (config.signal.eye_channels or ("EYE_HORIZONTAL", "EYE_VERTICAL"))]
    )


def make_event(participant_id="P001", *, label=EventLabel.PROBE, sample_index=100, trial=1):
    return StimulusEvent(
        participant_id,
        f"{participant_id}-trial-{trial:04d}",
        f"{participant_id}-block-0001",
        label,
        sample_index / 250.0,
        sample_index,
    )


def generate_component(config, events, profile, *, seed=1, participant_id="P001", n_samples=None, channels=None):
    if n_samples is None:
        n_samples = config.synthetic.n_samples
    return generate_p300_component(
        n_samples=n_samples,
        sampling_rate_hz=config.signal.sampling_rate,
        channels=channels or make_channels(config),
        events=tuple(events),
        primary_channel=config.signal.primary_p300_channel,
        settings=config.synthetic_p300,
        profile=profile,
        rng=RNGPlan(seed, participant_id).generator("p300"),
    )


@pytest.fixture
def config():
    # Keep shape/alignment assertions exact; a separate test covers trial jitter.
    return load_config(overrides={"synthetic_p300": {"trial_amplitude_sd_uv": 0.0}})


def test_gaussian_waveform_shape_peak_amplitude_and_units_volts(config):
    event = make_event(sample_index=100)
    profile = P300ResponseProfile(10.0, 0.0, 0.0)
    component = generate_component(config, [event], profile)
    pz = make_channels(config).index(ChannelInfo("Pz", ChannelRole.BRAIN, "V"))
    peak_index = event.sample_index + round(config.synthetic_p300.peak_latency_ms * config.signal.sampling_rate / 1000)

    assert component.shape == (config.signal.brain_channel_count + config.signal.eye_channel_count, config.synthetic.n_samples)
    assert component.dtype == np.float64
    assert np.isfinite(component).all()
    assert component[pz, peak_index] == pytest.approx(10e-6)
    assert np.argmax(component[pz]) == peak_index
    assert component[pz].max() < 1e-3  # Canonical volts, not microvolts.
    assert np.count_nonzero(component[:, :event.sample_index]) == 0


def test_waveform_amplitude_latency_and_width_settings_change_observable_output(config):
    from dataclasses import replace

    event = make_event(sample_index=100)
    base_profile = P300ResponseProfile(10.0, 0.0, 0.0)
    base = generate_component(config, [event], base_profile)
    pz = make_channels(config).index(ChannelInfo("Pz", ChannelRole.BRAIN, "V"))

    doubled = generate_component(config, [event], P300ResponseProfile(20.0, 0.0, 0.0))
    np.testing.assert_allclose(doubled[pz], 2 * base[pz], atol=1e-22)

    later_config = replace(
        config,
        synthetic_p300=replace(config.synthetic_p300, peak_latency_ms=600.0),
    )
    later = generate_component(later_config, [event], base_profile)
    assert np.argmax(later[pz]) - np.argmax(base[pz]) == 50

    wider_config = replace(
        config,
        synthetic_p300=replace(config.synthetic_p300, width_ms=200.0),
    )
    wider = generate_component(wider_config, [event], base_profile)
    above_half = lambda signal: np.count_nonzero(signal[pz] >= signal[pz].max() / 2)
    assert above_half(wider) > above_half(base)


def test_event_sample_index_controls_alignment_multiple_events_sum_and_boundary_is_safe(config):
    profile = P300ResponseProfile(5.0, 0.0, 0.0)
    first_event = make_event(sample_index=100, trial=1)
    second_event = make_event(sample_index=500, trial=2)
    first = generate_component(config, [first_event], profile)
    second = generate_component(config, [second_event], profile)
    together = generate_component(config, [first_event, second_event], profile)
    np.testing.assert_allclose(together, first + second)

    pz = make_channels(config).index(ChannelInfo("Pz", ChannelRole.BRAIN, "V"))
    peak = round(config.synthetic_p300.peak_latency_ms * config.signal.sampling_rate / 1000)
    assert np.argmax(first[pz]) == first_event.sample_index + peak
    assert np.argmax(second[pz]) == second_event.sample_index + peak

    # The sample index is authoritative even if the descriptive onset time differs.
    mismatched_time_event = StimulusEvent(
        "P001", "P001-trial-0099", "P001-block-0001", EventLabel.PROBE, 0.2, 700
    )
    sample_aligned = generate_component(config, [mismatched_time_event], profile)
    assert np.argmax(sample_aligned[pz]) == mismatched_time_event.sample_index + peak

    boundary = make_event(sample_index=config.synthetic.n_samples - 1)
    clipped = generate_component(config, [boundary], profile)
    assert clipped.shape == (config.signal.brain_channel_count + config.signal.eye_channel_count, config.synthetic.n_samples)
    assert np.isfinite(clipped).all()


def test_trial_amplitude_variability_is_seeded(config):
    from dataclasses import replace

    variable_config = replace(
        config,
        synthetic_p300=replace(config.synthetic_p300, trial_amplitude_sd_uv=1.0),
    )
    events = tuple(make_event(sample_index=100 + index * 400, trial=index + 1) for index in range(8))
    profile = P300ResponseProfile(8.0, 0.0, 0.0)
    first = generate_component(variable_config, events, profile, seed=77, n_samples=4000)
    repeated = generate_component(variable_config, events, profile, seed=77, n_samples=4000)
    different = generate_component(variable_config, events, profile, seed=78, n_samples=4000)
    np.testing.assert_array_equal(first, repeated)
    assert not np.array_equal(first, different)
    pz = make_channels(config).index(ChannelInfo("Pz", ChannelRole.BRAIN, "V"))
    peak_offsets = round(config.synthetic_p300.peak_latency_ms * config.signal.sampling_rate / 1000)
    trial_values = [first[pz, event.sample_index + peak_offsets] for event in events]
    assert np.std(trial_values) > 0


def test_p300_stream_is_independent_of_other_component_draws_and_participant_scoped(config):
    from dataclasses import replace

    variable_config = replace(
        config,
        synthetic_p300=replace(config.synthetic_p300, trial_amplitude_sd_uv=1.0),
    )
    profile = P300ResponseProfile(8.0, 2.0, 8.0)
    events = (make_event(sample_index=100),)
    one = generate_component(variable_config, events, profile, seed=79, participant_id="P-one")
    other = generate_component(variable_config, events, profile, seed=79, participant_id="P-two")

    consumed_plan = RNGPlan(79, "P-one")
    consumed_plan.generator("alpha").standard_normal(100_000)
    after_other_draws = generate_p300_component(
        n_samples=config.synthetic.n_samples,
        sampling_rate_hz=config.signal.sampling_rate,
        channels=make_channels(config),
        events=events,
        primary_channel=config.signal.primary_p300_channel,
        settings=variable_config.synthetic_p300,
        profile=profile,
        rng=consumed_plan.generator("p300"),
    )

    np.testing.assert_array_equal(one, after_other_draws)
    assert not np.array_equal(one, other)


def test_invalid_event_bounds_and_missing_primary_channel_fail_clearly(config):
    with pytest.raises(ValueError, match="outside recording bounds"):
        generate_component(
            config,
            [make_event(sample_index=config.synthetic.n_samples)],
            P300ResponseProfile(1.0, 1.0, 1.0),
        )

    no_pz = tuple(channel for channel in make_channels(config) if channel.name != "Pz")
    with pytest.raises(ValueError, match="required P300 channel 'Pz' is missing"):
        generate_component(config, [make_event()], P300ResponseProfile(1.0, 1.0, 1.0), channels=no_pz)


def test_channel_gains_are_name_based_and_eye_channels_get_no_neural_response(config):
    channels = make_channels(config)
    scrambled = tuple(reversed(channels))
    event = make_event()
    component = generate_component(
        config, [event], P300ResponseProfile(8.0, 0.0, 0.0), channels=scrambled
    )
    peak = event.sample_index + round(config.synthetic_p300.peak_latency_ms * config.signal.sampling_rate / 1000)
    rows = {channel.name: index for index, channel in enumerate(scrambled)}
    gains = dict(config.synthetic_p300.channel_gains)

    assert component[rows["Pz"], peak] == pytest.approx(8e-6)
    assert component[rows["Fz"], peak] == pytest.approx(8e-6 * gains["Fz"])
    assert component[rows["EYE_HORIZONTAL"]].max() == 0
    assert component[rows["EYE_VERTICAL"]].max() == 0


def test_condition_profiles_have_expected_response_relationships_across_trials(config):
    settings = config.synthetic_p300
    knowing = response_profile_for_condition(ParticipantCondition.KNOWING, settings)
    innocent = response_profile_for_condition(ParticipantCondition.INNOCENT, settings)
    countermeasures = response_profile_for_condition(ParticipantCondition.COUNTERMEASURES, settings)
    inattentive = response_profile_for_condition(ParticipantCondition.INATTENTIVE, settings)
    blinkers = response_profile_for_condition(ParticipantCondition.DELIBERATE_PROBE_BLINKERS, settings)

    assert knowing.probe_amplitude_uv > knowing.irrelevance_amplitude_uv
    assert knowing.target_amplitude_uv > 0
    assert innocent.probe_amplitude_uv == innocent.irrelevance_amplitude_uv
    assert innocent.target_amplitude_uv > 0
    assert countermeasures.selected_irrelevance_count > 0
    assert countermeasures.selected_irrelevance_amplitude_uv == countermeasures.probe_amplitude_uv
    assert inattentive.target_amplitude_uv < knowing.target_amplitude_uv
    assert blinkers == knowing  # Neural responses match; no blink artifact is generated here.

    # Repeated trials show that one selected Irrelevance becomes Probe-like,
    # reducing the average separation without making up a behavioral mechanism.
    labels = (EventLabel.PROBE, EventLabel.IRRELEVANCE, EventLabel.TARGET) * 20
    events = tuple(
        make_event(label=label, sample_index=100 + i * 400, trial=i + 1)
        for i, label in enumerate(labels)
    )
    n_samples = events[-1].sample_index + 1000
    pz = make_channels(config).index(ChannelInfo("Pz", ChannelRole.BRAIN, "V"))

    def trial_peaks(profile, seed):
        component = generate_component(config, events, profile, seed=seed, n_samples=n_samples)
        peaks = {label: [] for label in EventLabel}
        latency = round(settings.peak_latency_ms * config.signal.sampling_rate / 1000)
        for event in events:
            peaks[event.label].append(component[pz, event.sample_index + latency] / 1e-6)
        return {label: np.asarray(values) for label, values in peaks.items()}

    knowing_peaks = trial_peaks(knowing, 601)
    innocent_peaks = trial_peaks(innocent, 601)
    countermeasure_peaks = trial_peaks(countermeasures, 601)
    inattentive_peaks = trial_peaks(inattentive, 601)
    assert knowing_peaks[EventLabel.PROBE].mean() > knowing_peaks[EventLabel.IRRELEVANCE].mean()
    assert innocent_peaks[EventLabel.PROBE].mean() == pytest.approx(
        innocent_peaks[EventLabel.IRRELEVANCE].mean(), abs=0.3
    )
    assert countermeasure_peaks[EventLabel.IRRELEVANCE].mean() > innocent_peaks[EventLabel.IRRELEVANCE].mean()
    assert np.count_nonzero(countermeasure_peaks[EventLabel.IRRELEVANCE] > 6.0) == 1
    assert (
        knowing_peaks[EventLabel.PROBE].mean() - countermeasure_peaks[EventLabel.IRRELEVANCE].mean()
        < knowing_peaks[EventLabel.PROBE].mean() - knowing_peaks[EventLabel.IRRELEVANCE].mean()
    )
    assert inattentive_peaks[EventLabel.TARGET].mean() < knowing_peaks[EventLabel.TARGET].mean()
    assert Counter(event.label for event in events) == {
        EventLabel.PROBE: 20,
        EventLabel.IRRELEVANCE: 20,
        EventLabel.TARGET: 20,
    }


@pytest.mark.parametrize("picture_count", [1, 2])
def test_countermeasures_raise_every_trial_of_the_selected_pictures(config, picture_count):
    settings = config.synthetic_p300
    profile = P300ResponseProfile(
        8.0, 2.0, 8.0, selected_irrelevance_count=picture_count, selected_irrelevance_amplitude_uv=8.0
    )
    events = tuple(generate_event_schedule(config, "P001"))
    component = generate_component(config, events, profile, n_samples=events[-1].sample_index + 1000)
    pz = make_channels(config).index(ChannelInfo("Pz", ChannelRole.BRAIN, "V"))
    latency = round(settings.peak_latency_ms * config.signal.sampling_rate / 1000)

    peaks = {}
    for event in events:
        if event.label is EventLabel.IRRELEVANCE:
            peaks.setdefault(event.stimulus_id, []).append(component[pz, event.sample_index + latency])
    raised = [values for values in peaks.values() if np.allclose(values, 8e-6)]
    normal = [values for values in peaks.values() if np.allclose(values, 2e-6)]

    assert len(raised) == picture_count
    assert len(raised) + len(normal) == len(peaks) == 8
    assert all(len(values) == config.session.repetitions_per_picture for values in raised)


def test_selecting_more_irrelevance_pictures_than_exist_is_rejected(config):
    events = tuple(generate_event_schedule(config, "P001"))
    profile = P300ResponseProfile(
        8.0, 2.0, 8.0, selected_irrelevance_count=9, selected_irrelevance_amplitude_uv=8.0
    )
    with pytest.raises(ValueError, match="only 8 Irrelevance pictures"):
        generate_component(config, events, profile, n_samples=events[-1].sample_index + 1000)


def test_selected_irrelevance_count_needs_an_amplitude():
    with pytest.raises(ValueError, match="needs selected_irrelevance_amplitude_uv"):
        P300ResponseProfile(8.0, 2.0, 8.0, selected_irrelevance_count=1)


@pytest.mark.parametrize("bad", [-1.0, float("nan"), True, np.float32(8.0)])
def test_profile_rejects_invalid_amplitudes(bad):
    with pytest.raises(ValueError, match="probe_amplitude_uv"):
        P300ResponseProfile(bad, 2.0, 8.0)
    with pytest.raises(ValueError, match="selected_irrelevance_amplitude_uv"):
        P300ResponseProfile(8.0, 2.0, 8.0, selected_irrelevance_amplitude_uv=bad)


def test_trial_latency_varies_within_its_limit_and_fits_the_response_support(config):
    from dataclasses import replace

    settings = replace(config.synthetic_p300, trial_latency_sd_ms=50.0)
    trial_samples, sampling_rate = 300, config.signal.sampling_rate
    events = tuple(make_event(sample_index=i * trial_samples, trial=i + 1) for i in range(1000))
    component = generate_component(
        replace(config, synthetic_p300=settings), events, P300ResponseProfile(8.0, 2.0, 8.0),
        n_samples=len(events) * trial_samples,
    )
    pz = make_channels(config).index(ChannelInfo("Pz", ChannelRole.BRAIN, "V"))
    trials = component[pz].reshape(len(events), trial_samples)

    # Peaks fall on whole samples, so allow half a sample of rounding.
    shifts_ms = trials.argmax(axis=1) / sampling_rate * 1000 - settings.peak_latency_ms
    assert np.std(shifts_ms) == pytest.approx(50.0, rel=0.1)
    assert np.abs(shifts_ms).max() <= 3 * 50.0 + 500 / sampling_rate

    last_response_s = np.flatnonzero(trials.any(axis=0)).max() / sampling_rate
    assert last_response_s <= response_support_duration_s(settings)


def test_source_composes_background_and_p300_and_keeps_p300_optional(config):
    events = (make_event(),)
    profile = P300ResponseProfile(8.0, 2.0, 8.0)
    source = SyntheticDataSource(
        config, participant_id="P001", events=events, seed=700, p300_profile=profile
    )
    with_p300 = source.load()
    without_p300 = SyntheticDataSource(
        config, participant_id="P001", events=events, seed=700
    ).load()
    assert with_p300.events == events
    assert with_p300.metadata["synthetic_p300_enabled"] is True
    assert len(with_p300.metadata["synthetic_p300_profile_sha256"]) == 64
    assert without_p300.metadata["synthetic_p300_enabled"] is False
    assert not np.array_equal(with_p300.data, without_p300.data)
    assert with_p300.data.shape[0] == len(with_p300.channels)
    assert with_p300.n_samples < config.synthetic.n_samples
    assert with_p300.duration_s >= (
        events[-1].onset_time_s
        + config.synthetic_p300.peak_latency_ms / 1000
        + 4 * config.synthetic_p300.width_ms / 1000
    )
    assert not hasattr(with_p300, "condition")
    assert "condition" not in with_p300.metadata


def test_source_rejects_a_p300_profile_without_events(config):
    with pytest.raises(ValueError, match="p300_profile needs events"):
        SyntheticDataSource(config, p300_profile=P300ResponseProfile(8.0, 2.0, 8.0))


def test_evaluation_runner_maps_all_five_conditions_without_metadata_leak(config):
    ids = ("P-K", "P-I", "P-C", "P-A", "P-B")
    conditions = tuple(ParticipantCondition)
    cohort = ParticipantCohort(
        tuple(Participant(person, condition) for person, condition in zip(ids, conditions)), seed=701
    )
    event_map = {person: (make_event(person, sample_index=100),) for person in ids}
    recordings = generate_recordings_for_cohort(config, cohort, event_map, seed=702)

    assert set(recordings) == set(ids)
    for recording in recordings.values():
        assert recording.metadata["synthetic_p300_enabled"] is True
        assert not hasattr(recording, "condition")
        assert "condition" not in recording.metadata
        assert "ground_truth" not in recording.metadata
        assert recording.events[0].label is EventLabel.PROBE

    forbidden = {condition.value for condition in conditions}
    for recording in recordings.values():
        assert all(value not in recording.metadata.values() for value in forbidden)


def test_evaluation_runner_is_independent_of_participant_generation_order(config):
    participants = tuple(
        Participant(f"P-order-{index}", condition)
        for index, condition in enumerate(ParticipantCondition)
    )
    forward_cohort = ParticipantCohort(participants, seed=711)
    reverse_cohort = ParticipantCohort(tuple(reversed(participants)), seed=711)
    events = {
        person.participant_id: (make_event(person.participant_id, sample_index=100),)
        for person in participants
    }
    forward = generate_recordings_for_cohort(config, forward_cohort, events, seed=712)
    reverse = generate_recordings_for_cohort(config, reverse_cohort, events, seed=712)
    assert forward.keys() == reverse.keys()
    for participant_id in forward:
        np.testing.assert_array_equal(forward[participant_id].data, reverse[participant_id].data)


def test_production_p300_generator_does_not_accept_evaluation_truth():
    params = inspect.signature(generate_p300_component).parameters
    assert "condition" not in params
    assert "cohort" not in params
    import imprint.data.synthetic.p300_generation as p300_module
    imported = set()
    for node in ast.walk(ast.parse(inspect.getsource(p300_module))):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
            imported.update(alias.name for alias in node.names)
    assert not any("evaluation" in name.split(".") for name in imported)
