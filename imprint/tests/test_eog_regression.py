"""Controlled tests of calibrated ocular regression, with amplitudes in volts."""

from dataclasses import replace

import numpy as np
import pytest

from imprint.analysis.blink import detect_event_locked_blinks
from imprint.config import load_config
from imprint.core import ChannelInfo, ChannelRole, EventLabel, Recording, StimulusEvent
from imprint.processing.blink_detection import BlinkStatus
from imprint.processing.eog_regression import EOGRegression, EOGRegressionUnavailable


BRAIN, EYE, OTHER = ChannelRole.BRAIN, ChannelRole.EYE, ChannelRole.OTHER
CHANNELS = tuple(
    ChannelInfo(name, role, "V")
    for name, role in (
        ("eye-b", EYE),
        ("Pz", BRAIN),
        ("aux", OTHER),
        ("eye-a", EYE),
        ("Cz", BRAIN),
    )
)
SLOPES = np.array([[0.5, -1.2], [-0.25, 0.75]])
RATE = 250.0


def make_recording(data, recording_id="cal", channels=CHANNELS, **metadata):
    identity = {
        "participant_id": "p1",
        "session_id": "visit1",
        "recording_id": recording_id,
        **metadata,
    }
    event = StimulusEvent(
        identity["participant_id"],
        "trial1",
        "block1",
        EventLabel.PROBE,
        0,
        0,
        "item1",
    )
    return Recording(data, RATE, channels, (event,), identity)


@pytest.fixture
def calibration():
    rng = np.random.default_rng(22)
    eyes = rng.normal(size=(128, 2)) * 15e-6 + [2e-6, -3e-6]
    brain = eyes @ SLOPES + [3e-6, 7e-6]
    auxiliary = rng.normal(size=128)
    calibration_data = np.vstack(
        (eyes[:, 0], brain[:, 0], auxiliary, eyes[:, 1], brain[:, 1])
    )
    return make_recording(calibration_data)


@pytest.fixture
def model(calibration):
    return EOGRegression.fit(calibration, config=load_config())


@pytest.fixture
def blink_target():
    n_samples = 250
    eye_b = np.zeros(n_samples)
    eye_b[10:35] = 120e-6
    eye_a = 10e-6 + np.arange(n_samples) * 1e-9
    brain_b = 3e-6 + eye_b * SLOPES[0, 0] + eye_a * SLOPES[1, 0]
    brain_a = 7e-6 + eye_b * SLOPES[0, 1] + eye_a * SLOPES[1, 1]
    data = np.vstack((eye_b, brain_b, np.zeros(n_samples), eye_a, brain_a))
    return make_recording(data, "target")


@pytest.fixture
def blink_config():
    return load_config(
        overrides={"blink_correction": {"eog_blink_channel_names": ["eye-b"]}}
    )


def test_channelwise_correction_and_p300_preservation(calibration, model):
    t = np.arange(250) / RATE
    # Different calibration and target means expose accidental re-centering/refitting.
    blink = 30e-6 * np.exp(-0.5 * ((t - 0.48) / 0.035) ** 2)
    eye_variation = np.column_stack(
        (blink + 4e-6, 8e-6 * np.sin(2 * np.pi * t))
    )
    eyes = model.eog_mean + eye_variation
    p300 = 7e-6 * np.exp(-0.5 * ((t - 0.4) / 0.06) ** 2)
    clean = np.column_stack((p300 + 3e-6, -0.3 * p300 + 7e-6))
    contaminated = clean + (eyes - model.eog_mean) @ SLOPES
    target_data = np.vstack(
        (eyes[:, 0], contaminated[:, 0], t, eyes[:, 1], contaminated[:, 1])
    )
    target = make_recording(target_data, "target")
    before = target.data.copy()
    corrected = model.transform(target)
    np.testing.assert_allclose(model.coefficients, SLOPES, atol=1e-14)
    expected_eog_mean = calibration.data[[0, 3]].mean(axis=1)
    np.testing.assert_allclose(model.eog_mean, expected_eog_mean)
    # Round-off budget scaled to the largest modeled signal.
    tol = 100 * np.finfo(float).eps * np.max(np.abs(contaminated))
    np.testing.assert_allclose(corrected.data[[1, 4]].T, clean, rtol=0, atol=tol)
    window = (t >= 0.3) & (t < 0.6)
    assert abs(contaminated[window, 0].mean() - clean[window, 0].mean()) > tol
    assert abs(corrected.data[1, window].mean() - clean[window, 0].mean()) <= tol
    np.testing.assert_array_equal(target.data, before)
    np.testing.assert_array_equal(corrected.data[[0, 2, 3]], before[[0, 2, 3]])
    assert corrected is not target and not np.shares_memory(target.data, corrected.data)
    assert corrected.data.shape == target.data.shape
    corrected_contract = (
        corrected.channels,
        corrected.events,
        corrected.metadata,
        corrected.sampling_rate_hz,
        corrected.signal_unit,
    )
    target_contract = (target.channels, target.events, target.metadata, RATE, "V")
    assert corrected_contract == target_contract
    assert model.sample_count == calibration.n_samples


def test_task23_uses_task22_preserved_eye_channel_without_changing_blink_result(
    model, blink_target, blink_config
):
    raw_blinks = detect_event_locked_blinks(blink_target, config=blink_config)
    corrected = model.transform(blink_target)
    corrected_blinks = detect_event_locked_blinks(corrected, config=blink_config)

    assert raw_blinks.event_results[0].status is BlinkStatus.POSITIVE
    assert corrected_blinks.event_results[0].status is BlinkStatus.POSITIVE
    assert corrected_blinks.event_results[0].maximum_peak_to_peak_uv == pytest.approx(
        raw_blinks.event_results[0].maximum_peak_to_peak_uv
    )
    np.testing.assert_array_equal(corrected.data[[0, 3]], blink_target.data[[0, 3]])


