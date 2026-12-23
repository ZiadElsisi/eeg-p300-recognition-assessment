# EOG and blink logic

Blinking causes two separate problems, and each has its own file:

| Problem | File | Main function |
|---|---|---|
| A blink leaks into the brain channels and distorts the P300 | `processing/eog_regression.py` | `remove_eye_signal(recording, calibration, settings)` returns a corrected recording |
| A person may blink on purpose at Probe pictures to hide recognition | `analysis/blink_check.py` | `check_blinks(recording, config)` returns one `CheckResult` |

EOG is the electrical signal of the eyes, recorded by the eye channels.

`analyze()` in `analysis/pipeline.py` uses them in this order:

1. Check blinks on the original recording.
2. If a calibration recording is given, remove the eye signal from the brain channels.
3. Filter, epoch, reject artifacts, correct the baseline and measure P300.
4. Decide, using the blink check first.

## Removing the eye signal

The calibration is a separate recording from the same session. It shows how strongly each eye channel reaches each brain channel.

1. Keep only the slow part of the calibration, 0.5 to 6 Hz. Faster brain waves, such as alpha, can be mistaken for eye signal.
2. Fit least-squares slopes from the eye channels to each brain channel.
3. Correct the session recording:

```text
corrected brain = brain − (eye − calibration eye mean) × slopes
```

Eye channels, events and metadata do not change. Without a calibration recording, nothing is corrected, and the report shows `"eye_signal_removed": false`.

It stops with an error if:
- the two recordings differ in participant, `session_id`, channels or sampling rate;
- the calibration is the session recording itself or a copy of it;
- there are no eye or brain channels, or an eye channel is constant in either recording;
- the eye channels are too similar to separate, or the calibration is too short to filter.

**Numerical details:** the first sample is subtracted before filtering, so a large constant offset does not hide small changes. Each eye channel is divided by its largest value before fitting. The eye channels count as too similar below a relative cutoff of max(√ε, ε × samples), where ε is float64 precision.

## Checking blinks

1. **Get the eye signal:** one channel, or the first channel minus the second. The first must be an eye channel.
2. **Look at the first 1 second after each Probe and Irrelevance picture appears.** Slide a 100 ms window across it in 25 ms steps, always including a final window that ends at the last sample. It is a blink if the highest value minus the lowest is above 100 µV in any window. A picture with less than 1 second of recording after it is not counted.
3. **Compare the shares:** Probe share minus Irrelevance share, and Fisher's exact test of whether Probe pictures have more blinks.

| Result | When | Decision |
|---|---|---|
| `DETECTED` | The difference is above 0.10 **and** p is below 0.05 | Inconclusive; the other checks are not run |
| `PASSED` | Otherwise | The other checks and the bootstrap decide |
| `INSUFFICIENT_DATA` | Fewer than 10 usable Probe or Irrelevance pictures, or the eye channel is missing | No decision (`None`) |

If artifact rejection removes every epoch, the result is inconclusive whatever the blink check says. The blink check never sets the "investigation required" flag.

The report lists it with the other checks, for example: "Blinks on 48 of 80 Probe and 32 of 320 Irrelevance pictures, p = 6.24e-20."

## Settings

They are all in `[blink_check]` in `configs/default.toml`. None is approved by the protocol owner.

| Setting | Default | Meaning |
|---|---|---|
| `channels` | `["EYE_VERTICAL"]` | The eye signal; ERP CORE needs `["VEOG_lower", "FP2"]` |
| `blink_threshold_uv` | 100 | A larger change within one window counts as a blink |
| `time_after_picture_ms` | 1000 | How long after a picture appears to look for blinks; at most the shortest interval between pictures. It was the picture time, 300 ms, until 2026-12-23 |
| `window_ms` | 100 | Window length; at most `time_after_picture_ms` |
| `window_step_ms` | 25 | Window step; at most the window length |
| `minimum_trials` | 10 | Usable Probe and Irrelevance pictures, each |
| `share_difference_threshold` | 0.10 | Smallest suspicious difference in blink share |
| `significance_level` | 0.05 | p-value limit |

Removing the eye signal has two settings, in `[eog_regression]`: `learn_low_hz` (0.5) and `learn_high_hz` (6).

## Limits

- Simulated deliberate blinkers blink more on Probe pictures, starting 300 to 600 ms after the picture. The blink check catches most of them, but it can miss someone who also blinks a lot after other pictures. `make_calibration` creates the calibration of a simulated session. The notebooks do not use it yet, so their sessions are not cleaned.
- Regression removes everything that resembles the eye signal, including real brain activity.
- Nothing here has been tested on real Imprint recordings. The physical eye channels and their polarity are not decided.
- On ERP CORE participant `sub-001`, Jasmine recorded 21 of 200 pictures as blinks with the earlier version (2026-12-14). The dataset has no blink labels, so this is not an accuracy figure.

## Findings to use when adding simulated blinks

These come from a throwaway estimate with added blinks (20 simulated people per group). They are not project results.

- The check caught 20 of 20 deliberate Probe blinkers and no natural blinkers.
- Regression saved about 1 to 2 rejected trials per person but did not change the decision totals.
- Calibration with blinks alone gave false slopes of up to 0.49 for the horizontal eye channel. Adding side-to-side eye movements reduced this to 0.08.

## History

Jasmine wrote the first version (branch `refactor/blink`, commit `41fafde`). It was rebuilt on 2026-12-23 with the same rules in a simpler structure. On 300 made-up sessions, the version from commit `5ebe69c` and the new one gave identical results, counts and corrected signals.
