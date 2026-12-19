/**
 * A computer that a model uses in real time.
 *
 * The agent inside the sandbox watches the screen up to 120 times a second, clicks and types, and runs reflexes on its own.
 * When it needs the model, it sends a picture and a line of status here; this side asks the model and streams the reply back.
 */

import { agentPath } from "./agent.js";
import { addUsage, emptyUsage, type Message, type Model, type Usage } from "./models.js";
import { LineQueue, type Process, type Sandbox } from "./sandboxes.js";

/** Something that happened during a task: `type` is done, ask, confirm, say, stopped, action, progress, show or model_error. */
export type Event = { type: string; [key: string]: unknown };
export type OnEvent = (e: Event) => void | Promise<void>;
/** Decides whether an action that needs approval may go ahead. Gets the action's label. */
export type OnConfirm = (label: string) => boolean | Promise<boolean>;

/**
 * How a task ended. `status` is done, asked (the model has a question; answer with `steer`), stuck (the same actions changed nothing three times, or every action was refused), confirm (an action
 * waits for approval), stopped, timeout or error.
 */
export class Result {
  constructor(
    public status: string,
    public text = "",
    public usage: Usage = emptyUsage(),
    public seconds = 0,
    public calls = 0,
    public events: Event[] = [],
  ) {}

  get ok(): boolean {
    return this.status === "done";
  }
}

export interface ComputerOptions {
  /** How often the model may look per task. Default 200. */
  maxTurns?: number;
  /** Ask before anything that cannot be identified. */
  strict?: boolean;
  /** Apps that may be used without asking, for example ["Google-chrome"]. */
  apps?: string[];
  /** Send movement as video strips. Default true. */
  video?: boolean;
  /** Always send the whole screen. */
  alwaysFull?: boolean;
  /** Milliseconds to hold a click. Default 6. */
  holdMs?: number;
  /** The agent binary on this computer. See agentPath(). */
  agent?: string;
  /** Where the agent goes inside the sandbox. Default /tmp/noground-agent. */
  remotePath?: string;
  /** A log file inside the sandbox. */
  log?: string;
  onEvent?: OnEvent;
  /** Answers approval requests. Without it, run() returns with status "confirm". */
  onConfirm?: OnConfirm;
}

/** One conversation with the model. Messages are answered one at a time, in order. */
export class Conversation {
  history: Message[] = [];
  dead = false;
  private queue = new LineQueue<[string | null, string, number]>();
  private current: AbortController | null = null;
  /** Messages handed over but not yet begun, and whether the next one was stopped before it began. */
  private pending = 0;
  private cut = false;

  constructor(private c: Computer, private sid: number, private system: string) {
    void this.work();
  }

  private async work(): Promise<void> {
    for await (const [image, text, task] of this.queue) {
      this.pending--;
      try {
        this.history.push(this.c.model.user(image, text));
        if (this.cut) {
          // Stopped before it began: the message still happened, and the agent hears that the reply ended early.
          this.cut = false;
          this.history.push(this.c.model.assistant(""));
          await this.c.tell({ op: "model_end", s: this.sid, normal: false, usage: emptyUsage() });
          continue;
        }
        await this.answer(task);
        if (this.c.closing) return;
      } finally {
        if (task === 0) this.c.warmingDone();
      }
    }
  }

  private async answer(task: number): Promise<void> {
    const ac = new AbortController();
    this.current = ac;
    const said: string[] = [];
    let usage = emptyUsage();
    let normal = true;
    try {
      for await (const piece of this.c.model.stream(this.system, this.history, ac.signal)) {
        if (ac.signal.aborted) break;
        if (typeof piece === "string") {
          said.push(piece);
          await this.c.tell({ op: "model", s: this.sid, d: piece });
        } else {
          usage = piece.usage;
        }
      }
      if (ac.signal.aborted) normal = false;
    } catch (e) {
      if (ac.signal.aborted) {
        normal = false;
      } else {
        // Every failure ends the conversation the same way.
        const error = String((e as Error)?.message ?? e).slice(0, 300);
        this.dead = true;
        await this.c.tell({ op: "model_dead", s: this.sid, error });
        this.c.event({ type: "model_error", error });
        return;
      }
    } finally {
      this.current = null;
    }
    if (this.c.closing) return;
    // A reply that was stopped stays in the history as far as it got, so the model knows what it already did.
    this.history.push(this.c.model.assistant(said.join("")));
    this.c.used(usage, task);
    await this.c.tell({ op: "model_end", s: this.sid, normal, usage });
  }

