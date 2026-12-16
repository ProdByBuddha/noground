//! Warm, streaming connections to the models. Each one takes a picture and a line of status and streams text back.

use crate::keyguard;
use base64::Engine;
use serde_json::{json, Value};
use std::{io::{BufRead, BufReader, Read, Write}, process::{Child, ChildStdin, Command, Stdio}, sync::{atomic::{AtomicBool, AtomicU64, Ordering::SeqCst}, Arc, Mutex}, time::Duration};

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Usage { pub input: u64, pub cached: u64, pub output: u64 }

#[derive(Clone, Debug, PartialEq)]
pub enum Out { Delta(String), End { normal: bool, usage: Usage }, Dead(String) }

pub type Sink = Box<dyn Fn(Out) + Send + Sync>;

pub trait Session: Send {
    fn send(&mut self, jpeg: Option<&[u8]>, text: &str);
    fn interrupt(&mut self);
}

#[derive(Clone, Debug)]
pub enum Kind { Claude { model: String, effort: String }, Codex { model: String, effort: String, ssh: Option<String>, tier: Option<String> }, Local { url: String, model: String }, Script(Vec<String>) }

pub fn open(kind: &Kind, system: &str, sink: Sink) -> Result<Box<dyn Session>, String> {
    Ok(match kind {
        Kind::Claude { model, effort } => Box::new(claude(model, effort, system, sink)?),
        Kind::Codex { model, effort, ssh, tier } => Box::new(codex(model, effort, ssh.as_deref(), tier.as_deref(), system, sink)?),
        Kind::Local { url, model } => Box::new(Local::new(url, model, system, sink)?),
        Kind::Script(r) => Box::new(Script { replies: r.clone().into(), sink }),
    })
}

fn b64(j: &[u8]) -> String { base64::engine::general_purpose::STANDARD.encode(j) }

/// Stops the child when the session is dropped, so no model process outlives a run.
struct Proc(Child);
impl Drop for Proc { fn drop(&mut self) { let _ = self.0.kill(); let _ = self.0.wait(); } }

fn spawn(mut c: Command) -> Result<(Proc, ChildStdin, impl Iterator<Item = Value>), String> {
    c.env_clear().envs(keyguard::child_env(std::env::vars())).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    let mut p = c.spawn().map_err(|e| format!("could not start {:?}: {e}", c.get_program()))?;
    let (i, o) = (p.stdin.take().unwrap(), p.stdout.take().unwrap());
    Ok((Proc(p), i, BufReader::new(o).lines().map_while(Result::ok).filter_map(|l| serde_json::from_str(&l).ok())))
}
fn put(w: &Mutex<ChildStdin>, v: &Value) { let mut w = w.lock().unwrap(); let _ = writeln!(w, "{v}"); let _ = w.flush(); }

// ---- Claude Code ----
struct Claude { _p: Proc, w: Mutex<ChildStdin>, n: u64 }

