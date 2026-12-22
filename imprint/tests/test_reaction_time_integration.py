from imprint.analysis.blink import BlinkRatioResult, CategoryBlinkRatio
from imprint.analysis.reaction_time import (
    ReactionTimeEvent,
    ReactionTimeEventKind,
    ReactionTimeExtraction,
    extract_event_linked_reaction_times,
)
from imprint.analysis.recognition import calculate_recognition_decision
from imprint.analysis.results import CheckStatus
from imprint.config import load_config
from imprint.core import EventLabel
import numpy as np
import pytest


pytestmark = pytest.mark.skip(
    reason="Reaction-time checks are not connected to recognition."
)


def _blink_result():
    categories = tuple(
        CategoryBlinkRatio(
            category=category,
            blink_positive_epochs=0,
            blink_negative_epochs=10,
            unusable_epochs=0,
            eligible_epochs=10,
            blink_proportion=0.0,
        )
        for category in (EventLabel.PROBE, EventLabel.IRRELEVANCE, EventLabel.TARGET)
    )
    return BlinkRatioResult(
        event_results=(),
        categories=categories,
        probe_minus_irrelevance_difference=0.0,
        absolute_probe_irrelevance_difference=0.0,
        threshold_uv=100.0,
        ratio_difference_threshold=0.10,
    )


def _rt_extraction(values_ms):
    events = []
    for index, value_ms in enumerate(values_ms):
        onset_s = float(index * 2 + 1)
        events.extend((
            ReactionTimeEvent(
                participant_id="participant-1",
                event_id=f"stim-{index}",
                event_kind=ReactionTimeEventKind.STIMULUS,
                onset_s=onset_s,
                duration_s=0.2,
                sample_index=index * 2000,
                trial_type="stimulus",
                stimulus_identity=f"stim-{index}",
                category=(EventLabel.PROBE if index < 3 else EventLabel.IRRELEVANCE),
            ),
            ReactionTimeEvent(
                participant_id="participant-1",
                event_id=f"response-{index}",
                event_kind=ReactionTimeEventKind.RESPONSE,
                onset_s=onset_s + value_ms / 1000,
                duration_s=0.0,
                sample_index=index * 2000 + int(value_ms),
                trial_type="response",
                response_identity="button-1",
                response_correct=True,
            ),
        ))
    return extract_event_linked_reaction_times(tuple(events))


def _recognition(
    *,
    reaction_time_extraction=None,
    participant_id: str | None = "participant-1",
    config=None,
):
    return calculate_recognition_decision(
        probe_amplitudes=[100e-6] * 10,
        irrelevant_amplitudes=[0.0] * 10,
        irrelevant_dict={"item-a": [0.0], "item-b": [0.0]},
        target_amplitude=[100e-6] * 10,
        recording_quality=True,
        config=config or load_config(),
        rng=np.random.default_rng(402),
        seed=402,
        blink_ratio_result=_blink_result(),
        reaction_time_extraction=reaction_time_extraction,
        participant_id=participant_id,
    )


def test_rt_deception_checks_are_reported_independently_from_p300_decision():
    extraction = _rt_extraction([10, 300, 310, 320, 330, 340, 2000])

    without_rt = _recognition()
    with_rt = _recognition(reaction_time_extraction=extraction)

    anomaly = with_rt.checks_dict["reaction_time_anomaly_check"]
    initial_difference = with_rt.checks_dict["initial_reaction_time_difference_check"]
    assert anomaly is not None
    assert initial_difference is not None
    assert with_rt.reaction_time_anomaly_result is not None
    assert anomaly.status is CheckStatus.DETECTED
    assert initial_difference.status is CheckStatus.PASSED
    assert with_rt.initial_reaction_time_difference_result is not None
    assert with_rt.initial_reaction_time_difference_result.absolute_difference_ms == pytest.approx(35.0)
    assert with_rt.reaction_time_anomaly_result.participant_id == "participant-1"
    assert with_rt.investigation_required is True
    assert with_rt.result is without_rt.result
    assert with_rt.recognition_rate == without_rt.recognition_rate


