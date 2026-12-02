"""Scientific and contract tests for Task 17 P300 measurement."""

from dataclasses import dataclass

import numpy as np
import pytest

from imprint.analysis.p300 import P300InputError, measure_p300
from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, StimulusEvent


@dataclass
class EpochBatch:
    """Small structural fixture implementing the processing boundary."""

    data: np.ndarray
    times: np.ndarray
    sampling_rate_hz: float
    channels: tuple[ChannelInfo, ...]
    events: tuple[StimulusEvent, ...]
    signal_unit: str = "V"
    recording_id: str | None = "recording-7"


def make_batch(
    *,
    n_epochs: int = 1,
    sampling_rate_hz: float = 1000.0,
    channels: tuple[ChannelInfo, ...] | None = None,
    data: np.ndarray | None = None,
    signal_unit: str = "V",
) -> EpochBatch:
    times = np.arange(-0.2, 1.5 + 0.5 / sampling_rate_hz, 1 / sampling_rate_hz)
    channels = channels or (
        ChannelInfo("Cz", ChannelRole.BRAIN, "V"),
        ChannelInfo("Pz", ChannelRole.BRAIN, "V"),
    )
    if data is None:
        data = np.zeros((n_epochs, len(channels), len(times)), dtype=np.float64)
    labels = (EventLabel.PROBE, EventLabel.IRRELEVANCE, EventLabel.TARGET)
    events = tuple(
        StimulusEvent("p-1", f"trial-{i}", "block-2", labels[i % 3], i + 0.1, i)
        for i in range(n_epochs)
    )
    return EpochBatch(data, times, sampling_rate_hz, channels, events, signal_unit)


def test_constant_microvolt_signal_is_measured_in_volts_and_keeps_metadata():
    config = load_config()
    batch = make_batch(n_epochs=3)
    batch.data[:, 1, :] = 5e-6

    result = measure_p300(batch, config)

    assert len(result.measurements) == 3
    assert not result.exclusions
    first = result.measurements[0]
    assert first.p300_amplitude_v == pytest.approx(5e-6)
    assert first.event_type is EventLabel.PROBE
    assert first.participant_id == "p-1"
    assert first.trial_id == "trial-0"
    assert first.block_id == "block-2"
    assert first.event_sample_index == 0
    assert first.recording_id == "recording-7"
    assert first.epoch_index == 0
    assert first.sample_count == 300
    assert (first.window_start_s, first.window_end_s) == (0.3, 0.6)
    assert tuple(item.event_type for item in result.measurements) == (
        EventLabel.PROBE, EventLabel.IRRELEVANCE, EventLabel.TARGET
    )


@pytest.mark.parametrize("sampling_rate", [250.0, 500.0, 1000.0])
def test_channel_lookup_and_mean_are_independent_of_order_and_sampling_rate(sampling_rate):
    channels = (
        ChannelInfo("Pz", ChannelRole.BRAIN, "V"),
        ChannelInfo("Cz", ChannelRole.BRAIN, "V"),
    )
    batch = make_batch(sampling_rate_hz=sampling_rate, channels=channels)
    batch.data[0, 0, :] = 99e-6
    inside = (batch.times >= 0.3) & (batch.times < 0.6)
    batch.data[0, 0, inside] = np.linspace(1e-6, 9e-6, inside.sum())

    measurement = measure_p300(batch, load_config()).measurements[0]

    assert measurement.channel == "Pz"
    assert measurement.p300_amplitude_v == pytest.approx(5e-6)
    assert measurement.sample_count == int(inside.sum())


def test_half_open_window_uses_300ms_and_excludes_600ms_and_outside_samples():
    batch = make_batch(sampling_rate_hz=1000)
    batch.data[0, 1, :] = 1e-6
    at_start = int(np.argmin(np.abs(batch.times - 0.3)))
    at_end = int(np.argmin(np.abs(batch.times - 0.6)))
    before_start = int(np.argmin(np.abs(batch.times - 0.2)))
    batch.data[0, 1, at_start] = 10e-6
    batch.data[0, 1, at_end] = 100e-6
    batch.data[0, 1, before_start] = -100e-6

    measurement = measure_p300(batch, load_config()).measurements[0]

    assert measurement.p300_amplitude_v == pytest.approx((299 * 1e-6 + 10e-6) / 300)
    assert measurement.sample_count == 300


