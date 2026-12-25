from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np

from imprint import config
from imprint.core import StimulusEvent, ChannelInfo, ChannelRole, EventLabel, Recording
from imprint.core.value_validation import validate_observable_text
import edfio as edf
class SessionType(str, Enum):
    CALIBRATION = "CALIBRATION"
    SESSION = "SESSION"
CONFIG = config.load_config()
# default.toml does not name the eye channels yet, so use the simulator's names.
EYE_CHANNELS = CONFIG.signal.eye_channels or ("EYE_HORIZONTAL", "EYE_VERTICAL")
CHANNEL_ROLES = {
    **dict.fromkeys(CONFIG.signal.brain_channels, ChannelRole.BRAIN),
    **dict.fromkeys(EYE_CHANNELS, ChannelRole.EYE),
}
@dataclass
class SessionInput:
    session_data: np.ndarray  # given in volts, stored in microvolts
    session_name: str
    session_type: SessionType
    session_freq_hz: float
    session_participant_id: str
    session_events: Iterable[StimulusEvent]
    session_channel_names: Iterable[str]

    def __post_init__(self):
        self.session_name = self.clean_name(self.session_name, "session_name")
        self.session_participant_id = self.clean_name(
            self.session_participant_id, "session_participant_id"
        )
        # Raises ValueError for anything other than SESSION or CALIBRATION.
        if not isinstance(self.session_type, SessionType):
            raise ValueError("Session type must be SESSION or CALIBRATION.")
        # frequency validations
        freq = self.session_freq_hz
        self.session_channel_names = list(self.session_channel_names)
        if not (freq > 0 and float(freq).is_integer()):
            raise ValueError("session_freq_hz must be a positive whole number.")
        # frequency must be an integer number for correct padding
        self.session_freq_hz = int(freq)
        # data 2d array validations
        data = self.session_data
        if not (
            isinstance(data, np.ndarray)
            and data.ndim == 2
            and data.size > 0
            and np.issubdtype(data.dtype, np.floating)
        ):
            raise ValueError("session_data must be a non-empty 2D array of floats.")
        if not np.isfinite(data).all():
            raise ValueError("session_data must not contain NaN or infinity.")

        # Volts to microvolts, then check the range and pad to a full second.
        data = data * 1_000_000
        if np.abs(data).max() > 1000:
            raise ValueError("session_data must be within -1000 to +1000 microvolts.")
        self.session_data = self.pad_data(int(self.session_freq_hz), data)
        if self.session_data.shape[0]!= len(self.session_channel_names):
            raise ValueError("each used channel must be included in channel_names.")
        unknown = [name for name in self.session_channel_names if name not in CHANNEL_ROLES]
        if unknown:
            raise ValueError(f"Unknown channels: {', '.join(map(str, unknown))}.")

        # A list can be read more than once, unlike some iterables.
        self.session_events = list(self.session_events)
        if not all(isinstance(e, StimulusEvent) for e in self.session_events):
            raise ValueError("Every event must be a StimulusEvent.")
        if self.session_type == SessionType.CALIBRATION and self.session_events:
            raise ValueError("A calibration must not have events.")

    @staticmethod
    def clean_name(value: str, field: str) -> str:
        """Replace spaces between words with _ and reject unsafe characters."""
        if not isinstance(value, str):
            raise ValueError(f"{field} must be text.")
        # replace any spaces with _
        value = "_".join(value.split())
        # remove _ "replace it with empty strings" to inspect the rest of the letters
        letters = value.replace("_", "").replace("-","")
        # if the letters contained non ascii characters or contained other symbols (other than _ or - ) raise an error
        # according to the EDF+ specs. Subfields must be ASCII (32..126) and may not contain spaces.
        if not (letters.isascii() and letters.isalnum()):
            raise ValueError(f"{field} may only use English letters, numbers, _ and - .")
        # The true answer must never be in the file or its name.
        validate_observable_text(value, field=field)
        return value

    @staticmethod
    def pad_data(sampling_rate_hz: int, data: np.ndarray) -> np.ndarray:
        """Pad the recording by repeating its last sample until it ends on a full second."""
        current_samples = data.shape[1]

        # Convert to int to avoid float TypeError in np.repeat
        target_samples = int(np.ceil(current_samples / sampling_rate_hz) * sampling_rate_hz)
        padding_samples = target_samples - current_samples

        if padding_samples == 0:
            return data.copy()

        # Add 1 to include the original last sample alongside the new padded copies
        repeats = [1] * (current_samples - 1) + [padding_samples + 1]

        return np.repeat(data, repeats, axis=1)
