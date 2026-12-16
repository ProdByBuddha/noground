# Results

All runs: Sonnet 5.5, effort low, through Claude Code on a subscription login, December 15, 2026. Hits are counted by the test page (`bench/arena.html`), not by noground. Reproduce with `scripts/bench.py`.

**What the labels mean**
- **MODEL**: the model looks at a new picture before every single click.
- **BATCH**: the model decides many clicks from one look; they run as it writes them.
- **REFLEX**: the model boxes a picture on the screen and says "click this wherever it shows up". Local code does the rest, with no model involved per click.

## Linux (virtual 1600x900 screen, Chrome)

| test | label | landed hits | per minute | misses | median reaction | looks | tokens per hit |
|---|---|---|---|---|---|---|---|
| target jumps when hit, 30 s | REFLEX | 849 | 1,698 | 2 | 34 ms | 1 | 5.0 |
| target drifts and jumps when hit, 30 s | REFLEX | 578 | 1,156 | 0 | 50 ms | 1 | 5.2 |
| 60 still targets | BATCH | 60 of 60 | all in 0.84 s | 0 | - | 2 | 51.5 |
| target jumps when hit, 30 s | MODEL | 45 | 90 | 0 | 665 ms | 46 | 827 |
| target appears after a random pause, 30 s | MODEL | 13 | - | 0 | 634 ms | 27 | 1,738 |

## Mac (M4 in Low Power Mode, real desktop, Chrome)

| test | label | landed hits | per minute | misses | median reaction | tokens per hit |
|---|---|---|---|---|---|---|
| target drifts and jumps when hit, 15 s | REFLEX | 86 | 344 | 0 | 170 ms | - |
| 40 still targets | BATCH | 40 of 40 | all in 0.84 s | 0 | - | 119 |
| target jumps when hit, 30 s | MODEL | 23 | 46 | 0 | 1,330 ms | 986 |

Low Power Mode held the screen at 60 Hz and Chrome at about 30 frames a second, which limits the Mac reflex figure.

## Next to Skydive

OpenAI says Skydive can click "over 300 times per minute" in its Fastest mode, on a test where the model clicks a moving target. It has not said whether that counts landed hits, and we have not run Skydive on our page.
- With a fresh look for every click, noground is **slower**: 90 a minute at best.
- With a reflex it is **faster**: 1,156 a minute on a drifting target. That is a different thing: the model sets the rule once and local code carries it out.
- Terra (through Codex) has not been measured yet. That is next.