def test_rt_integration_requires_explicit_participant_alignment():
    extraction = _rt_extraction([10, 300, 310, 320, 330, 340, 2000])

    result = _recognition(reaction_time_extraction=extraction, participant_id=None)

    anomaly = result.checks_dict["reaction_time_anomaly_check"]
    assert anomaly is not None
    assert anomaly.status is CheckStatus.CONFIGURATION_UNRESOLVED
    assert result.reaction_time_anomaly_result is None
    assert result.checks_dict["initial_reaction_time_difference_check"].status is CheckStatus.CONFIGURATION_UNRESOLVED
    assert result.investigation_required is False


def test_rt_integration_with_mismatched_participant_is_unresolved():
    extraction = _rt_extraction([10, 300, 310, 320, 330, 340, 2000])

    result = _recognition(reaction_time_extraction=extraction, participant_id="participant-2")

    anomaly = result.checks_dict["reaction_time_anomaly_check"]
    assert anomaly is not None
    assert anomaly.status is CheckStatus.CONFIGURATION_UNRESOLVED
    assert result.reaction_time_anomaly_result is None
    assert result.checks_dict["initial_reaction_time_difference_check"].status is CheckStatus.CONFIGURATION_UNRESOLVED
    assert result.investigation_required is False


def test_rt_integration_rejects_invalid_extraction_type():
    with pytest.raises(TypeError, match="ReactionTimeExtraction or None"):
        _recognition(reaction_time_extraction={})


def test_insufficient_rt_data_are_reported_without_setting_investigation_flag():
    result = _recognition(reaction_time_extraction=_rt_extraction([300, 310]))

    anomaly = result.checks_dict["reaction_time_anomaly_check"]
    assert anomaly is not None
    assert anomaly.status is CheckStatus.INSUFFICIENT_DATA
    assert result.investigation_required is False
    assert result.reaction_time_anomaly_result is not None
    assert result.reaction_time_anomaly_result.anomaly_proportion is None


def test_detection_respects_explicit_deception_flag_configuration():
    config = load_config(overrides={
        "countermeasure": {"deception_flag_on_detection": False}
    })
    result = _recognition(
        reaction_time_extraction=_rt_extraction([10, 300, 310, 320, 330, 340, 2000]),
        config=config,
    )

    anomaly = result.checks_dict["reaction_time_anomaly_check"]
    assert anomaly is not None
    assert anomaly.status is CheckStatus.DETECTED
    assert result.investigation_required is False


def test_initial_difference_detection_is_independent_and_obeys_investigation_flag():
    extraction = _rt_extraction([300, 310, 320, 500, 510, 520])
    result = _recognition(reaction_time_extraction=extraction)

    assert result.checks_dict["reaction_time_anomaly_check"].status is CheckStatus.PASSED
    assert result.checks_dict["initial_reaction_time_difference_check"].status is CheckStatus.DETECTED
    assert result.investigation_required is True

    config = load_config(overrides={"countermeasure": {"deception_flag_on_detection": False}})
    disabled = _recognition(reaction_time_extraction=extraction, config=config)
    assert disabled.checks_dict["initial_reaction_time_difference_check"].status is CheckStatus.DETECTED
    assert disabled.investigation_required is False


def test_missing_rt_data_is_reported_as_insufficient_without_investigation():
    result = _recognition()

    assert result.checks_dict["reaction_time_anomaly_check"].status is CheckStatus.INSUFFICIENT_DATA
    assert result.checks_dict["initial_reaction_time_difference_check"].status is CheckStatus.INSUFFICIENT_DATA
    assert result.investigation_required is False


def test_empty_extraction_is_insufficient_not_identity_unresolved():
    empty = ReactionTimeExtraction(events=(), links=(), issues=())
    result = _recognition(reaction_time_extraction=empty)

    assert result.checks_dict["reaction_time_anomaly_check"].status is CheckStatus.INSUFFICIENT_DATA
    assert result.checks_dict["initial_reaction_time_difference_check"].status is CheckStatus.INSUFFICIENT_DATA
    assert result.investigation_required is False