class EDF:
    @staticmethod
    def load_session(folder, participant_id) -> tuple[Recording, Recording]:
        folder = Path(folder)
        session_path = folder / f"{participant_id}_session.edf"
        calibration_path = folder / f"{participant_id}_calibration.edf"
        if not session_path.exists() or not calibration_path.exists():
            raise FileNotFoundError("can't find the session calibration pair files.")
        session_edf = edf.read_edf(session_path, lazy_load_data=False)
        calibration_edf = edf.read_edf(calibration_path, lazy_load_data=False)
        return EDF.create_recording(session_edf), EDF.create_recording(calibration_edf)
    @staticmethod
    def save_session(session: SessionInput, calibration: SessionInput, folder: str):
        if session.session_type != SessionType.SESSION or calibration.session_type != SessionType.CALIBRATION:
            raise ValueError("Pass the session first and the calibration second.")
        if session.session_participant_id != calibration.session_participant_id:
            raise ValueError("Session and calibration must be for the same person.")
        if session.session_name != calibration.session_name:
            raise ValueError("Session and calibration must have the same session name.")
        if list(session.session_channel_names) != list(calibration.session_channel_names):
            raise ValueError("Session and calibration must have the same channels.")
        session_edf = EDF.create_edf_file(session)
        calibration_edf = EDF.create_edf_file(calibration)
        folder = Path(folder)
        session_path = folder / f"{session.session_participant_id}_session.edf"
        calibration_path = folder / f"{calibration.session_participant_id}_calibration.edf"
        if session_path.exists() or calibration_path.exists():
            raise FileExistsError(f"{session.session_participant_id} already has data in this {folder} folder.")
        folder.mkdir(parents=True, exist_ok=True)
        session_edf.write(session_path)
        calibration_edf.write(calibration_path)

    @staticmethod
    def create_edf_file(session: SessionInput):
        session_signal = []
        for idx, channel_name in enumerate(session.session_channel_names):
            channel_signal = edf.EdfSignal(data=session.session_data[idx], sampling_frequency=session.session_freq_hz,
                                           label=channel_name, physical_dimension="uV", physical_range=(-1000, 1000))
            session_signal.append(channel_signal)
        patient = edf.Patient(code=session.session_participant_id)
        recording = EDF.get_recording(session_name=session.session_name,recording_type=SessionType(session.session_type))
        annotations = tuple([EDF.make_annotation(event) for event in session.session_events])
        session_edf = edf.Edf(signals=session_signal, recording=recording, patient=patient, annotations=annotations)
        return session_edf

    @staticmethod
    def make_annotation(event: StimulusEvent) -> edf.EdfAnnotation:
        """Convert one picture event into an EDF+ annotation."""
        onset_time = float(event.onset_time_s)

        if not np.isfinite(onset_time) or onset_time < 0:
            raise ValueError("Annotation onset must be a finite, non-negative time.")

        if any(";" in str(v) for v in (event.stimulus_id, event.trial_id, event.block_id)):
            raise ValueError("Event IDs must not contain ';'.")

        # Only these four fields are written.
        # Other event metadata, including any truth information, is ignored.
        description = (
            f"label={event.label.value};"
            f"stimulus_id={event.stimulus_id};"
            f"trial={event.trial_id};"
            f"block={event.block_id}"
        )

        return edf.EdfAnnotation(
            onset=onset_time,
            duration=0,
            text=description,
        )

    @staticmethod
    def get_recording(session_name: str,recording_type: SessionType) -> edf.Recording:
        """Create the EDF+ recording header."""
        additional = (
            f"session_name={session_name}",
            f"recording_type={recording_type.value}",
        )
        return edf.Recording(additional=additional)

    @staticmethod
    def create_recording(session_edf: edf.Edf) -> Recording:
        session_signal = []
        channels = []
        freq_hz = session_edf.signals[0].sampling_frequency
        for channel_signal in session_edf.signals:
            channel_data = channel_signal.data * 1e-6  # transform back to volt
            session_signal.append(channel_data)
            if channel_signal.label not in CHANNEL_ROLES:
                raise ValueError(f"Channel {channel_signal.label} is not a known brain or eye channel.")
            channels.append(ChannelInfo(name=channel_signal.label, role=CHANNEL_ROLES[channel_signal.label], unit="V"))

        data = np.stack(session_signal)
        participant_id = session_edf.patient.code
        events = []
        for event in session_edf.annotations:
            onset_time = event.onset
            description = event.text
            fields = description.split(";")
            label = fields[0].split("=", 1)[1]
            stimulus_id = fields[1].split("=", 1)[1]
            trial_id = fields[2].split("=", 1)[1]
            block_id = fields[3].split("=", 1)[1]
            sample_index = round(onset_time * freq_hz)
            events.append(StimulusEvent(participant_id=participant_id, trial_id=trial_id, stimulus_id=stimulus_id,
                                        block_id=block_id, sample_index=sample_index, label=EventLabel(label),
                                        onset_time_s=onset_time))
        # The analysis uses these to check that a session and its calibration belong together.
        header = dict(field.split("=", 1) for field in session_edf.recording.additional)
        metadata = {
            "participant_id": participant_id,
            "session_id": header["session_name"],
            "recording_type": header["recording_type"].lower(),
        }
        return Recording(data=data, sampling_rate_hz=freq_hz, channels=tuple(channels), events=tuple(events),
                         metadata=metadata)