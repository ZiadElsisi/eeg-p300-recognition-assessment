"""Group measured P300 amplitudes by event category and stimulus identity."""

from imprint.analysis.p300 import P300MeasurementSet
from imprint.core import EventLabel


def data_preparation(
    p300_measurement_set: P300MeasurementSet,
) -> tuple[list[float], list[float], list[float], dict[str, list[float]]]:
    if not isinstance(p300_measurement_set, P300MeasurementSet):
        raise TypeError("p300_measurement_set must be a P300MeasurementSet")
    probe_amplitudes = []
    target_amplitudes = []
    irrelevant_amplitudes = []
    irrelevant_dict = {}

    for measurement in p300_measurement_set.measurements:

        if measurement.event_type is EventLabel.PROBE:
            probe_amplitudes.append(measurement.p300_amplitude_v)

        elif measurement.event_type is EventLabel.IRRELEVANCE:
            amplitude = measurement.p300_amplitude_v
            stimulus_id = measurement.stimulus_id

            irrelevant_amplitudes.append(amplitude)

            if stimulus_id not in irrelevant_dict:
                irrelevant_dict[stimulus_id] = []

            irrelevant_dict[stimulus_id].append(amplitude)

        elif measurement.event_type is EventLabel.TARGET:
            target_amplitudes.append(measurement.p300_amplitude_v)

    return (
        probe_amplitudes,
        target_amplitudes,
        irrelevant_amplitudes,
        irrelevant_dict
    )
