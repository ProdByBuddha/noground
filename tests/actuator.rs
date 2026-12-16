use noground::{actuator::*, grammar::{Action, Line, Parser}, vision::Pt};
use proptest::prelude::*;
use std::sync::atomic::Ordering::SeqCst;

fn act(s: &str) -> Action { match Parser::default().feed(format!("{s}\n").as_bytes()).remove(0) { Line::Act(a) => a, b => panic!("{b:?}") } }
/// Counts what is still held down after a list of events reached the computer.
fn held(ev: &[Raw]) -> i32 { ev.iter().map(|e| match e { Raw::Down(..) | Raw::Key { down: true, .. } => 1, Raw::Up(..) | Raw::Key { down: false, .. } => -1, _ => 0 }).sum() }

proptest! {
    #![proptest_config(ProptestConfig::with_cases(4000))]
    /// Interrupt any action after any number of events, by takeover or by stop: nothing more is done and nothing stays pressed.
    #[test] fn interrupted_anywhere_lets_go(i in 0usize..9, cut in 0usize..80, halt in any::<bool>()) {
        let a = act(["100100*7", "d100100", "r100100", "g100100300300200200", "k cmd+shift+s a*3 enter", r"t hello\nworld\tagain and again", "s100100+5-3", "m100100", "g100100101101"][i]);
        let pts: Vec<_> = a.points().iter().map(|p| Pt { x: p.x as f64, y: p.y as f64 }).collect();
        let ev = plan(&a, &pts, 2);
        let gate = Gate::default(); gate.epoch.store(5, SeqCst);
        let mut out = vec![];
        let all = run(&ev, 5, &gate, &mut |e| { out.push(e.clone()); if out.len() == cut { if halt { gate.halt.store(true, SeqCst) } else { gate.epoch.store(6, SeqCst) } } }, &mut |_| {});
        prop_assert_eq!(held(&out), 0);
        if !all { prop_assert!(out.len() <= cut + 1, "posted {} events after the cut", out.len() - cut) }
        if cut == 0 { prop_assert!(all); }
    }
}
#[test] fn a_void_action_does_nothing() {
    let gate = Gate::default(); gate.epoch.store(6, SeqCst); let mut n = 0;
    assert!(!run(&plan(&act("100100"), &[Pt { x: 1.0, y: 1.0 }], 0), 5, &gate, &mut |_| n += 1, &mut |_| {})); assert_eq!(n, 0);
}
#[test] fn typing_keeps_every_character() {
    let ev = plan(&act(r"t Café 👩‍💻 a\tb\nc"), &[], 0);
    let s: String = ev.iter().map(|e| match e { Raw::Text(t) => t.clone(), Raw::Key { chord, down: true } => if chord.key == "enter" { "\n".into() } else { "\t".into() }, _ => String::new() }).collect();
    assert_eq!(s, "Café 👩‍💻 a\tb\nc");
}