  send(image: string | null, text: string): void {
    if (!this.dead) {
      this.pending++;
      if (this.c.task === 0) this.c.warmingBegin();
      this.queue.push([image, text, this.c.task]);
    }
  }

  /** Stops the reply under way. If the next message has not begun yet, it is stopped as soon as it begins,
   * the way noground's own Codex connection does, so a stop is never lost and never hits a later reply. */
  interrupt(): void {
    if (this.current) this.current.abort();
    else if (this.pending > 0) this.cut = true;
  }

  close(): void {
    this.interrupt();
    this.queue.end();
  }
}

interface Deferred<T> {
  promise: Promise<T>;
  resolve: (v: T) => void;
  settled: boolean;
}

function deferred<T>(): Deferred<T> {
  let resolve!: (v: T) => void;
  const d = { settled: false } as Deferred<T>;
  d.promise = new Promise<T>((r) => (resolve = r));
  d.resolve = (v) => {
    if (!d.settled) {
      d.settled = true;
      resolve(v);
    }
  };
  return d;
}

/** Resolves with `p`, or with `undefined` after `seconds`. */
function within<T>(p: Promise<T>, seconds?: number | null): Promise<T | undefined> {
  if (seconds == null) return p;
  let t: ReturnType<typeof setTimeout>;
  return Promise.race([p, new Promise<undefined>((r) => (t = setTimeout(() => r(undefined), seconds * 1000)))]).finally(() => clearTimeout(t));
}

/**
 * A sandboxed computer, driven by a model through noground.
 *
 *     const pc = new Computer(new E2B(), new OpenAI("gpt-6.1-terra"));
 *     await pc.start();
 *     const r = await pc.run("Open the browser and find the weather in Paris");
 *     console.log(r.status, r.text, r.usage);
 *     await pc.close();
 *
 * Options match the noground command line: `maxTurns` caps how often the model looks per task, `strict` asks
 * before anything that cannot be identified, `apps` limits which apps may be used without asking.
 */
export class Computer {
  readonly sandbox: Sandbox;
  readonly model: Model;
  readonly args: string[];
  /** The screen size in pixels, once the agent is ready. */
  screen: [number, number] | null = null;
  /** The agent's version. */
  version = "";
  /** The agent's totals, sent when it ends. */
  stats: Record<string, unknown> = {};
  /** @internal */
  closing = false;

  private agent?: string;
  private remotePath: string;
  private onEvent?: OnEvent;
  private onConfirm?: OnConfirm;
  private proc: Process | null = null;
  private convs = new Map<number, Conversation>();
  private ready = deferred<void>();
  private reader: Promise<void> | null = null;
  private current: Deferred<[string, string]> | null = null;
  private runUsage = emptyUsage();
  private runCalls = 0;
  /** Which task model calls belong to: a call counts toward the task during which it was asked. */
  task = 0;
  /**
   * Model calls the agent makes before the first task (its warm-up). start() waits for them, so they never count
   * toward a task: the agent asks for them before it hears of the task, but they can reach us after.
   */
  private warming = 0;
  private warmStarted = deferred<void>();
  private warmDone = deferred<void>();
  /** Every token used since start(), warm-up included. A Result counts only the calls made during its task. */
  usage: Usage = emptyUsage();
  private events: Event[] = [];
  private writing: Promise<void> = Promise.resolve();

