"""Combined project tests: LOSO evaluation and pre-hardware Step 9."""

# ---------------------------------------------------------------------------
# Pre-hardware Step 9 pipeline tests
# ---------------------------------------------------------------------------

"""The eight main unit tests corresponding to pre-hardware guide UT-01–UT-08."""

import sys
from pathlib import Path

import numpy as np
import mne

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.loaders import bnci2014_008 as loader
from src.preprocessing import pipeline
from src.simulation.synthetic_p300 import DEFAULT_CHANNELS, generate_synthetic_p300


def _make_raw_with_events():
    """Small deterministic recording with the project's channels and markers."""
    sfreq = 256.0
    n_samples = int(8 * sfreq)
    rng = np.random.default_rng(17)
    eeg = rng.normal(0.0, 3e-6, size=(len(pipeline.EEG_CHANNELS), n_samples))
    target_stim = np.zeros(n_samples)
    flash_stim = np.zeros(n_samples)
    event_samples = [512, 768, 1024, 1280]
    event_codes = [1, 2, 1, 2]
    flash_codes = [1, 2, 3, 4]
    for sample, event_code, flash_code in zip(
        event_samples, event_codes, flash_codes
    ):
        target_stim[sample] = event_code
        flash_stim[sample] = flash_code

    info = mne.create_info(
        pipeline.EEG_CHANNELS + ["Target stim", "Flash stim"],
        sfreq,
        ch_types=["eeg"] * len(pipeline.EEG_CHANNELS) + ["stim", "stim"],
    )
    data = np.vstack([eeg, target_stim, flash_stim])
    return mne.io.RawArray(data, info, verbose=False)


def test_ut01_loader_returns_requested_subject_metadata_and_events(monkeypatch):
    raw = _make_raw_with_events()

    class FakeDataset:
        subject_list = [1]

        def get_data(self, subjects):
            assert subjects == [1]
            return {1: {"session": {"run": raw}}}

    monkeypatch.setattr(loader, "BNCI2014_008", FakeDataset)
    monkeypatch.setattr(loader.mne, "set_config", lambda *args, **kwargs: None)

    dataset, subject_data = loader.load_bnci2014_008(subjects=[1])
    loaded = subject_data[1]["session"]["run"]
    events = mne.find_events(loaded, stim_channel="Target stim", verbose=False)

    assert dataset.subject_list == [1]
    assert loaded.info["sfreq"] == 256.0
    assert len(loaded.ch_names) == 10
    assert events[:, 2].tolist() == [1, 2, 1, 2]


def test_ut02_filtering_keeps_expected_trial_count():
    epochs = pipeline.preprocess_eeg(_make_raw_with_events())

    assert len(epochs) == 4
    assert epochs.events[:, 2].tolist() == [1, 2, 1, 2]


def test_ut03_epoch_window_has_expected_sample_count():
    epochs = pipeline.preprocess_eeg(_make_raw_with_events())
    one_sample_seconds = 1.0 / epochs.info["sfreq"]

    # MNE snaps requested boundaries to the 256 Hz sample grid; ±200/800 ms
    # are not exact sample indices at this rate.
    assert abs(epochs.tmin - pipeline.TMIN) <= one_sample_seconds
    assert abs(epochs.tmax - pipeline.TMAX) <= one_sample_seconds
    assert len(epochs.times) == 257


def test_ut04_baseline_is_approximately_zero_after_correction():
    epochs = pipeline.preprocess_eeg(_make_raw_with_events())

    residual = pipeline._verify_baseline(epochs)
    assert residual <= 1e-10


def test_ut05_synthetic_target_has_positive_p300_window_difference():
    data, labels, times = generate_synthetic_p300(seed=42)
    assert DEFAULT_CHANNELS == (
        "Fz", "Cz", "Pz", "P3", "P4", "P7/T5", "P8/T6", "Fp1"
    )
    assert data.shape == (300, 8, 250)
    pz_index = DEFAULT_CHANNELS.index("Pz")
    window = (times >= 0.300) & (times <= 0.500)
    target = data[labels == 1, pz_index][:, window].mean()
    nontarget = data[labels == 0, pz_index][:, window].mean()

    assert target > nontarget
    assert target - nontarget > 2.0


def test_ut06_synthetic_no_p300_control_has_no_target_window_effect():
    data, labels, times = generate_synthetic_p300(
        seed=42,
        include_p300=False,
    )
    assert data.shape == (300, 8, 250)
    pz_index = DEFAULT_CHANNELS.index("Pz")
    window = (times >= 0.300) & (times <= 0.500)
    target = data[labels == 1, pz_index][:, window].mean()
    nontarget = data[labels == 0, pz_index][:, window].mean()

    assert abs(target - nontarget) < 1.0


