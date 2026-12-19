"""Unit tests: a fake agent speaking noground's line protocol, and fake model APIs. No network, no screen."""

import asyncio
import json
import os
import stat
import sys
import textwrap

import httpx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from noground import Anthropic, Computer, Local, OpenAI, Usage  # noqa: E402

FAKE_AGENT = textwrap.dedent(r'''
    #!PYTHON
    import json, sys
    def out(v): print(json.dumps(v), flush=True)
    later = []  # lines that came while waiting for a reply; the real agent handles them in order too
    def read():
        for line in sys.stdin:
            yield json.loads(line)
    raw = read()
    def lines():
        while True:
            if later: yield later.pop(0); continue
            v = next(raw, None)
            if v is None: return
            yield v
    def reply(s):
        text = ""
        for v in raw:
            if v.get("op") == "model" and v["s"] == s: text += v["d"]
            elif v.get("op") == "model_end" and v["s"] == s: return text, v["normal"], v["usage"]
            elif v.get("op") == "model_dead" and v["s"] == s: return "DEAD:" + v["error"], False, {}
            else: later.append(v)
    out({"ev": "ready", "screen": [1280, 800], "version": "fake"})
    out({"ev": "open", "s": 1, "system": "SYS"})
    out({"ev": "send", "s": 1, "image": None, "text": "Warm-up. Reply with the single line: w"})
    reply(1)
    for v in lines():
        op = v.get("op")
        if op == "task":
            if v["text"] == "interrupt me":
                out({"ev": "send", "s": 1, "image": "AAAA", "text": v["text"]})
                out({"ev": "interrupt", "s": 1})
                text, normal, usage = reply(1)
                out({"ev": "show", "v": {"done": f"normal={normal}"}})
            elif v["text"] == "loop":
                out({"ev": "show", "v": {"stuck": "the same actions changed nothing three times"}})
            elif v["text"] == "ask":
                out({"ev": "show", "v": {"ask": "Which file?"}})
            elif v["text"] == "confirm":
                out({"ev": "show", "v": {"confirm": 7, "label": "delete it"}})
            else:
                out({"ev": "send", "s": 1, "image": "AAAA", "text": v["text"]})
                text, normal, usage = reply(1)
                out({"ev": "show", "v": {"caption": text}})
                out({"ev": "show", "v": {"done": "finished: " + text}})
        elif op in ("yes", "no"):
            out({"ev": "show", "v": {"done": f"{op} {v['id']}"}})
        elif op == "steer":
            out({"ev": "show", "v": {"done": "steered: " + v["text"]}})
        elif op == "quit":
            break
    out({"ev": "close", "s": 1})
    out({"ev": "exit", "stats": {"turns": 1}})
''').lstrip().replace("#!PYTHON", "#!" + sys.executable)


@pytest.fixture
def agent(tmp_path):
    p = tmp_path / "fake-agent"
    p.write_text(FAKE_AGENT)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


@pytest.fixture
def slow_warm_agent(tmp_path):
    """Like the real agent: it says it is ready first, and asks for its warm-up a moment later."""
    p = tmp_path / "slow-agent"
    p.write_text(FAKE_AGENT.replace('out({"ev": "open", "s": 1', 'import time; time.sleep(0.2)\nout({"ev": "open", "s": 1', 1))
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


def openai_sse(chunks, usage=(100, 80, 5), delay=0.0):
    async def body():
        for c in chunks:
            if delay:
                await asyncio.sleep(delay)
            yield f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n".encode()
        u = {"prompt_tokens": usage[0], "completion_tokens": usage[2], "prompt_tokens_details": {"cached_tokens": usage[1]}}
        yield f"data: {json.dumps({'choices': [], 'usage': u})}\n\ndata: [DONE]\n\n".encode()
    return body()


class Recorder:
    def __init__(self, handler):
        self.requests, self.handler = [], handler

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append((request, body))
        return await self.handler(request, body)


def model_with(handler, kind=OpenAI):
    rec = Recorder(handler)
    client = httpx.AsyncClient(transport=httpx.MockTransport(rec))
    m = kind("test-model", api_key="k", base_url="http://model.test", client=client) if kind is OpenAI else kind("test-model", api_key="k", base_url="http://model.test", client=client)
    return m, rec


