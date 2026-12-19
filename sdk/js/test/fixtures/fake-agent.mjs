#!/usr/bin/env node
// A stand-in for `noground serve`: it speaks the same JSON lines, so the SDK can be tested without a screen.
// The task text picks what it does: echo:<text>, interrupt, dead, queue, ask, confirm, hang.
import { createInterface } from "node:readline";

const out = (v) => process.stdout.write(JSON.stringify(v) + "\n");
const show = (v) => out({ ev: "show", v });
let next = 1;
let turns = 0;
const convs = new Map(); // s -> { said, onDelta, onEnd, onDead }

function open(system) {
  const s = next++;
  const c = { said: "", onDelta: null, onEnd: null, onDead: null };
  convs.set(s, c);
  out({ ev: "open", s, system });
  return { s, c };
}

// Sends one message and resolves with how the reply ended.
function ask(s, c, text, image = null) {
  turns++;
  c.said = "";
  return new Promise((resolve) => {
    c.onEnd = (v) => resolve({ said: c.said, normal: v.normal, usage: v.usage });
    c.onDead = (v) => resolve({ dead: v.error });
    out({ ev: "send", s, image, text });
  });
}

let pending = null; // what to do on steer / yes / no / stop

async function task(text) {
  if (text.startsWith("echo:")) {
    const { s, c } = open("You are a test.");
    show({ caption: "looking" });
    show({ tap: [10, 20], label: "OK" });
    show({ hud: { step: 1 } });
    const r = await ask(s, c, text.slice(5), "aGVsbG8=");
    out({ ev: "close", s });
    show({ done: JSON.stringify(r) });
  } else if (text === "interrupt") {
    const { s, c } = open("You are a test.");
    c.onDelta = () => {
      c.onDelta = null;
      out({ ev: "interrupt", s });
    };
    const first = await ask(s, c, "first");
    const second = await ask(s, c, "second");
    show({ done: JSON.stringify({ first, second }) });
  } else if (text === "dead") {
    const { s, c } = open("You are a test.");
    const r = await ask(s, c, "boom");
    show({ done: JSON.stringify(r) });
  } else if (text === "queue") {
    const { s, c } = open("You are a test.");
    // Two messages at once: the SDK must answer them one at a time, in order.
    const ends = [];
    const done = new Promise((resolve) => {
      const check = setInterval(() => {
        if (ends.length === 2) {
          clearInterval(check);
          resolve();
        }
      }, 5);
    });
    let buf = "";
    c.onDeltaRaw = (d) => (buf += d);
    out({ ev: "send", s, image: null, text: "one" });
    out({ ev: "send", s, image: null, text: "two" });
    c.onEnd = (v) => {
      ends.push({ said: buf, normal: v.normal });
      buf = "";
    };
    await done;
    show({ done: JSON.stringify(ends) });
  } else if (text === "loop") {
    show({ stuck: "the same actions changed nothing three times" });
  } else if (text === "ask") {
    show({ ask: "Which one?" });
    pending = (v) => v.op === "steer" && show({ done: "steered: " + v.text });
  } else if (text === "confirm") {
    show({ confirm: 7, label: "Delete file" });
    pending = (v) => (v.op === "yes" || v.op === "no") && show({ done: `${v.op} ${v.id}` });
  } else if (text === "hang") {
    pending = (v) => v.op === "stop" && show({ state: "stopped" });
  } else {
    show({ done: "unknown task" });
  }
}

out({ ev: "ready", screen: [1280, 800], version: "fake" });
// Run as fake-agent-warm.mjs, it warms up like the real agent: a moment after it says it is ready.
if (process.argv[1].endsWith("-warm.mjs")) {
  setTimeout(() => {
    const { s, c } = open("You are a test.");
    void ask(s, c, "Warm-up. Reply with the single line: w");
  }, 200);
}
const rl = createInterface({ input: process.stdin });
rl.on("line", (line) => {
  const v = JSON.parse(line);
  if (v.op === "task") return void task(v.text);
  if (v.op === "quit") {
    out({ ev: "exit", stats: { turns } });
    process.exit(0);
  }
  if (v.op === "model") {
    const c = convs.get(v.s);
    if (!c) return;
    c.said += v.d;
    c.onDeltaRaw?.(v.d);
    c.onDelta?.(v.d);
  } else if (v.op === "model_end") {
    convs.get(v.s)?.onEnd?.(v);
  } else if (v.op === "model_dead") {
    convs.get(v.s)?.onDead?.(v);
  } else if (pending) {
    pending(v);
  }
});
rl.on("close", () => process.exit(0));
