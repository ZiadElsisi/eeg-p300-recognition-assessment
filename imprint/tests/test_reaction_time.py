import json

import pytest

from imprint.analysis.reaction_time import (
    ReactionTimeEvent,
    ReactionTimeEventKind,
    EventLinkedReactionTime,
    ReactionTimeIssueKind,
    ReactionTimeLinkStatus,
    ReactionTimeTimingBasis,
    evaluate_initial_reaction_time_difference,
    evaluate_reaction_time_anomalies,
    evaluate_initial_reaction_time_difference,
    extract_event_linked_reaction_times,
)
from imprint.analysis.results import CheckStatus
from imprint.config import load_config
from imprint.data.erp_core.reaction_time import parse_erp_core_p3_events
from imprint.core import EventLabel


_HEADER = "onset\tduration\tsample\ttrial_type\tstim_file\tvalue\n"


def _parse(tmp_path, rows, participant_id="sub-001"):
    path = tmp_path / f"{participant_id}_task-P3_events.tsv"
    path.write_text(_HEADER + "".join(rows), encoding="utf-8")
    metadata = {
        "value": {
            "Levels": {
                str(code): description
                for code, description in {
                    11: "Stimulus onset - letter A",
                    12: "Stimulus onset - letter B",
                    22: "Stimulus onset - target letter B",
                    201: "Response - correct button press",
                    202: "Response - incorrect button press (error)",
                    999: "Other event marker",
                }.items()
            }
        }
    }
    (tmp_path / "task-P3_events.json").write_text(json.dumps(metadata), encoding="utf-8")
    return parse_erp_core_p3_events(path, participant_id=participant_id)


def _event(
    event_id, kind, onset, *, identity=None, correct=None, sample_index=None, issues=()
):
    return ReactionTimeEvent(
        participant_id="participant-1",
        event_id=event_id,
        event_kind=kind,
        onset_s=onset,
        duration_s=0.0,
        sample_index=sample_index,
        trial_type=kind.value,
        stimulus_identity=identity if kind is ReactionTimeEventKind.STIMULUS else None,
        response_identity=identity if kind is ReactionTimeEventKind.RESPONSE else None,
        response_correct=correct,
        raw_value=identity or "",
        issues=issues,
    )


def _matched_events(
    reaction_times_ms,
    *,
    participant_id="participant-1",
    correctness=None,
    categories=None,
):
    events = []
    for index, reaction_time_ms in enumerate(reaction_times_ms):
        onset = float(index * 2 + 1)
        events.append(ReactionTimeEvent(
            participant_id=participant_id,
            event_id=f"stim-{index}",
            event_kind=ReactionTimeEventKind.STIMULUS,
            onset_s=onset,
            duration_s=0.2,
            sample_index=index * 2000,
            trial_type="stimulus",
            stimulus_identity=f"stim-code-{index}",
            category=None if categories is None else categories[index],
        ))
        events.append(ReactionTimeEvent(
            participant_id=participant_id,
            event_id=f"resp-{index}",
            event_kind=ReactionTimeEventKind.RESPONSE,
            onset_s=onset + reaction_time_ms / 1000,
            duration_s=0.0,
            sample_index=index * 2000 + int(reaction_time_ms),
            trial_type="response",
            response_identity=f"response-{index}",
            response_correct=True if correctness is None else correctness[index],
        ))
    return extract_event_linked_reaction_times(tuple(events))


