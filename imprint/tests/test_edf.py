"""Round-trip tests: write EDF+ files, read them back, compare.

Generated .edf files are kept in <repo>/data/edf_tests/ so they can be inspected.
"""
import importlib
import tempfile
from pathlib import Path
import edfio
import numpy as np
import pytest

from imprint import config
from imprint.analysis.pipeline import ParticipantAnalysisPipeline
from imprint.core import EventLabel, StimulusEvent
from imprint.data.synthetic import make_calibration
from imprint.evaluation.ground_truth import Participant, ParticipantCohort, ParticipantCondition
from imprint.evaluation.synthetic_generation import generate_recordings_for_cohort

edf_io = importlib.import_module("imprint.data.storage.edf")
EDF, SessionInput, SessionType = edf_io.EDF, edf_io.SessionInput, edf_io.SessionType

# imprint/tests/test_edf.py -> parents[2] is the repository root
OUTPUT_ROOT = Path(__file__).resolve().parents[2] / "data" / "edf_tests"
CHANNELS = list(config.load_config().signal.brain_channels)
FREQ = 256
# One 16-bit step over the -1000..+1000 uV range, expressed in volts.
TOLERANCE_V = 2000 / 65535 * 1e-6


@pytest.fixture
def folder():
    """A new folder per test, because save_session refuses to overwrite."""
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=OUTPUT_ROOT))


def make_signal(n_samples, seed):
    """Random EEG-sized data in volts (about +-50 uV)."""
    return np.random.default_rng(seed).uniform(-50e-6, 50e-6, (len(CHANNELS), n_samples))


def make_event(index, onset):
    return StimulusEvent(
        participant_id="P_01",
        trial_id=f"t{index}",
        stimulus_id=f"img_{index}",
        block_id="b1",
        sample_index=round(onset * FREQ),
        label=list(EventLabel)[0],
        onset_time_s=onset,
    )


def make_input(session_type, data, events=(), **overrides):
    values = dict(
        session_data=data,
        session_name="first run",
        session_type=session_type,
        session_freq_hz=FREQ,
        session_participant_id="P 01",
        session_events=events,
        session_channel_names=CHANNELS,
    )
    values.update(overrides)
    return SessionInput(**values)


def make_pair():
    events = [make_event(0, 0.5), make_event(1, 1.25)]
    session = make_input(SessionType.SESSION, make_signal(FREQ * 2, 1), events)
    calibration = make_input(SessionType.CALIBRATION, make_signal(FREQ, 2))
    return session, calibration


def test_save_creates_readable_edf_plus_files(folder):
    session, calibration = make_pair()
    EDF.save_session(session, calibration, folder)

    raw = edfio.read_edf(folder / "P_01_session.edf")
    assert (folder / "P_01_calibration.edf").is_file()
    assert [s.label for s in raw.signals] == CHANNELS
    assert all(s.sampling_frequency == FREQ for s in raw.signals)
    assert all(s.physical_dimension == "uV" for s in raw.signals)
    assert raw.patient.code == "P_01"
    assert raw.recording.additional == ("session_name=first_run", "recording_type=SESSION")
    assert len(raw.annotations) == 2


def test_round_trip_preserves_signal_and_events(folder):
    original = make_signal(FREQ * 2, 1)
    events = [make_event(0, 0.5), make_event(1, 1.25)]
    session = make_input(SessionType.SESSION, original, events)
    calibration_data = make_signal(FREQ, 2)
    calibration = make_input(SessionType.CALIBRATION, calibration_data)

    EDF.save_session(session, calibration, folder)
    loaded, loaded_calibration = EDF.load_session(folder, "P_01")

    np.testing.assert_allclose(loaded.data, original, rtol=0, atol=TOLERANCE_V)
    np.testing.assert_allclose(loaded_calibration.data, calibration_data, rtol=0, atol=TOLERANCE_V)
    assert loaded.sampling_rate_hz == FREQ
    assert [c.name for c in loaded.channels] == CHANNELS
    assert len(loaded_calibration.events) == 0
    assert len(loaded.events) == len(events)
    for got, expected in zip(loaded.events, events):
        for field in ("participant_id", "trial_id", "stimulus_id", "block_id", "sample_index", "label"):
            assert getattr(got, field) == getattr(expected, field), field
        assert got.onset_time_s == pytest.approx(expected.onset_time_s)


