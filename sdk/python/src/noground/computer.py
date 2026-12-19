"""A computer that a model uses in real time.

The agent inside the sandbox watches the screen up to 120 times a second, clicks and types, and runs reflexes on its own.
When it needs the model, it sends a picture and a line of status here; this side asks the model and streams the reply back.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional, Union

from .agent import agent_path
from .models import Model, ModelError, Usage
from .sandboxes import Process, Sandbox

Event = dict
OnEvent = Callable[[Event], Union[None, Awaitable[None]]]
OnConfirm = Callable[[str], Union[bool, Awaitable[bool]]]


@dataclass
class Result:
    """How a task ended. `status` is done, asked (the model has a question; answer with `steer`), confirm (an action
    waits for approval), stuck (the same actions changed nothing three times, or every action was refused),
    stopped, timeout or error."""

    status: str
    text: str = ""
    usage: Usage = field(default_factory=Usage)
    seconds: float = 0.0
    calls: int = 0
    events: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == "done"


class _Conversation:
    """One conversation with the model. Messages are answered one at a time, in order."""

    def __init__(self, c: "Computer", sid: int, system: str):
        self.c, self.sid, self.system = c, sid, system
        self.history: list[dict] = []
        self.queue: asyncio.Queue = asyncio.Queue()
        self.current: Optional[asyncio.Task] = None
        self.dead = False
        self.cut = False
        self.worker = asyncio.create_task(self._work())

    async def _work(self) -> None:
        while True:
            item = await self.queue.get()
            if item is None:
                return
            image, text, task = item
            try:
                self.history.append(self.c.model.user(image, text))
                if self.cut:
                    # Stopped before it began: the message still happened, and the agent hears that the reply ended early.
                    self.cut = False
                    self.history.append(self.c.model.assistant(""))
                    await self.c._tell({"op": "model_end", "s": self.sid, "normal": False, "usage": Usage().as_dict()})
                    continue
                self.current = asyncio.create_task(self._answer(task))
                try:
                    await self.current
                except asyncio.CancelledError:
                    if self.c._closing:
                        return
                finally:
                    self.current = None
            finally:
                if task == 0:
                    self.c._warming_done()

    async def _answer(self, task: int) -> None:
        said: list[str] = []
        usage = Usage()
        normal = True
        try:
            async for piece in self.c.model.stream(self.system, self.history):
                if isinstance(piece, Usage):
                    usage = piece
                else:
                    said.append(piece)
                    await self.c._tell({"op": "model", "s": self.sid, "d": piece})
        except asyncio.CancelledError:
            normal = False
        except (ModelError, Exception) as e:  # noqa: BLE001 - every failure ends the conversation the same way
            self.dead = True
            await self.c._tell({"op": "model_dead", "s": self.sid, "error": str(e)[:300]})
            self.c._event({"type": "model_error", "error": str(e)[:300]})
            return
        self.history.append(self.c.model.assistant("".join(said)))
        self.c._used(usage, task)
        await self.c._tell({"op": "model_end", "s": self.sid, "normal": normal, "usage": usage.as_dict()})

    def send(self, image: Optional[str], text: str) -> None:
        if not self.dead:
            if self.c._task == 0:
                self.c._warming_begin()
            self.queue.put_nowait((image, text, self.c._task))

    def interrupt(self) -> None:
        """Stops the reply under way. If the next message has not begun yet, it is stopped as soon as it begins,
        the way noground's own Codex connection does, so a stop is never lost and never hits a later reply."""
        if self.current is not None and not self.current.done():
            self.current.cancel()
        elif not self.queue.empty():
            self.cut = True

    def close(self) -> None:
        self.interrupt()
        self.queue.put_nowait(None)


