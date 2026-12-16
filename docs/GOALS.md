# noground: goals

An open computer-use harness with Skydive's real-time feel at a fraction of the cost, built on subscriptions people already pay for.

## Requirements
1. Mac version first, then Linux.
2. Models: GPT-6.1 Terra through Codex, Sonnet 5.5 through Claude Code, and a local Qwen model. Never an API key. The only keyed endpoint allowed is a local model on the user's own computers.
3. The frontier model itself decides every action. No smaller decision model in between.
4. Actions are streamed text tokens, not tool calls.
5. Look the way a person looks: a moving high-detail window plus a cheap overview, and no tokens spent on an unchanged screen.
6. Many clicks per second, real-time steering (type or talk while it works), narration and on-screen feedback.
7. Unit, integration, regression and smoke tests; formal verification for the tricky parts.
8. Most testing on Claude Code, because the Codex budget is small.
9. Demo videos that are easy to reshoot.

## What Skydive is (OpenAI, December 14, 2026)
- GPT-6.1 Terra with live desktop video and audio interleaved with its reasoning. Mac only, Pro and Business Premium plans.
- "Over 300 clicks per MINUTE" in Fastest mode (about 5 per second), measured on a synthetic test where the model clicks a moving target. Not 300 per second.
- 17x (Default) and 26x (Fastest) faster reaction than ChatGPT computer use with Terra. About 2 minutes per OSWorld 2.1 task versus 11.
- Pro 500: 25 h/week on Default, 2.7 h/week on Fastest.
- Pauses before sending messages or deleting files. Moving the mouse takes over. Escape twice stops it.
- Livestream demos: draw on screen, 2048 by voice and then alone, Gmail draft that waits for "send it", live Excalidraw diagram, finding a video moment, Photo Booth rock-paper-scissors, Illustrator clock with a moving second hand, Premiere by voice.

## Measured here (December 15, 2026)
Warm Claude Code session (`claude -p`, stream-json both ways, no tools, own system prompt, subscription login, API keys removed from the environment):

| | result |
|---|---|
| Sonnet 5.5, effort low, 768x432 JPEG in, first token | 0.76-1.18 s warm, 2.6-2.9 s for the first two turns |
| Haiku 5.5 | 0.60-0.83 s warm |
| New tokens per turn (image + text), rest read from cache | ~473 |
| Output speed | ~210-260 tokens/s |

Cost of 40 random clicks, Sonnet 5.5, each echoed exactly:

| encoding | tokens per click | clicks per second while streaming |
|---|---|---|
| `⌖xxx,yyy⎆` (original plan) | 9.05 | 23 |
| `c x,y` + newline | 6.03 | 43 |
| `x,y;` | 4.05 | 62 |
| `xxxyyy` + newline | 3.02 | 86 |

Rare Unicode symbols are the most expensive option. A run of three digits is one token.

Codex's app-server supports custom base instructions, text deltas, `turn/steer`, `turn/interrupt`, effort and service tier. Terra has not been measured yet.

## Constraints found
- Modern Linux desktops often run Wayland, where X11 capture and xdotool do not work on the real desktop. The first Linux version uses X11, including virtual screens.
- Small local models need their output held to the action grammar, and may point better in thousandths than in pixels.
