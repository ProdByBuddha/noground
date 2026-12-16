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

## Update, December 16, 2026

Sonnet 5.5, effort low, Claude Code 2.1.346 (Linux) and 2.1.348 (Mac). Linux, 30 s runs:

| test | label | landed hits | per minute | misses | median reaction | tokens per hit |
|---|---|---|---|---|---|---|
| drifting target, before following was added | MODEL | 0 to 2 (40 s) | 0 to 3 | 12 to 332 | - | - |
| drifting target, 120 px/s | MODEL | 39 | 78 | 0 | 816 ms | 1,004 |
| drifting target, 200 px/s | MODEL | 36 | 72 | 0 | 852 ms | 991 |
| jumping target | MODEL | 48 | 96 | 0 | 619 ms | 914 |
| drifting target | REFLEX | 864 | 1,728 | 1 | 33 ms | 3.6 |

**What did and did not make the model answer sooner** (median time to first text, same picture)

| change | result |
|---|---|
| newer Claude Code (2.1.312 to 2.1.346, same Mac, alternating turns) | 1,043 ms to 514 ms |
| no picture at all | 963 ms against 1,238 ms with one (old version) |
| picture a fifth of the size | 1,096 ms against 1,238 ms (old version) |
| Haiku 5.5 instead of Sonnet 5.5 | about 60 to 100 ms sooner; 82 hits a minute against 86 on the jumping target |
| thinking turned off | no clear change |
| three sessions racing on the same picture | about 10% sooner for three times the tokens |

**Video strip:** asked which way a circle was moving, Claude was right 8 of 8 times with the strip and 6 of 8 without it. It does not improve aim by itself.

## Planning ahead and talking (Mac, December 16, 2026)

**Ten-step export** in `demos/steps.html`, where each step opens 120 to 250 ms after the last. Five runs each, alternating, `scripts/steps.py`:

| | finished correctly | median time | median looks |
|---|---|---|---|
| planning ahead | 5 of 5 | 6.5 s | 3 |
| looking after every step | 5 of 5 | 9.9 s | 8 |

**Talking, hands-free:** from the moment the sentence counts as finished (0.8 s without a new word) to the first click: median 357 ms, from 127 to 1,075 ms over nine spoken instructions. Thinking early costs extra looks: a long sentence can restart it several times. Tested with computer speech played into the real recognizer (`tests/voice_live.py`).

## Speech, time, small pictures and camera (December 16, 2026)

**Speech engines** on the same recording: 24 spoken instructions in three computer voices, with pauses, clean and with loud added noise.

| engine | where | words wrong, clean | words wrong, noisy | sentences found of 24 | time per guess |
|---|---|---|---|---|---|
| Parakeet TDT 0.6b v3 | Mac | 0.9% | 0.9% | 24 / 24 | about 180 ms |
| Parakeet TDT 0.6b v3 | Linux, RTX 3090 | 0.5% | 1.4% | 24 / 24 | about 50 ms |
| Nemotron Speech Streaming 0.6b | Linux, RTX 3090 | 1.9% | 2.3% | 24 / 24 | about 75 ms |
| Whisper small.en | Linux, RTX 3090 | 2.8% | 4.2% | 24 / 24 | about 40 ms |
| Apple's on-device recognizer | Mac | 7.0% | 9.9% | 25 / 29 | not measured |

Apple's two recordings ran at the same time, which may have cost it some accuracy.

**Small pictures**, jumping target, 25 s, Linux: 616 tokens per hit against 952 with the full picture every time, at the same speed (84 and 79 hits a minute, with other work running on the machine).

**Time:** 45 second-hand ticks from one look, each released within about 1 ms of the second by noground's own log. Drawing the hand takes a little longer.

**Camera:** a synthetic feed with sensor noise showed four hand signs. Claude named each one once, in order, in 22 looks over 25 s.

## Knowing when to look (December 16, 2026)

noground now learns what normally moves in each part of the screen and the camera picture, and ignores it. On made-up clips (42 for testing, tuned on 28 others) the old rule sent 12.6 needless looks per 10 s of ordinary movement and the new one 0.23. Both caught all 24 events, and the new one pointed at the right place in 24 of 24 against 12 of 24. Real footage is harder; see "Knowing when to look, on real footage" below.

Live, with the hand-sign camera feed: all four signs named in two runs out of two, with 14 and 16 looks. Before, it took 22. A first version used 8 looks but missed a sign; `tests/watch.rs` keeps that from coming back.

## Rules (December 16, 2026)

Claude can now write rules that local code runs between looks: `when BOX ACTION` each time something enters a box, and `once BOX ACTION` the first time a box changes. Sonnet 5.5, effort low, Linux virtual screen. Other work on the machine was paused for the dinosaur runs.

