# noground for Python

Fast, low-cost computer use for any model, in any sandbox.

Most computer-use agents make one tool call per action: the model asks for a screenshot, waits, asks for a click, waits again. noground works differently:

- **No tool calls.** The model writes short action lines: `412300` clicks that pixel, `t hello` types, `k cmd+s` presses keys. A click costs about 2 tokens instead of dozens.
- **Actions run as they stream.** Each line runs the moment it is complete, while the model is still writing the next one.
- **The agent lives next to the screen.** A small static program runs inside the sandbox. It watches the screen up to 120 times a second, clicks and types locally, and runs reflexes on its own, such as "click this target wherever it appears". Your program only passes the model's pictures and text back and forth.
- **One cached conversation.** The model keeps one conversation, read from cache on every look. When little has changed it gets a small picture of just the change, or no picture at all.

Your API keys stay in your program. The sandbox never sees them.

## Install

```bash
pip install noground            # add [e2b] for E2B sandboxes
```

## Use it

```python
import asyncio
from noground import Computer, E2B, OpenAI

async def main():
    async with Computer(E2B(), OpenAI("gpt-6.1-terra", reasoning_effort="low")) as pc:
        r = await pc.run("In Wikipedia, look up Duluth, Minnesota and tell me its population from the article")
        print(r.status, r.text)       # done  Duluth, Minnesota's population was 86,697 at the 2020 census...
        print(r.usage)                # Usage(input=..., cached=..., output=...)

asyncio.run(main())
```

Or in one line, for a single task:

```python
from noground import run, Docker, Anthropic
r = run("Fill in the signup form with the test user", Docker("my-desktop"), Anthropic("claude-sonnet-5-5"))
```

### Models

- `OpenAI(model, api_key=None, base_url="https://api.openai.com/v1", reasoning_effort=None)`: any OpenAI-compatible Chat Completions API, including OpenRouter, vLLM and llama.cpp. The key defaults to `OPENAI_API_KEY`.
- `Anthropic(model, api_key=None, base_url="https://api.anthropic.com")`: Anthropic's Messages API. The instructions and the newest message are marked for caching. The key defaults to `ANTHROPIC_API_KEY`.

The model needs to understand images. It never needs tool calling.

### Sandboxes

- `E2B()` creates an [E2B Desktop](https://e2b.dev) sandbox and removes it at the end. `E2B(existing_sandbox)` uses one you made yourself, and `.stream_url()` gives you a link to watch the screen live.
- `Docker("container", display=":1")` uses a running container that has an X11 display. `sdk/sandbox/Dockerfile` in the repo builds one with Chrome in it. Add `host="user@server"` to reach Docker on another machine over SSH.
- `Local(":1")` uses an X11 display on this Linux computer.

Any x86-64 Linux with X11 works, including Xvfb. The agent is a single static file: the SDK downloads the release that matches its version from GitHub, checks its SHA-256, and copies it into the sandbox. Set `NOGROUND_AGENT=/path/to/noground` to use your own build.

### While a task runs

`run()` returns when the model says it is done, asks a question, or wants approval:

| `status` | what happened | what to do |
|---|---|---|
| `done` | finished; `text` says what it did | |
| `asked` | the model has a question in `text` | `await pc.steer("answer")`, then `await pc.resume()` |
| `confirm` | an action needs approval (see `strict`, `apps`) | `await pc.approve(id)`, or pass `on_confirm=` |
| `stuck` | the same actions changed nothing three times, or every action was refused | rephrase the task, or look at the screen |
| `stopped`, `timeout`, `error` | it ended early | |

`on_event=` receives what happens as it happens: what the model says, each action, progress counts. `steer()` changes the task while it runs, and `stop()` stops it.

Options match the noground command line: `max_turns` (default 200 looks per task), `strict`, `apps=["Google-chrome"]` to allow only those apps without asking, `video`, `always_full`, `hold_ms`, `log` (a file inside the sandbox).

## Test it without paying for API calls

`noground proxy` answers OpenAI and Anthropic API requests with Claude Code or Codex, using your own login on your own computer. Models named `claude-*` go to Claude Code, and the rest go to Codex. It keeps one warm conversation per chat, so every look is read from cache just as it is in noground itself.

```bash
noground proxy                    # listens on 127.0.0.1:8788 only
```

```python
OpenAI("gpt-6.1-terra", api_key="local", base_url="http://127.0.0.1:8788/v1", reasoning_effort="low")
Anthropic("claude-sonnet-5-5", api_key="local", base_url="http://127.0.0.1:8788")
```

The proxy is for testing your integration. Check your plan's terms before you use it for anything more.

## How close is it to noground itself?

It is the same engine. The agent in the sandbox is noground, and only the model connection moves out to your program. `tests/parity.py` runs the same tasks three ways: noground on its own, the SDK in OpenAI format, and the SDK in Anthropic format. The results are in [docs/SDK.md](https://github.com/tcmartin/noground/blob/main/docs/SDK.md).
