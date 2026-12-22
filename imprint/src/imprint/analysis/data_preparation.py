"""Group measured P300 amplitudes by event category and stimulus identity."""

from imprint.analysis.p300 import P300MeasurementSet
from imprint.core import EventLabel


def data_preparation(
    p300_measurement_set: P300MeasurementSet,
) -> tuple[list[float], list[float], list[float], dict[str, list[float]]]:
    """
    Organizes P300 amplitude measurements according to their stimulus event types.

    Separates Probe, Target, and Irrelevance amplitudes into individual collections.
    Additionally, groups Irrelevance amplitudes by stimulus ID, allowing the
    amplitudes belonging to each irrelevant stimulus to be analyzed separately.

    Args:
        p300_measurement_set: A collection of P300 measurements, where each
            measurement contains an event type, stimulus ID, and P300 amplitude.

    Returns:
        A tuple containing:
            - probe_amplitudes: P300 amplitudes of all Probe events.
            - target_amplitudes: P300 amplitudes of all Target events.
            - irrelevant_amplitudes: P300 amplitudes of all Irrelevance events
              combined into one list.
            - irrelevant_dict: A dictionary mapping each irrelevant stimulus ID
              to the list of its corresponding P300 amplitudes.
    """
    # validate input
    if not isinstance(p300_measurement_set, P300MeasurementSet):
        raise TypeError("p300_measurement_set must be a P300MeasurementSet")
    # prepare the new data arrangement
    probe_amplitudes: list[float] = []
    target_amplitudes: list[float] = []
    irrelevant_amplitudes: list[float] = [] # contain all the amplitudes of all irrelevant stimulus events (no separation)
    irrelevant_dict: dict[str, list[float]] = {} # separate each irrelevant stimulus's event amplitudes from the others using stimulus id

    for measurement in p300_measurement_set.measurements:
        # check the type of each p300 measure (mean of the specified window)
        # is it a probe? is it a target? is it an irrelevant?
        if measurement.event_type is EventLabel.PROBE:
            probe_amplitudes.append(measurement.p300_amplitude_v)

        elif measurement.event_type is EventLabel.IRRELEVANCE:
            amplitude = measurement.p300_amplitude_v
            stimulus_id = measurement.stimulus_id

            irrelevant_amplitudes.append(amplitude)

            if stimulus_id not in irrelevant_dict: # if the stimulus has no section yet, create one.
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
