# Demo plan

The map from today's code to a plan for the examiner demo. It lists what is decided, what is still open and in which order to decide it. Nothing here is built yet, unless it says so.

**Started:** 2026-12-23

## Destination

One approved, written build plan for four parts, in this order. No code is written before the plan is approved, except the [eye signal steps](#eye-signal-steps) and the [EDF+ tickets](#edf-tickets), which Ziad approved first.

1. **Eye signals** in the simulated sessions
2. **EDF+ files** for the signals
3. **Demo screen** that plays a stored session and shows the decision
4. **PostgreSQL**, then **LDA**, if time allows

Parts 1 to 3 are the must-haves: the demo is complete without part 4.

## Notes

- **Time:** plan for less than three weeks until the exam date is known.
- **Working method:** settle one open question at a time, with Ziad. Add the answer to "Decisions so far" and remove the question from the open list.
- **Files:** decisions and open questions stay in this document. Do not create a file for each question. GitHub issues are only for approved building work, such as the [EDF+ tickets](#edf-tickets).
- **Existing rules still apply:** settings go through `ImprintConfig`, true answers stay in `evaluation/`, and no recordings or reports are committed. See [AGENTS.md](../../AGENTS.md).
- **The analysis package must not depend on a web page or a database** ([architecture](../Imprint_System_Architecture_IMPRINT-02.md), section 15).

**Words used here**

| Word | Meaning |
|---|---|
| Session | One person's full recording: 480 pictures, about 20 minutes |
| Calibration recording | A short recording from the same session, used to learn how much eye signal reaches each brain channel |
| Playback | Showing a stored session as if it were happening now. No headset is involved |
| True answer | The person's simulated condition. The analysis never sees it |
| Official decision | The result of the current method: P300 size at `Pz`, compared by the bootstrap |

## Decisions so far

All agreed with Ziad on 2026-12-23.

| Topic | Decision |
|---|---|
| Meaning of "live" | Playback of stored simulated sessions, at normal speed or faster, with a clear "simulated data" label |
| Eye signals | Everyone blinks and moves their eyes naturally, and some of it leaks into the brain channels. Deliberate blinkers blink more on Probe pictures. Every session gets a calibration recording |
| Eye signal values | See [Eye signal values](#eye-signal-values) |
| Deliberate blinkers | They blink normally, and also on about 60% of Probe pictures (an assumption), starting 0.3 to 0.6 seconds after the picture. See [Blink check timing](#blink-check-timing) |
| Blink check | It looks at the first 1 second after each picture instead of 0.3, as its own setting in `default.toml`. This changes an earlier rule, so tell Jasmine and get supervisor approval with the other blink settings |
| Calibration recording | 1 minute per session: half repeated blinks, half side-to-side eye movements. The amounts are learned from the calibration filtered to 0.5 to 6 Hz, and the cleaning is applied to the full session signal. When a session has a calibration recording, the eye signal is always removed and the report says so. See [Calibration test](#calibration-test) |
| Measuring accuracy again | 750 new simulated people, 150 of each type, with and without eye signals. Report the results as they are. If a setting changes because of them, test again on new people. The result replaces the old 85.29%. See [Accuracy results](#accuracy-results) |
| What a blink detection means | "Deliberate blinker" is only the name of a simulated condition, used when the data is created. The analysis cannot know intent, so someone who blinks more on Probe than on Irrelevance pictures gets "Inconclusive", and the reason gives only the blink counts |
| Ordinary blinks | Mostly after pictures, for every participant |
| Signal storage | EDF+ holds the signals and the picture times. Two files per person, the session and its calibration, with a range of ±1000 µV and only a code in the name. The reader and writer go in one file, `src/imprint/data/edf.py`. Git must ignore the folder, and the files never contain the true answer. See [STORAGE_DESIGN.pdf](../STORAGE_DESIGN.pdf) |
| Saving and loading sessions | One session per person. Saving stops if the person already exists, and loading stops if the session or calibration file is missing |
| Database contents | Participants, sessions, EDF+ file locations, settings, check results and decisions. True answers go in a separate table that the analysis never reads |
| Database failure | The demo still runs when the database is off |
| Demo program | A web page that runs only on the demo computer, without internet |
| People in the demo | Five prepared sessions, one per condition. The screen shows a code such as "Participant 3" and reveals the true answer only after the decision |
| Role of LDA | It scores each picture from all six brain channels, and the bootstrap compares those scores. Both decisions are shown. The current method stays official unless LDA is clearly better on simulated people it was not trained on |

**Facts already checked**

- A full simulated session was saved as EDF+ and read back: all 480 pictures were there, the signal differed by less than 0.01 µV, and the file was 4.8 MB. `edfio` 0.4.18 is installed in the shared environment.
- Five sessions with blinks, one of each type, were saved in the agreed layout and read back: every picture came back, the signals differed by less than 0.02 µV, and all five decisions were the same.
- Analysing one session takes about 0.15 seconds, so the decision can appear as soon as playback ends.
- The filter used by the analysis needs the whole recording. The moving signal on the screen needs its own display filter, and the official decision comes at the end.
- Simulated sessions contain ordinary blinks and sideways eye movements, and deliberate blinkers blink more on Probe. The blink check catches most of them, and they get "Inconclusive".
- PostgreSQL is not installed on the demo computer. Docker is, and can run it.
- The older LDA in `src/models/` at the repository root was trained on a public speller dataset. It cannot be used as it is.

## Eye signal steps

Ziad approved these steps on 2026-12-23. They can start before the other questions are settled, because they do not depend on them.

| Step | What | Status |
|---|---|---|
| 1 | Add the blink settings to `configs/default.toml` and check them when they are loaded | Done |
| 2 | Create ordinary blinks and sideways eye movements in the simulator | Done |
| 3 | Add the extra Probe blinks of deliberate blinkers | Done |
| 4 | Make the blink check look at 1 second after each picture | Done |
| 5 | Add the calibration recording and learn the amounts from its 0.5 to 6 Hz part | Done |
| 6 | Measure accuracy again | Done; see [Accuracy results](#accuracy-results) |
| 7 | Run all tests, finish the docs, tell Jasmine and ask for supervisor approval | Next |

## EDF+ tickets

Ziad approved these on 2026-12-23. Do them in this order. GitHub shows their current status.

1. [EDF+ : Save a session](https://github.com/ZiadElsisi/eeg-p300-recognition-assessment/issues/42)
2. [EDF+ : Load a session](https://github.com/ZiadElsisi/eeg-p300-recognition-assessment/issues/43)
3. [EDF+ : Create the five demo sessions](https://github.com/ZiadElsisi/eeg-p300-recognition-assessment/issues/44): one person of each type, in a mixed order, with the true answers in a separate file

## Open questions

Each question ends in a decision, not in code. "Ready" means nothing has to be decided first.

| Question | Part | Can start |
|---|---|---|
| [Exam date and requirements](#exam-date-and-requirements) | All | Ready |
| [Where the new code lives](#where-the-new-code-lives) | All | Ready |
| [Web tool](#web-tool) | Demo | Ready |
| [Screen design](#screen-design) | Demo | After Web tool |
| [Database tables](#database-tables) | PostgreSQL | Ready; a draft is written |
| [LDA training](#lda-training) | LDA | Ready |
| [When LDA is better](#when-lda-is-better) | LDA | After LDA training and the new accuracy results |

### Exam date and requirements

*To do, Ziad.* What is the exam date, how long is the demo slot, and do the examiners or supervisor require any of the four parts? The answer sets where to cut if time runs out.

### Where the new code lives

*Discussion.* Which part of `imprint/` holds the demo page, the database code and LDA? Aim for one file per job. The EDF+ file is settled; the storage design suggests `src/imprint/database.py` for the database. Which new packages are required, and which are optional?

### Web tool

*Discussion.* Which tool draws eight channels smoothly at 250 samples per second, works offline and is quick to build? Compare a small Python server with a plain page, Streamlit, and Dash.

### Screen design

*Prototype.*

- What does the screen show before, during and after a session?
- How do we choose a participant, change speed and jump to the end?
- Does it show a running average during the session? If so, how is it marked as unofficial?
- Where does it show the signal before and after cleaning?

Settle this with a clickable mock-up.

### Database tables

*Discussion.* [STORAGE_DESIGN.pdf](../STORAGE_DESIGN.pdf) suggests five tables and what to do when the database is off. Ziad has not approved this part yet. Which tables and links are needed, can one session be analysed more than once with different settings, and how is the true-answer table kept away from the analysis? How is PostgreSQL started, and where do results go when it is off?

### LDA training

*Discussion.* Which pictures does LDA learn from? Target against Irrelevance uses only the picture type. Probe against Irrelevance needs the true answers. Which part of each picture's signal does it use, and how are the training people kept separate from the test and demo people?

### When LDA is better

*Discussion.* Which measure decides, on how many unseen simulated people, and by how much must LDA win? Fix this before looking at any LDA result.

## Eye signal values

Agreed with Ziad on 2026-12-23. They go into `configs/default.toml` as provisional settings.

| Setting | Value | Based on |
|---|---|---|
| Blinks per minute | 12 on average, different for each person | Between the published rates |
| Blink size in `EYE_VERTICAL` | 200 µV, varying by 40 | Published |
| Blink length | 0.2 to 0.4 seconds | Within the published range |
| Share of a blink at `Fz` / `Cz` / `Pz` | 19% / 10% / 5% | Published |
| Share of a blink at `P3` / `P4` / `Oz` | 5% / 5% / 2% | Assumption |
| Sideways eye movements | Up to 30 µV in `EYE_HORIZONTAL`, with almost none reaching the back of the head | Partly published |

Four more values were chosen when the settings were built, because no published value was found: how much the blink rate differs between people, how much the blink timing varies, how often the eyes move sideways, and the share of a sideways movement at `Fz`, `Cz`, `P3` and `P4`. `configs/default.toml` marks them as assumptions.

## Blink check timing

Why the blink check looks at 1 second. It used to look only at the first 300 ms, while the picture is shown, but published studies put most blinks about 600 ms after a picture. The P300 is measured from 300 to 600 ms, so late blinks fall where they can change it.

In a rough test on 2026-12-23, 60 simulated people per row blinked on 60% of Probe pictures, on top of ordinary blinking at random times:

| Deliberate blinks start | Caught when checking 300 ms (before) | Caught when checking 1000 ms |
|---|---|---|
| No deliberate blinks | 0 of 60 | 1 of 60 |
| 100 or 200 ms after the picture | 60 of 60 | 60 of 60 |
| 300 ms | 28 of 60 | 60 of 60 |
| 450 or 600 ms | 0 of 60 | 60 of 60 |

The longer check wrongly flagged 1 of 60 people without deliberate blinks. Measure this again with more people. The expected result for a deliberate blinker is "Inconclusive".

**Why it matters even when nobody means to cheat.** The same 60 simulated people who do not know the Probe were tested with three ways of blinking, before the check looked at 1 second:

| How they blink | Wrongly called "Recognise" |
|---|---|
| Normally | 3 of 60 |
| A lot, after all pictures | 3 of 60 |
| Extra, after about 60% of Probe pictures | 19 of 60 |

Blinking a lot changes nothing, because it affects Probe and Irrelevance pictures equally. Extra blinks on Probe look like a larger P300 at `Pz`. The check therefore protects the comparison; it does not judge intent.

## Calibration test

Why the calibration is filtered before the amounts are learned. On 2026-12-23, a test showed that with today's `remove_eye_signal`, a simulated calibration can teach the wrong amounts. The simulator gives the eye and brain channels alpha waves of the same frequency, and the fit partly mistakes them for eye signal. Real recordings may have a similar problem, but that was not tested.

A rough test with 150 simulated people used the agreed eye signal values, with half the calibration spent on repeated blinks and half on side-to-side movements. Without any correction, a 200 µV blink adds 10 µV at `Pz`.

| Calibration | Error left at `Pz`, typical / worst 5% | People for whom correcting was worse than not correcting |
|---|---|---|
| 1 minute, as now | 5.0 / 13.7 µV | 19% |
| 2 minutes, as now | 4.7 / 12.9 µV | 11% |
| 1 minute, amounts learned from 0.5 to 6 Hz only | 0.9 / 2.9 µV | 0% |
| 2 minutes, amounts learned from 0.5 to 6 Hz only | 0.6 / 1.9 µV | 0% |

A calibration with blinks only was poor for sideways movements: it typically left about 4 µV for a 30 µV movement, against about 0.4 µV with both.

Schlögl and colleagues also used about one minute of eye movements and repeated blinks. An earlier rough test found that removing the eye signal saved only one or two trials per person, so the demo should show a cleaner signal and not promise better decisions.

## Accuracy results

Measured on 2026-12-23 with throwaway scripts that call the project code and its default settings. All people are simulated, so this does not show how Imprint performs on real EEG.

**Main test:** 750 new simulated people, 150 of each type (seed 750231), each analysed three ways.

| People who got the expected decision, out of 150 | Expected | No blinks | Blinks, not cleaned | Blinks, cleaned (full system) |
|---|---|---|---|---|
| Knows | Recognise | 142 | 138 | 137 |
| Does not know | Not recognise | 143 | 137 | 136 |
| Uses tricks | Recognise | 123 | 120 | 119 |
| Not paying attention | Inconclusive | 96 | 91 | 99 |
| Blinks on purpose | Inconclusive | 3 | 139 | 139 |
| **All 750** | | **507** | **625** | **630** |

- The blink check caught 139 of 150 deliberate blinkers. The other 11 were called "Recognise". It wrongly flagged 21 of the 600 other people (3.5%).
- Cleaning made almost no difference to the decisions.

**Accuracy** counts only Knows and Does not know, and leaves out inconclusive results. The full system was also tested on other groups of 300, because one group is not enough:

| Group | Accuracy | Knows called "Recognise" | Does not know called "Not recognise" |
|---|---|---|---|
| Main test | 96.81% of 282 | 137 of 140 | 136 of 142 |
| The 300 people of the 2026-12-11 test | 91.23% of 285 | 135 of 143 | 125 of 142 |
| New group, seed 810001 | 94.41% of 286 | 136 of 144 | 134 of 142 |
| New group, seed 810002 | 96.79% of 280 | 139 of 140 | 132 of 140 |
| **All 1,200 people** | **94.79% of 1,133** (95% interval 93.3% to 95.9%) | 547 of 567 | 527 of 566 |

67 of the 1,200 were inconclusive.

**Why it is higher than the old 85.29%.** The analysis did not get better. Today's code with the old noise setting gives 85.35% on the same 300 people. The simulated drift was lowered from 30 to 21 µV on 2026-12-22 to match real EEG, which raises that group to 91.23% in the full system, and the old group is also a harder one than the other three.

## Accuracy preview

On 2026-12-23, throwaway code added the agreed eye signals, calibration and 1-second blink check to 60 simulated people of each type. It is too small to quote as a result.

| People with the expected decision, out of 60 | Expected | Today, no eye signals | Blinks at random times, cleaned | Blinks mostly after pictures, cleaned |
|---|---|---|---|---|
| Knows | Recognise | 54 | 52 | 51 |
| Does not know | Not recognise | 57 | 55 | 55 |
| Uses tricks | Recognise | 54 | 53 | 52 |
| Not paying attention | Inconclusive | 42 | 42 | 42 |
| Blinks on purpose | Inconclusive | 0 | 60 | 53 |

- The blink check wrongly flagged 8 of the 240 other people (3.3%) with random blinks, and 10 of 240 (4.2%) with blinks after pictures.
- Cleaning made almost no difference to the decisions.

## Published blink sizes

Looked up on 2026-12-23. The numbers come from people in other experiments with other electrodes, so they are starting points and not approved values.

| What | Published value | Source |
|---|---|---|
| Blinks per minute | 17 at rest, 4.5 while reading (150 people) | Bentivoglio 1997, abstract |
| | 4.2, SD 3.9, while looking at a fixed cross | Hoffmann 2008 |
| Blink size above the eye | 215 µV, SD 40 | Hoffmann 2008 |
| Blink length | Usually 100 to 500 ms | Kleifges 2017 |
| Share of a blink that reaches the brain channels | `Fz` about 19%, `Cz` about 10%, `Pz` about 5% | Lins 1993, as quoted by Zhang 2024 |
| Share of a sideways eye movement that reaches them | `Pz` 1% (± 4%), `Oz` 0% (± 3%) | Lins 1993, as quoted by Petrin 2025 |
| Size of a sideways eye movement | About 6 µV per degree, in one face-electrode setup | PMC6797659 |
| When people blink after a picture | On average 595 ms after ordinary pictures and 779 ms after targets. A blink followed 46% and 48% of them within 1.5 seconds | Scientific Reports 2023 |
| Do important pictures cause more blinks? | No clear difference between targets and other pictures (40 people, p = .60), but the timing differed | Zhang 2024 |

**What this means for the demo**

- A 200 µV blink adds about 10 µV at `Pz` at its peak. That is about the size of the normal variation of one trial there (9.6 µV), so blinks matter, but much less than at `Fz` (about 38 µV).
- Blinks often come near the end of the 300 to 600 ms window in which the P300 is measured.
- Targets did not cause clearly more blinks than other pictures. This supports checking for extra blinks on Probe pictures, but Probe pictures were not tested in that study.

**Not found**

- The share of a blink that reaches `P3`, `P4` and `Oz`. These need an assumed value.
- The share of a sideways eye movement that reaches `Fz`, `Cz`, `P3` and `P4`.
- The original Lins 1993 tables. The values above are quoted from later papers and should be checked against the original before they go into the thesis.
- How often people blink on purpose to trick this kind of test.

**Sources**

- [Bentivoglio et al. 1997](https://pubmed.ncbi.nlm.nih.gov/9399231/), blink rates
- [Hoffmann and Falkenstein 2008](https://pmc.ncbi.nlm.nih.gov/articles/PMC2500159), blink correction methods
- [Kleifges et al. 2017](https://pmc.ncbi.nlm.nih.gov/articles/PMC5289990), BLINKER
- [Zhang et al. 2024](https://onlinelibrary.wiley.com/doi/10.1111/psyp.14511), blinks in the ERP CORE experiments
- [Petrin et al. 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12743177), sideways eye movements
- [Eye movements measured with an EEG net](https://pmc.ncbi.nlm.nih.gov/articles/PMC6797659)
- [Blinks in a picture task, Scientific Reports 2023](https://www.nature.com/articles/s41598-023-39500-z)
- [Schlögl et al. 2007](https://pub.ista.ac.at/~schloegl/publications/schloegl2007eog.pdf), calibration recording

## Not yet specified

These need earlier answers before they can be asked clearly.

- The order of the demonstration, what to say, and likely examiner questions
- A backup if the live demo fails, such as a recorded video
- Who in the team builds which part
- How the two decisions are explained on the screen if they disagree

## Out of scope

- A real EEG headset or live recording from a person
- Any claim about accuracy on real people
- Reconnecting the reaction-time checks
- Changing the older research code at the repository root