async def test_task_round_trip_and_history(agent, tmp_path):
    async def h(req, body):
        last = body["messages"][-1]["content"][-1]["text"]
        return httpx.Response(200, content=openai_sse(["w\n"] if "Warm-up" in last else ["1234", "56\n"]))
    m, rec = model_with(h)
    events = []
    async with Computer(Local(":0"), m, agent=agent, remote_path=str(tmp_path / "a"), on_event=events.append) as pc:
        assert pc.screen == (1280, 800)
        r = await pc.run("click it", timeout=10)
    assert r.status == "done" and r.ok
    assert r.text == "finished: 123456\n"
    assert r.usage == Usage(input=20, cached=80, output=5)
    assert r.calls == 1
    assert {"type": "say", "text": "123456\n"} in events
    # The second request carries the whole conversation: warm-up, its reply, then the task with its picture.
    req, body = rec.requests[-1]
    assert req.headers["authorization"] == "Bearer k"
    assert body["stream"] is True and body["messages"][0] == {"role": "system", "content": "SYS"}
    assert [x["role"] for x in body["messages"]] == ["system", "user", "assistant", "user"]
    assert body["messages"][2]["content"] == "w\n"
    assert body["messages"][3]["content"][0] == {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}}


async def test_interrupt_keeps_partial_reply_and_ends_abnormally(agent, tmp_path):
    async def h(req, body):
        last = body["messages"][-1]["content"][-1]["text"]
        return httpx.Response(200, content=openai_sse(["w\n"] if "Warm-up" in last else ["a"] * 50, delay=0.05))
    m, rec = model_with(h)
    async with Computer(Local(":0"), m, agent=agent, remote_path=str(tmp_path / "a")) as pc:
        r = await pc.run("interrupt me", timeout=10)
    assert r.text == "normal=False"


async def test_model_error_reaches_the_agent(agent, tmp_path):
    async def h(req, body):
        last = body["messages"][-1]["content"][-1]["text"]
        if "Warm-up" in last:
            return httpx.Response(200, content=openai_sse(["w\n"]))
        return httpx.Response(429, json={"error": {"message": "slow down"}})
    m, _ = model_with(h)
    events = []
    async with Computer(Local(":0"), m, agent=agent, remote_path=str(tmp_path / "a"), on_event=events.append) as pc:
        r = await pc.run("click it", timeout=10)
    assert r.text.startswith("finished: DEAD:429 from the model API")
    assert any(e["type"] == "model_error" for e in events)


async def test_questions_confirmations_and_steering(agent, tmp_path):
    async def h(req, body):
        return httpx.Response(200, content=openai_sse(["w\n"]))
    m, _ = model_with(h)
    async with Computer(Local(":0"), m, agent=agent, remote_path=str(tmp_path / "a")) as pc:
        r = await pc.run("ask", timeout=10)
        assert (r.status, r.text) == ("asked", "Which file?")
        await pc.steer("the red one")
        r = await pc.resume(timeout=10)
        assert (r.status, r.text) == ("done", "steered: the red one")
        r = await pc.run("loop", timeout=10)
        assert (r.status, r.ok) == ("stuck", False) and r.text.startswith("the same actions")
        r = await pc.run("confirm", timeout=10)
        assert (r.status, r.text) == ("confirm", "delete it")
        await pc.approve(7, False)
        assert (await pc.resume(timeout=10)).text == "no 7"
    async with Computer(Local(":0"), m, agent=agent, remote_path=str(tmp_path / "b"), on_confirm=lambda label: label == "delete it") as pc:
        r = await pc.run("confirm", timeout=10)
        assert r.text == "yes 7"


