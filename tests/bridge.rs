//! The two pieces that connect noground to the SDKs: the relay (model work handed to the program outside)
//! and the proxy (OpenAI and Anthropic request formats answered by a warm conversation).

use noground::backend::{Out, Session, Sink, Usage};
use noground::proxy::{self, Chat, Format, Piece, Pool, Role, Turn};
use noground::relay::Relay;
use proptest::prelude::*;
use serde_json::{json, Value};
use std::{io::Write, sync::{Arc, Mutex}};

#[derive(Clone, Default)]
struct Buf(Arc<Mutex<Vec<u8>>>);
impl Write for Buf {
    fn write(&mut self, b: &[u8]) -> std::io::Result<usize> { self.0.lock().unwrap().extend_from_slice(b); Ok(b.len()) }
    fn flush(&mut self) -> std::io::Result<()> { Ok(()) }
}
impl Buf {
    fn lines(&self) -> Vec<Value> { String::from_utf8(self.0.lock().unwrap().clone()).unwrap().lines().map(|l| serde_json::from_str(l).unwrap()).collect() }
}

fn collect() -> (Sink, Arc<Mutex<Vec<Out>>>) {
    let got = Arc::new(Mutex::new(vec![]));
    let g = got.clone();
    (Box::new(move |o| g.lock().unwrap().push(o)), got)
}

#[test]
fn relay_speaks_the_documented_lines() {
    let buf = Buf::default();
    let r = Relay::new(Box::new(buf.clone()));
    let (sink, got) = collect();
    let mut s = r.open("be quick", sink);
    s.send(Some(&[1, 2, 3]), "look");
    s.send(None, "again");
    s.interrupt();
    let l = buf.lines();
    assert_eq!(l[0], json!({"ev": "open", "s": 1, "system": "be quick"}));
    assert_eq!(l[1], json!({"ev": "send", "s": 1, "image": "AQID", "text": "look"}));
    assert_eq!(l[2], json!({"ev": "send", "s": 1, "image": null, "text": "again"}));
    assert_eq!(l[3], json!({"ev": "interrupt", "s": 1}));
    assert!(r.deliver(&json!({"op": "model", "s": 1, "d": "123456\n"})));
    assert!(r.deliver(&json!({"op": "model_end", "s": 1, "normal": false, "usage": {"input": 5, "cached": 7, "output": 2}})));
    assert!(r.deliver(&json!({"op": "model_dead", "s": 1, "error": "gone"})));
    assert!(!r.deliver(&json!({"op": "task", "text": "x"})), "other lines are not the relay's");
    assert_eq!(*got.lock().unwrap(), vec![Out::Delta("123456\n".into()), Out::End { normal: false, usage: Usage { input: 5, cached: 7, output: 2 } }, Out::Dead("gone".into())]);
    drop(s);
    assert_eq!(buf.lines().last().unwrap(), &json!({"ev": "close", "s": 1}));
    assert_eq!(r.open_count(), 0);
}

#[test]
fn relay_keeps_conversations_apart_and_drops_replies_for_closed_ones() {
    let buf = Buf::default();
    let r = Relay::new(Box::new(buf.clone()));
    let (a, got_a) = collect();
    let (b, got_b) = collect();
    let sa = r.open("A", a);
    let sb = r.open("B", b);
    r.deliver(&json!({"op": "model", "s": 2, "d": "for b"}));
    r.deliver(&json!({"op": "model", "s": 1, "d": "for a"}));
    drop(sa);
    r.deliver(&json!({"op": "model", "s": 1, "d": "late"}));
    r.deliver(&json!({"op": "model", "s": 99, "d": "nobody"}));
    assert_eq!(*got_a.lock().unwrap(), vec![Out::Delta("for a".into())]);
    assert_eq!(*got_b.lock().unwrap(), vec![Out::Delta("for b".into())]);
    drop(sb);
}

// ---- proxy ----

fn img_url(b: &[u8]) -> String { format!("data:image/jpeg;base64,{}", base64_encode(b)) }
fn base64_encode(b: &[u8]) -> String { use base64::Engine; base64::engine::general_purpose::STANDARD.encode(b) }