def test_ut07_fixed_seed_reproduces_grouped_splits_and_fold_metrics(tmp_path):
    from scipy.io import savemat
    from src.evaluation.subject_dependent_5fold import assert_no_group_overlap
    from src.models.LDA_pipeline import EEGClassifier, EvaluationReporter
    from src.validation.epoch_splitting import EpochManager, get_block_ids

    # 35 trials of four epochs each, in the layout the splitter reads from a MAT file.
    trial_starts = np.arange(35) * 100
    mat_path = tmp_path / "A01.mat"
    savemat(mat_path, {"data": {"trial": trial_starts + 1}})  # MATLAB is one-based

    rng = np.random.default_rng(23)
    labels = np.tile([2, 1, 1, 1], 35)
    features = rng.normal(size=(len(labels), 8))
    features[labels == 2, 0] += 1.5

    class Epochs:
        def __init__(self, samples, codes, values):
            self.events = np.column_stack([samples, np.zeros_like(samples), codes])
            self.values = values

        def __len__(self):
            return len(self.events)

        def __getitem__(self, index):
            return Epochs(self.events[index, 0], self.events[index, 2], self.values[index])

    class KeepAll:
        def fit(self, epochs):
            return self

        def transform(self, epochs):
            return epochs, None

    class UseValues:
        def fit_transform(self, epochs):
            return epochs.values

        def transform(self, epochs):
            return epochs.values

    samples = np.repeat(trial_starts, 4) + np.tile([10, 20, 30, 40], 35)
    epochs = Epochs(samples, labels, features)
    groups = get_block_ids(mat_path, epochs)
    reporter = EvaluationReporter(tmp_path, tmp_path)

    def run_folds():
        splits = EpochManager().make_cv_splits(epochs, labels, mat_path, seed=42)
        metrics = []
        for train_idx, test_idx in splits:
            assert_no_group_overlap(groups, train_idx, test_idx)
            model = EEGClassifier(
                feature_extractor=UseValues(), artifact_rejection=KeepAll()
            ).fit(epochs[train_idx])
            probabilities = model.predict_proba(epochs[test_idx])
            predictions = np.where(probabilities >= 0.5, 2, 1)
            metrics.append(
                reporter.evaluate(labels[test_idx], predictions, probabilities)[0]
            )
        return splits, metrics

    first_splits, first_metrics = run_folds()
    second_splits, second_metrics = run_folds()

    assert len(first_splits) == 5
    for (train_a, test_a), (train_b, test_b) in zip(first_splits, second_splits):
        np.testing.assert_array_equal(train_a, train_b)
        np.testing.assert_array_equal(test_a, test_b)
    assert first_metrics == second_metrics


def test_ut08_loso_excludes_held_out_subject_and_reports_imbalance_metrics(monkeypatch):
    from src.evaluation import loso
    import pytest

    subjects = np.repeat([1, 2, 3], 8)
    labels = np.tile([1, 1, 2, 2], 6)

    class Epochs:
        def __init__(self, subject_ids, codes):
            self.subject_ids = subject_ids
            self.events = np.column_stack([subject_ids, subject_ids, codes])

        def __getitem__(self, index):
            return Epochs(self.subject_ids[index], self.events[index, 2])

    class FitSpy:
        def __init__(self):
            self.fitted_subject_sets = []
            self.predicted_subject_sets = []

        def fit(self, epochs):
            self.fitted_subject_sets.append(set(epochs.subject_ids.tolist()))
            return self

        def predict_proba(self, epochs):
            self.predicted_subject_sets.append(set(epochs.subject_ids.tolist()))
            self.last = epochs
            return np.full(len(epochs.subject_ids), 0.5)

        def get_last_transformed_epochs(self):
            return self.last

    runner = loso.LeaveOneOut()
    runner.model = spy = FitSpy()
    monkeypatch.setattr(
        runner, "load_all_subjects", lambda: (Epochs(subjects, labels), subjects)
    )
    monkeypatch.setattr(runner, "save_loso_results", lambda: None)  # keep real results
    runner.run()
    results = runner.folds_results

    assert len(results) == 3
    assert all({"roc_auc", "pr_auc", "balanced_accuracy"} <= row.keys() for row in results)
    assert len(spy.fitted_subject_sets) == 3  # one fit per fold; no tuning fit
    assert len(spy.predicted_subject_sets) == 3
    for row, train_seen, test_seen in zip(
        results, spy.fitted_subject_sets, spy.predicted_subject_sets
    ):
        held_out = row["held_out_subject"]
        assert train_seen == set(subjects.tolist()) - {held_out}
        assert test_seen == {held_out}

    fold = runner.make_loso_folds(subjects)[0]
    leaking_fold = dict(fold)
    leaking_fold["train_idx"] = np.append(fold["train_idx"], fold["test_idx"][0])
    with pytest.raises(loso.LeakageError):
        runner.assert_fold_integrity(leaking_fold, subjects)
