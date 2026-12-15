"""ERP CORE adapter tests using a small synthetic BIDS fixture."""

import csv
import json

import numpy as np
import pytest
from scipy.io import savemat

from imprint.core import EventLabel
from imprint.analysis.blink import detect_event_locked_blinks
from imprint.analysis.pipeline import ParticipantAnalysisPipeline
from imprint.config import load_config
from imprint.data.erp_core import ERPCoreEventSelection, ERPCoreSource, ERPCoreStimulusLabel, RawEEG
from imprint.data.erp_core.source import DatasetMismatchError, ERPCoreSourceError, read_raw_with_scipy
from imprint.data.erp_core.source import EXPECTED_CHANNELS


def make_dataset(root):
    participant = "sub-001"
    eeg_dir = root / participant / "eeg"
    eeg_dir.mkdir(parents=True)
    (root / "dataset_description.json").write_text(
        json.dumps({"Name": "ERP CORE fixture", "Version": "1.1.1"}), encoding="utf-8"
    )
    (eeg_dir / f"{participant}_task-P3_eeg.set").write_text("fixture", encoding="utf-8")
    n_samples = 110_000
    sidecar = {
        "SamplingFrequency": 1024,
        "EEGChannelCount": 30,
        "EOGChannelCount": 3,
        "RecordingDuration": n_samples / 1024,
    }
    (eeg_dir / f"{participant}_task-P3_eeg.json").write_text(json.dumps(sidecar), encoding="utf-8")
    with (eeg_dir / f"{participant}_task-P3_channels.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(("name", "type", "units"))
        writer.writerows((name, role, "microV") for name, role in EXPECTED_CHANNELS)

    rows = []
    annotations = []
    event_number = 0
    for block in "12345":
        for _ in range(8):
            for presented in "12345":
                code = f"{block}{presented}"
                sample = 1_000 + event_number * 512
                rows.append({
                    "onset": f"{(sample - 1) / 1024:.6f}",
                    "duration": "0.2",
                    "sample": str(sample),
                    "trial_type": "stimulus",
                    "stim_file": "n/a",
                    "value": code,
                })
                annotations.append((code, sample - 1))
                if event_number < 200:
                    response_sample = sample + 128
                    response_code = "201" if event_number % 2 == 0 else "202"
                    rows.append({
                        "onset": f"{(response_sample - 1) / 1024:.6f}",
                        "duration": "0.0",
                        "sample": str(response_sample),
                        "trial_type": "response",
                        "stim_file": "n/a",
                        "value": response_code,
                    })
                    annotations.append((response_code, response_sample - 1))
                event_number += 1
    for extra in range(2):
        sample = 105_000 + extra * 128
        rows.append({
            "onset": f"{(sample - 1) / 1024:.6f}",
            "duration": "0.0",
            "sample": str(sample),
            "trial_type": "response",
            "stim_file": "n/a",
            "value": "201",
        })
        annotations.append(("201", sample - 1))

    with (eeg_dir / f"{participant}_task-P3_events.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    def raw_reader(_path):
        return RawEEG(
            np.zeros((len(EXPECTED_CHANNELS), n_samples), dtype=np.float64),
            1024.0,
            tuple(name for name, _ in EXPECTED_CHANNELS),
            tuple(annotations),
        )

    return raw_reader, rows


def test_all_source_stimuli_preserve_erp_core_labels_codes_and_metadata(tmp_path):
    raw_reader, source_rows = make_dataset(tmp_path)
    source = ERPCoreSource(
        tmp_path,
        "sub-001",
        event_selection=ERPCoreEventSelection.ALL_STIMULI,
        raw_reader=raw_reader,
    )
    stimuli = source.load_source_stimuli()

    assert len(stimuli) == 200
    assert sum(event.label is ERPCoreStimulusLabel.TARGET for event in stimuli) == 40
    assert sum(event.label is ERPCoreStimulusLabel.NON_TARGET for event in stimuli) == 160
    assert all(not isinstance(event.label, EventLabel) for event in stimuli)
    assert len({event.trial_id for event in stimuli}) == 200
    assert len({event.sample_index for event in stimuli}) == 200
    assert all(event.event_code in {str(code) for code in range(11, 56) if code // 10 != 0} for event in stimuli)
    assert all(dict(event.metadata)["trial_type"] == "stimulus" for event in stimuli)
    assert all(dict(event.metadata)["value"] == event.event_code for event in stimuli)
    assert all(dict(event.metadata)["duration"] == "0.2" for event in stimuli)
    assert len(source_rows) == 402  # 200 stimuli + 202 response rows


def test_target_only_selection_remains_backward_compatible(tmp_path):
    raw_reader, _ = make_dataset(tmp_path)
    recording = ERPCoreSource(tmp_path, "sub-001", raw_reader=raw_reader).load()
    all_stimuli = ERPCoreSource(
        tmp_path, "sub-001", raw_reader=raw_reader
    ).load_source_stimuli()

    assert len(recording.events) == 40
    assert all(event.label is EventLabel.TARGET for event in recording.events)
    assert recording.metadata["signal"]["eog_blink_channel_names"] == ("VEOG_lower", "FP2")
    assert tuple(event.sample_index for event in recording.events) == tuple(
        event.sample_index for event in all_stimuli
        if event.label is ERPCoreStimulusLabel.TARGET
    )
    blink_result = detect_event_locked_blinks(recording, config=load_config())
    assert len(blink_result.event_results) == 40


def test_all_erp_core_stimuli_reach_task23_with_source_labels_metadata_and_duration(tmp_path):
    raw_reader, _ = make_dataset(tmp_path)
    source = ERPCoreSource(tmp_path, "sub-001", raw_reader=raw_reader)
    recording = source.load()
    stimuli = source.load_source_stimuli()
    config = load_config()

    result = ParticipantAnalysisPipeline(config).run_erp_core_blink_detection(recording, stimuli)

    assert config.session.picture_duration_ms == 300.0
    assert len(result.event_results) == 200
    assert tuple(item.event for item in result.event_results) == stimuli
    assert sum(item.event.label is ERPCoreStimulusLabel.TARGET for item in result.event_results) == 40
    assert sum(item.event.label is ERPCoreStimulusLabel.NON_TARGET for item in result.event_results) == 160
    assert all(dict(item.event.metadata)["trial_type"] == "stimulus" for item in result.event_results)
    assert tuple(item.event.sample_index for item in result.event_results) == tuple(
        sorted(item.event.sample_index for item in result.event_results)
    )
    assert {item.detection_interval_ms for item in result.event_results} == {200.0}
    assert result.blink_positive_epochs == 0
    assert result.blink_negative_epochs == 200
    assert result.unusable_epochs == 0
    assert result.windows_evaluated == 1000


def test_all_source_stimuli_cannot_be_loaded_as_imprint_recording_events(tmp_path):
    raw_reader, _ = make_dataset(tmp_path)
    source = ERPCoreSource(
        tmp_path,
        "sub-001",
        event_selection=ERPCoreEventSelection.ALL_STIMULI,
        raw_reader=raw_reader,
    )
    assert len(source.load_source_stimuli()) == 200
    with pytest.raises(ERPCoreSourceError, match="use load_source_stimuli"):
        source.load()


def test_duplicate_source_event_rows_are_rejected(tmp_path):
    raw_reader, rows = make_dataset(tmp_path)
    events_path = tmp_path / "sub-001" / "eeg" / "sub-001_task-P3_events.tsv"
    with events_path.open("a", newline="", encoding="utf-8") as stream:
        csv.DictWriter(stream, fieldnames=tuple(rows[0]), delimiter="\t").writerow(rows[0])

    with pytest.raises(DatasetMismatchError, match="duplicate code/sample rows"):
        ERPCoreSource(
            tmp_path,
            "sub-001",
            event_selection=ERPCoreEventSelection.ALL_STIMULI,
            raw_reader=raw_reader,
        ).load_source_stimuli()


def test_missing_p3_stimulus_is_rejected_instead_of_silently_omitted(tmp_path):
    raw_reader, rows = make_dataset(tmp_path)
    events_path = tmp_path / "sub-001" / "eeg" / "sub-001_task-P3_events.tsv"
    rows.remove(next(row for row in rows if row["trial_type"] == "stimulus"))
    with events_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(DatasetMismatchError, match="expected 40 Target and 160 Non-target"):
        ERPCoreSource(
            tmp_path,
            "sub-001",
            event_selection=ERPCoreEventSelection.ALL_STIMULI,
            raw_reader=raw_reader,
        ).load_source_stimuli()


def test_scipy_eeglab_reader_converts_declared_microvolts_to_volts_once(tmp_path):
    set_path = tmp_path / "sub-001_task-P3_eeg.set"
    data_path = tmp_path / "sub-001_task-P3_eeg.fdt"
    samples_microvolts = np.array([[100.0, 130.0], [10.0, -10.0]], dtype=np.float32)
    samples_microvolts.ravel(order="F").tofile(data_path)
    savemat(set_path, {
        "EEG": {
            "nbchan": 2,
            "pnts": 2,
            "srate": 1024.0,
            "datfile": data_path.name,
            "chanlocs": [{"labels": "VEOG_lower"}, {"labels": "FP2"}],
            "event": [{"type": "11", "latency": 1.0}],
        }
    })

    raw = read_raw_with_scipy(set_path)

    assert raw.sampling_rate_hz == 1024.0
    assert raw.channel_names == ("VEOG_lower", "FP2")
    assert raw.annotations == (("11", 0),)
    np.testing.assert_allclose(raw.data, samples_microvolts.astype(np.float64) * 1e-6)
    assert np.max(np.abs(raw.data)) == pytest.approx(130e-6)
