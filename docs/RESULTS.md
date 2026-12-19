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
- Terra, through Codex, is slower than Sonnet here. See "Codex" below.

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

The clips in "Knowing when to look" were made up. This is the same method on real recordings that were not used to tune it: 8 apps and websites (127 changes, 13.5 quiet minutes), and 23 people and rooms from the AMI and MEVA recordings (193 events such as sitting down, entering or picking something up, 94 quiet minutes). The comparison is a plain timer that looks equally often.

**Correction:** the first version of this table came from a Python copy that left out two shortcuts in the released code, and they mattered more than we thought. These numbers come from the app's own code. A reply takes about 1.5 s, and it cannot look again during one.

| | looks per quiet minute | caught | caught within 1 s |
|---|---|---|---|
| Screens: 0.3.1 | 13.1 | 97% | 40% |
| **Screens: 0.4.0** | **11.4** | **95%** | **65%** |
| Screens: timer looking as often | 11.4 | 47% | 19% |
| People: noground | 36.4 | 96% | 62% |
| People: timer looking as often | 36.4 | 100% | 61% |

"Caught" means a look from 0.5 s before to 2 s after the change began.

**What changed in 0.4.0, for screens only:** it waits for a change to finish before reporting it again, and a small change counts once it has stayed for 0.8 s. The settings were chosen on other recordings. The price was two more misses out of 127 changes. We had scored close variants on these recordings before settling on this one, so expect slightly less on new ones.

**On screens it is much better than a timer. On people it is not:** a timer that looks as often misses less and is about as quick. None of 72 other settings we tried on other recordings fixed that, so the camera keeps the old ones.

An earlier version of this page gave 17 looks per quiet minute for 70% of movements and gestures. That number is withdrawn: about half of the missed hand movements could not be seen from that camera.

**Can a learned model do better?** We trained a 5.8M-parameter one to find out and published it with its scores in [look-gate](../look-gate/README.md). On screens it is about level with noground's own rule. For people sitting down or standing up at a webcam, a simple check for large movements did better than the model. That check misses most changes between hand signs, so noground keeps its current rule and does not use the model.

## Codex (December 16, 2026)

noground now runs on a ChatGPT plan through the Codex CLI. Hits in two 30 s runs each on the Linux machine, which was heavily loaded by other work at the time, so compare the rows with each other and not with the tables above.

| model | jumping target | drifting target |
|---|---|---|
| GPT-6.1 Terra | 13, 14 | 5, 7 |
| GPT-6.1 Terra, priority tier | 18, 21 | 14, 10 |
| Claude Sonnet 5.5 | 37, 29 | 26, 14 |

All three clicked 40 of 40 still targets in every run. In one priority-tier run the overloaded page redrew about a second late, the next look still showed old targets, and some were clicked twice (66 clicks for 40 targets). A second round gave GPT-6 Luna 13 and 14, Terra 16 and 14 (both on the priority tier) and Haiku 5.5 3 and 10, so Terra stays the default for Codex.

**What the first live runs broke.** Codex hung at the start because two messages sent close together became one, a late stop cancelled the next reply, and Codex was not found when noground was opened from the Finder. All are fixed and tested. A session also carried 27,600 tokens before any work, because Codex loads its own tools and skills. Turning off what noground does not use brought that to about 13,000 on the Mac and 7,500 on Linux, most of it the user's own `AGENTS.md`.

## Next to Freefall (December 16, 2026)