def test_erp_core_p3_tsv_preserves_event_identities_and_builds_candidate_rt(tmp_path):
    events = _parse(tmp_path, [
        "1.0000\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.4250\t0.0\t1425\tresponse\tn/a\t201\n",
        "2.0000\t0.2\t2000\tstimulus\tn/a\t22\n",
        "2.5500\t0.0\t2550\tresponse\tn/a\t202\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert events[0].participant_id == "sub-001"
    assert events[0].stimulus_identity == "11"
    assert events[1].response_identity == "201"
    assert events[1].response_correct is True
    assert events[3].response_identity == "202"
    assert events[3].response_correct is False
    assert [link.candidate_reaction_time_ms for link in extracted.links] == pytest.approx([425.0, 550.0])
    assert all(link.status is ReactionTimeLinkStatus.MATCHED for link in extracted.links)
    assert extracted.issues == ()


def test_response_before_first_stimulus_is_reported_as_unmatched(tmp_path):
    events = _parse(tmp_path, [
        "0.5\t0.0\t500\tresponse\tn/a\t201\n",
        "1.0\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t201\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.MATCHED
    unmatched = [issue for issue in extracted.issues if issue.kind is ReactionTimeIssueKind.UNMATCHED_RESPONSE]
    assert len(unmatched) == 1
    assert unmatched[0].event_ids == (events[0].event_id,)


def test_missing_final_response_is_not_reported_as_negative_or_zero_rt(tmp_path):
    events = _parse(tmp_path, ["1.0\t0.2\t1000\tstimulus\tn/a\t11\n"])

    extracted = extract_event_linked_reaction_times(events)

    assert len(extracted.links) == 1
    assert extracted.links[0].status is ReactionTimeLinkStatus.MISSING_RESPONSE
    assert extracted.links[0].candidate_reaction_time_ms is None


def test_multiple_responses_for_one_stimulus_are_not_paired_silently(tmp_path):
    events = _parse(tmp_path, [
        "1.0\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.3\t0.0\t1300\tresponse\tn/a\t201\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t202\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.MULTIPLE_RESPONSES
    assert len(extracted.links[0].response_events) == 2
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert any(issue.kind is ReactionTimeIssueKind.AMBIGUOUS_PAIRING for issue in extracted.issues)


def test_response_after_multiple_pending_stimuli_is_ambiguous(tmp_path):
    events = _parse(tmp_path, [
        "1.0\t0.2\t1000\tstimulus\tn/a\t11\n",
        "2.0\t0.2\t2000\tstimulus\tn/a\t12\n",
        "2.4\t0.0\t2400\tresponse\tn/a\t201\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert [link.status for link in extracted.links] == [
        ReactionTimeLinkStatus.AMBIGUOUS,
        ReactionTimeLinkStatus.AMBIGUOUS,
    ]
    assert all(link.candidate_reaction_time_ms is None for link in extracted.links)


@pytest.mark.parametrize("invalid_onset", ["", "not-a-time", "nan", "inf", "-0.1"])
def test_invalid_timestamps_are_retained_and_candidate_is_withheld(tmp_path, invalid_onset):
    events = _parse(tmp_path, [
        f"{invalid_onset}\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t201\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert events[0].onset_s is None
    assert any("timestamp" in issue for issue in events[0].issues)
    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_TIMESTAMP
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert any(issue.kind is ReactionTimeIssueKind.INVALID_TIMESTAMP for issue in extracted.issues)


def test_response_timestamp_before_stimulus_is_invalid_not_negative_rt():
    extracted = extract_event_linked_reaction_times((
        _event("stim-1", ReactionTimeEventKind.STIMULUS, 2.0, identity="11"),
        _event("resp-1", ReactionTimeEventKind.RESPONSE, 1.9, identity="201", correct=True),
    ))

    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_TIMESTAMP
    assert extracted.links[0].candidate_reaction_time_ms is None


def test_timestamp_order_regression_is_reported_and_invalidates_affected_pair():
    events = (
        _event("stim-1", ReactionTimeEventKind.STIMULUS, 2.0, identity="11"),
        _event("resp-1", ReactionTimeEventKind.RESPONSE, 1.9, identity="201", correct=True),
        _event("stim-2", ReactionTimeEventKind.STIMULUS, 3.0, identity="12"),
        _event("resp-2", ReactionTimeEventKind.RESPONSE, 3.4, identity="201", correct=True),
    )

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_TIMESTAMP
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert extracted.links[1].status is ReactionTimeLinkStatus.MATCHED
    assert any(issue.kind is ReactionTimeIssueKind.NON_CHRONOLOGICAL_EVENT for issue in extracted.issues)


def test_sample_index_order_regression_is_reported_and_candidate_withheld():
    stimulus = ReactionTimeEvent(
        participant_id="participant-1", event_id="stim", event_kind=ReactionTimeEventKind.STIMULUS,
        onset_s=1.0, duration_s=0.2, sample_index=100, trial_type="stimulus", stimulus_identity="11",
    )
    response = ReactionTimeEvent(
        participant_id="participant-1", event_id="response", event_kind=ReactionTimeEventKind.RESPONSE,
        onset_s=1.4, duration_s=0.0, sample_index=90, trial_type="response", response_identity="201",
    )

    extracted = extract_event_linked_reaction_times((stimulus, response))

    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_TIMESTAMP
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert any(issue.kind is ReactionTimeIssueKind.NON_CHRONOLOGICAL_EVENT for issue in extracted.issues)


def test_equal_stimulus_and_response_timestamps_do_not_create_zero_rt():
    extracted = extract_event_linked_reaction_times((
        _event("stim", ReactionTimeEventKind.STIMULUS, 1.0, identity="11"),
        _event("response", ReactionTimeEventKind.RESPONSE, 1.0, identity="201", correct=True),
    ))

    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_TIMESTAMP
    assert extracted.links[0].candidate_reaction_time_ms is None


def test_empty_event_input_is_reported_as_empty_extraction():
    extracted = extract_event_linked_reaction_times(())
    assert extracted.events == ()
    assert extracted.links == ()
    assert extracted.issues == ()


def test_unknown_event_between_stimulus_and_response_makes_pair_ambiguous(tmp_path):
    events = _parse(tmp_path, [
        "1.0\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.2\t0.0\t1200\tother_marker\tn/a\t999\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t201\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.AMBIGUOUS
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert any(issue.kind is ReactionTimeIssueKind.UNMATCHED_EVENT for issue in extracted.issues)


def test_multiple_responses_in_final_stimulus_interval_are_ambiguous(tmp_path):
    events = _parse(tmp_path, [
        "1.0\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t201\n",
        "1.5\t0.0\t1500\tresponse\tn/a\t202\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.MULTIPLE_RESPONSES
    assert any(issue.kind is ReactionTimeIssueKind.AMBIGUOUS_PAIRING for issue in extracted.issues)


def test_input_must_not_mix_participants_or_duplicate_event_ids():
    stimulus = _event("same", ReactionTimeEventKind.STIMULUS, 1.0, identity="11")
    response = _event("same", ReactionTimeEventKind.RESPONSE, 1.4, identity="201", correct=True)

    with pytest.raises(ValueError, match="event IDs must be unique"):
        extract_event_linked_reaction_times((stimulus, response))

    other_participant = ReactionTimeEvent(
        participant_id="participant-2",
        event_id="response-2",
        event_kind=ReactionTimeEventKind.RESPONSE,
        onset_s=1.4,
        duration_s=0.0,
        sample_index=None,
        trial_type="response",
        response_identity="201",
        response_correct=True,
    )
    with pytest.raises(ValueError, match="one participant"):
        extract_event_linked_reaction_times((stimulus, other_participant))


def test_erp_core_adapter_rejects_missing_required_columns(tmp_path):
    path = tmp_path / "bad.tsv"
    path.write_text("onset\ttrial_type\n1.0\tstimulus\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing columns"):
        parse_erp_core_p3_events(path, participant_id="sub-001")


def test_erp_core_adapter_uses_event_metadata_for_correctness_not_hardcoded_codes(tmp_path):
    path = tmp_path / "custom_events.tsv"
    path.write_text(_HEADER + "1.0\t0.2\t1000\tstimulus\tn/a\tS\n1.4\t0.0\t1400\tresponse\tn/a\tR_OK\n", encoding="utf-8")
    metadata_path = tmp_path / "custom_events.json"
    metadata_path.write_text(json.dumps({"value": {"Levels": {
        "S": "Stimulus onset - item S",
        "R_OK": "Response - correct button press",
    }}}), encoding="utf-8")

    events = parse_erp_core_p3_events(
        path, participant_id="custom-participant", event_metadata_json=metadata_path
    )
    extracted = extract_event_linked_reaction_times(events)

    assert events[1].response_correct is True
    assert extracted.links[0].status is ReactionTimeLinkStatus.MATCHED
    assert extracted.links[0].candidate_reaction_time_ms == pytest.approx(400.0)


def test_unknown_response_code_keeps_rt_candidate_but_records_unknown_correctness(tmp_path):
    events = _parse(tmp_path, [
        "1.0\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t9999\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert events[1].response_correct is None
    assert extracted.links[0].status is ReactionTimeLinkStatus.MATCHED
    assert any(issue.kind is ReactionTimeIssueKind.UNKNOWN_RESPONSE_CODE for issue in extracted.issues)


def test_incomplete_stimulus_identity_is_reported_without_losing_valid_timing(tmp_path):
    events = _parse(tmp_path, [
        "1.0\t0.2\t1000\tstimulus\tn/a\tn/a\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t201\n",
    ])

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.MATCHED
    assert extracted.links[0].candidate_reaction_time_ms == pytest.approx(400.0)
    assert any(issue.kind is ReactionTimeIssueKind.INVALID_METADATA for issue in extracted.issues)


def test_conflicting_row_type_and_event_metadata_invalidates_candidate(tmp_path):
    _parse(tmp_path, [
        "1.0\t0.2\t1000\tstimulus\tn/a\t11\n",
        "1.4\t0.0\t1400\tresponse\tn/a\t201\n",
    ])
    (tmp_path / "task-P3_events.json").write_text(json.dumps({"value": {"Levels": {
        "11": "Stimulus onset - letter A",
        "201": "Stimulus onset - conflicting metadata",
    }}}), encoding="utf-8")
    events = parse_erp_core_p3_events(
        tmp_path / "sub-001_task-P3_events.tsv", participant_id="sub-001"
    )

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_METADATA
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert any(issue.kind is ReactionTimeIssueKind.INVALID_METADATA for issue in extracted.issues)


@pytest.mark.parametrize("values", [[], [300.0, 310.0]])
def test_anomaly_check_returns_insufficient_data_for_too_few_candidates(values):
    result = evaluate_reaction_time_anomalies(
        _matched_events(values), config=load_config()
    )

    assert result.check.status is CheckStatus.INSUFFICIENT_DATA
    assert result.check.passed is False
    assert result.anomaly_proportion is None


def test_anomaly_check_passes_for_regular_values_and_is_reproducible():
    extraction = _matched_events([300, 310, 320, 330, 340, 350])

    first = evaluate_reaction_time_anomalies(extraction, config=load_config())
    second = evaluate_reaction_time_anomalies(extraction, config=load_config())

    assert first == second
    assert first.check.status is CheckStatus.PASSED
    assert first.anomalies == ()
    assert first.valid_candidate_count == 6
    assert first.anomaly_proportion == 0.0


def test_anomaly_check_flags_extreme_values_and_reports_candidate_identity():
    extraction = _matched_events([10, 300, 310, 320, 330, 340, 2000])

    result = evaluate_reaction_time_anomalies(extraction, config=load_config())

    assert result.check.status is CheckStatus.DETECTED
    assert result.check.passed is False
    assert result.valid_candidate_count == 7
    assert len(result.valid_candidate_links) == 7
    assert len(result.anomalies) >= 1
    assert all(candidate.stimulus_event_id and candidate.response_event_id for candidate in result.anomalies)
    assert all(abs(candidate.modified_z_score) > result.check.threshold for candidate in result.anomalies)


def test_anomaly_cutoff_is_read_from_injected_validated_config():
    extraction = _matched_events([300, 310, 320, 330, 340, 1000])
    config = load_config(overrides={
        "additional_deception_checks": {"reaction_time_anomaly_modified_z_cutoff": 100.0}
    })

    result = evaluate_reaction_time_anomalies(extraction, config=config)

    assert result.check.threshold == 100.0
    assert result.check.status is CheckStatus.PASSED


def _categorized_events(probe_rts, irrelevant_rts, *, target_rts=(), participant_id="participant-1"):
    rts = [*probe_rts, *irrelevant_rts, *target_rts]
    categories = (
        [EventLabel.PROBE] * len(probe_rts)
        + [EventLabel.IRRELEVANCE] * len(irrelevant_rts)
        + [EventLabel.TARGET] * len(target_rts)
    )
    return _matched_events(rts, participant_id=participant_id, categories=categories)


@pytest.mark.parametrize(
    "probe,irrelevant,expected_status,expected_abs",
    [
        ([350, 350, 350], [301, 301, 301], CheckStatus.PASSED, 49.0),
        ([350, 350, 350], [300, 300, 300], CheckStatus.PASSED, 50.0),
        ([351, 351, 351], [300, 300, 300], CheckStatus.DETECTED, 51.0),
    ],
)
def test_initial_difference_uses_strict_absolute_50_ms_rule(probe, irrelevant, expected_status, expected_abs):
    config = load_config()
    extraction = _categorized_events(probe, irrelevant)

    result = evaluate_initial_reaction_time_difference(
        extraction, config=config, participant_id="participant-1"
    )

    assert result.check.status is expected_status
    assert result.check.measured_value == pytest.approx(expected_abs)
    assert result.absolute_difference_ms == pytest.approx(expected_abs)
    assert result.threshold_ms == pytest.approx(50.0)


def test_initial_difference_uses_first_unique_correct_pair_medians_and_excludes_target():
    extraction = _categorized_events(
        [300, 500, 400], [350, 450, 550], target_rts=[900, 950]
    )
    result = evaluate_initial_reaction_time_difference(
        extraction, config=load_config(), participant_id="participant-1"
    )

    assert result.probe_median_rt_ms == pytest.approx(400.0)
    assert result.irrelevance_median_rt_ms == pytest.approx(450.0)
    assert result.signed_difference_ms == pytest.approx(-50.0)
    assert result.absolute_difference_ms == pytest.approx(50.0)
    assert len(result.probe_links) == 3
    assert len(result.irrelevance_links) == 3
    assert sum("Target" in item.reason for item in result.excluded_links) == 2


def test_initial_difference_excludes_incorrect_and_unknown_correctness_auditably():
    events = _categorized_events([300, 310, 320], [300, 310, 320])
    altered = list(events.events)
    # Each consecutive stimulus/response pair is a distinct trial.
    altered[1] = ReactionTimeEvent(**{**altered[1].__dict__, "response_correct": False})
    altered[3] = ReactionTimeEvent(**{**altered[3].__dict__, "response_correct": False})
    altered[9] = ReactionTimeEvent(**{**altered[9].__dict__, "response_correct": None})
    extraction = extract_event_linked_reaction_times(tuple(altered))

    result = evaluate_initial_reaction_time_difference(
        extraction, config=load_config(overrides={
            "countermeasure": {"reaction_time_difference_minimum_valid_trials": 2}
        }), participant_id="participant-1"
    )

    assert result.check.status is CheckStatus.INSUFFICIENT_DATA
    assert len(result.probe_links) == 1
    assert len(result.irrelevance_links) == 2
    assert any("incorrect" in item.reason for item in result.excluded_links)
    assert any("unknown" in item.reason for item in result.excluded_links)


def test_initial_difference_reports_invalid_pairing_and_insufficient_category():
    extraction = _categorized_events([300, 310, 320], [300])
    result = evaluate_initial_reaction_time_difference(
        extraction, config=load_config(), participant_id="participant-1"
    )

    assert result.check.status is CheckStatus.INSUFFICIENT_DATA
    assert "Irrelevance has 1" in result.check.reason
    assert result.probe_median_rt_ms is None


@pytest.mark.skip(reason="Reaction-time checks are not connected to recognition.")
def test_initial_difference_requires_caller_identity_when_integrated_with_p300():
    extraction = _categorized_events([300, 310, 320], [300, 310, 320])
    result = evaluate_initial_reaction_time_difference(
        extraction,
        config=load_config(),
        require_participant_identity=True,
    )

    assert result.check.status is CheckStatus.CONFIGURATION_UNRESOLVED
    assert result.absolute_difference_ms is None


def test_initial_difference_never_pools_participants():
    other_participant = _categorized_events(
        [800, 810, 820], [800, 810, 820], participant_id="participant-2"
    )

    result = evaluate_initial_reaction_time_difference(
        other_participant, config=load_config(), participant_id="participant-1"
    )

    assert result.check.status is CheckStatus.CONFIGURATION_UNRESOLVED
    assert result.absolute_difference_ms is None
    assert "does not match requested participant" in result.check.reason


def test_anomaly_check_excludes_but_reports_ambiguous_links():
    valid = list(_matched_events([300, 310, 320, 330]).events)
    valid.extend((
        _event("ambiguous-stim", ReactionTimeEventKind.STIMULUS, 20.0, identity="11"),
        _event("ambiguous-response-a", ReactionTimeEventKind.RESPONSE, 20.3, identity="201", correct=True),
        _event("ambiguous-response-b", ReactionTimeEventKind.RESPONSE, 20.4, identity="202", correct=False),
    ))
    extraction = extract_event_linked_reaction_times(tuple(valid))

    result = evaluate_reaction_time_anomalies(extraction, config=load_config())

    assert result.valid_candidate_count == 4
    assert len(result.excluded_links) == 1
    assert result.excluded_links[0].status is ReactionTimeLinkStatus.MULTIPLE_RESPONSES
    assert result.issues


def test_nonfinite_candidate_time_is_rejected_at_model_boundary():
    with pytest.raises(ValueError, match="finite positive duration"):
        EventLinkedReactionTime(
            participant_id="participant-1",
            stimulus_event=_event("stim", ReactionTimeEventKind.STIMULUS, 1.0, identity="11"),
            response_events=(_event("response", ReactionTimeEventKind.RESPONSE, 1.2, identity="R"),),
            status=ReactionTimeLinkStatus.MATCHED,
            candidate_reaction_time_ms=float("inf"),
            reason="invalid candidate",
        )


def test_non_tuple_event_input_is_rejected_explicitly():
    with pytest.raises(TypeError, match="tuple of ReactionTimeEvent"):
        extract_event_linked_reaction_times([])  # type: ignore[arg-type]


def test_sample_indices_can_supply_rt_only_with_explicit_sampling_frequency():
    events = (
        _event("stim", ReactionTimeEventKind.STIMULUS, None, identity="stim", sample_index=100),
        _event("response", ReactionTimeEventKind.RESPONSE, None, identity="button", sample_index=350),
    )

    extracted = extract_event_linked_reaction_times(events, sampling_frequency_hz=500.0)

    link = extracted.links[0]
    assert link.stimulus_event is not None
    assert link.status is ReactionTimeLinkStatus.MATCHED
    assert link.candidate_reaction_time_ms == pytest.approx(500.0)
    assert link.timing_basis is ReactionTimeTimingBasis.SAMPLE_INDICES
    assert link.stimulus_event.sample_index == 100
    assert link.response_events[0].sample_index == 350
    assert any(issue.kind is ReactionTimeIssueKind.TIMESTAMP_UNAVAILABLE for issue in extracted.issues)
    assert not any(issue.kind is ReactionTimeIssueKind.INVALID_TIMESTAMP for issue in extracted.issues)


def test_sample_only_events_without_frequency_are_invalid_and_auditable():
    events = (
        _event("stim", ReactionTimeEventKind.STIMULUS, None, identity="stim", sample_index=100),
        _event("response", ReactionTimeEventKind.RESPONSE, None, identity="button", sample_index=350),
    )

    extracted = extract_event_linked_reaction_times(events)

    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_TIMESTAMP
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert "explicit sampling frequency" in extracted.links[0].reason


def test_sample_index_candidate_is_rejected_when_response_sample_precedes_stimulus():
    events = (
        _event("stim", ReactionTimeEventKind.STIMULUS, None, identity="stim", sample_index=350),
        _event("response", ReactionTimeEventKind.RESPONSE, None, identity="button", sample_index=100),
    )

    extracted = extract_event_linked_reaction_times(events, sampling_frequency_hz=500.0)

    assert extracted.links[0].status is ReactionTimeLinkStatus.INVALID_TIMESTAMP
    assert extracted.links[0].candidate_reaction_time_ms is None
    assert any(issue.kind is ReactionTimeIssueKind.NON_CHRONOLOGICAL_EVENT for issue in extracted.issues)


def test_anomaly_screen_retains_sample_timing_basis_for_sample_only_candidates():
    events = []
    for index, rt_ms in enumerate([300, 310, 320, 2000]):
        stim_sample = index * 5000
        events.extend((
            _event(
                f"stim-{index}", ReactionTimeEventKind.STIMULUS, None,
                identity="stim", sample_index=stim_sample,
            ),
            _event(
                f"response-{index}", ReactionTimeEventKind.RESPONSE, None,
                identity="button", correct=True,
                sample_index=stim_sample + rt_ms,
            ),
        ))

    extracted = extract_event_linked_reaction_times(
        tuple(events), sampling_frequency_hz=1000.0
    )
    result = evaluate_reaction_time_anomalies(extracted, config=load_config())

    assert result.valid_candidate_count == 4
    assert result.scored_candidates
    assert all(
        candidate.timing_basis is ReactionTimeTimingBasis.SAMPLE_INDICES
        for candidate in result.scored_candidates
    )
    assert all(candidate.stimulus_onset_s is None for candidate in result.scored_candidates)


def test_anomaly_policy_includes_errors_by_default_and_reports_correctness():
    extraction = _matched_events(
        [300, 310, 320, 330, 340], correctness=[True, False, None, True, False]
    )

    result = evaluate_reaction_time_anomalies(extraction, config=load_config())

    assert result.response_policy == "include_all"
    assert result.valid_candidate_count == 5
    assert len(result.scored_candidates) == 5
    assert [candidate.response_correct for candidate in result.scored_candidates] == [
        True, False, None, True, False
    ]


def test_correct_only_policy_excludes_incorrect_and_unknown_correctness_explicitly():
    extraction = _matched_events(
        [10, 300, 310, 320, 900, 1000],
        correctness=[True, True, True, True, False, None],
    )
    config = load_config(overrides={
        "additional_deception_checks": {
            "reaction_time_anomaly_response_policy": "correct_only",
        }
    })

    result = evaluate_reaction_time_anomalies(extraction, config=config)

    assert result.response_policy == "correct_only"
    assert result.valid_candidate_count == 6
    assert len(result.scored_candidates) == 4
    assert len(result.response_policy_excluded_links) == 2
    assert [link.response_events[0].response_correct for link in result.response_policy_excluded_links] == [
        False, None
    ]


def test_configured_minimum_applies_after_response_policy_filtering():
    extraction = _matched_events(
        [300, 310, 320, 330], correctness=[True, True, False, None]
    )
    config = load_config(overrides={
        "additional_deception_checks": {
            "reaction_time_anomaly_minimum_valid_trials": 3,
            "reaction_time_anomaly_response_policy": "correct_only",
        }
    })

    result = evaluate_reaction_time_anomalies(extraction, config=config)

    assert result.check.status is CheckStatus.INSUFFICIENT_DATA
    assert result.valid_candidate_count == 4
    assert len(result.response_policy_excluded_links) == 2
    assert result.anomaly_proportion is None


def test_zero_log_rt_mad_is_insufficient_not_a_detection():
    result = evaluate_reaction_time_anomalies(
        _matched_events([300, 300, 300, 300]), config=load_config()
    )

    assert result.check.status is CheckStatus.INSUFFICIENT_DATA
    assert result.anomalies == ()
    assert result.anomaly_proportion is None


@pytest.mark.parametrize("sampling_frequency_hz", [0, -1, float("nan"), float("inf"), True])
def test_sample_fallback_requires_a_finite_positive_sampling_frequency(sampling_frequency_hz):
    events = (
        _event("stim", ReactionTimeEventKind.STIMULUS, None, identity="stim", sample_index=100),
        _event("response", ReactionTimeEventKind.RESPONSE, None, identity="button", sample_index=350),
    )

    with pytest.raises(ValueError, match="sampling_frequency_hz must be finite and positive"):
        extract_event_linked_reaction_times(events, sampling_frequency_hz=sampling_frequency_hz)
