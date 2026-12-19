# noground for TypeScript and JavaScript

Fast, low-cost computer use for any model, in any sandbox.

Most computer-use agents make one tool call per action: the model asks for a screenshot, waits, asks for a click, waits again. noground works differently:

- **No tool calls.** The model writes short action lines: `412300` clicks that pixel, `t hello` types, `k cmd+s` presses keys. A click costs about 2 tokens instead of dozens.
- **Actions run as they stream.** Each line runs the moment it is complete, while the model is still writing the next one.
- **The agent lives next to the screen.** A small static program runs inside the sandbox. It watches the screen up to 120 times a second, clicks and types locally, and runs reflexes on its own, such as "click this target wherever it appears". Your program only passes the model's pictures and text back and forth.
- **One cached conversation.** The model keeps one conversation, read from cache on every look. When little has changed it gets a small picture of just the change, or no picture at all.

Your API keys stay in your program. The sandbox never sees them.

## Install

```bash
npm install noground                 # add @e2b/desktop for E2B sandboxes
```

Needs Node 18 or later. The package is ESM and ships its own types. It has no runtime dependencies; it uses the built-in `fetch`.

## Use it

```ts
import { Computer, E2B, OpenAI } from "noground";

const pc = new Computer(new E2B(), new OpenAI("gpt-6.1-terra", { reasoningEffort: "low" }));
await pc.start();
try {
  const r = await pc.run("In Wikipedia, look up Duluth, Minnesota and tell me its population from the article");
  console.log(r.status, r.text); // done  Duluth, Minnesota's population was 86,697 at the 2020 census...
  console.log(r.usage);          // { input: ..., cached: ..., output: ... }
} finally {
  await pc.close();
}
```

Or in one call, for a single task:

```ts
import { run, Docker, Anthropic } from "noground";
const r = await run("Fill in the signup form with the test user", new Docker("my-desktop"), new Anthropic("claude-sonnet-5-5"));
```

### Models

- `new OpenAI(model, { apiKey, baseUrl = "https://api.openai.com/v1", reasoningEffort, maxTokens })`: any OpenAI-compatible Chat Completions API, including OpenRouter, vLLM and llama.cpp. The key defaults to `OPENAI_API_KEY`.
- `new Anthropic(model, { apiKey, baseUrl = "https://api.anthropic.com", maxTokens = 1024, cache = true })`: Anthropic's Messages API. The instructions and the newest message are marked for caching. The key defaults to `ANTHROPIC_API_KEY`.

Both also take `headers`, `extra` (fields added to every request), `timeout` (seconds the API may stay silent, default 120) and `fetch` (your own fetch function). The model needs to understand images. It never needs tool calling.

### Sandboxes

- `new E2B()` creates an [E2B Desktop](https://e2b.dev) sandbox and removes it at the end. `new E2B(existingSandbox)` uses one you made yourself, and `await box.streamUrl()` gives you a link to watch the screen live. Install `@e2b/desktop` and set `E2B_API_KEY`.
- `new Docker("container", { display: ":1" })` uses a running container that has an X11 display. `sdk/sandbox/Dockerfile` in the repo builds one with Chrome in it. Add `host: "user@server"` to reach Docker on another machine over SSH.
- `new Local(":1")` uses an X11 display on this Linux computer.

Any x86-64 Linux with X11 works, including Xvfb. The agent is a single static file: the SDK downloads the release that matches its version from GitHub, checks its SHA-256, and copies it into the sandbox. Set `NOGROUND_AGENT=/path/to/noground`, or pass `agent: "/path/to/noground"`, to use your own build.

### While a task runs

`run()` returns when the model says it is done, asks a question, or wants approval:

| `status` | what happened | what to do |
|---|---|---|
| `done` | finished; `text` says what it did | |
| `asked` | the model has a question in `text` | `await pc.steer("answer")`, then `await pc.resume()` |
| `confirm` | an action needs approval (see `strict`, `apps`) | `await pc.approve(id)`, or pass `onConfirm` |
| `stuck` | the same actions changed nothing three times, or every action was refused | rephrase the task, or look at the screen |
| `stopped`, `timeout`, `error` | it ended early | |

`run(task, { timeout })` takes the timeout in seconds. `onEvent` receives what happens as it happens: what the model says, each action, progress counts. `steer()` changes the task while it runs, and `stop()` stops it.

Options match the noground command line: `maxTurns` (default 200 looks per task), `strict`, `apps: ["Google-chrome"]` to allow only those apps without asking, `video`, `alwaysFull`, `holdMs`, `log` (a file inside the sandbox).

## Test it without paying for API calls

`noground proxy` answers OpenAI and Anthropic API requests with Claude Code or Codex, using your own login on your own computer. Models named `claude-*` go to Claude Code, and the rest go to Codex.

```bash
noground proxy                    # listens on 127.0.0.1:8788 only
```

```ts
new OpenAI("gpt-6.1-terra", { apiKey: "local", baseUrl: "http://127.0.0.1:8788/v1", reasoningEffort: "low" });
new Anthropic("claude-sonnet-5-5", { apiKey: "local", baseUrl: "http://127.0.0.1:8788" });
```

The proxy is for testing your integration. Check your plan's terms before you use it for anything more.

## Develop

```bash
npm install
npm test          # builds, then runs the unit tests (Node 20 or later): a fake agent and a local model server, no network
```

`live/arena.ts` runs one real task against the real agent in Docker, through `noground proxy`: it opens the arena page in grid mode and asks the model to click all 40 circles. Build it with `npx tsc -p tsconfig.test.json`, then run `NG_PAGE=../../bench/arena.html node dist-test/live/arena.js openai` (or `anthropic`).