  constructor(sandbox: Sandbox, model: Model, opts: ComputerOptions = {}) {
    this.sandbox = sandbox;
    this.model = model;
    const args = ["--max-turns", String(opts.maxTurns ?? 200), "--hold", String(opts.holdMs ?? 6)];
    if (opts.strict) args.push("--strict");
    if (opts.apps?.length) args.push("--apps", opts.apps.join(","));
    if (opts.video === false) args.push("--no-video");
    if (opts.alwaysFull) args.push("--always-full");
    if (opts.log) args.push("--log", opts.log);
    this.args = args;
    this.agent = opts.agent;
    this.remotePath = opts.remotePath ?? "/tmp/noground-agent";
    this.onEvent = opts.onEvent;
    this.onConfirm = opts.onConfirm;
  }

  /** Starts the sandbox and the agent in it. Waits until the agent sees the screen. */
  async start(): Promise<void> {
    await this.sandbox.start();
    await this.sandbox.put(await agentPath(this.agent), this.remotePath);
    this.proc = await this.sandbox.spawn([this.remotePath, "serve", ...this.args], { RUST_BACKTRACE: "0" });
    this.reader = this.read();
    const started = await within(this.ready.promise.then(() => true), 60);
    if (!started) {
      await this.close();
      throw new Error("the noground agent did not start; is there an X11 display in the sandbox?");
    }
    if (this.screen === null) {
      const why = (this.stats.error as string) || "no reason given";
      await this.close();
      throw new Error(`the noground agent stopped: ${why}`);
    }
    // The agent warms up right after it is ready. The first task's message waits behind the warm-up in the
    // same conversation anyway, so waiting here costs nothing and keeps the warm-up out of the task's usage.
    if ((await within(this.warmStarted.promise.then(() => true), 1)) === true) await within(this.warmDone.promise, 60);
  }

  /**
   * Gives the model a task and waits until it is done, asks something, or needs approval.
   * `timeout` is in seconds; when it runs out the task is stopped and the status is "timeout".
   */
  async run(task: string, opts: { timeout?: number } = {}): Promise<Result> {
    if (this.proc === null) await this.start();
    if (this.current && !this.current.settled) throw new Error("a task is already running; use steer() to change it");
    this.current = deferred();
    this.runUsage = emptyUsage();
    this.runCalls = 0;
    this.events = [];
    this.task += 1;
    const t0 = performance.now();
    await this.tell({ op: "task", text: task });
    const got = await within(this.current.promise, opts.timeout);
    if (got === undefined) await this.stop();
    const [status, text] = got ?? ["timeout", ""];
    return new Result(status, text, this.runUsage, (performance.now() - t0) / 1000, this.runCalls, this.events);
  }

  /** Waits for the current task again, for example after answering a question with steer(). */
  async resume(opts: { timeout?: number } = {}): Promise<Result> {
    this.current = deferred();
    const t0 = performance.now();
    const got = await within(this.current.promise, opts.timeout);
    const [status, text] = got ?? ["timeout", ""];
    return new Result(status, text, this.runUsage, (performance.now() - t0) / 1000, this.runCalls, this.events);
  }

  /** Tells the model something while it works, or answers its question. */
  async steer(text: string): Promise<void> {
    await this.tell({ op: "steer", text });
  }

  /** Answers an approval request (the `id` of a confirm event). */
  async approve(confirmId: number, yes = true): Promise<void> {
    await this.tell({ op: yes ? "yes" : "no", id: confirmId });
  }

  /** Stops the task. The agent stays ready for the next one. */
  async stop(): Promise<void> {
    await this.tell({ op: "stop" });
  }

  /** Ends the agent and, if this created it, the sandbox. */
  async close(): Promise<void> {
    this.closing = true;
    if (this.proc !== null) {
      try {
        await this.tell({ op: "quit" });
      } catch {
        // The agent may already be gone.
      }
      if (this.reader) await within(this.reader.catch(() => {}), 5);
      await this.proc.kill();
      this.proc = null;
    }
    for (const c of this.convs.values()) c.close();
    this.convs.clear();
    await this.sandbox.close();
    await this.model.close();
  }

