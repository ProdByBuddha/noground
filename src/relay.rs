//! Hands the model's work to the program that started noground, one JSON line at a time.
//!
//! This is how the SDKs drive noground inside a sandbox: noground sees the screen, clicks and runs its reflexes there,
//! and the program outside talks to the model. API keys stay outside; only the pictures the model needs cross over.
//!
//! noground writes:  {"ev":"open","s":1,"system":"..."}           start a conversation with these instructions
//!                   {"ev":"send","s":1,"image":"<base64 jpeg>","text":"..."}   one more message in it (image may be null)
//!                   {"ev":"interrupt","s":1}                       stop the reply under way
//!                   {"ev":"close","s":1}                           the conversation is no longer needed
//! and expects back: {"op":"model","s":1,"d":"text"}               part of the reply
//!                   {"op":"model_end","s":1,"normal":true,"usage":{"input":0,"cached":0,"output":0}}
//!                   {"op":"model_dead","s":1,"error":"..."}        the conversation cannot go on

use crate::backend::{Out, Session, Sink, Usage};
use base64::Engine;
use serde_json::{json, Value};
use std::{collections::HashMap, io::Write, sync::{atomic::{AtomicU64, Ordering::SeqCst}, Arc, Mutex}};

pub struct Relay { out: Mutex<Box<dyn Write + Send>>, next: AtomicU64, sinks: Mutex<HashMap<u64, Arc<Sink>>> }

impl std::fmt::Debug for Relay {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { write!(f, "Relay({} open)", self.sinks.lock().map_or(0, |s| s.len())) }
}

impl Relay {
    pub fn new(out: Box<dyn Write + Send>) -> Arc<Relay> { Arc::new(Relay { out: Mutex::new(out), next: AtomicU64::new(1), sinks: Mutex::default() }) }

    /// Writes one line. Every line noground sends to the program outside goes through here, so lines never mix.
    pub fn emit(&self, v: &Value) { let mut o = self.out.lock().unwrap(); let _ = writeln!(o, "{v}"); let _ = o.flush(); }

    pub fn open(self: &Arc<Self>, system: &str, sink: Sink) -> Box<dyn Session> {
        let id = self.next.fetch_add(1, SeqCst);
        self.sinks.lock().unwrap().insert(id, Arc::new(sink));
        self.emit(&json!({"ev": "open", "s": id, "system": system}));
        Box::new(Conversation { r: self.clone(), id })
    }

    /// A line from the program outside about a conversation. Returns false if the line was about something else.
    pub fn deliver(&self, v: &Value) -> bool {
        let out = match v["op"].as_str() {
            Some("model") => Out::Delta(v["d"].as_str().unwrap_or_default().into()),
            Some("model_end") => { let u = &v["usage"]; let n = |k: &str| u[k].as_u64().unwrap_or(0); Out::End { normal: v["normal"].as_bool().unwrap_or(true), usage: Usage { input: n("input"), cached: n("cached"), output: n("output") } } }
            Some("model_dead") => Out::Dead(v["error"].as_str().unwrap_or("the model connection failed").into()),
            _ => return false,
        };
        // Replies for a conversation that was closed are dropped: nobody is listening for them.
        let sink = v["s"].as_u64().and_then(|id| self.sinks.lock().unwrap().get(&id).cloned());
        if let Some(s) = sink { s(out) }
        true
    }

    pub fn open_count(&self) -> usize { self.sinks.lock().unwrap().len() }
}

struct Conversation { r: Arc<Relay>, id: u64 }

impl Session for Conversation {
    fn send(&mut self, jpeg: Option<&[u8]>, text: &str) {
        let image = jpeg.map(|j| base64::engine::general_purpose::STANDARD.encode(j));
        self.r.emit(&json!({"ev": "send", "s": self.id, "image": image, "text": text}));
    }
    fn interrupt(&mut self) { self.r.emit(&json!({"ev": "interrupt", "s": self.id})) }
}

impl Drop for Conversation {
    fn drop(&mut self) { self.r.sinks.lock().unwrap().remove(&self.id); self.r.emit(&json!({"ev": "close", "s": self.id})) }
}
