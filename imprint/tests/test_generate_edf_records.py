"""Tests for saving simulated people as EDF+ files with separate true answers."""

import edfio
import pytest

from imprint.analysis.pipeline import ParticipantAnalysisPipeline
from imprint.config import load_config
from imprint.core.value_validation import validate_observable_text
from imprint.data.storage.edf import EDF
from imprint.evaluation.generate_edf_records import generate_synthetic_edf_records
from imprint.evaluation.ground_truth import ParticipantCohort, ParticipantCondition

CODES = ["P001", "P002", "P003", "P004", "P005"]


def create(folder, codes=CODES):
    one_of_each = {condition: 1 for condition in ParticipantCondition}
    generate_synthetic_edf_records(codes, one_of_each, load_config(), folder / "sessions")


def saved_files(folder):
    return sorted(path.name for path in folder.rglob("*") if path.is_file())


def test_creates_five_people_that_can_be_loaded_and_analysed(tmp_path):
    create(tmp_path)

    expected = [f"{code}_{kind}.edf" for code in CODES for kind in ("calibration", "session")]
    assert saved_files(tmp_path) == expected + ["true_answers.json"]
    cohort = ParticipantCohort.load(tmp_path / "answers" / "true_answers.json")
    assert [person.participant_id for person in cohort.participants] == CODES
    conditions = [person.condition for person in cohort.participants]
    assert set(conditions) == set(ParticipantCondition)
    assert conditions != list(ParticipantCondition)  # The order is mixed.

    pipeline = ParticipantAnalysisPipeline(load_config())
    for code in CODES:
        session, calibration = EDF.load_session(tmp_path / "sessions", code)
        result = pipeline.analyze(session, participant_id=code, recording_quality=True, calibration_recording=calibration)
        assert result.recognition.result is not None

    # The true answer must not be in any file name, header or picture note.
    for path in (tmp_path / "sessions").iterdir():
        file = edfio.read_edf(path)
        for text in (path.name, str(file.patient), str(file.recording), *(note.text for note in file.annotations)):
            validate_observable_text(text, field=path.name)


def test_nothing_changes_when_one_person_already_exists(tmp_path):
    (tmp_path / "sessions").mkdir()
    old_file = tmp_path / "sessions" / "P003_calibration.edf"
    old_file.write_text("old")

    with pytest.raises(FileExistsError, match="P003 already has files"):
        create(tmp_path)

    assert saved_files(tmp_path) == ["P003_calibration.edf"]
    assert old_file.read_text() == "old"


@pytest.mark.parametrize("bad_code", ["Participant 5", "P.5"])
def test_a_code_that_is_not_allowed_leaves_no_files(tmp_path, bad_code):
    with pytest.raises(ValueError):
        create(tmp_path, CODES[:4] + [bad_code])
    assert saved_files(tmp_path) == []
