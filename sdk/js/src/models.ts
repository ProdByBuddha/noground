/**
 * Model connections: any OpenAI-compatible chat API, or Anthropic's Messages API.
 *
 * noground never uses tool calls. The model writes short action lines as plain text, and every line runs inside the
 * sandbox the moment it is complete. So a model here only has to stream text.
 */

/** Tokens, the way noground counts them: `input` was not read from cache (cache writes included), `cached` was. */
export interface Usage {
  input: number;
  cached: number;
  output: number;
}

export function emptyUsage(): Usage {
  return { input: 0, cached: 0, output: 0 };
}

export function addUsage(a: Usage, b: Usage): Usage {
  return { input: a.input + b.input, cached: a.cached + b.cached, output: a.output + b.output };
}

/** The model API refused a request or broke off. The conversation it belonged to cannot go on. */
export class ModelError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ModelError";
  }
}

/** One message in a conversation, in the shape the model's API expects. */
export type Message = { role: string; content: unknown };

/** What a model stream yields: a piece of the reply, or the reply's token counts. */
export type Piece = string | { usage: Usage };

/** A chat model. Subclasses turn one conversation into a streaming request. */
export abstract class Model {
  abstract user(imageB64: string | null | undefined, text: string): Message;

  assistant(text: string): Message {
    return { role: "assistant", content: text };
  }

  /** Streams the reply to `messages`. Stops with an AbortError when `signal` is aborted. */
  abstract stream(system: string, messages: Message[], signal?: AbortSignal): AsyncIterable<Piece>;

  async close(): Promise<void> {}
}

interface Common {
  apiKey?: string;
  baseUrl?: string;
  headers?: Record<string, string>;
  /** Extra fields merged into every request body. */
  extra?: Record<string, unknown>;
  /** Seconds to wait for the API to say anything (the first reply, or the next piece of it). Default 120. */
  timeout?: number;
  /** Your own fetch, for proxies or tests. Defaults to the global fetch. */
  fetch?: typeof fetch;
}

/**
 * Posts `body` and yields server-sent events as [event name, parsed data].
 * The request is aborted if `signal` is, or if the API goes quiet for longer than `timeout` seconds.
 */
