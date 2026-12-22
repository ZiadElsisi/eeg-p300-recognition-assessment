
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
    n_epochs: int = 1,  # Number of epochs to generate. Default is 1.
    sampling_rate_hz: float = 1000.0,  # Sampling frequency. Default is 1000 Hz.
    channels: tuple[ChannelInfo, ...] | None = None,  # EEG channels to include. If not provided, default channels are created.
    data: np.ndarray | None = None,  # Allows us to provide our own EEG data. If omitted, zero-filled data is generated.
    signal_unit: str = "V",
) -> EpochBatch:
    """Creates artificial EEG epoch data for testing.

    It generates a time axis, default EEG channels if none are provided,
    zero-filled EEG data if no custom data is supplied, and stimulus event
    metadata corresponding to each epoch.

    This allows the tests to create controlled input data without requiring
    a real EEG recording.
    """

    # Create time axis.
    times = np.arange(
        -0.2,
        1.5 + (0.5 / sampling_rate_hz),
        1 / sampling_rate_hz,
    )  # np.arange(start, end, step) excludes the end, so add half a sampling interval to the end to include 1.5 seconds.

    # Create channels if not given.
    if channels is None:
        channels = (
            ChannelInfo("Cz", ChannelRole.BRAIN, "V"),
            ChannelInfo("Pz", ChannelRole.BRAIN, "V"),
        )

    # Create data if not given.
    if data is None:
        data = np.zeros((n_epochs, len(channels), len(times)), dtype=np.float64)

    labels = (EventLabel.PROBE, EventLabel.IRRELEVANCE, EventLabel.TARGET)

    # Generate events.
    events = tuple(
        StimulusEvent(
            participant_id="p-1",
            trial_id=f"trial-{i}",
            block_id="block-2",
            label=labels[i % 3],
            onset_time_s=i + 0.1,
            sample_index=i,
        )
        for i in range(n_epochs)
    )

    return EpochBatch(data, times, sampling_rate_hz, channels, events, signal_unit)


def test_constant_microvolt_signal_is_measured_in_volts_and_keeps_metadata():
    """Checks that a constant EEG signal of 5 µV is measured correctly
    in volts and that the resulting measurements preserve the associated
    event and recording metadata.

    It also verifies that every epoch produces one measurement, no epochs
    are excluded, the configured measurement window and sample count are
    correct, and the event labels remain in their original order.
    """

    config = load_config()
    batch = make_batch(n_epochs=3)  # Initially all data is a numpy array of zeros.
    batch.data[:, 1, :] = 5e-6  # At channel Pz specifically (index 1), replace all samples in all epochs with 5 × 10⁻⁶.
    # Then we expect that the mean across the [start_sec:end_sec] window is 5 × 10⁻⁶, AKA all P300 measurements are 5 × 10⁻⁶.

    result = measure_p300(batch, config)  # Get the P300 measurement result containing measurement and exclusion tuples.

    assert len(result.measurements) == 3  # 3 epochs, each with one extracted P300 measurement.
    assert not result.exclusions  # No excluded P300 measurements.

    first = result.measurements[0]  # Get the first extracted P300 measurement to verify that it equals 5 × 10⁻⁶.

    assert first.p300_amplitude_v == pytest.approx(5e-6)  # Why pytest.approx()?
    # Because floating-point calculations can produce tiny precision differences.
    # It checks whether the values are sufficiently close rather than requiring exact equality.

    # Make sure the metadata is exactly as expected since we created the input data and know its metadata.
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
        EventLabel.PROBE,
        EventLabel.IRRELEVANCE,
        EventLabel.TARGET,
    )


@pytest.mark.parametrize("sampling_rate", [250.0, 500.0, 1000.0])
def test_channel_lookup_and_mean_are_independent_of_order_and_sampling_rate(sampling_rate):
    """Checks that the function identifies the configured P300 channel
    by its name rather than assuming a fixed channel position.

    It also verifies that the mean P300 amplitude is calculated correctly
    at different sampling frequencies (250, 500, and 1000 Hz), and that
    only samples inside the configured measurement window are included.
    """

    # Reverse the order of channels: Pz is at index 0 instead of index 1.
    channels = (
        ChannelInfo("Pz", ChannelRole.BRAIN, "V"),
        ChannelInfo("Cz", ChannelRole.BRAIN, "V"),
    )

    # Run the testing function each time with a different sampling frequency.
    batch = make_batch(sampling_rate_hz=sampling_rate, channels=channels)

    batch.data[0, 0, :] = 99e-6

    inside = (batch.times >= 0.3) & (batch.times < 0.6)
    batch.data[0, 0, inside] = np.linspace(1e-6, 9e-6, inside.sum())

    measurement = measure_p300(batch, load_config()).measurements[0]

    assert measurement.channel == "Pz"
    assert measurement.p300_amplitude_v == pytest.approx(5e-6)
    assert measurement.sample_count == int(inside.sum())


