from imprint.src.imprint.analysis.bootstrap import bootstrap, evaluate_bootstrap
from imprint.src.imprint.analysis.results import RecognitionResult,CheckResult,RecognitionDecision
from imprint.src.imprint.config.loader import load_config

config = load_config()
# Bootstrap settings
iterations = config.bootstrap.iterations
equalize_samples = config.bootstrap.equalize_samples
resampling_method = config.bootstrap.resampling_method
recognition_threshold = config.bootstrap.recognition_threshold
attention_threshold=config.attention_evaluation.attention_threshold
deception_checks_threshold=config.additional_deception_checks.deception_checks_threshold
minimum_probe_epochs=config.bootstrap.minimum_probe_epochs
# Reproducibility settings
seed = config.reproducibility.default_seed

def calculate_recognition_decision(probe_amplitudes:list, irrelevant_amplitudes:list, irrelevant_dict:dict[str,list], target_amplitude:list, recording_quality:bool):
    checks_dict={}
    probe_count_check=evaluate_probe_count(len(probe_amplitudes))
    checks_dict["probe_count_check"]=probe_count_check
    recording_quality_check=evaluate_recording_quality(recording_quality)
    checks_dict["recording_quality_check"]=recording_quality_check
    attention_check=evaluate_attention(target_amplitude, irrelevant_amplitudes)
    checks_dict["attention_check"]=attention_check
    irrelevant_vs_irrelevant_check=evaluate_irrelevant_vs_irrelevant(irrelevant_dict)
    investigation_required = not irrelevant_vs_irrelevant_check.passed
    checks_dict["irrelevance_vs_irrelevance_check"]=irrelevant_vs_irrelevant_check
    if not probe_count_check.passed or not attention_check.passed or not recording_quality_check.passed:
        return RecognitionResult(result=RecognitionDecision.INCONCLUSIVE, checks_dict=checks_dict, recognition_rate=None, threshold=None, total_rounds=None,investigation_required=investigation_required)
    bootstrap_result=bootstrap(first_amplitudes=probe_amplitudes, second_amplitudes=irrelevant_amplitudes, first_group_name="probe", second_group_name="irrelevant")
    recognition_rate=evaluate_bootstrap(bootstrap_result)
    recognition_decision = RecognitionDecision.RECOGNISE if recognition_rate >= recognition_threshold else RecognitionDecision.NOT_RECOGNISE

    return RecognitionResult(result=recognition_decision, checks_dict=checks_dict, recognition_rate=recognition_rate,threshold=recognition_threshold, total_rounds=len(bootstrap_result.rounds),investigation_required=investigation_required)

def evaluate_probe_count(probe_count)->CheckResult:
    if probe_count < minimum_probe_epochs:
        return CheckResult(passed=False,measured_value=probe_count,threshold=minimum_probe_epochs,reason="number of probe epochs is less than minimum probe epochs threshold.")
    else:
        return CheckResult(passed=True,measured_value=probe_count,threshold=minimum_probe_epochs,reason="number of probe epochs is sufficient.")

def evaluate_recording_quality(quality_passed:bool)->CheckResult:
    return CheckResult(passed=quality_passed,measured_value=None,threshold=None,reason=f"recording quality evaluation state:{quality_passed}")
def evaluate_attention(target_amplitudes,irrelevance_amplitude)->CheckResult:
    bootstrap_result=bootstrap(target_amplitudes,irrelevance_amplitude,first_group_name="target",second_group_name="irrelevance")
    attention_rate = evaluate_bootstrap(bootstrap_result)
    attention_decision = True if attention_rate >= attention_threshold else False
    return CheckResult(passed=attention_decision,measured_value=attention_rate,threshold=attention_threshold,reason=f"attention probability :{attention_rate}")
def evaluate_irrelevant_vs_irrelevant(irrelevance_dict:dict[str,list])->CheckResult:
    if len(irrelevance_dict) < 2:
        raise ValueError("At least two irrelevant photos are required.")
    for key_1,value_1 in irrelevance_dict.items():
        first_amplitude=value_1
        second_amplitude=[]
        for key_2,value_2 in irrelevance_dict.items():
            if key_2==key_1:continue
            second_amplitude+=value_2
        bootstrap_result = bootstrap(first_amplitude, second_amplitude,first_group_name=key_1,second_group_name=f"other_irrelevant_photos_not_{key_1}")
        rate = evaluate_bootstrap(bootstrap_result)
        deceive=True if rate>=deception_checks_threshold else False
        if deceive: return CheckResult(passed=False,measured_value=rate,threshold=deception_checks_threshold,reason=f"the {key_1}'s response is higher than all other irrelevant photos' responses.")
    return CheckResult(passed=True,measured_value=None,threshold=deception_checks_threshold,reason="all irrelevant photos responses are similar")
def detect_reaction_time_anomalies():
    pass
def evaluate_initial_reaction_time_difference():
    pass


