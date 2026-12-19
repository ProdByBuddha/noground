# The noground SDK

noground as a library, for products that run computer use in cloud sandboxes with any model.

## Why build it

Before building it we looked for a general library that does fast, low-token computer use and can be embedded in a product (checked December 19, 2026). There wasn't one:

- **Sandbox SDKs** such as E2B Desktop and Cua start the computer and move the mouse, but they have no agent. E2B Desktop also runs each click and screenshot as a separate command in the sandbox, so every action waits on the network.
- **Agent loops** such as Anthropic's computer-use reference, OpenAI's CUA sample and E2B's Surf make one tool call per action, with a screenshot after each.
- **Browser agents** such as browser-use and Stagehand work only in a browser, through the page's structure.
- **Freefall** and other open Skydive clones are apps, not libraries.

None of them streams plain action lines, keeps reflexes next to the screen, or sends small pictures of just what changed.

## How it works

```
your program (Python or TypeScript)                 sandbox (E2B, Docker, any Linux with X11)
  Computer.run("task")  ──── task, steering ────▶  noground serve
  model API  ◀── picture + status, when needed ───  watches the screen up to 120 times a second,
             ─── the reply, as it streams ──────▶   clicks, types, runs reflexes, checks each target
```

The program in the sandbox is noground itself. It is a single static Linux file, about 2 MB. Only the model connection moves out of it: when noground needs the model, it writes a JSON line with the picture and the status (see `src/relay.rs`), and the SDK sends that to the API and streams the reply back. So:

- **Your API key never enters the sandbox.** Neither does any other secret.
- **Seeing and clicking never wait on the network.** Reflexes such as "click this target wherever it appears" run inside the sandbox at full speed.
- **Any model that reads images works.** It needs no tool calling. The SDK speaks OpenAI's Chat Completions format (OpenAI, OpenRouter, vLLM, llama.cpp and others) and Anthropic's Messages format, with caching marked so each look re-reads the conversation from cache.

## Testing without paying for API calls

`noground proxy` answers OpenAI and Anthropic API requests with Claude Code or Codex, using the login already on the computer. It listens on 127.0.0.1 only, and the model processes it starts get no API keys. Requests are stateless and carry the whole chat. The proxy keeps one warm conversation per chat, matched by a fingerprint of the history it has already seen, and sends only the newest message. So a chat that grows one turn at a time costs what it costs in noground. A property test (`tests/bridge.rs`) checks that, however several chats interleave, each one keeps a single conversation.

## How close it is to noground itself

`sdk/python/tests/parity.py` runs the same task three ways, in a fresh sandbox each time (Docker, Xvfb at 1280×800, Chrome):

- **noground**: the command-line app, looking at the sandbox's screen.
- **SDK, OpenAI format**: the agent inside the sandbox, the model reached through the proxy in Chat Completions format.
- **SDK, Anthropic format**: the same, in Messages format.

Model: GPT-6.1 Terra at low effort, through Codex, for all three. Two seeds per task, run in turn. Done on December 19, 2026.

| task | | noground | SDK, OpenAI | SDK, Anthropic |
|---|---|---|---|---|
| click 40 circles once each | all 40, no misses | 2 of 2 | 2 of 2 | 2 of 2 |
| | seconds | 6.8 | 8.8 | 8.8 |
| | input tokens (uncached) | 28,666 (5,094) | 28,626 (5,758) | 33,084 (5,413) |
| fill in a 7-field form | all 7 right | 2 of 2 | 2 of 2 | 2 of 2 |
| | seconds | 8.2 | 6.2 | 6.7 |
| | input tokens (uncached) | 28,168 (2,803) | 29,113 (2,219) | 33,343 (1,669) |
| click Open file the moment it appears | clicked, never early | 2 of 2 | 2 of 2 | 2 of 2 |
| | reaction, ms | 881, 753 | 828, 1,110 | 864, 1,218 |
| | input tokens (uncached) | 50,986 (3,059) | 46,970 (2,204) | 50,985 (1,650) |

Every run of every variant got every task right, with about the same tokens and time. The token counts are noground's own, and they include the warm-up. In these runs, the SDK's count of what the API reported matched them exactly. Since December 19 the SDK leaves the warm-up out of a task's `usage` (it stays in the session total, `usage` on the computer), so a task's count is now lower than noground's own by the warm-up.

**Clicking a jumping circle for 30 seconds** (model speed matters most here, and it varies from minute to minute). In the first rounds the SDK in Anthropic format got fewer hits: 21.8 on average against 25 for noground and 24.4 for the OpenAI format. The cause was a bug in the proxy, not the SDK. A reply that was stopped comes back to the proxy cut short, or as the placeholder "(stopped)" in Anthropic format, so the proxy did not recognize the chat and opened a fresh, uncached conversation. Once fixed, four more rounds in rotated order:

| | noground | SDK, OpenAI | SDK, Anthropic |
|---|---|---|---|
| hits per run | 17, 20, 21, 21 | 20, 14, 17, 19 | 27, 19, 22, 18 |
| average | 19.8 | 17.5 | 21.5 |

The differences are smaller than the spread from run to run, and no variant comes out behind across rounds.

## Live checks beyond the table

- **Claude, from another computer:** the SDK on a Mac, the sandbox in Docker on a Linux server over SSH, Claude Sonnet 5.5 through the proxy in Anthropic format. All 40 circles in 3.5 seconds with no misses, from one look.
- **A real website:** "In Wikipedia, look up Duluth, Minnesota and tell me its population from the article." Claude closed the donation banner, searched, opened the article and answered in 11.5 seconds from start, in 5 looks, with 86% of the input read from cache. That is about 1.6¢ at Sonnet 5.5 API prices.
- **TypeScript:** the same 40-circle task through both formats, 40 of 40 each.

## Unit tests

- Rust (`cargo test --test bridge`): the relay's line protocol, both request formats, warm-conversation matching (including a property test), stopping a reply when the reader leaves, and valid stream output.
- Python (`sdk/python/tests/test_sdk.py`) and TypeScript (`sdk/js`, `npm test`): a fake agent and fake model APIs. They cover the history sent to the model, usage parsing, cache marking, interrupts, model errors, questions, approvals and steering. A stop that lands before a reply begins, during it, or after it ends gives each message exactly one ending, and only the stopped one ends early. Testing this found a real bug in both SDKs: a stop that came before the reply began was lost. It is fixed, and the test stays in the suite. A second test covers an agent that asks for its warm-up a moment after it says it is ready, as the real one does. That warm-up could be counted toward the first task. Now `start()` waits for the warm-up to finish, which adds at most about half a second before the first task, since that task's message would wait behind the warm-up anyway.

## Not tested yet

- **E2B itself.** The E2B adapter follows E2B's SDK, and the TypeScript one is tested against a mock, but neither has run in a real E2B sandbox, because that needs an E2B API key.
- Paid API endpoints. The proxy stands in for them; a paid run will show whether caching saves as much there.