def test_half_open_window_uses_300ms_and_excludes_600ms_and_outside_samples():
    """Checks that the P300 measurement window follows a half-open
    interval: the starting time (300 ms) is included, while the ending
    time (600 ms) is excluded.

    It also verifies that samples before and at the ending boundary do
    not affect the calculated mean amplitude.
    """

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
    """Checks how the function handles non-finite EEG values (NaN,
    positive infinity, and negative infinity).

    An epoch containing a non-finite value inside the P300 measurement
    window must be excluded because its mean cannot be calculated reliably.

    A non-finite value outside the measurement window must not cause
    the epoch to be excluded.

    It also verifies that every epoch is accounted for exactly once,
    either as a successful measurement or an exclusion.
    """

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
    """Checks that measuring P300 does not modify the original EEG data.

    It also verifies deterministic behavior: calling measure_p300()
    twice with the same input data and configuration must produce
    identical results.
    """

    batch = make_batch(n_epochs=2)
    batch.data[:, 1, :] = 5e-6
    original = batch.data.copy()

    first = measure_p300(batch, load_config())
    second = measure_p300(batch, load_config())

    np.testing.assert_array_equal(batch.data, original)
    assert first == second


def test_missing_duplicate_or_non_brain_configured_channel_is_rejected():
    """Checks that the function rejects invalid configurations of the
    channel selected for P300 measurement.

    The configured channel must exist exactly once in the epoch data
    and must have the BRAIN role.

    The test verifies that an error is raised if the channel is missing,
    appears more than once, or is incorrectly identified as an eye channel.
    """

    config = load_config()

    missing = make_batch(channels=(ChannelInfo("Cz", ChannelRole.BRAIN),))
    with pytest.raises(P300InputError, match="exactly once"):
        measure_p300(missing, config)

    duplicate = make_batch(channels=(
        ChannelInfo("Pz", ChannelRole.BRAIN),
        ChannelInfo("Pz", ChannelRole.BRAIN),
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
    """Checks that the function rejects epoch batches that violate the
    expected input data contract.

    Different invalid conditions are tested, including an incorrect or
    missing signal unit, an invalid sampling frequency, duplicated or
    irregular time samples, missing events, inconsistent data dimensions,
    incorrect channel metadata, and a time axis that does not start at
    the expected epoch origin.

    The parametrized test runs once for each invalid condition and
    verifies that the function raises an appropriate exception.
    """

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
    """Checks that the configuration loader rejects invalid P300
    measurement windows.

    The measurement start must be earlier than the measurement end,
    and the start time must not be negative.

    This ensures that invalid measurement settings are caught when
    the configuration is loaded rather than during P300 measurement.
    """

    with pytest.raises(ValueError, match="earlier than its end"):
        load_config(overrides={
            "p300": {
                "measurement_start_ms": 700.0,
                "measurement_end_ms": 600.0,
            }
        })

    with pytest.raises(ValueError, match="must be non-negative"):
        load_config(overrides={"p300": {"measurement_start_ms": -1.0}})


def test_nonfinite_epoch_samples_outside_measurement_window_do_not_affect_value():
    """Checks that non-finite EEG samples outside the P300 measurement
    window do not affect the measurement.

    The epoch contains a NaN value outside the configured window, but
    the function should still calculate the correct P300 amplitude using
    the valid samples inside the window without excluding the epoch.
    """

    batch = make_batch()
    batch.data[0, 1, :] = 2e-6
    batch.data[0, 1, 0] = np.nan

    result = measure_p300(batch, load_config())

    assert len(result.measurements) == 1
    assert result.measurements[0].p300_amplitude_v == pytest.approx(2e-6)
    assert not result.exclusions


def test_central_configuration_overrides_channel_and_window():
    """Checks that measure_p300() follows the channel and measurement
    window specified in the loaded configuration.

    The test overrides the default P300 channel from Pz to Cz and changes
    the measurement window from 300–600 ms to 400–500 ms.

    It verifies that the function uses the configured channel, calculates
    the amplitude using the configured time window, and returns the
    correct number of samples.
    """

    config = load_config(overrides={
        "signal": {"primary_p300_channel": "Cz"},
        "p300": {
            "channel": "Cz",
            "measurement_start_ms": 400.0,
            "measurement_end_ms": 500.0,
        },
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
    """Checks that the configured P300 measurement window is valid
    relative to the available epoch time coverage.

    The function must reject a measurement window that extends beyond
    the epoch's available time range.

    It must also reject a window that contains no actual time samples,
    even if the requested time boundaries are within the epoch coverage.
    """

    outside = load_config(overrides={"p300": {"measurement_end_ms": 1800.0}})

    with pytest.raises(P300InputError, match="outside epoch time coverage"):
        measure_p300(make_batch(), outside)

    impossible_rate = make_batch(sampling_rate_hz=1.0)

    with pytest.raises(P300InputError, match="contains no epoch samples"):
        measure_p300(impossible_rate, load_config())


def test_custom_signal_magnitude_is_not_converted_implicitly():
    """Checks that the function does not automatically convert EEG
    signal magnitudes based on their numerical values.

    The input data is declared to be in volts, so a value of 5.0 must
    remain 5.0 in the resulting measurement.

    This verifies that the function respects the declared signal unit
    instead of guessing or applying an implicit unit conversion.
    """

    batch = make_batch()
    batch.data[0, 1, :] = 5.0

    measurement = measure_p300(batch, load_config()).measurements[0]

    assert measurement.p300_amplitude_v == pytest.approx(5.0)
