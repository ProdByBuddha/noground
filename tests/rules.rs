//! Rules: the lines that switch them on, and the code that decides when one fires.
use noground::{grammar::{Action, Line, Parser, P}, vision::{Frame, Rect, Trigger}};
use proptest::prelude::*;
use std::sync::Arc;

const W: usize = 400; const H: usize = 200;
const BOX: Rect = Rect { x: 180, y: 80, w: 30, h: 60 };
/// A plain background, a ground line below the box, and things drawn as (x, y, w, h, colour).
fn scene(bg: u8, things: &[(i32, i32, i32, i32, u8)]) -> Frame {
    let mut px = [bg, bg, bg, 255].repeat(W * H);
    let mut put = |x: i32, y: i32, w: i32, h: i32, c: u8| for j in y.max(0)..(y + h).min(H as i32) { for i in x.max(0)..(x + w).min(W as i32) { px[(j as usize * W + i as usize) * 4..][..3].fill(c) } };
    put(0, 160, 400, 2, 255 - bg);
    for t in things { put(t.0, t.1, t.2, t.3, t.4) }
    Frame { w: W, h: H, t: 0, px: Arc::new(px) }
}
fn one(s: &str) -> Line { Parser::default().feed(format!("{s}\n").as_bytes()).remove(0) }