[Freefall](https://github.com/walidboulanouar/freefall) is another open alternative to Skydive. We ran both on the same ChatGPT plan with the same model (GPT-6.1 Terra, low effort), the same Linux screen, pages and wording, three runs each, taking turns. Tokens are Codex's own counts, read the same way for both. Freefall cannot use a Claude subscription, so the Claude column is only there to show what noground does with it.

**What each run would cost at API prices** (average of three runs, in US cents). Both tools ran on a ChatGPT plan, which has no per-token bill, but the same tokens use up the plan's limits. Prices are the standard tiers on OpenAI's and Anthropic's pricing pages, read December 17, 2026: GPT-6.1 Terra $1 per million input tokens, $0.05 cached, $5 output; Claude Sonnet 5.5 $2 input, $0.10 cached, $10 output, with all of Claude's uncached input priced as cache writes at $2.50, which is the most it can cost.

| | Freefall, Terra | noground, Terra | noground, Claude Sonnet 5.5 |
|---|---|---|---|
| 40 still targets, per run | 3.9¢ | **0.5¢** | 1.2¢ |
| form with 7 answers, per run | 1.7¢ | **0.6¢** | 0.8¢ |
| waiting 45 s for a button, per run | 2.5¢ | **0.7¢** | 1.1¢ |
| jumping target, per hit | 0.45¢ | **0.14¢** | 0.30¢ |
| drifting target, per hit | no hits (9.4¢ a run) | **0.14¢** | 0.32¢ |
| jumping target, per 30 s run | 3.9¢ | **3.0¢** | 17.8¢ |

With the same model, noground cost about a third as much per task, and an eighth as much on the 40 targets. Most of the difference is caching: noground keeps one conversation, so most of what it sends is cached input at a twentieth of the price. If OpenAI also charges its listed $1.25 cache-write rate on fresh input, every Terra figure rises by up to a fifth and the ratios barely move. Freefall's drifting runs lasted 75 s because it never hit the target; noground's lasted about 35 s. Code: [bench/freefall/cost.py](../bench/freefall/cost.py).

| | Freefall, Terra | noground, Terra | noground, Claude Sonnet 5.5 |
|---|---|---|---|
| jumping target, hits in 30 s | 8, 10, 8 | 23, 19, 24 | 55, 59, 64 |
| drifting target, hits in 30 s | none landed | 22, 20, 21 | 46, 44, 38 |
| 40 still targets, time to finish | 28.4 s | 9.5 s | 3.1 s |
| form with 7 answers, time to finish | 17.6 s | 6.5 s | 1.9 s |
| form, answers right | 7, 7, 7 | 6, 7, 7 | 7, 7, 7 |
| waiting 45 s for a button, time to click it | 4.2 s | 1.6 s | 0.4 s |
| clicks in the wrong place | 0 | 1 | 0 |

Times are medians. "Time to finish" includes the first look.

**Tokens per run**, on average. Cached tokens are far cheaper, so both counts matter.

| | Freefall, Terra: all / not cached | noground, Terra: all / not cached | noground, Claude: all / not cached |
|---|---|---|---|
| jumping target, per hit | 21,700 / 3,400 | 14,400 / 650 | 14,700 / 620 |
| drifting target, per hit | no hits | 14,500 / 650 | 15,700 / 650 |
| 40 still targets | 171,300 / 30,300 | 28,900 / 3,500 | 21,500 / 3,500 |
| form | 100,200 / 11,900 | 37,900 / 4,200 | 21,200 / 1,800 |
| waiting 45 s | 256,300 / 10,700 | 56,100 / 4,600 | 38,900 / 2,500 |

Over a whole 30 s jumping run noground used **more** tokens in total (316,000 against 188,000), because it looked more than twice as often. Codex does not report replies that are cut off, so each one is counted as one more request the size of the last, for both.

**Why they differ.** Freefall starts a new conversation for every look and makes two requests per look. noground keeps one conversation, so most of it is cached. Freefall writes at most six actions per look; noground has no such limit. And while nothing changes, noground does not send a picture.

**Where Freefall does better.** It made no wrong click and got every answer right. It also cancels a click if its picture is more than 1.5 s old and the target area has changed. That is careful, and it is also why nothing landed on the drifting target: it aimed about 60 times and cancelled every one. It offers more than we tested, including any model by API key, instant commands without a model, and a finished Mac app.

**Be fair to it:** the test pages are ours, apart from the form they suit fast clicking, and three runs is few. Its Linux version is a preview, and its Mac app may do better. The Linux client has no way to allow mouse control, so we allowed it with a [small patch](../bench/freefall/freefall-drive.patch), turned its approval questions off and raised its limit of 10 turns. It sends one picture a second there; sending four did not help (8, 7 and 7 hits). noground was told not to use its reflex, which would have raised its scores. Freefall at commit 4ddb9ab; the code for this test is in [bench/freefall](../bench/freefall).

**What the comparison taught us.** noground had two mistakes in it: it typed `t` in a list and got Tuesday instead of Thursday, and it clicked where it guessed a button would appear. Both came from its instructions and are fixed in 0.4.0. Rerun with the fixes: five of five forms fully right, and five of five waits with no wrong click. The tables above are from before the fixes.

## Cheaper looks (December 17, 2026)

Every look re-reads the whole conversation, so anything that stays in it is paid for again and again. Three changes cut that:

- The two practice turns at the start of each conversation now carry a 192x108 thumbnail instead of the full 768x724 picture. They stay in the history, so the full picture was re-read on every later look.
- A conversation's first real look is always the full picture. Before, the full picture went to the old conversation just before it was replaced.
- The motion strip under the picture appears only for steady movement (at least six new screen pictures in the last second, and all four strip pictures different), not for a thing that jumped once or twice.

Claude Sonnet 5.5 on the Linux screen, before and after, three seeds each, runs taken in turns. Prices as above, with all of Claude's uncached input priced as cache writes.

| | before | after | before → after |
|---|---|---|---|
| jumping target, per hit | 0.30¢ (15.7¢ a run) | **0.26¢** (13.2¢ a run) | hits 51, 56, 48 → 51, 50, 51 |
| 40 still targets, per run | 0.91¢ | **0.84¢** | 40 of 40 in every run |
| form, per run | 0.82¢ | 0.82¢ | 7 of 7 in every run; 1.9–2.6 s → 2.1–2.5 s |
| waiting 45 s, per run | 0.87¢ | **0.79¢** | no early clicks; reaction 417–717 ms → 553–1125 ms |

Cached tokens per run fell by 15% on the jumping target (740,000 → 628,000) and by about a quarter on the short tasks (waiting 37,500 → 28,400; 40 targets 19,700 → 14,800). Median first reply was the same or faster in every mode. The 1,125 ms reaction was one slow reply from Claude (1.0 s for a 768x288 picture, the same picture as before); noground sent the look 55 ms after the button appeared.

**What did not help.** Starting a new conversation every 16 looks instead of every 40 cut the jumping run to 0.23¢ a hit, but it made 2 fewer hits a run and the form took about 0.8 s longer, so it is not in. Prompt trimming was not tried: the prompt is cached across conversations and costs about 0.03¢ a look. JPEG quality does not change token counts, only the picture's size on the wire.

**Limits.** This is about a 10–15% saving, not 2x. On the jumping target the floor is the new picture written on every look, about 0.12¢ at cache-write prices. Halving that needs smaller pictures, which has not been tested for accuracy on small targets. Three seeds is few, and a first test the same morning (with the 16-look change) showed before-costs about 20% higher, because the practice pictures were not yet cached across runs.

**Codex (GPT-6.1 Terra), measured later the same day.** Same machine and seeds taken in turns; Terra prices as above. Jump and form had three seeds each, grid and waiting six.

| | before | after | before → after |
|---|---|---|---|
| jumping target, per hit | 0.137¢ (2.34¢ a run) | **0.119¢** (2.31¢ a run) | hits 16, 16, 19 → 20, 22, 16; no misses |
| 40 still targets, per run, median | 0.61¢ | **0.50¢** (mean 0.57¢ → 0.56¢) | 40 of 40 in every run; median run time 8.5 s → 9.1 s |
| form, per run | 0.59¢ | **0.44¢** | answers right 5, 7, 7 → 7, 7, 7 |
| waiting 45 s, per run, mean | 0.75¢ | **0.49¢** | no early clicks; median reaction 1.5 s → 1.4 s |

Two "after" runs were slower than every "before" run: 15.0 s for the 40 targets, and a 6.9 s reaction while waiting. In both, noground sent its looks on time and Codex took several seconds to answer (8 s for the first practice turn; 3 s and 5 s for two small pictures), and neither happened again in three more seeds. Terra was slower overall that day than on December 16 (16 to 22 jump hits against 19 to 24).

## Hand gestures on a real camera (December 17, 2026)

We played recorded webcam videos of people making hand gestures (the IPN Hand test set, CC BY 4.0) into noground as its camera, in real time, and asked Claude to say the name of each quick gesture: click, double click, throw up, down, left or right, open twice, zoom in, zoom out or grab. The test set was four 2-minute clips of four different people (46 labelled gestures), one run each. A gesture counts if Claude says its name between its start and 2.5 s after its end. "Family" also accepts click for double click and left for right. Costs are at API prices for Sonnet 5.5, from the token counts. Reproduce with `bench/camera/`.

| | right name | right family | false alarms per minute | looks per minute | cost per minute | delay after the gesture, median (90%) |
|---|---|---|---|---|---|---|
| Before | 10 (22%) | 19 (41%) | 13.1 | 86 | $0.31 | 0.6 s (1.8 s) |
| Before, with the new task text | 10 (22%) | 18 (39%) | 6.8 | 88 | $0.32 | 0.7 s (2.0 s) |
| **New pictures and timing, new task text** | **28 (61%)** | **30 (65%)** | **4.0** | **45** | **$0.18** | **1.1 s (2.1 s)** |

**What changed.**
- **The pictures show the whole movement.** Before, Claude saw the camera now and twice before, over about a second. Now it sees 12 small pictures in time order. They start a little before the last movement began, or at the last look, and end now, so a gesture cut in two by one look is seen whole in the next. They show only the part of the room where things moved, weighted by how much moved, so the hand is large.
- **It looks when a movement ends.** A new watcher for the camera (`Burst` in `src/watch.rs`) measures how much of the picture changes from one frame to the next. It asks for a look when a movement stops for a quarter of a second, or every 1.2 s while movement goes on, and never while everything is still. Before, almost any change in the room asked for a look.
- **The task text describes each gesture and says what is not one** (pointing, raising or lowering the hand, moving it somewhere else). It also says that left and right are the person's own. The labels use the person's own left and right; the old task said "as seen in the camera picture", which turned them around.

**Where each gain came from.** The new task text alone halved the false alarms but did not catch more gestures. Catching more came from the pictures and the timing. Shown only the frames of one gesture, cut out by hand from the labels, Claude named 73% right and 81% in the right family (37 gestures, 3 other people). Shown a 2-second stretch that ends just after the gesture, it named about 63% in the right family. Live, it gets 65%. So the timing still costs something: the pictures do not always fit the gesture as closely as a hand cut would.

**How the settings were chosen.** The watcher's settings came from the movement in 48 other clips, which are not in the test set. Picture layouts and task texts were tried on two other people's clips, partly offline by asking Claude about single pictures, which costs about a tenth of a live run. The test clips were used only for the runs in the table.

**Limits.** One dataset and one kind of framing: a laptop webcam, one person, upper body. Four people and one run per version, so a difference of a few gestures may be noise. The task text names this dataset's ten gestures; other gestures need their own descriptions. A look costs about 720 new tokens and 18,600 cached ones; the screen picture above the camera is half of the new tokens even when the screen has not changed.

## Freefall 0.3.0 (December 19, 2026)

Freefall 0.3.0 came out on December 17 with faster action checks and fewer pictures on a busy screen, so we ran the same benchmark again: Freefall at commit 67d3757 (0.3.0 plus seven later commits) against noground as of today. The model, low effort, screen, pages, words and token counting are the same as before. Seeds 11 to 13, three runs per task for each agent, run in turn. Costs are at OpenAI's API prices for GPT-6.1 Terra (`bench/freefall/cost.py`).

| | Freefall before | Freefall 0.3.0 | noground before | noground now |
|---|---|---|---|---|
| jumping target: hits in 30 s | 8, 10, 8 | 9, 9, 9 | 23, 19, 24 | 25, 27, 26 |
| jumping target: cost per hit | 0.45¢ | 0.54¢ | 0.14¢ | 0.12¢ |
| 40 targets: seconds to finish | 28.4 | 31.1 | 9.5 | 6.6 |
| 40 targets: cost | 3.9¢ | 4.1¢ | 0.5¢ | 0.64¢ |
| form: answers right | 7, 7, 7 | 7, 7, 7 | 6, 7, 7 | 7, 7, 7 |
| form: seconds | 17.6 | 10.3 | 6.5 | 6.7 |
| form: cost | 1.7¢ | 1.7¢ | 0.6¢ | 0.49¢ |
| wait: seconds to click | 4.2 | 4.05 | 1.6 | 1.05 |
| wait: cost | 2.5¢ | 2.6¢ | 0.7¢ | 0.51¢ |

Seconds are medians. Every run of both agents hit all 40 targets with no wrong or early clicks.

0.3.0 fills in the form faster than before, and otherwise performs about as it did. noground now costs about 4.5 times less per jumping hit, 6 times less on the 40 targets, 3.5 times less on the form and 5 times less on the wait. Over a whole 30-second jumping run it still reads more tokens than Freefall (342,000 against 228,000), because it looks about three times as often. Almost all of them come from cache.

To run 0.3.0 on Linux we still needed the drive patch: its new `--yes` flag answers the consent question, but the client still refuses drive mode without the patch. The patch no longer applies as a file, so the same two edits were made by hand. `run.py` now passes `--yes`.