def test_task23_blink_detection_sees_original_eye_signal_before_and_after_task22(
    model, blink_target, blink_config
):
    raw_result = detect_event_locked_blinks(blink_target, config=blink_config)
    corrected = model.transform(blink_target)
    corrected_result = detect_event_locked_blinks(corrected, config=blink_config)

    assert raw_result.event_results[0].status is BlinkStatus.POSITIVE
    assert corrected_result.event_results[0].status is BlinkStatus.POSITIVE
    assert corrected_result.event_results[0].maximum_peak_to_peak_uv == pytest.approx(
        raw_result.event_results[0].maximum_peak_to_peak_uv
    )
    np.testing.assert_array_equal(corrected.data[[0, 3]], blink_target.data[[0, 3]])


def test_correlated_neural_activity_in_fit_is_also_removed():
    eye = np.arange(-5, 6) * 1e-6
    neural = 0.25 * eye
    channels = (ChannelInfo("a", EYE), ChannelInfo("b", BRAIN))
    recording = make_recording(np.vstack((eye, 0.75 * eye + neural)), channels=channels)
    model = EOGRegression.fit(recording, config=load_config())
    corrected = model.transform(recording, allow_calibration_recording=True)
    np.testing.assert_allclose(model.coefficients, [[1.0]])
    np.testing.assert_allclose(corrected.data[1], 0, atol=10 * np.finfo(float).eps * np.ptp(eye))


@pytest.mark.parametrize(
    "kind", ["no_eye", "no_brain", "constant", "duplicate", "near_duplicate", "few"]
)
def test_unavailable_fit(calibration, kind):
    data = calibration.data.copy()
    channels = calibration.channels
    if kind in ("no_eye", "no_brain"):
        role = EYE if kind == "no_eye" else BRAIN
        keep = [i for i, c in enumerate(channels) if c.role != role]
        channels, data = tuple(channels[i] for i in keep), data[keep]
    elif kind == "constant":
        data[0] = 1e-6
    elif kind in ("duplicate", "near_duplicate"):
        data[3] = data[0] + (1e-12 * data[3] if kind == "near_duplicate" else 0)
    else:
        data = data[:, :3]
    with pytest.raises(EOGRegressionUnavailable):
        EOGRegression.fit(make_recording(data, channels=channels), config=load_config())


def test_disabled_invalid_type_and_nonfinite(calibration, model):
    disabled_config = load_config(
        overrides={"blink_correction": {"use_eye_channels": False}}
    )
    with pytest.raises(EOGRegressionUnavailable, match="disabled"):
        EOGRegression.fit(calibration, config=disabled_config)
    with pytest.raises(TypeError):
        EOGRegression.fit(None, config=load_config())  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError):
        model.transform(None)
    data = calibration.data.copy()
    alias = data.view()
    target = make_recording(data, "target")
    alias[0, 5] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        model.transform(target)
    with pytest.raises(ValueError, match="non-finite"):
        EOGRegression.fit(target, config=load_config())


def test_compatibility_and_reuse(calibration, model):
    reused_recordings = (
        calibration,
        make_recording(calibration.data.copy(), "copy"),
        make_recording(calibration.data[:, :8], "slice"),
    )
    for target in reused_recordings:
        with pytest.raises(ValueError, match="opt-in|allow_calibration"):
            model.transform(target)
    for key in ("participant_id", "session_id"):
        with pytest.raises(ValueError, match="participant/session"):
            model.transform(make_recording(calibration.data, **{key: "different"}))
    with pytest.raises(ValueError, match="layout"):
        model.transform(replace(calibration, channels=calibration.channels[::-1]))
    with pytest.raises(ValueError, match="sampling rate"):
        model.transform(replace(calibration, sampling_rate_hz=500.0))
    no_identity = replace(calibration, metadata={}, events=())
    with pytest.raises(ValueError, match="participant"):
        EOGRegression.fit(no_identity, config=load_config())
    with pytest.raises(ValueError, match="session_id"):
        EOGRegression.fit(replace(calibration, metadata={}), config=load_config())


def test_flat_target_is_unavailable(calibration, model):
    data = calibration.data.copy()
    data[3] = 0
    with pytest.raises(EOGRegressionUnavailable, match="Constant"):
        model.transform(make_recording(data, "target"))


def test_recording_id_cannot_impersonate_session_id(calibration, model):
    target = replace(calibration, metadata={"recording_id": model.session_id})
    with pytest.raises(ValueError, match="participant/session"):
        model.transform(target, allow_calibration_recording=True)
    # A shared acquisition ID still identifies a session for older recordings.
    same = replace(calibration, metadata={"recording_id": "cal"})
    model.transform(same, allow_calibration_recording=True)


def test_centering_retains_sub_ulp_mean_offset():
    origin = 1.0
    step = np.spacing(origin)
    varying = np.array([0., 0., 1., 1.])
    data = np.vstack([origin + step * varying, varying * step])
    channels = (ChannelInfo("a", EYE), ChannelInfo("b", BRAIN))
    recording = make_recording(data, channels=channels)
    model = EOGRegression.fit(recording, config=load_config())
    np.testing.assert_allclose(model.coefficients, [[1.]])
    corrected = model.transform(recording, allow_calibration_recording=True)
    np.testing.assert_allclose(corrected.data[1], step / 2, atol=0, rtol=1e-14)