#[test] fn rule_lines_are_read_and_written_the_same() {
    for s in ["when 100100120200 k space", "once 100100120200 300300", "when 100100120200 k down*3", "once 100100120200 d300300", "when 100100120200 k space~300", "k right~3000*2", "when 100100120200 g100100200200"] {
        let Line::Act(a) = one(s) else { panic!("{s}") }; assert_eq!(a.encode(), s);
    }
}
#[test] fn a_rule_cannot_hold_anything_but_input() {
    for s in ["when 100100120200 t hi", "when 100100120200 done", "when 100100120200 when 100100120200 k a", "when 100100120200", "when 100100120200 ", "when 100100100200 k a", "when 100200120200 k a", "once 100100120200 c Send", "when 100100 k a", "k space~0", "k space~3001", "k space~", "k ~5"] { assert!(matches!(one(s), Line::Bad(_)), "{s}") }
}
#[test] fn any_two_opposite_corners_make_the_same_box() { for s in ["when 120100100200 k a", "when 100200120100 k a", "when 120200100100 k a"] { let Line::Act(a) = one(s) else { panic!("{s}") }; assert_eq!(a.encode(), "when 100100120200 k a") } }
#[test] fn the_points_of_a_rule_are_all_checked() {
    let Line::Act(a) = one("when 100100120200 300301") else { panic!() };
    assert_eq!(a.points().last(), Some(&P { x: 300, y: 301 })); assert!(!a.yields() && !a.is_input()); assert!(matches!(a, Action::When { once: false, .. }));
}
#[test] fn it_fires_once_for_each_thing_that_passes() {
    let mut t = Trigger::new(&scene(255, &[]), BOX, false).unwrap(); let mut n = 0;
    for x in (-400..400).rev().step_by(7) { if t.step(&scene(255, &[(x, 100, 12, 40, 80), (x + 300, 100, 25, 40, 80)])) { n += 1 } }
    assert_eq!(n, 2);
}
#[test] fn a_tile_that_fills_the_whole_box_counts_once() {
    let mut t = Trigger::new(&scene(255, &[]), BOX, false).unwrap(); let mut n = 0;
    for y in (-100..200).step_by(9) { if t.step(&scene(255, &[(150, y, 100, 80, 0)])) { n += 1 } }
    assert_eq!(n, 1);
}
/// Seen live: wide, flat boxes fired twice for each tile, because the tile covered everything near the box.
#[test] fn a_tile_much_larger_than_a_flat_box_counts_once() {
    let big = |things: &[(usize, usize)]| { let (w, h) = (1600, 900); let mut px = [240u8, 240, 240, 255].repeat(w * h); for (x, y) in things { for j in *y..(y + 90).min(h) { for i in *x..x + 144 { px[(j * w + i) * 4..][..3].fill(10) } } } Frame { w, h, t: 0, px: Arc::new(px) } };
    for b in [Rect { x: 521, y: 688, w: 83, h: 20 }, Rect { x: 490, y: 730, w: 41, h: 12 }] {
        let mut t = Trigger::new(&big(&[]), b, false).unwrap(); let mut n = 0;
        for y in (300..890).step_by(7) { if t.step(&big(&[(488, y), (648, y - 160), (808, y - 300)])) { n += 1 } }
        assert_eq!(n, 1);
    }
}
#[test] fn something_already_in_the_picture_does_not_blind_it() {
    let mut t = Trigger::new(&scene(255, &[(185, 100, 12, 40, 80)]), BOX, false).unwrap();
    assert!(!t.step(&scene(255, &[(185, 100, 12, 40, 80)]))); assert!(!t.step(&scene(255, &[])));
    assert!(t.step(&scene(255, &[(190, 100, 12, 40, 80)])));
}
#[test] fn night_falls_slowly_or_at_once_without_firing_and_it_still_works_after() {
    for step in [5, 255] {
        let mut t = Trigger::new(&scene(255, &[]), BOX, false).unwrap(); let mut bg = 255i32;
        while bg > 0 { bg = (bg - step).max(0); assert!(!t.step(&scene(bg as u8, &[])), "fired at {bg}") }
        assert!(t.step(&scene(0, &[(190, 100, 12, 40, 170)]))); assert!(!t.step(&scene(0, &[]))); assert!(!t.step(&scene(0, &[]))); assert!(t.step(&scene(0, &[(190, 100, 12, 40, 170)])));
    }
}
#[test] fn one_half_drawn_picture_does_not_make_it_fire_again() {
    let mut t = Trigger::new(&scene(255, &[]), BOX, false).unwrap(); let thing = scene(255, &[(190, 100, 12, 40, 80)]);
    assert!(t.step(&thing)); assert!(!t.step(&scene(255, &[]))); assert!(!t.step(&thing));
}
#[test] fn once_fires_for_any_change_and_never_again() {
    let start = scene(255, &[(185, 90, 20, 20, 30)]);
    let mut t = Trigger::new(&start, BOX, true).unwrap();
    assert!(!t.step(&start)); assert!(t.step(&scene(255, &[]))); assert!(!t.step(&start)); assert!(!t.step(&scene(255, &[])));
}
proptest! {
    /// Whatever passes, at whatever speed the screen can show: one shot per thing, if the box is empty between them.
    #[test] fn one_shot_per_visitor(sizes in proptest::collection::vec((6i32..40, 12i32..50, 0u8..150, 45i32..120), 1..8), speed in 1i32..24, seed in 0i32..24) {
        let mut t = Trigger::new(&scene(255, &[]), BOX, false).unwrap();
        let mut x = 400 + seed; let mut things = vec![];
        for (w, h, c, gap) in &sizes { things.push((x, 140 - h, w.max(&speed).to_owned(), *h, *c)); x += w.max(&speed) + gap.max(&(30 + 2 * speed)) }
        let mut n = 0;
        for k in 0..=(x + 50) / speed { let v: Vec<_> = things.iter().map(|a| (a.0 - k * speed, a.1, a.2, a.3, a.4)).collect(); if t.step(&scene(255, &v)) { n += 1 } }
        prop_assert_eq!(n, sizes.len());
    }
}
/// Seen live: after a click that did nothing, a plain `w` waited 15 seconds for a change that never came.
#[test] fn an_action_that_does_nothing_is_noticed_soon() {
    use noground::sched::*;
    let mut s = State::new(Cfg::default()); let mut sends = vec![];
    let mut go = |s: &mut State, e: Event, t: Ms| { for f in s.step(e, t) { if let Effect::Send { .. } = f { sends.push(t) } } };
    go(&mut s, Event::Task("x".into()), 0); go(&mut s, Event::Warm(0), 10);
    go(&mut s, Event::Delta(0, b"100100\nw\n".to_vec()), 500); go(&mut s, Event::Checked { act: 1, fresh: true, verdict: Verdict::Allow }, 501); go(&mut s, Event::Done(1), 510); go(&mut s, Event::End(0, false), 520);
    for t in (530..4000).step_by(10) { go(&mut s, Event::Tick, t) }
    assert_eq!(sends.len(), 2, "{sends:?}"); assert!((1700..1800).contains(&sends[1]), "{sends:?}");
}
#[test] fn other_names_for_keys_are_understood() {
    for (a, b) in [("k escape", "k esc"), ("k return", "k enter"), ("k control+pageup", "k ctrl+pgup"), ("k option+command+del", "k cmd+alt+delete")] { let Line::Act(x) = one(a) else { panic!("{a}") }; assert_eq!(x.encode(), b) }
}