class Computer:
    """A sandboxed computer, driven by a model through noground.

        async with Computer(E2B(), OpenAI("gpt-6.1-terra")) as pc:
            r = await pc.run("Open the browser and find the weather in Paris")
            print(r.status, r.text, r.usage)

    Options match the noground command line: `max_turns` caps how often the model looks per task, `strict` asks
    before anything that cannot be identified, `apps` limits which apps may be used without asking.
    """

    def __init__(self, sandbox: Sandbox, model: Model, *, max_turns: int = 200, strict: bool = False, apps: Optional[list[str]] = None,
                 video: bool = True, always_full: bool = False, hold_ms: int = 6, agent: Optional[str] = None,
                 remote_path: str = "/tmp/noground-agent", log: Optional[str] = None, on_event: Optional[OnEvent] = None,
                 on_confirm: Optional[OnConfirm] = None):
        self.sandbox, self.model = sandbox, model
        args = ["--max-turns", str(max_turns), "--hold", str(hold_ms)]
        if strict:
            args.append("--strict")
        if apps:
            args += ["--apps", ",".join(apps)]
        if not video:
            args.append("--no-video")
        if always_full:
            args.append("--always-full")
        if log:
            args += ["--log", log]
        self.args, self.agent, self.remote_path = args, agent, remote_path
        self.on_event, self.on_confirm = on_event, on_confirm
        self.proc: Optional[Process] = None
        self.convs: dict[int, _Conversation] = {}
        self.screen: Optional[tuple[int, int]] = None
        self.version = ""
        self.stats: dict = {}
        self._ready = asyncio.Event()
        self._reader: Optional[asyncio.Task] = None
        self._run: Optional[asyncio.Future] = None
        self._usage = Usage()
        self._calls = 0
        self._task = 0
        # Model calls the agent makes before the first task (its warm-up). start() waits for them, so they never
        # count toward a task: the agent asks for them before it hears of the task, but they can reach us after.
        self._warming = 0
        self._warm_started = asyncio.Event()
        self._warm_done = asyncio.Event()
        #: Every token used since start(), warm-up included. A Result counts only the calls made during its task.
        self.usage = Usage()
        self._events: list = []
        self._closing = False
        self._write = asyncio.Lock()
        self._tasks: set = set()

    async def __aenter__(self) -> "Computer":
        await self.start()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    async def start(self) -> None:
        """Starts the sandbox and the agent in it. Waits until the agent sees the screen."""
        await self.sandbox.start()
        await self.sandbox.put(agent_path(self.agent), self.remote_path)
        self.proc = await self.sandbox.spawn([self.remote_path, "serve", *self.args], {"RUST_BACKTRACE": "0"})
        self._reader = asyncio.create_task(self._read())
        try:
            await asyncio.wait_for(self._ready.wait(), 60)
        except asyncio.TimeoutError:
            await self.close()
            raise RuntimeError("the noground agent did not start; is there an X11 display in the sandbox?") from None
        if self.screen is None:
            raise RuntimeError(f"the noground agent stopped: {self.stats.get('error', 'no reason given')}")
        # The agent warms up right after it is ready. The first task's message waits behind the warm-up in the
        # same conversation anyway, so waiting here costs nothing and keeps the warm-up out of the task's usage.
        try:
            await asyncio.wait_for(self._warm_started.wait(), 1)
            await asyncio.wait_for(self._warm_done.wait(), 60)
        except asyncio.TimeoutError:
            pass

    async def run(self, task: str, *, timeout: Optional[float] = None) -> Result:
        """Gives the model a task and waits until it is done, asks something, or needs approval."""
        if self.proc is None:
            await self.start()
        if self._run is not None and not self._run.done():
            raise RuntimeError("a task is already running; use steer() to change it")
        self._run = asyncio.get_running_loop().create_future()
        self._usage, self._calls, self._events = Usage(), 0, []
        self._task += 1
        t0 = time.monotonic()
        await self._tell({"op": "task", "text": task})
        try:
            status, text = await asyncio.wait_for(asyncio.shield(self._run), timeout)
        except asyncio.TimeoutError:
            await self.stop()
            status, text = "timeout", ""
        return Result(status, text, self._usage, time.monotonic() - t0, self._calls, self._events)

    async def resume(self, *, timeout: Optional[float] = None) -> Result:
        """Waits for the current task again, for example after answering a question with steer()."""
        self._run = asyncio.get_running_loop().create_future()
        t0 = time.monotonic()
        try:
            status, text = await asyncio.wait_for(asyncio.shield(self._run), timeout)
        except asyncio.TimeoutError:
            status, text = "timeout", ""
        return Result(status, text, self._usage, time.monotonic() - t0, self._calls, self._events)

    async def steer(self, text: str) -> None:
        """Tells the model something while it works, or answers its question."""
        await self._tell({"op": "steer", "text": text})

    async def approve(self, confirm_id: int, yes: bool = True) -> None:
        await self._tell({"op": "yes" if yes else "no", "id": confirm_id})

    async def stop(self) -> None:
        await self._tell({"op": "stop"})

    async def close(self) -> None:
        """Ends the agent and, if this created it, the sandbox."""
        self._closing = True
        if self.proc is not None:
            try:
                await self._tell({"op": "quit"})
            except Exception:
                pass
            if self._reader is not None:
                try:
                    await asyncio.wait_for(asyncio.shield(self._reader), 5)
                except (asyncio.TimeoutError, Exception):
                    pass
            await self.proc.kill()
            self.proc = None
        for c in list(self.convs.values()):
            c.close()
        self.convs.clear()
        if self._reader is not None:
            self._reader.cancel()
        await self.sandbox.close()
        await self.model.aclose()

    # ---- inside ----

    async def _tell(self, v: dict) -> None:
        if self.proc is None:
            return
        async with self._write:
            await self.proc.write(json.dumps(v, separators=(",", ":")))

    def _warming_begin(self) -> None:
        self._warming += 1
        self._warm_started.set()

    def _warming_done(self) -> None:
        self._warming -= 1
        if self._warming == 0:
            self._warm_done.set()

    def _used(self, u: Usage, task: int = -1) -> None:
        """Counts a model call. It belongs to the task during which it was asked, so a warm-up that ends late
        is never billed to the task that follows it."""
        self.usage += u
        if task == self._task:
            self._usage += u
            self._calls += 1

    def _event(self, e: Event) -> None:
        self._events.append(e)
        if self.on_event is not None:
            r = self.on_event(e)
            if asyncio.iscoroutine(r):
                t = asyncio.ensure_future(r)
                self._tasks.add(t)
                t.add_done_callback(self._tasks.discard)

    def _finish(self, status: str, text: str = "") -> None:
        if self._run is not None and not self._run.done():
            self._run.set_result((status, text))

    async def _confirm(self, cid: int, label: str) -> None:
        ok = self.on_confirm(label)
        if asyncio.iscoroutine(ok):
            ok = await ok
        await self.approve(cid, bool(ok))

    async def _read(self) -> None:
        assert self.proc is not None
        try:
            async for line in self.proc.lines():
                try:
                    v = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ev = v.get("ev")
                if ev == "open":
                    self.convs[v["s"]] = _Conversation(self, v["s"], v.get("system", ""))
                elif ev == "send":
                    c = self.convs.get(v["s"])
                    if c is not None:
                        c.send(v.get("image"), v.get("text", ""))
                elif ev == "interrupt":
                    c = self.convs.get(v["s"])
                    if c is not None:
                        c.interrupt()
                elif ev == "close":
                    c = self.convs.pop(v["s"], None)
                    if c is not None:
                        c.close()
                elif ev == "ready":
                    self.screen, self.version = tuple(v.get("screen", (0, 0))), v.get("version", "")
                    self._ready.set()
                elif ev == "show":
                    self._shown(v.get("v") or {})
                elif ev == "exit":
                    self.stats = v.get("stats") or {"error": v.get("error")}
                    self._ready.set()
                    self._finish("error" if v.get("error") else "stopped", v.get("error") or "")
        finally:
            self._ready.set()
            self._finish("error", "the noground agent ended")

    def _shown(self, s: dict) -> None:
        if "done" in s:
            self._event({"type": "done", "text": s["done"]})
            self._finish("done", s["done"])
        elif "stuck" in s:
            self._event({"type": "stuck", "text": s["stuck"]})
            self._finish("stuck", s["stuck"])
        elif "ask" in s:
            self._event({"type": "ask", "text": s["ask"]})
            self._finish("asked", s["ask"])
        elif "confirm" in s and "label" in s:
            self._event({"type": "confirm", "id": s["confirm"], "label": s["label"]})
            if self.on_confirm is not None:
                t = asyncio.ensure_future(self._confirm(s["confirm"], s["label"]))
                self._tasks.add(t)
                t.add_done_callback(self._tasks.discard)
            else:
                self._finish("confirm", s["label"])
        elif "caption" in s:
            self._event({"type": "say", "text": s["caption"]})
        elif s.get("state") == "stopped":
            self._event({"type": "stopped"})
            self._finish("stopped")
        elif "tap" in s:
            self._event({"type": "action", "at": s["tap"], "label": s.get("label")})
        elif "hud" in s:
            self._event({"type": "progress", **s["hud"]})
        else:
            self._event({"type": "show", **s})
