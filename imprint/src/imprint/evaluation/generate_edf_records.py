from __future__ import annotations

from pathlib import Path
from typing import Mapping
from .synthetic_generation import ParticipantCondition,generate_recordings_for_cohort
from .ground_truth import assign_participant_conditions
from ..data.synthetic.eye_signals import make_calibration
from ..data.storage.edf import EDF, SessionInput, SessionType
from ..config import settings,loader


def generate_synthetic_edf_records(ParticipanIDs: list[str] ,
                                   condition_counts: Mapping[ParticipantCondition, int],
                                   config : settings.ImprintConfig ,
                                   outputputPath : str ,

 ):
    ## Checking the codes of the users
    for code in ParticipanIDs:
        if SessionInput.clean_name(code, "participant_id") != code:
            """Replace spaces between words with _ and reject unsafe characters."""
            raise ValueError(f"Code must not contain spaces: {code}")
        if list(Path(outputputPath).glob(f"{code}_*.edf")):
            raise FileExistsError(f"{code} already has files")

    cohort = assign_participant_conditions(ParticipanIDs, condition_counts, seed=1)
    recordings = generate_recordings_for_cohort(config=config ,cohort=cohort)
    for ParticipantId  , recording in recordings.items() :
        calibration = make_calibration(recording,config)
        session_recording = SessionInput(
            session_data=recording.data,
            session_name=recording.metadata['session_id'],
            session_type=SessionType.SESSION,
            session_freq_hz=recording.sampling_rate_hz,
            session_participant_id=ParticipantId,
            session_events=recording.events,
            session_channel_names=recording.channel_names)

        calibration_recording = SessionInput(
            session_data=calibration.data,
            session_name=calibration.metadata['session_id'],
            session_type=SessionType.CALIBRATION,
            session_freq_hz=calibration.sampling_rate_hz,
            session_participant_id=ParticipantId,
            session_events=calibration.events,
            session_channel_names=calibration.channel_names)

        EDF.save_session(session_recording,calibration_recording,outputputPath)
    cohort.save(Path(outputputPath).parent / "answers" / "true_answers.json")
if __name__ == "__main__":
    sessions_folder = loader.default_config_path().parents[1] / "storage" / "sessions"
    codes = ["P001", "P002", "P003", "P004", "P005"]
    one_of_each = {condition: 1 for condition in ParticipantCondition}

    generate_synthetic_edf_records(codes, one_of_each, loader.load_config(), sessions_folder)
    print(f"Saved {len(codes)} people in {sessions_folder}")

