"""Tests that start the demo program with a temporary folder and make the page's requests."""

import json
import shutil

import numpy as np
import pytest
from fastapi.testclient import TestClient

from imprint.config import load_config
from imprint.core.value_validation import validate_observable_text
from imprint.data.storage.edf import EDF
from imprint.demo.server import create_app
from imprint.evaluation.generate_edf_records import generate_synthetic_edf_records
from imprint.evaluation.ground_truth import ParticipantCondition
from imprint.processing.filtering import EEGFilter


@pytest.fixture(scope="module")
def sessions(tmp_path_factory):
    """Create two people once, because creating them is slow."""
    folder = tmp_path_factory.mktemp("storage") / "sessions"
    counts = {ParticipantCondition.KNOWING: 1, ParticipantCondition.INNOCENT: 1}
    generate_synthetic_edf_records(["P001", "P002"], counts, load_config(), folder)
    return folder


def open_demo(sessions_folder, page_folder=None):
    return TestClient(create_app(sessions_folder, page_folder or sessions_folder / "no-page"))


def test_lists_people_by_code(sessions, tmp_path):
    assert open_demo(sessions).get("/api/people").json() == {
        "people": [{"id": "P001", "code": "Participant 1"}, {"id": "P002", "code": "Participant 2"}]
    }
    assert open_demo(tmp_path / "empty").get("/api/people").json() == {"people": []}


def test_session_and_signals_match_the_stored_files(sessions):
    demo = open_demo(sessions)
    stored, _ = EDF.load_session(sessions, "P002")

    session = demo.get("/api/sessions/P002").json()
    pictures = session.pop("pictures")
    channels = session.pop("channels")
    assert session == {
        "id": "P002",
        "code": "Participant 2",
        "sampling_rate_hz": 250.0,
        "n_samples": stored.n_samples,
        "duration_s": stored.duration_s,
        "picture_duration_s": 0.3,
    }
    assert [channel["name"] for channel in channels] == list(stored.channel_names)
    assert [channel["role"] for channel in channels] == ["brain"] * 6 + ["eye"] * 2
    assert [channel["scale_uv"] for channel in channels] == [75] * 7 + [300]
    assert [picture["trial"] for picture in pictures] == list(range(1, 481))
    assert [picture["block"] for picture in pictures] == [block for block in (1, 2, 3, 4) for _ in range(120)]
    # The pictures are mixed: all 12 appear in the first block, and none twice in a row.
    shown = [picture["stimulus_id"] for picture in pictures]
    assert len(set(shown[:120])) == 12
    assert all(first != second for first, second in zip(shown, shown[1:]))
    for picture, event in zip(pictures, stored.events):
        assert picture["onset_s"] == pytest.approx(event.onset_time_s, abs=0.001)
        assert (picture["stimulus_id"], picture["picture_type"]) == (event.stimulus_id, event.label.value)

    reply = demo.get("/api/signals/P002")
    assert reply.headers["content-type"] == "application/octet-stream"
    assert len(reply.content) == len(channels) * stored.n_samples * 4
    values = np.frombuffer(reply.content, "<f4").reshape(len(channels), stored.n_samples)
    filtered = EEGFilter(load_config().filtering).transform(stored)
    np.testing.assert_allclose(values, filtered.data * 1_000_000, atol=0.001)


def test_no_reply_contains_a_true_answer(sessions):
    demo = open_demo(sessions)
    for path in ("/api/people", "/api/sessions/P001", "/api/sessions/P002"):
        validate_observable_text(demo.get(path).text, field=path)
    for path in ("/answers/true_answers.json", "/api/signals/..%2Fanswers%2Ftrue_answers"):
        assert demo.get(path).status_code == 404


def test_errors_are_messages_the_page_can_show(sessions, tmp_path):
    folder = tmp_path / "sessions"
    shutil.copytree(sessions, folder)
    (folder / "P001_calibration.edf").unlink()
    (folder / "P002_session.edf").write_text("broken")
    demo = open_demo(folder)

    for kind in ("sessions", "signals"):
        for person, status, message in (
            ("P999", 404, "No person has the id P999."),
            ("P001", 500, "P001_calibration.edf is missing."),
            ("P002", 500, "The files of P002 cannot be read."),
        ):
            reply = demo.get(f"/api/{kind}/{person}")
            assert (reply.status_code, json.loads(reply.text)) == (status, {"error": message})


def test_serves_the_built_page(sessions, tmp_path):
    (tmp_path / "index.html").write_text("the page")
    demo = open_demo(sessions, tmp_path)
    assert demo.get("/").text == "the page"
    assert len(demo.get("/api/people").json()["people"]) == 2