  // ---- inside ----

  /** @internal Sends one line to the agent. Lines are written one at a time, in order. */
  tell(v: Record<string, unknown>): Promise<void> {
    const p = this.proc;
    if (p === null) return Promise.resolve();
    const next = this.writing.then(() => p.write(JSON.stringify(v)));
    this.writing = next.catch(() => {});
    return next;
  }

  /** @internal */
  warmingBegin(): void {
    this.warming += 1;
    this.warmStarted.resolve();
  }

  /** @internal */
  warmingDone(): void {
    this.warming -= 1;
    if (this.warming === 0) this.warmDone.resolve();
  }

  /** @internal */
  used(u: Usage, task = -1): void {
    this.usage = addUsage(this.usage, u);
    if (task !== this.task) return;
    this.runUsage = addUsage(this.runUsage, u);
    this.runCalls += 1;
  }

  /** @internal */
  event(e: Event): void {
    this.events.push(e);
    if (this.onEvent) {
      try {
        const r = this.onEvent(e);
        if (r && typeof (r as Promise<void>).catch === "function") (r as Promise<void>).catch(() => {});
      } catch {
        // A failing listener must not stop the task.
      }
    }
  }

  private finish(status: string, text = ""): void {
    this.current?.resolve([status, text]);
  }

  private async confirm(id: number, label: string): Promise<void> {
    let ok = false;
    try {
      ok = Boolean(await this.onConfirm!(label));
    } catch {
      ok = false;
    }
    await this.approve(id, ok).catch(() => {});
  }

  private async read(): Promise<void> {
    const p = this.proc!;
    try {
      for await (const line of p.lines()) {
        let v: any;
        try {
          v = JSON.parse(line);
        } catch {
          continue;
        }
        if (v === null || typeof v !== "object") continue;
        switch (v.ev) {
          case "open":
            this.convs.set(v.s, new Conversation(this, v.s, v.system ?? ""));
            break;
          case "send":
            this.convs.get(v.s)?.send(v.image ?? null, v.text ?? "");
            break;
          case "interrupt":
            this.convs.get(v.s)?.interrupt();
            break;
          case "close": {
            const c = this.convs.get(v.s);
            this.convs.delete(v.s);
            c?.close();
            break;
          }
          case "ready":
            this.screen = Array.isArray(v.screen) ? [v.screen[0], v.screen[1]] : [0, 0];
            this.version = v.version ?? "";
            this.ready.resolve();
            break;
          case "show":
            this.shown(v.v ?? {});
            break;
          case "exit":
            this.stats = v.stats ?? { error: v.error };
            this.ready.resolve();
            this.finish(v.error ? "error" : "stopped", v.error ?? "");
            break;
        }
      }
    } finally {
      this.ready.resolve();
      this.finish("error", "the noground agent ended");
    }
  }

  private shown(s: Record<string, any>): void {
    if ("done" in s) {
      this.event({ type: "done", text: s.done });
      this.finish("done", s.done);
    } else if ("stuck" in s) {
      this.event({ type: "stuck", text: s.stuck });
      this.finish("stuck", s.stuck);
    } else if ("ask" in s) {
      this.event({ type: "ask", text: s.ask });
      this.finish("asked", s.ask);
    } else if ("confirm" in s && "label" in s) {
      this.event({ type: "confirm", id: s.confirm, label: s.label });
      if (this.onConfirm) void this.confirm(s.confirm, s.label);
      else this.finish("confirm", s.label);
    } else if ("caption" in s) {
      this.event({ type: "say", text: s.caption });
    } else if (s.state === "stopped") {
      this.event({ type: "stopped" });
      this.finish("stopped");
    } else if ("tap" in s) {
      this.event({ type: "action", at: s.tap, label: s.label });
    } else if ("hud" in s) {
      this.event({ type: "progress", ...s.hud });
    } else {
      this.event({ type: "show", ...s });
    }
  }
}