**Chrome's dinosaur game** (`chrome://dino`, unmodified). Claude was told only that this is the game, that space jumps, and to try again after a crash.

| run | length | best score |
|---|---|---|
| 1 | 150 s | over 1,035, still running when the timer ended |
| 2 | 240 s | 876 |
| 3 | 240 s | 923 |
| 4 | 200 s | 655 |
| version 0.2.0, without rules | 90 s | 47 |

**Correction:** those four runs were lucky. Nine more with version 0.3.0, most of them 120 s long, reached 961, 649, 1,051, 238, 1,101, 428, 302, 581 and over 855. Over all 13 the best scores run from 238 to 1,101, with a median of 855. The score depends a lot on where Claude puts its first box.

In run 1 Claude wrote a rule for jumping after its first crash, moved it as the game sped up, and added a second one for ducking after a bird ended its second game at 534. Earlier versions of this feature, tuned on the same game, scored 46 to 84. They showed that Claude needed to hold keys down, and that thin boxes are jumped over when the screen stutters.

**Falling tiles** (`demos/tiles.html`, four keys, speeds up): 181 tiles without a mistake from one look, then three mistakes at 5.3 tiles a second when the screen stuttered. After the fixes above: 82 in the first game, then 6.0 tiles a second with no mistakes when the timer ended.

**Waiting** (`demos/wait.html`): a button that works for one second, 20 to 28 s after the start. Clicked in 3 of 3 runs, 24, 95 and 272 ms after it came on, with no early clicks.

**A safety bug found on the way.** On a busy Mac, Chrome sometimes took longer than 80 ms to say what a button is called, and noground treated silence as harmless. It pressed a Send button on our test page without asking. Now it asks again with more time, then reads the words off the screen, and if it still knows nothing it asks you. Tested live seven times in a row, and with buttons that are only drawings. Fast clicking was not slowed: 37 clicks in 0.89 s.

## When something goes wrong (December 16, 2026)

**Pop-up while typing** (`tests/popup_live.py`, fixed replies, Linux): twelve words are typed over 3.6 s, and a pop-up takes the keyboard partway.

| | pop-up after 0.9 s | pop-up after 1.7 s |
|---|---|---|
| 0.3.0: words typed into the pop-up | 8 | 5 to 6 |
| 0.3.1: words typed into the pop-up | 0 to 1 | 1 |

**A form full of trouble** (`demos/trouble.html`): a pop-up that takes the keyboard, a button that ignores the first click, and an error that comes late. Both versions finished 6 of 6 in alternating runs, with a median of 17.6 s for 0.3.0 and 15.6 s for the new one. Claude already recovers well by itself, so the gain here is small.

**An action that ran but was reported as not run.** If a reply was cut off while an action was in progress, Claude was told it had not happened, and did it again. It was found when a box was drawn twice. Now Claude is told it may have gone through, and the checker proves that it always is.

**The dinosaur game again**, five alternating runs of 120 s each: best scores of 238, 1,101, 428, 302 and 581 for 0.3.0 and 700, 476, 591, 400 and 666 for 0.3.1. The difference is within luck.

## Knowing when to look, on real footage (December 16, 2026)

The clips in "Knowing when to look" were made up. This is the same method with the same settings on real recordings that were not used to tune it: 8 apps and websites (127 changes, 13.5 quiet minutes), and 23 people and rooms from the AMI and MEVA recordings (193 events such as sitting down, entering or picking something up, 94 quiet minutes). The comparison is a plain timer that looks equally often.

| | looks per quiet minute | caught | caught within 1 s |
|---|---|---|---|
| Screens: noground | 12.6 | 84% | 74% |
| Screens: timer, every 5 s | 12.1 | 51% | 21% |
| People: noground | 40.1 | 93% | 80% |
| People: timer, every 1.5 s | 40.1 | 100% | 68% |

"Caught" means a look from 0.5 s before to 2 s after the change began.

**On screens it is much better than a timer. On people it is not:** it reacts a little sooner, but it looks just as often, and a timer misses less. It is also weak on short result text (42% caught) and small pop-up notices (62%). Other settings gave fewer looks only by missing more, so the settings have not changed. These numbers come from a Python copy of the method, which leaves out two small shortcuts in the Rust version.

An earlier version of this page gave 17 looks per quiet minute for 70% of movements and gestures. That number is withdrawn: about half of the missed hand movements could not be seen from that camera.

**Can a learned model do better?** We trained a 5.8M-parameter one to find out and published it with its scores in [look-gate](../look-gate/README.md). On screens it is about level with noground's own rule. For people sitting down or standing up at a webcam, a simple check for large movements did better than the model. That check misses most changes between hand signs, so noground keeps its current rule and does not use the model.
