//! Local rules that can pause or refuse an action. They can never choose one, and no line the model writes turns them off.

use crate::{grammar::Action, sched::Verdict};

/// What the operating system says about the thing an action would touch. Empty when it says nothing.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Target { pub app: String, pub role: String, pub labels: Vec<String>, pub secure_field: bool, pub default_button: String,
    /// The app did not answer, so nothing is known about this place. Unknown is not the same as harmless.
    pub silent: bool }

#[derive(Clone, Debug, Default)]
pub struct Policy { pub apps: Vec<String>, pub strict: bool }

const RISKY: &[&str] = &["send", "send now", "post", "publish", "reply all", "tweet", "submit", "delete", "remove", "trash", "move to trash", "erase", "empty trash", "discard", "don't save", "format",
    "pay", "buy", "purchase", "place order", "order now", "checkout", "check out", "donate", "transfer", "confirm", "sign in", "log in", "unsubscribe", "uninstall", "reset", "shut down", "restart", "overwrite", "replace"];
const CHAT_APPS: &[&str] = &["messages", "mail", "slack", "discord", "whatsapp", "telegram", "signal", "microsoft teams", "outlook"];

fn words(s: &str) -> String { let w: Vec<String> = s.to_lowercase().replace('’', "'").split(|c: char| !(c.is_alphanumeric() || c == '\'')).filter(|w| !w.is_empty()).map(Into::into).collect(); format!(" {} ", w.join(" ")) }
/// The risky phrase in a button label, if any. Long text is content, not a button.
pub fn risky(label: &str) -> Option<&'static str> {
    if label.chars().count() > 60 { return None }
    let w = words(label);
    RISKY.iter().copied().filter(|r| w.contains(&words(r))).max_by_key(|r| r.len())
}

pub fn classify(a: &Action, t: &Target, p: &Policy) -> Verdict {
    use Action::*;
    let presses_enter = match a { Keys(k) => k.iter().any(|c| c.key == "enter"), Type(s) => s.contains('\n'), _ => false };
    if t.secure_field && match a { Type(_) => true, Keys(k) => k.iter().any(|c| c.key.len() == 1 && !c.cmd && !c.ctrl), _ => false } {
        return Verdict::Refuse("this is a password field; the user must type it".into());
    }
    if !p.apps.is_empty() && !t.app.is_empty() && !p.apps.iter().any(|x| x.eq_ignore_ascii_case(&t.app)) && !matches!(a, Move(_)) { return Verdict::Confirm(format!("use {}", t.app)) }
    let unnamed = t.labels.iter().all(|l| l.trim().is_empty());
    if t.silent && unnamed && matches!(a, Click(..) | Double(_) | Right(_) | Drag(_)) { return Verdict::Confirm("click here? The app did not say what this is".into()) }
    if t.silent && matches!(a, Type(_)) { return Verdict::Confirm("type here? The app did not say what this field is".into()) }
    match a {
        Click(..) | Double(_) | Right(_) | Drag(_) => {
            if let Some(l) = t.labels.iter().find(|l| risky(l).is_some()) { return Verdict::Confirm(format!("click \"{l}\"")) }
            if p.strict && t.labels.iter().all(|l| l.trim().is_empty()) { return Verdict::Confirm("click something unlabelled".into()) }
        }
        Keys(k) => {
            if k.iter().any(|c| (c.cmd || c.ctrl) && c.key == "enter") { return Verdict::Confirm("press the send shortcut".into()) }
            if k.iter().any(|c| c.cmd && (c.key == "delete" || c.key == "backspace")) { return Verdict::Confirm("press the delete shortcut".into()) }
        }
        _ => {}
    }
    if presses_enter {
        if risky(&t.default_button).is_some() { return Verdict::Confirm(format!("press Enter, which activates \"{}\"", t.default_button)) }
        if CHAT_APPS.contains(&t.app.to_lowercase().as_str()) { return Verdict::Confirm(format!("press Enter in {}", t.app)) }
        if p.strict { return Verdict::Confirm("press Enter".into()) }
    }
    Verdict::Allow
}