def test_partial_second_is_padded_with_last_sample(folder):
    data = make_signal(FREQ + 10, 3)
    session = make_input(SessionType.SESSION, data)
    calibration = make_input(SessionType.CALIBRATION, make_signal(FREQ, 2))

    EDF.save_session(session, calibration, folder)
    loaded, _ = EDF.load_session(folder, "P_01")

    assert loaded.data.shape == (len(CHANNELS), 2 * FREQ)
    padding = loaded.data[:, data.shape[1]:]
    np.testing.assert_allclose(padding, np.repeat(data[:, -1:], padding.shape[1], axis=1), rtol=0, atol=TOLERANCE_V)


def test_channel_names_may_be_a_generator():
    session = make_input(SessionType.SESSION, make_signal(FREQ, 1),
                         session_channel_names=(n for n in CHANNELS))
    assert session.session_channel_names == CHANNELS


def test_existing_files_are_not_overwritten(folder):
    session, calibration = make_pair()
    EDF().save_session(session, calibration, folder)
    with pytest.raises(FileExistsError):
        EDF().save_session(session, calibration, folder)


def input_from_recording(recording, session_type):
    return SessionInput(recording.data, "session-1", session_type, recording.sampling_rate_hz, "P001",
                        recording.events, recording.channel_names)


@pytest.mark.parametrize("condition", list(ParticipantCondition))
def test_loaded_session_gets_the_same_decision(tmp_path, condition):
    settings = config.load_config()
    cohort = ParticipantCohort((Participant("P001", condition),), seed=1)
    session = generate_recordings_for_cohort(settings, cohort)["P001"]
    calibration = make_calibration(session, settings)

    EDF.save_session(input_from_recording(session, SessionType.SESSION),
                     input_from_recording(calibration, SessionType.CALIBRATION), tmp_path)
    loaded, loaded_calibration = EDF.load_session(tmp_path, "P001")

    assert loaded.channels == loaded_calibration.channels == session.channels  # 6 brain and 2 eye channels
    before, after = (
        ParticipantAnalysisPipeline(settings).analyze(
            pair[0], participant_id="P001", recording_quality=True, calibration_recording=pair[1])
        for pair in ((session, calibration), (loaded, loaded_calibration))
    )
    assert before.recognition.result is not None
    assert after.recognition.result == before.recognition.result


def test_unknown_channel_is_rejected_when_saving():
    with pytest.raises(ValueError, match="Unknown channels: VEOG"):
        make_input(SessionType.SESSION, make_signal(FREQ, 1), session_channel_names=CHANNELS[:-1] + ["VEOG"])


def test_pair_must_have_the_same_session_name(folder):
    session, _ = make_pair()
    calibration = make_input(SessionType.CALIBRATION, make_signal(FREQ, 2), session_name="second run")
    with pytest.raises(ValueError, match="same session name"):
        EDF.save_session(session, calibration, folder)


def test_missing_pair_raises(folder):
    with pytest.raises(FileNotFoundError):
        EDF.load_session(folder, "P_01")


@pytest.mark.parametrize("overrides", [
    {"session_data": np.full((len(CHANNELS), FREQ), 0.002)},  # 2000 uV
    {"session_data": np.full((len(CHANNELS), FREQ), np.nan)},
    {"session_freq_hz": 256.5},
    {"session_name": "innocent run"},
    {"session_participant_id": "knows_01"},
])
def test_invalid_input_is_rejected(overrides):
    data = overrides.pop("session_data", make_signal(FREQ, 1))
    with pytest.raises(ValueError):
        make_input(SessionType.SESSION, data, **overrides)