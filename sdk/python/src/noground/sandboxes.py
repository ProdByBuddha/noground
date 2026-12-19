"""Where the screen is. noground's agent runs next to the screen, so seeing and clicking never cross the network.

Each sandbox can put a file in place and start a process whose stdin and stdout are JSON lines.
"""

from __future__ import annotations

import asyncio
import os
import shlex
from typing import AsyncIterator, Optional


class Process:
    """A running agent: write lines to it, read lines from it."""

    async def write(self, line: str) -> None:
        raise NotImplementedError

    def lines(self) -> AsyncIterator[str]:
        raise NotImplementedError

    async def kill(self) -> None:
        raise NotImplementedError


class Sandbox:
    """A Linux desktop with X11 (Xvfb is fine)."""

    display: str = ":0"

    async def start(self) -> None:
        pass

    async def put(self, local_path: str, remote_path: str) -> None:
        raise NotImplementedError

    async def spawn(self, argv: list[str], env: dict[str, str]) -> Process:
        raise NotImplementedError

    async def close(self) -> None:
        pass


class _Pipe(Process):
    def __init__(self, p: asyncio.subprocess.Process):
        self.p = p

    async def write(self, line: str) -> None:
        assert self.p.stdin is not None
        self.p.stdin.write((line + "\n").encode())
        await self.p.stdin.drain()

    async def lines(self) -> AsyncIterator[str]:
        assert self.p.stdout is not None
        while True:
            b = await self.p.stdout.readline()
            if not b:
                return
            yield b.decode(errors="replace").rstrip("\n")

    async def kill(self) -> None:
        if self.p.returncode is None:
            try:
                if self.p.stdin:
                    self.p.stdin.close()
                await asyncio.wait_for(self.p.wait(), 3)
            except (asyncio.TimeoutError, ProcessLookupError, BrokenPipeError, ConnectionResetError):
                try:
                    self.p.kill()
                except ProcessLookupError:
                    pass
                await self.p.wait()


async def _exec(argv: list[str], env: Optional[dict] = None) -> _Pipe:
    p = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                             stderr=None, env=env, limit=64 * 1024 * 1024)
    return _Pipe(p)


class Local(Sandbox):
    """An X11 display on this Linux computer, for example a virtual one started with `Xvfb :1`."""

    def __init__(self, display: Optional[str] = None):
        self.display = display or os.environ.get("DISPLAY", ":0")

    async def put(self, local_path: str, remote_path: str) -> None:
        if os.path.abspath(local_path) != os.path.abspath(remote_path):
            import shutil
            shutil.copy(local_path, remote_path)
            os.chmod(remote_path, 0o755)

    async def spawn(self, argv: list[str], env: dict[str, str]) -> Process:
        return await _exec(argv, {**{k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "USER", "LANG")}, **env, "DISPLAY": self.display})


class Docker(Sandbox):
    """A running Docker container with an X11 display inside (for example Xvfb and a browser)."""

    def __init__(self, container: str, display: str = ":1", docker: str = "docker", host: Optional[str] = None):
        self.container, self.display, self.docker = container, display, docker
        self.prefix = ["ssh", "-T", "-o", "BatchMode=yes", host] if host else []

    def _cmd(self, *args: str) -> list[str]:
        if self.prefix:
            return [*self.prefix, " ".join(shlex.quote(a) for a in (self.docker, *args))]
        return [self.docker, *args]

    async def _run(self, *args: str, stdin: Optional[bytes] = None) -> None:
        p = await asyncio.create_subprocess_exec(*self._cmd(*args), stdin=asyncio.subprocess.PIPE if stdin is not None else None,
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        _, err = await p.communicate(stdin)
        if p.returncode:
            raise RuntimeError(f"docker {args[0]} failed: {err.decode(errors='replace').strip()}")

    async def put(self, local_path: str, remote_path: str) -> None:
        with open(local_path, "rb") as f:
            data = f.read()
        await self._run("exec", "-i", self.container, "sh", "-c", f"cat > {shlex.quote(remote_path)} && chmod 755 {shlex.quote(remote_path)}", stdin=data)

    async def spawn(self, argv: list[str], env: dict[str, str]) -> Process:
        envs = [x for k, v in {**env, "DISPLAY": self.display}.items() for x in ("-e", f"{k}={v}")]
        return await _exec(self._cmd("exec", "-i", *envs, self.container, *argv))


class E2B(Sandbox):
    """An E2B Desktop sandbox (https://e2b.dev). Needs `pip install e2b-desktop` and E2B_API_KEY.

    Pass an existing `e2b_desktop.Sandbox`, or let this create one (it is then killed on close).
    The agent runs inside the sandbox; only the model's pictures and text travel to your program.
    """

    def __init__(self, sandbox=None, **create_args):
        self.sbx, self.create_args, self.own = sandbox, create_args, sandbox is None

    async def start(self) -> None:
        if self.sbx is None:
            from e2b_desktop import Sandbox as Desktop
            self.sbx = await asyncio.to_thread(Desktop.create, **self.create_args)
        self.display = getattr(self.sbx, "_display", ":0")

    async def put(self, local_path: str, remote_path: str) -> None:
        with open(local_path, "rb") as f:
            data = f.read()
        await asyncio.to_thread(self.sbx.files.write, remote_path, data)
        await asyncio.to_thread(self.sbx.commands.run, f"chmod 755 {shlex.quote(remote_path)}")

    async def spawn(self, argv: list[str], env: dict[str, str]) -> Process:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[Optional[str]] = asyncio.Queue()
        buf = [""]

        def out(chunk: str) -> None:
            buf[0] += chunk
            *done, buf[0] = buf[0].split("\n")
            for line in done:
                loop.call_soon_threadsafe(q.put_nowait, line)

        cmd = " ".join(shlex.quote(a) for a in argv)
        h = await asyncio.to_thread(self.sbx.commands.run, cmd, background=True, stdin=True, envs={**env, "DISPLAY": self.display},
                                    on_stdout=out, timeout=0)

        def wait() -> None:
            try:
                h.wait()
            except Exception:
                pass
            loop.call_soon_threadsafe(q.put_nowait, None)

        loop.run_in_executor(None, wait)
        return _E2BProcess(self.sbx, h, q)

    async def close(self) -> None:
        if self.own and self.sbx is not None:
            await asyncio.to_thread(self.sbx.kill)

    def stream_url(self) -> str:
        """A link to watch the screen live in a browser."""
        try:
            self.sbx.stream.start()
        except Exception:
            pass
        return self.sbx.stream.get_url()


class _E2BProcess(Process):
    def __init__(self, sbx, handle, q: "asyncio.Queue[Optional[str]]"):
        self.sbx, self.h, self.q = sbx, handle, q

    async def write(self, line: str) -> None:
        await asyncio.to_thread(self.sbx.commands.send_stdin, self.h.pid, line + "\n")

    async def lines(self) -> AsyncIterator[str]:
        while True:
            line = await self.q.get()
            if line is None:
                return
            yield line

    async def kill(self) -> None:
        try:
            await asyncio.to_thread(self.h.kill)
        except Exception:
            pass