#[test]
fn proxy_reads_both_request_formats_the_same_way() {
    let o = json!({"model": "claude-x", "stream": true, "reasoning_effort": "medium", "messages": [
        {"role": "system", "content": "rules"},
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": img_url(&[9, 9])}}, {"type": "text", "text": "look"}]},
        {"role": "assistant", "content": "123456\n"},
        {"role": "user", "content": "go on"}]});
    let a = json!({"model": "claude-x", "stream": true, "system": [{"type": "text", "text": "rules", "cache_control": {"type": "ephemeral"}}], "messages": [
        {"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64_encode(&[9, 9])}}, {"type": "text", "text": "look"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "123456\n"}]},
        {"role": "user", "content": [{"type": "text", "text": "go on", "cache_control": {"type": "ephemeral"}}]}]});
    let co = proxy::parse(Format::OpenAI, &o).unwrap();
    let ca = proxy::parse(Format::Anthropic, &a).unwrap();
    assert_eq!(co.turns, ca.turns);
    assert_eq!(co.system, "rules");
    assert_eq!(ca.system, "rules");
    assert_eq!(co.effort, "medium");
    assert_eq!(ca.effort, "low");
    assert_eq!(co.turns[0].image, Some(vec![9, 9]));
    assert!(co.stream && ca.stream);
    assert!(proxy::parse(Format::OpenAI, &json!({"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]})).is_err(), "must end with the user");
    assert!(proxy::parse(Format::OpenAI, &json!({"messages": [{"role": "tool", "content": "a"}]})).is_err());
    assert!(proxy::parse(Format::OpenAI, &json!({})).is_err());
}

/// A model that answers at once: "<conversation number>:<how many messages it has seen>:<the text>".
struct Echo { n: usize, seen: usize, sink: Sink, interrupted: Arc<Mutex<u32>> }
impl Session for Echo {
    fn send(&mut self, _: Option<&[u8]>, text: &str) {
        self.seen += 1;
        (self.sink)(Out::Delta(format!("{}:{}:", self.n, self.seen)));
        (self.sink)(Out::Delta(text.chars().take(20).collect()));
        (self.sink)(Out::End { normal: true, usage: Usage { input: 1, cached: 2, output: 3 } });
    }
    fn interrupt(&mut self) { *self.interrupted.lock().unwrap() += 1 }
}

struct Opener { count: Arc<Mutex<usize>>, interrupted: Arc<Mutex<u32>>, systems: Arc<Mutex<Vec<String>>> }
impl Opener {
    fn new() -> Self { Opener { count: Arc::default(), interrupted: Arc::default(), systems: Arc::default() } }
    fn open(&self) -> impl Fn(&noground::backend::Kind, &str, Sink) -> Result<Box<dyn Session>, String> + '_ {
        move |_, sys, sink| { let mut c = self.count.lock().unwrap(); *c += 1; self.systems.lock().unwrap().push(sys.into()); Ok(Box::new(Echo { n: *c, seen: 0, sink, interrupted: self.interrupted.clone() })) }
    }
}

fn chat(system: &str, turns: &[Turn]) -> Chat { Chat { format: Format::OpenAI, model: "claude-x".into(), effort: "low".into(), system: system.into(), turns: turns.to_vec(), stream: true } }
fn user(t: &str) -> Turn { Turn { role: Role::User, text: t.into(), image: None } }
fn said(t: &str) -> Turn { Turn { role: Role::Assistant, text: t.into(), image: None } }

fn ask(pool: &Pool, o: &Opener, c: &Chat) -> (String, Option<Usage>) {
    let (mut text, mut usage) = (String::new(), None);
    pool.answer(c, &o.open(), &mut |p| { match p { Piece::Text(t) => text += &t, Piece::End { usage: u, .. } => usage = Some(u), Piece::Failed(e) => panic!("{e}") } true });
    (text, usage)
}

#[test]
fn proxy_keeps_one_warm_conversation_per_chat() {
    let (pool, o) = (Pool::default(), Opener::new());
    let (r1, u) = ask(&pool, &o, &chat("S", &[user("one")]));
    assert_eq!(r1, "1:1:one");
    assert_eq!(u, Some(Usage { input: 1, cached: 2, output: 3 }));
    let (r2, _) = ask(&pool, &o, &chat("S", &[user("one"), said(&r1), user("two")]));
    assert_eq!(r2, "1:2:two", "the same conversation, sent only the new message");
    // A history the proxy never saw: a new conversation, told what came before.
    let (r3, _) = ask(&pool, &o, &chat("S", &[user("one"), said("something else"), user("two")]));
    assert!(r3.starts_with("2:1:Earlier in this"), "{r3}");
    // Other instructions are another chat.
    let (r4, _) = ask(&pool, &o, &chat("T", &[user("one")]));
    assert_eq!(r4, "3:1:one");
    assert_eq!(*o.count.lock().unwrap(), 3);
    assert_eq!(*o.systems.lock().unwrap(), vec!["S", "S", "T"]);
}

#[test]
fn proxy_stops_the_model_when_nobody_reads() {
    let (pool, o) = (Pool::default(), Opener::new());
    let mut n = 0;
    pool.answer(&chat("S", &[user("one")]), &o.open(), &mut |_| { n += 1; false });
    assert_eq!(n, 1, "nothing more is written once the reader is gone");
    assert_eq!(*o.interrupted.lock().unwrap(), 1);
    // The conversation is kept under what was really said, so the next turn still finds it.
    let (r, _) = ask(&pool, &o, &chat("S", &[user("one"), said("1:1:one"), user("two")]));
    assert_eq!(r, "1:2:two");
}

#[test]
fn proxy_keeps_the_conversation_when_a_reply_comes_back_cut_short() {
    let (pool, o) = (Pool::default(), Opener::new());
    let (r1, _) = ask(&pool, &o, &chat("S", &[user("one")]));
    assert_eq!(r1, "1:1:one");
    // The client stopped reading after "1:1", so that is all it can send back.
    let (r2, _) = ask(&pool, &o, &chat("S", &[user("one"), said("1:1"), user("two")]));
    assert_eq!(r2, "1:2:two");
    // An answer cut off before it said anything comes back empty, or as Anthropic's placeholder.
    let (r3, _) = ask(&pool, &o, &chat("S", &[user("one"), said("1:1"), user("two"), said(""), user("three")]));
    assert_eq!(r3, "1:3:three");
    let (r4, _) = ask(&pool, &o, &chat("S", &[user("one"), said("1:1"), user("two"), said(""), user("three"), said("(stopped)"), user("four")]));
    assert_eq!(r4, "1:4:four");
    // Something it never said is another history.
    let (r5, _) = ask(&pool, &o, &chat("S", &[user("one"), said("1:1"), user("two"), said(""), user("three"), said("(stopped)"), user("four"), said("1:9"), user("five")]));
    assert!(r5.starts_with("2:1:"), "{r5}");
    assert!(proxy::same_answer("abc", "ab") && proxy::same_answer("abc", "") && proxy::same_answer("abc", "(stopped)") && !proxy::same_answer("abc", "abd"));
}

#[test]
fn proxy_wire_formats_are_valid() {
    let u = Usage { input: 10, cached: 90, output: 4 };
    for p in [Piece::Text("12".into()), Piece::End { normal: true, usage: u.clone() }, Piece::Failed("x".into())] {
        for l in proxy::sse_openai("m", &p).lines().filter_map(|l| l.strip_prefix("data: ")) { if l != "[DONE]" { serde_json::from_str::<Value>(l).unwrap(); } }
        for l in proxy::sse_anthropic("m", true, &p).lines().filter_map(|l| l.strip_prefix("data: ")) { serde_json::from_str::<Value>(l).unwrap(); }
    }
    let end = proxy::sse_openai("m", &Piece::End { normal: true, usage: u.clone() });
    let v: Value = serde_json::from_str(end.lines().next().unwrap().strip_prefix("data: ").unwrap()).unwrap();
    assert_eq!(v["usage"]["prompt_tokens"], 100);
    assert_eq!(v["usage"]["prompt_tokens_details"]["cached_tokens"], 90);
    assert!(end.ends_with("data: [DONE]\n\n"));
    let a = proxy::sse_anthropic("m", false, &Piece::End { normal: true, usage: u });
    assert!(a.contains("\"cache_read_input_tokens\":90") && a.contains("\"input_tokens\":10") && a.contains("message_stop"));
}

proptest! {
    /// However several chats interleave, each one that only ever grows by its own replies keeps a single conversation,
    /// and every reply is the next one in that conversation.
    #[test]
    fn growing_chats_never_lose_their_conversation(steps in prop::collection::vec(0usize..4, 1..40)) {
        let (pool, o) = (Pool::default(), Opener::new());
        let mut chats: Vec<Vec<Turn>> = vec![vec![]; 4];
        let mut conv_of: Vec<Option<String>> = vec![None; 4];
        for (k, c) in steps.iter().enumerate() {
            let mut turns = chats[*c].clone();
            turns.push(user(&format!("m{k}")));
            let (r, _) = ask(&pool, &o, &chat(&format!("S{c}"), &turns));
            let mut parts = r.splitn(3, ':');
            let (n, seen) = (parts.next().unwrap().to_string(), parts.next().unwrap().parse::<usize>().unwrap());
            if let Some(prev) = &conv_of[*c] { prop_assert_eq!(prev, &n); } else { conv_of[*c] = Some(n); }
            prop_assert_eq!(seen, turns.len() / 2 + 1);
            turns.push(said(&r));
            chats[*c] = turns;
        }
        let used = conv_of.iter().filter(|x| x.is_some()).count();
        prop_assert_eq!(*o.count.lock().unwrap(), used);
    }
}