fn claude(model: &str, effort: &str, system: &str, sink: Sink) -> Result<Claude, String> {
    let home = std::env::var("HOME").unwrap_or_default();
    let bin = [format!("{home}/.local/bin/claude"), "/opt/homebrew/bin/claude".into(), "/usr/local/bin/claude".into()].into_iter().find(|p| std::path::Path::new(p).exists()).unwrap_or("claude".into());
    let mut c = Command::new(bin);
    c.args(["-p", "--model", model, "--input-format", "stream-json", "--output-format", "stream-json", "--include-partial-messages", "--verbose", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt", system]);
    if !effort.is_empty() { c.args(["--effort", effort]); }
    c.current_dir(std::env::temp_dir());
    let (p, w, lines) = spawn(c)?;
    std::thread::spawn(move || {
        for v in lines { if let Some(o) = claude_event(&v) { let dead = matches!(o, Out::Dead(_)); sink(o); if dead { return } } }
        sink(Out::Dead("Claude Code exited".into()));
    });
    Ok(Claude { _p: p, w: Mutex::new(w), n: 0 })
}
pub fn claude_event(v: &Value) -> Option<Out> {
    match v["type"].as_str()? {
        "system" if v["subtype"] == "init" => keyguard::claude_ok(v).err().map(Out::Dead),
        "stream_event" => v["event"]["delta"]["text"].as_str().map(|t| Out::Delta(t.into())),
        "result" => {
            let u = &v["usage"];
            let n = |k: &str| u[k].as_u64().unwrap_or(0);
            if v["is_error"] == true && v["subtype"] == "success" { return Some(Out::Dead(v["result"].as_str().unwrap_or("model error").chars().take(200).collect())) }
            Some(Out::End { normal: v["subtype"] == "success" && v["stop_reason"] != "max_tokens", usage: Usage { input: n("input_tokens") + n("cache_creation_input_tokens"), cached: n("cache_read_input_tokens"), output: n("output_tokens") } })
        }
        _ => None,
    }
}
impl Session for Claude {
    fn send(&mut self, jpeg: Option<&[u8]>, text: &str) {
        let mut c = vec![];
        if let Some(j) = jpeg { c.push(json!({"type":"image","source":{"type":"base64","media_type":"image/jpeg","data":b64(j)}})) }
        c.push(json!({"type":"text","text":text}));
        put(&self.w, &json!({"type":"user","message":{"role":"user","content":c}}));
    }
    fn interrupt(&mut self) { self.n += 1; put(&self.w, &json!({"type":"control_request","request_id":format!("i{}", self.n),"request":{"subtype":"interrupt"}})) }
}

// ---- Codex ----
struct Codex { _p: Proc, w: Arc<Mutex<ChildStdin>>, thread: Arc<(Mutex<CodexState>, std::sync::Condvar)>, n: u64, effort: String }
#[derive(Default)] struct CodexState { thread: Option<String>, turn: Option<String>, failed: bool, interrupt: bool }

fn codex(model: &str, effort: &str, ssh: Option<&str>, tier: Option<&str>, system: &str, sink: Sink) -> Result<Codex, String> {
    let mut c;
    if let Some(h) = ssh {
        c = Command::new("ssh");
        // The far side also starts from an empty environment, so a key set over there cannot leak in.
        c.args(["-T", "-o", "BatchMode=yes", h, "mkdir -p /tmp/noground && cd /tmp/noground && exec env -i HOME=\"$HOME\" USER=\"$USER\" PATH=\"$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin\" codex app-server -c 'mcp_servers={}' -c 'web_search=\"disabled\"'"]);
    } else { c = Command::new("codex"); c.args(["app-server", "-c", "mcp_servers={}", "-c", "web_search=\"disabled\""]).current_dir(std::env::temp_dir()); }
    let (p, w, lines) = spawn(c)?;
    let w = Arc::new(Mutex::new(w));
    let st = Arc::new((Mutex::new(CodexState::default()), std::sync::Condvar::new()));
    let mut start = json!({"model":model,"ephemeral":true,"cwd":"/tmp","sandbox":"read-only","approvalPolicy":"never","baseInstructions":system});
    if let Some(t) = tier { start["serviceTier"] = json!(t) }
    put(&w, &json!({"id":1,"method":"initialize","params":{"clientInfo":{"name":"noground","version":env!("CARGO_PKG_VERSION")}}}));
    let (w2, st2) = (w.clone(), st.clone());
    std::thread::spawn(move || {
        let mut usage = Usage::default();
        let fail = |m: String| { let mut s = st2.0.lock().unwrap(); s.failed = true; st2.1.notify_all(); drop(s); sink(Out::Dead(m)) };
        for v in lines {
            if v["id"].is_u64() && v.get("error").is_some() { return fail(v["error"]["message"].as_str().unwrap_or("Codex error").into()) }
            match v["id"].as_u64() {
                Some(1) => { put(&w2, &json!({"method":"initialized","params":{}})); put(&w2, &json!({"id":2,"method":"account/read","params":{}})) }
                Some(2) => { if let Err(e) = keyguard::codex_ok(&v["result"]) { return fail(e) } put(&w2, &json!({"id":3,"method":"thread/start","params":start})) }
                Some(3) => { st2.0.lock().unwrap().thread = v["result"]["thread"]["id"].as_str().map(Into::into); st2.1.notify_all() }
                _ => {}
            }
            let q = &v["params"];
            match v["method"].as_str().unwrap_or("") {
                "turn/started" => {
                    let mut s = st2.0.lock().unwrap();
                    s.turn = q["turn"]["id"].as_str().map(Into::into);
                    if std::mem::take(&mut s.interrupt) { put(&w2, &json!({"id":9,"method":"turn/interrupt","params":{"threadId":s.thread,"turnId":s.turn}})) }
                }
                "item/agentMessage/delta" => if let Some(t) = q["delta"].as_str() { sink(Out::Delta(t.into())) },
                "thread/tokenUsage/updated" => { let u = &q["tokenUsage"]["last"]; let n = |k: &str| u[k].as_u64().unwrap_or(0); usage = Usage { input: n("inputTokens").saturating_sub(n("cachedInputTokens")), cached: n("cachedInputTokens"), output: n("outputTokens") } }
                "error" if q["willRetry"] != true => return fail(q["error"]["message"].as_str().unwrap_or("Codex error").into()),
                "turn/completed" => { st2.0.lock().unwrap().turn = None; sink(Out::End { normal: q["turn"]["status"] == "completed", usage: std::mem::take(&mut usage) }) }
                _ => {}
            }
        }
        fail("Codex exited".into())
    });
    Ok(Codex { _p: p, w, thread: st, n: 100, effort: effort.into() })
}
impl Session for Codex {
    fn send(&mut self, jpeg: Option<&[u8]>, text: &str) {
        let g = self.thread.0.lock().unwrap();
        let (g, _) = self.thread.1.wait_timeout_while(g, Duration::from_secs(15), |s| s.thread.is_none() && !s.failed).unwrap();
        let Some(t) = g.thread.clone() else { return }; // the reader already reported why
        let mut input = vec![];
        if let Some(j) = jpeg { input.push(json!({"type":"image","url":format!("data:image/jpeg;base64,{}", b64(j))})) }
        input.push(json!({"type":"text","text":text}));
        self.n += 1;
        put(&self.w, &json!({"id":self.n,"method":"turn/start","params":{"threadId":t,"effort":self.effort,"input":input}}));
    }
    fn interrupt(&mut self) {
        let mut s = self.thread.0.lock().unwrap();
        self.n += 1;
        if s.turn.is_some() { put(&self.w, &json!({"id":self.n,"method":"turn/interrupt","params":{"threadId":s.thread,"turnId":s.turn}})) } else { s.interrupt = true }
    }
}

// ---- A model on the user's own computer (llama.cpp and compatible servers) ----
struct Local { host: String, port: u16, path: String, model: String, system: String, sink: Arc<Sink>, turn: Arc<AtomicU64>, stop: Arc<AtomicBool> }
impl Local {
    fn new(url: &str, model: &str, system: &str, sink: Sink) -> Result<Self, String> {
        let r = url.strip_prefix("http://").ok_or("a local model address must start with http://")?;
        let (hp, path) = r.split_once('/').map_or((r, String::new()), |(a, b)| (a, format!("/{}", b.trim_end_matches('/'))));
        let (host, port) = hp.rsplit_once(':').and_then(|(h, p)| Some((h, p.parse().ok()?))).unwrap_or((hp, 80));
        if !keyguard::local_host_ok(host) { return Err(format!("{host} is not one of your own computers; refusing to send your screen there")) }
        Ok(Local { host: host.into(), port, path, model: model.into(), system: system.into(), sink: Arc::new(sink), turn: Arc::default(), stop: Arc::default() })
    }
}
impl Session for Local {
    /// Every turn stands alone: instructions, one picture, one status. The history never grows.
    fn send(&mut self, jpeg: Option<&[u8]>, text: &str) {
        let mut c = vec![];
        if let Some(j) = jpeg { c.push(json!({"type":"image_url","image_url":{"url":format!("data:image/jpeg;base64,{}", b64(j))}})) }
        c.push(json!({"type":"text","text":text}));
        let body = json!({"model":self.model,"stream":true,"temperature":0,"max_tokens":600,"cache_prompt":true,"speculative.n_max":0,"speculative.n_min":0,"grammar":include_str!("actions.gbnf"),"stream_options":{"include_usage":true},"chat_template_kwargs":{"enable_thinking":false},
            "messages":[{"role":"system","content":self.system},{"role":"user","content":c}]}).to_string();
        let req = format!("POST {}/chat/completions HTTP/1.1\r\nHost: {}:{}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", self.path, self.host, self.port, body.len());
        let (sink, addr) = (self.sink.clone(), (self.host.clone(), self.port));
        self.stop = Arc::default();
        let stop = self.stop.clone();
        self.turn.fetch_add(1, SeqCst);
        std::thread::spawn(move || {
            let go = || -> Result<(bool, Usage), String> {
                let mut s = std::net::TcpStream::connect(addr).map_err(|e| e.to_string())?;
                s.write_all(req.as_bytes()).and_then(|_| s.write_all(body.as_bytes())).map_err(|e| e.to_string())?;
                let mut r = BufReader::new(s.take(u64::MAX));
                let mut first = String::new(); r.read_line(&mut first).map_err(|e| e.to_string())?;
                if !first.contains(" 200") { return Err(format!("local model answered {}", first.trim())) }
                let (mut normal, mut u) = (false, Usage::default());
                for l in r.lines().map_while(Result::ok) {
                    if stop.load(SeqCst) { return Ok((false, u)) }
                    let Some(v) = l.strip_prefix("data: ").and_then(|d| serde_json::from_str::<Value>(d).ok()) else { continue };
                    if let Some(t) = v["choices"][0]["delta"]["content"].as_str() { if !t.is_empty() { sink(Out::Delta(t.into())) } }
                    if v["choices"][0]["finish_reason"] == "stop" { normal = true }
                    if let Some(n) = v["usage"]["prompt_tokens"].as_u64() { let c = v["usage"]["prompt_tokens_details"]["cached_tokens"].as_u64().unwrap_or(0); u = Usage { input: n - c.min(n), cached: c, output: v["usage"]["completion_tokens"].as_u64().unwrap_or(0) } }
                }
                Ok((normal, u))
            };
            match go() { Ok((normal, usage)) => sink(Out::End { normal, usage }), Err(e) => sink(Out::Dead(e)) }
        });
    }
    fn interrupt(&mut self) { self.stop.store(true, SeqCst) }
}

// ---- Canned replies, for tests that must cost nothing ----
struct Script { replies: std::collections::VecDeque<String>, sink: Sink }
impl Session for Script {
    fn send(&mut self, _: Option<&[u8]>, text: &str) {
        let r = if text.contains("Warm-up.") { "w\n".into() } else { self.replies.pop_front().unwrap_or("done\n".into()) };
        for c in r.as_bytes().chunks(5) { (self.sink)(Out::Delta(String::from_utf8_lossy(c).into())) }
        (self.sink)(Out::End { normal: true, usage: Usage::default() });
    }
    fn interrupt(&mut self) {}
}
