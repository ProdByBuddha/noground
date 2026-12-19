/**
 * Where the screen is. noground's agent runs next to the screen, so seeing and clicking never cross the network.
 *
 * Each sandbox can put a file in place and start a process whose stdin and stdout are JSON lines.
 */

import { spawn as nodeSpawn, type ChildProcess } from "node:child_process";
import { chmod, copyFile, readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { createInterface } from "node:readline";

/** A running agent: write lines to it, read lines from it. */
export interface Process {
  write(line: string): Promise<void>;
  lines(): AsyncIterable<string>;
  kill(): Promise<void>;
}

/** A Linux desktop with X11 (Xvfb is fine). */
export abstract class Sandbox {
  display = ":0";
  async start(): Promise<void> {}
  abstract put(localPath: string, remotePath: string): Promise<void>;
  abstract spawn(argv: string[], env: Record<string, string>): Promise<Process>;
  async close(): Promise<void> {}
}

/** A queue you can wait on. `end()` makes the reader stop once the queue is empty. */
export class LineQueue<T> implements AsyncIterable<T> {
  private items: T[] = [];
  private waiting: ((r: IteratorResult<T>) => void)[] = [];
  private ended = false;

  push(item: T): void {
    if (this.ended) return;
    const w = this.waiting.shift();
    if (w) w({ value: item, done: false });
    else this.items.push(item);
  }

  end(): void {
    this.ended = true;
    for (const w of this.waiting.splice(0)) w({ value: undefined as T, done: true });
  }

  next(): Promise<IteratorResult<T>> {
    if (this.items.length) return Promise.resolve({ value: this.items.shift() as T, done: false });
    if (this.ended) return Promise.resolve({ value: undefined as T, done: true });
    return new Promise((r) => this.waiting.push(r));
  }

  [Symbol.asyncIterator](): AsyncIterator<T> {
    return { next: () => this.next() };
  }
}

/** Quotes one argument for a POSIX shell. */
export function shellQuote(s: string): string {
  if (s !== "" && /^[A-Za-z0-9_@%+=:,./-]+$/.test(s)) return s;
  return "'" + s.replace(/'/g, `'"'"'`) + "'";
}

class Pipe implements Process {
  private q = new LineQueue<string>();
  private exited: Promise<void>;

  constructor(private p: ChildProcess) {
    const rl = createInterface({ input: p.stdout!, crlfDelay: Infinity });
    rl.on("line", (l) => this.q.push(l));
    rl.on("close", () => this.q.end());
    this.exited = new Promise((r) => {
      if (p.exitCode !== null || p.signalCode !== null) r();
      else p.once("exit", () => r());
    });
    p.once("error", () => this.q.end());
    // A closed pipe shows up as an error on stdin; the reader notices the end on its own.
    p.stdin?.on("error", () => {});
  }

  write(line: string): Promise<void> {
    const stdin = this.p.stdin;
    if (!stdin || stdin.destroyed || !stdin.writable) return Promise.reject(new Error("the noground agent is not running"));
    return new Promise((res, rej) => stdin.write(line + "\n", (e) => (e ? rej(e) : res())));
  }

  lines(): AsyncIterable<string> {
    return this.q;
  }

  async kill(): Promise<void> {
    if (this.p.exitCode !== null || this.p.signalCode !== null) return;
    this.p.stdin?.end();
    const quit = await Promise.race([this.exited.then(() => true), sleep(3000).then(() => false)]);
    if (!quit) {
      this.p.kill("SIGKILL");
      await this.exited;
    }
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms).unref?.());
}

function exec(argv: string[], env?: NodeJS.ProcessEnv): Promise<Process> {
  return new Promise((res, rej) => {
    const p = nodeSpawn(argv[0], argv.slice(1), { stdio: ["pipe", "pipe", "inherit"], env });
    p.once("spawn", () => res(new Pipe(p)));
    p.once("error", (e) => rej(new Error(`could not start ${argv[0]}: ${e.message}`)));
  });
}

/** Runs a command to the end, feeding it `stdin`. Throws with its error output if it fails. */
function runOnce(argv: string[], stdin?: Buffer, what = argv[0]): Promise<void> {
  return new Promise((res, rej) => {
    const p = nodeSpawn(argv[0], argv.slice(1), { stdio: [stdin ? "pipe" : "ignore", "ignore", "pipe"] });
    let err = "";
    p.stderr!.on("data", (d) => (err += d));
    p.once("error", (e) => rej(new Error(`${what} failed: ${e.message}`)));
    p.once("close", (code) => (code ? rej(new Error(`${what} failed: ${err.trim()}`)) : res()));
    if (stdin) {
      p.stdin!.on("error", () => {});
      p.stdin!.end(stdin);
    }
  });
}

/** An X11 display on this Linux computer, for example a virtual one started with `Xvfb :1`. */
export class Local extends Sandbox {
  constructor(display?: string) {
    super();
    this.display = display ?? process.env.DISPLAY ?? ":0";
  }

  async put(localPath: string, remotePath: string): Promise<void> {
    if (resolve(localPath) !== resolve(remotePath)) {
      await copyFile(localPath, remotePath);
      await chmod(remotePath, 0o755);
    }
  }

  async spawn(argv: string[], env: Record<string, string>): Promise<Process> {
    const keep: NodeJS.ProcessEnv = {};
    for (const k of ["PATH", "HOME", "USER", "LANG"]) if (process.env[k] !== undefined) keep[k] = process.env[k];
    return exec(argv, { ...keep, ...env, DISPLAY: this.display });
  }
}

export interface DockerOptions {
  /** The X display inside the container. Default ":1". */
  display?: string;
  /** The docker command. Default "docker". */
  docker?: string;
  /** Run docker on another computer over SSH, for example "user@host". */
  host?: string;
}

/** A running Docker container with an X11 display inside (for example Xvfb and a browser). */
export class Docker extends Sandbox {
  readonly container: string;
  readonly docker: string;
  private prefix: string[];

  constructor(container: string, opts: DockerOptions = {}) {
    super();
    this.container = container;
    this.display = opts.display ?? ":1";
    this.docker = opts.docker ?? "docker";
    this.prefix = opts.host ? ["ssh", "-T", "-o", "BatchMode=yes", opts.host] : [];
  }

  private cmd(...args: string[]): string[] {
    if (this.prefix.length) return [...this.prefix, [this.docker, ...args].map(shellQuote).join(" ")];
    return [this.docker, ...args];
  }

  async put(localPath: string, remotePath: string): Promise<void> {
    const data = await readFile(localPath);
    const q = shellQuote(remotePath);
    await runOnce(this.cmd("exec", "-i", this.container, "sh", "-c", `cat > ${q} && chmod 755 ${q}`), data, "docker exec");
  }

  async spawn(argv: string[], env: Record<string, string>): Promise<Process> {
    const envs = Object.entries({ ...env, DISPLAY: this.display }).flatMap(([k, v]) => ["-e", `${k}=${v}`]);
    return exec(this.cmd("exec", "-i", ...envs, this.container, ...argv));
  }
}

/**
 * An E2B Desktop sandbox (https://e2b.dev). Needs `npm install @e2b/desktop` and E2B_API_KEY.
 *
 * Pass an existing `Sandbox` from `@e2b/desktop`, or let this create one (it is then killed on close).
 * The agent runs inside the sandbox; only the model's pictures and text travel to your program.
 */
export class E2B extends Sandbox {
  sbx: any;
  private own: boolean;

  /** `createOptions` go to `Sandbox.create` from `@e2b/desktop` when this creates the sandbox. */
  constructor(sandbox?: unknown, private createOptions: Record<string, unknown> = {}) {
    super();
    this.sbx = sandbox;
    this.own = sandbox == null;
  }

  async start(): Promise<void> {
    if (this.sbx == null) {
      const name = "@e2b/desktop";
      let mod: any;
      try {
        mod = await import(name);
      } catch {
        throw new Error("E2B needs the @e2b/desktop package: npm install @e2b/desktop");
      }
      this.sbx = await mod.Sandbox.create(this.createOptions);
    }
    this.display = this.sbx.display ?? ":0";
  }

  async put(localPath: string, remotePath: string): Promise<void> {
    const data = await readFile(localPath);
    await this.sbx.files.write(remotePath, new Uint8Array(data));
    await this.sbx.commands.run(`chmod 755 ${shellQuote(remotePath)}`);
  }

  async spawn(argv: string[], env: Record<string, string>): Promise<Process> {
    const q = new LineQueue<string>();
    let buf = "";
    // Output arrives in chunks that do not follow line breaks.
    const onStdout = (chunk: string) => {
      buf += chunk;
      const parts = buf.split("\n");
      buf = parts.pop() ?? "";
      for (const line of parts) q.push(line);
    };
    const cmd = argv.map(shellQuote).join(" ");
    const h = await this.sbx.commands.run(cmd, {
      background: true,
      stdin: true,
      envs: { ...env, DISPLAY: this.display },
      onStdout,
      timeoutMs: 0,
    });
    Promise.resolve(h.wait())
      .catch(() => {})
      .finally(() => {
        if (buf) q.push(buf);
        q.end();
      });
    return new E2BProcess(this.sbx, h, q);
  }

  async close(): Promise<void> {
    if (this.own && this.sbx != null) await this.sbx.kill();
  }

  /** A link to watch the screen live in a browser. */
  async streamUrl(): Promise<string> {
    try {
      await this.sbx.stream.start();
    } catch {
      // Already started.
    }
    return this.sbx.stream.getUrl();
  }
}

class E2BProcess implements Process {
  constructor(private sbx: any, private h: any, private q: LineQueue<string>) {}

  async write(line: string): Promise<void> {
    await this.sbx.commands.sendStdin(this.h.pid, line + "\n");
  }

  lines(): AsyncIterable<string> {
    return this.q;
  }

  async kill(): Promise<void> {
    try {
      await this.h.kill();
    } catch {
      // Already gone.
    }
  }
}