async function* postSse(
  f: typeof fetch,
  url: string,
  headers: Record<string, string>,
  body: unknown,
  timeout: number,
  signal?: AbortSignal,
): AsyncGenerator<[string, any]> {
  const ac = new AbortController();
  let timedOut = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const arm = () => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      timedOut = true;
      ac.abort();
    }, timeout * 1000);
  };
  const onAbort = () => ac.abort(signal?.reason);
  if (signal?.aborted) throw abortError();
  signal?.addEventListener("abort", onAbort, { once: true });
  arm();
  try {
    let resp: Response;
    try {
      resp = await f(url, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "text/event-stream", ...headers },
        body: JSON.stringify(body),
        signal: ac.signal,
      });
    } catch (e) {
      throw failure(e, timedOut, timeout, signal);
    }
    if (resp.status >= 400) {
      const text = (await resp.text().catch(() => "")).slice(0, 500);
      throw new ModelError(`${resp.status} from the model API: ${text}`);
    }
    if (!resp.body) throw new ModelError("the model API sent no reply body");
    const reader = (resp.body as ReadableStream<Uint8Array>).getReader();
    const decoder = new TextDecoder();
    let buf = "";
    let event = "";
    try {
      for (;;) {
        let chunk: { done: boolean; value?: Uint8Array };
        try {
          chunk = await reader.read();
        } catch (e) {
          throw failure(e, timedOut, timeout, signal);
        }
        if (chunk.done) break;
        arm();
        buf += decoder.decode(chunk.value, { stream: true });
        let nl: number;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, nl).replace(/\r$/, "");
          buf = buf.slice(nl + 1);
          if (line.startsWith("event:")) {
            event = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            const data = line.slice(5).trim();
            if (data === "[DONE]") return;
            let v: unknown;
            try {
              v = JSON.parse(data);
            } catch {
              continue;
            }
            if (signal?.aborted) throw abortError();
            yield [event, v];
          } else if (line === "") {
            event = "";
          }
        }
      }
    } finally {
      reader.cancel().catch(() => {});
    }
  } finally {
    if (timer) clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

function abortError(): Error {
  const e = new Error("the reply was stopped");
  e.name = "AbortError";
  return e;
}

function failure(e: unknown, timedOut: boolean, timeout: number, signal?: AbortSignal): Error {
  if (signal?.aborted) return abortError();
  if (timedOut) return new ModelError(`the model API said nothing for ${timeout} seconds`);
  if (e instanceof ModelError) return e;
  const err = e as { message?: string; cause?: { message?: string } };
  const why = err?.cause?.message ? `${err.message}: ${err.cause.message}` : (err?.message ?? String(e));
  return new ModelError(`could not reach the model API: ${why}`);
}

function trimSlash(s: string): string {
  return s.replace(/\/+$/, "");
}

export interface OpenAIOptions extends Common {
  /** Sent only when set; noground's own tests use "low". */
  reasoningEffort?: string;
  maxTokens?: number;
}

/**
 * Any OpenAI-compatible Chat Completions API: OpenAI, OpenRouter, vLLM, llama.cpp, Together, and others.
 *
 *     new OpenAI("gpt-6.1-terra", { reasoningEffort: "low" })
 */
export class OpenAI extends Model {
  readonly model: string;
  apiKey: string;
  baseUrl: string;
  reasoningEffort?: string;
  maxTokens?: number;
  headers: Record<string, string>;
  extra: Record<string, unknown>;
  timeout: number;
  private f: typeof fetch;

  constructor(model: string, opts: OpenAIOptions = {}) {
    super();
    this.model = model;
    this.apiKey = opts.apiKey ?? process.env.OPENAI_API_KEY ?? "";
    this.baseUrl = opts.baseUrl ?? "https://api.openai.com/v1";
    this.reasoningEffort = opts.reasoningEffort;
    this.maxTokens = opts.maxTokens;
    this.headers = opts.headers ?? {};
    this.extra = opts.extra ?? {};
    this.timeout = opts.timeout ?? 120;
    this.f = opts.fetch ?? globalThis.fetch;
  }

  user(imageB64: string | null | undefined, text: string): Message {
    const parts: unknown[] = [];
    if (imageB64) parts.push({ type: "image_url", image_url: { url: `data:image/jpeg;base64,${imageB64}` } });
    parts.push({ type: "text", text });
    return { role: "user", content: parts };
  }

  async *stream(system: string, messages: Message[], signal?: AbortSignal): AsyncIterable<Piece> {
    const body: Record<string, unknown> = {
      model: this.model,
      stream: true,
      stream_options: { include_usage: true },
      messages: [{ role: "system", content: system }, ...messages],
    };
    if (this.reasoningEffort) body.reasoning_effort = this.reasoningEffort;
    if (this.maxTokens) body.max_completion_tokens = this.maxTokens;
    Object.assign(body, this.extra);
    const headers = { authorization: `Bearer ${this.apiKey}`, ...this.headers };
    for await (const [, v] of postSse(this.f, trimSlash(this.baseUrl) + "/chat/completions", headers, body, this.timeout, signal)) {
      if (v?.error) throw new ModelError(String(v.error.message ?? JSON.stringify(v.error)));
      for (const c of v?.choices ?? []) {
        const t = c?.delta?.content;
        if (t) yield t as string;
      }
      const u = v?.usage;
      if (u) {
        const prompt = u.prompt_tokens ?? 0;
        const cached = u.prompt_tokens_details?.cached_tokens ?? 0;
        yield { usage: { input: prompt - cached, cached, output: u.completion_tokens ?? 0 } };
      }
    }
  }
}

export interface AnthropicOptions extends Common {
  maxTokens?: number;
  /** Mark the instructions and the newest message for caching. Default true. */
  cache?: boolean;
}

/**
 * Anthropic's Messages API. The instructions and the newest message are marked for caching, so each look
 * re-reads the conversation from cache, as in noground.
 */
export class Anthropic extends Model {
  readonly model: string;
  apiKey: string;
  baseUrl: string;
  maxTokens: number;
  cache: boolean;
  headers: Record<string, string>;
  extra: Record<string, unknown>;
  timeout: number;
  private f: typeof fetch;

  constructor(model = "claude-sonnet-5-5", opts: AnthropicOptions = {}) {
    super();
    this.model = model;
    this.apiKey = opts.apiKey ?? process.env.ANTHROPIC_API_KEY ?? "";
    this.baseUrl = opts.baseUrl ?? "https://api.anthropic.com";
    this.maxTokens = opts.maxTokens ?? 1024;
    this.cache = opts.cache ?? true;
    this.headers = opts.headers ?? {};
    this.extra = opts.extra ?? {};
    this.timeout = opts.timeout ?? 120;
    this.f = opts.fetch ?? globalThis.fetch;
  }

  user(imageB64: string | null | undefined, text: string): Message {
    const parts: unknown[] = [];
    if (imageB64) parts.push({ type: "image", source: { type: "base64", media_type: "image/jpeg", data: imageB64 } });
    parts.push({ type: "text", text });
    return { role: "user", content: parts };
  }

  assistant(text: string): Message {
    // The API refuses an empty assistant turn; a reply that was stopped before it said anything still happened.
    return { role: "assistant", content: text || "(stopped)" };
  }

  async *stream(system: string, messages: Message[], signal?: AbortSignal): AsyncIterable<Piece> {
    let msgs = messages;
    let sys: unknown = system;
    if (this.cache && messages.length) {
      sys = [{ type: "text", text: system, cache_control: { type: "ephemeral" } }];
      const last = messages[messages.length - 1];
      const content = Array.isArray(last.content)
        ? last.content.map((p) => ({ ...(p as object) }))
        : [{ type: "text", text: String(last.content) }];
      (content[content.length - 1] as Record<string, unknown>).cache_control = { type: "ephemeral" };
      msgs = [...messages.slice(0, -1), { ...last, content }];
    }
    const body = { model: this.model, max_tokens: this.maxTokens, stream: true, system: sys, messages: msgs, ...this.extra };
    const headers = { "x-api-key": this.apiKey, "anthropic-version": "2023-06-01", ...this.headers };
    const usage = emptyUsage();
    for await (const [ev, v] of postSse(this.f, trimSlash(this.baseUrl) + "/v1/messages", headers, body, this.timeout, signal)) {
      const kind = v?.type ?? ev;
      if (kind === "content_block_delta" && v?.delta?.type === "text_delta") {
        yield v.delta.text as string;
      } else if (kind === "message_start" || kind === "message_delta") {
        const u = kind === "message_start" ? v?.message?.usage : v?.usage;
        if (u) {
          usage.input = Math.max(usage.input, (u.input_tokens ?? 0) + (u.cache_creation_input_tokens ?? 0));
          usage.cached = Math.max(usage.cached, u.cache_read_input_tokens ?? 0);
          usage.output = Math.max(usage.output, u.output_tokens ?? 0);
        }
      } else if (kind === "error") {
        throw new ModelError(String(v?.error?.message ?? JSON.stringify(v)));
      }
    }
    yield { usage };
  }
}
