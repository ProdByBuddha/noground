# look-gate: when is a screen or camera picture worth a look, and where?

A 5.8M-parameter model that watches 5 pictures a second and says "something worth seeing happened, here". It was built to decide when a large model should be sent a picture. It never chooses an action.

**Try a simple rule first.** In our tests simple rules were as good or better (table below). This is a research release.

noground does not use this model: its own rule is about as good on screens and needs no extra install.

## Use
Download `look-gate.zip` from [the release](https://github.com/tcmartin/noground/releases/tag/look-gate-v1) (it includes the weights), unzip it, and in that folder:
```
pip install -r requirements.txt
python test_gate.py                                   # checks the model and prints the speed on your machine
ffmpeg -i clip.mp4 -vf fps=5,scale=640:360 -f rawvideo -pix_fmt rgb24 - | python look_gate.py --size 640x360 --kind screen
```
Each line of output is JSON: `{"wake": 1.8, "x": 410, "y": 96, "w": 170, "h": 48, "t": 12.4}`. `--model` takes another folder. `--kind camera` uses the webcam threshold.

## What it is
- A ViT-Tiny/14 encoder that keeps every patch (24 x 14). It started from the encoder of Trevor Martin's 18M-parameter JEPA (simulation-only checkpoint `cb_full_aug_d400`), and training continued on the data below.
- A per-patch predictor for 0.2 s and 1 s ahead, which also estimates how wrong it expects to be.
- A small head that reads the prediction error and the drift from four running averages (0.3, 1, 4 and 15 s).
- Collapse guard: SIGReg, the Gaussian test from LeWorldModel. Effective rank at the end of training was 18 of 96.

## Results
"Looks" = wakes per minute of quiet time. "Caught" = a wake from 0.5 s before to 2 s after the event starts. "Timer" = what looking just as often at random would catch. No test app, person or room was used in training.

Thresholds fixed in advance, as shipped:

| Test set | Looks | Caught | Timer | Within 1 s | Timer |
|---|---|---|---|---|---|
| 8 unseen apps and websites, 127 events | 3.0 | 65% | 13% | 40% | 5% |
| 13 unseen people at a webcam-like camera, 29 sit/stand events | 3.8 | 76% | 16% | 59% | 6% |
| 10 recordings from unseen room cameras, 157 events | 12.7 | 64% | 53% | 50% | 21% |

### Where it loses
- **People at a webcam:** comparing average brightness in 32 x 18 blocks, and waking when 10% of them change by more than 14 levels within 0.1 s, caught 86% (79% within 1 s) at 2.0 looks. That is better, and free.
- **Screens:** background learning (ignore areas that always change) caught 80% at 8.6 looks, and 70% at 5.5. At the same number of looks this model is about level; the difference is inside the error range.
- **Room cameras, where people are small:** not clearly better than a timer.
- **Short result text:** caught 21% of the time near the 80% setting.
- **Pointing:** when it caught an event on screen, it pointed at the right place 55% of the time (simple rule: 60%).
- **Hand signs:** untested. We had no footage with trustworthy labels.

## Speed
Measured on 16 December 2026, per frame, including resizing. It needs 5 frames a second.

| Machine | Time per frame |
|---|---|
| RTX 3090 | 12 ms (43 MB of GPU memory) |
| Apple M4, GPU | 26 ms (machine in normal use) |
| Apple M4, processor only, 4 threads | 41 ms |
| 4 desktop CPU cores | 36 ms |

## Training data
| Data | Licence | Use |
|---|---|---|
| AMI Meeting Corpus, close-up cameras (19 videos) | CC BY 4.0 | people sitting, standing, gesturing, talking |
| MEVA, room cameras (9 recordings) | CC BY 4.0 | enter, leave, sit, stand, pick up, put down |
| Our own recordings of 6 applications (xterm, mousepad, JupyterLab, Streamlit, MkDocs, Wikipedia article pages) | recordings not published | page loads, dialogs, results, errors |
| Clips drawn by our own code | ours | spinners, adverts, carets, light changes |

Credit: the AMI Consortium (Carletta et al., 2005) and the MEVA dataset (Corona et al., WACV 2021; Kitware and IARPA). The starting encoder was trained on simulated robot images from the INTACT release (MIT). V-JEPA 2 was used only for comparison; none of its weights or outputs are in this model.

## Limits and intended use
For deciding when software should look at its own screen or the user's own camera. Not for identifying, tracking, rating or monitoring people, and not for safety or security. About 5 hours of training footage from a few rooms and six applications: expect it to be wrong elsewhere, and set the threshold on your own footage.

## Licence
MIT for code and weights. The base code, starting weights and simulated data are MIT or the author's own; AMI and MEVA are CC BY 4.0, which allows this with the credit above. No training pictures are included.