def test_nonfinite_values_inside_window_are_excluded_but_outside_are_ignored():
    batch = make_batch(n_epochs=4)
    inside = np.flatnonzero((batch.times >= 0.3) & (batch.times < 0.6))
    batch.data[:, 1, :] = 3e-6
    batch.data[0, 1, inside[0]] = np.nan
    batch.data[1, 1, inside[0]] = np.inf
    batch.data[2, 1, inside[0]] = -np.inf
    batch.data[3, 1, 0] = np.nan

    result = measure_p300(batch, load_config())

    assert [item.epoch_index for item in result.measurements] == [3]
    assert [item.epoch_index for item in result.exclusions] == [0, 1, 2]
    assert {item.reason for item in result.exclusions} == {"non_finite_measurement_window_data"}
    assert len(result.measurements) + len(result.exclusions) == 4
    assert len({item.epoch_index for item in (*result.measurements, *result.exclusions)}) == 4


def test_input_data_is_not_modified_and_calls_are_deterministic():
    batch = make_batch(n_epochs=2)
    batch.data[:, 1, :] = 5e-6
    original = batch.data.copy()

    first = measure_p300(batch, load_config())
    second = measure_p300(batch, load_config())

    np.testing.assert_array_equal(batch.data, original)
    assert first == second


def test_missing_duplicate_or_non_brain_configured_channel_is_rejected():
    config = load_config()
    missing = make_batch(channels=(ChannelInfo("Cz", ChannelRole.BRAIN),))
    with pytest.raises(P300InputError, match="exactly once"):
        measure_p300(missing, config)

    duplicate = make_batch(channels=(
        ChannelInfo("Pz", ChannelRole.BRAIN), ChannelInfo("Pz", ChannelRole.BRAIN),
    ))
    with pytest.raises(P300InputError, match="exactly once"):
        measure_p300(duplicate, config)

    wrong_role = make_batch(channels=(ChannelInfo("Pz", ChannelRole.EYE),))
    with pytest.raises(P300InputError, match="brain role"):
        measure_p300(wrong_role, config)


@pytest.mark.parametrize(
    "change",
    ["unit", "missing_unit", "rate", "times", "grid", "events", "shape", "channels", "origin"],
)
def test_invalid_epoch_contract_is_rejected(change):
    batch = make_batch()
    if change == "unit":
        batch.signal_unit = "uV"
    elif change == "missing_unit":
        batch.signal_unit = None
    elif change == "rate":
        batch.sampling_rate_hz = 0
    elif change == "times":
        batch.times[20] = batch.times[19]
    elif change == "grid":
        batch.times[20] += 0.0002
    elif change == "events":
        batch.events = ()
    elif change == "origin":
        batch.times = batch.times + 1.0
    elif change == "channels":
        batch.channels = (*batch.channels, ChannelInfo("Oz", ChannelRole.BRAIN))
    else:
        batch.data = batch.data[:, :, :-1]
    with pytest.raises((P300InputError, TypeError)):
        measure_p300(batch, load_config())


def test_invalid_central_p300_window_is_rejected_by_config_loader():
    with pytest.raises(ValueError, match="earlier than its end"):
        load_config(overrides={"p300": {"measurement_start_ms": 700.0, "measurement_end_ms": 600.0}})
    with pytest.raises(ValueError, match="must be non-negative"):
        load_config(overrides={"p300": {"measurement_start_ms": -1.0}})


def test_nonfinite_epoch_samples_outside_measurement_window_do_not_affect_value():
    batch = make_batch()
    batch.data[0, 1, :] = 2e-6
    batch.data[0, 1, 0] = np.nan

    result = measure_p300(batch, load_config())

    assert len(result.measurements) == 1
    assert result.measurements[0].p300_amplitude_v == pytest.approx(2e-6)
    assert not result.exclusions


def test_central_configuration_overrides_channel_and_window():
    config = load_config(overrides={
        "signal": {"primary_p300_channel": "Cz"},
        "p300": {"channel": "Cz", "measurement_start_ms": 400.0, "measurement_end_ms": 500.0},
    })
    batch = make_batch()
    batch.data[0, 0, :] = 3e-6
    batch.data[0, 1, :] = 8e-6

    measurement = measure_p300(batch, config).measurements[0]

    assert measurement.channel == "Cz"
    assert measurement.window_start_s == pytest.approx(0.4)
    assert measurement.window_end_s == pytest.approx(0.5)
    assert measurement.sample_count == 100
    assert measurement.p300_amplitude_v == pytest.approx(3e-6)


def test_window_must_fit_epoch_and_contain_samples():
    outside = load_config(overrides={"p300": {"measurement_end_ms": 1800.0}})
    with pytest.raises(P300InputError, match="outside epoch time coverage"):
        measure_p300(make_batch(), outside)

    impossible_rate = make_batch(sampling_rate_hz=1.0)
    with pytest.raises(P300InputError, match="contains no epoch samples"):
        measure_p300(impossible_rate, load_config())


def test_custom_signal_magnitude_is_not_converted_implicitly():
    batch = make_batch()
    batch.data[0, 1, :] = 5.0

    measurement = measure_p300(batch, load_config()).measurements[0]

    assert measurement.p300_amplitude_v == pytest.approx(5.0)