async def test_anthropic_format_and_caching(agent, tmp_path):
    async def h(req, body):
        last = body["messages"][-1]["content"][-1]["text"]
        text = "w\n" if "Warm-up" in last else "k enter\n"

        async def sse():
            def ev(name, v):
                return f"event: {name}\ndata: {json.dumps(v)}\n\n".encode()
            yield ev("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": 3, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 500, "output_tokens": 1}}})
            yield ev("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}})
            yield ev("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 4}})
            yield ev("message_stop", {"type": "message_stop"})
        return httpx.Response(200, content=sse())
    m, rec = model_with(h, Anthropic)
    async with Computer(Local(":0"), m, agent=agent, remote_path=str(tmp_path / "a")) as pc:
        r = await pc.run("press enter", timeout=10)
    assert r.text == "finished: k enter\n"
    assert r.usage == Usage(input=13, cached=500, output=4)
    req, body = rec.requests[-1]
    assert req.url.path == "/v1/messages" and req.headers["x-api-key"] == "k"
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    marked = [p for msg in body["messages"] for p in msg["content"] if isinstance(msg["content"], list) and "cache_control" in p]
    assert len(marked) == 1 and marked[0] is body["messages"][-1]["content"][-1], "only the newest message is marked"
    assert body["messages"][-1]["content"][0]["source"] == {"type": "base64", "media_type": "image/jpeg", "data": "AAAA"}


async def test_agent_that_cannot_see_a_screen(tmp_path):
    p = tmp_path / "broken"
    p.write_text("#!" + sys.executable + "\nimport json; print(json.dumps({'ev': 'exit', 'error': 'no picture of the screen'}), flush=True)\n")
    p.chmod(0o755)
    m = OpenAI("x", api_key="k", base_url="http://model.test", client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    pc = Computer(Local(":0"), m, agent=str(p), remote_path=str(tmp_path / "a"))
    with pytest.raises(RuntimeError, match="no picture of the screen"):
        await pc.start()
    await pc.close()


async def test_a_stop_is_never_lost_and_never_hits_a_later_reply():
    """Stops that land before a reply begins, during it, or after it ends: every message still gets exactly one end,
    and only the stopped one ends early."""
    from noground.computer import _Conversation

    class Slow:
        def user(self, image, text):
            return {"role": "user", "content": [{"type": "text", "text": text}]}

        def assistant(self, text):
            return {"role": "assistant", "content": text}

        async def stream(self, system, messages):
            for _ in range(5):
                await asyncio.sleep(0.02)
                yield "x"
            yield Usage(1, 2, 3)

    class Host:
        model, _closing = Slow(), False

        def __init__(self):
            self.told = []

        async def _tell(self, v):
            self.told.append(v)

        _task = 0

        def _used(self, u, task=-1):
            pass

        def _warming_begin(self):
            pass

        def _warming_done(self):
            pass

        def _event(self, e):
            pass

    for when in ("before", "during", "after"):
        h = Host()
        c = _Conversation(h, 1, "S")
        c.send(None, "one")
        if when == "during":
            await asyncio.sleep(0.03)
        if when == "after":
            await asyncio.sleep(0.3)
        c.interrupt()
        c.send(None, "two")
        await asyncio.sleep(0.4)
        ends = [v["normal"] for v in h.told if v["op"] == "model_end"]
        assert ends == ([True, True] if when == "after" else [False, True]), (when, ends)
        assert [m["role"] for m in c.history] == ["user", "assistant", "user", "assistant"]
        c.close()


async def test_a_late_warm_up_is_not_billed_to_the_task(agent, tmp_path):
    async def h(req, body):
        last = body["messages"][-1]["content"][-1]["text"]
        if "Warm-up" in last:
            return httpx.Response(200, content=openai_sse(["w\n"], usage=(1000, 0, 1), delay=0.3))
        return httpx.Response(200, content=openai_sse(["1234", "56\n"], usage=(100, 80, 5)))
    m, _ = model_with(h)
    async with Computer(Local(":0"), m, agent=agent, remote_path=str(tmp_path / "a")) as pc:
        r = await pc.run("click it", timeout=10)
        assert r.usage == Usage(input=20, cached=80, output=5) and r.calls == 1
        assert pc.usage == Usage(input=1020, cached=80, output=6), "the session total keeps the warm-up"


async def test_a_warm_up_asked_after_ready_is_not_billed_to_the_first_task(slow_warm_agent, tmp_path):
    async def h(req, body):
        last = body["messages"][-1]["content"][-1]["text"]
        if "Warm-up" in last:
            return httpx.Response(200, content=openai_sse(["w\n"], usage=(1000, 0, 1)))
        return httpx.Response(200, content=openai_sse(["1234", "56\n"], usage=(100, 80, 5)))
    m, _ = model_with(h)
    async with Computer(Local(":0"), m, agent=slow_warm_agent, remote_path=str(tmp_path / "a")) as pc:
        r = await pc.run("click it", timeout=10)
        assert r.usage == Usage(input=20, cached=80, output=5) and r.calls == 1
        assert pc.usage == Usage(input=1020, cached=80, output=6)
