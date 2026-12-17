//! What should and should not wake the model.
use noground::{vision::{Frame, Pt}, watch::Watch};
use std::sync::Arc;

const W: usize = 640; const H: usize = 360;
struct Pic(Vec<u8>, u32);
impl Pic {
    fn new(c: u8) -> Self { Pic(vec![c; W * H * 4], 7) }
    fn rect(&mut self, x: usize, y: usize, w: usize, h: usize, c: [u8; 3]) -> &mut Self { for j in y..(y + h).min(H) { for i in x..(x + w).min(W) { self.0[(j * W + i) * 4..][..3].copy_from_slice(&c) } } self }
    fn grain(&mut self, seed: u32) -> &mut Self { let mut r = seed.wrapping_mul(2654435761) | 1; for p in self.0.iter_mut() { r ^= r << 13; r ^= r >> 17; r ^= r << 5; *p = p.saturating_add((r >> 28) as u8) } self }
    fn frame(&self) -> Frame { Frame { w: W, h: H, t: 0, px: Arc::new(self.0.clone()) } }
}
/// Plays `secs` of pictures at 10 a second and returns when and where it woke up.
fn play(w: &mut Watch, from: u64, secs: f64, draw: impl Fn(f64, &mut Pic)) -> Vec<(u64, Pt)> {
    (0..(secs * 10.0) as u64).filter_map(|i| { let t = from + i * 100; let mut p = Pic::new(60); draw(t as f64 / 1000.0, &mut p); w.step(&p.frame(), t).map(|a| (t, a)) }).collect()
}
#[test] fn ordinary_movement_is_learned_and_ignored() {
    let ad = |t: f64, p: &mut Pic| { let k = (t * 2.0) as usize % 4; p.rect(400, 40, 160, 120, [[200, 40, 40], [40, 200, 40], [40, 40, 200], [200, 200, 40]][k]); };
    let mut w = Watch::default(); let woke = play(&mut w, 0, 20.0, ad);
    assert!(woke.iter().all(|w| w.0 < 3000), "a looping ad kept waking it: {woke:?}");
    // With the ad still running, a dialog opens somewhere else.
    let woke = play(&mut w, 20000, 3.0, |t, p| { ad(t, p); if t > 21.0 { p.rect(100, 180, 200, 120, [240, 240, 240]); } });
    assert!((1..=2).contains(&woke.len()) && (21000..21500).contains(&woke[0].0), "{woke:?}");
    assert!((woke[0].1.x - 200.0).abs() < 30.0 && (woke[0].1.y - 240.0).abs() < 30.0, "it should point at the dialog: {:?}", woke[0].1);
}
#[test] fn noise_light_and_a_caret_do_not_wake_it() {
    let mut w = Watch::default();
    let woke = play(&mut w, 0, 15.0, |t, p| { let l = 60 + (t * 4.0) as u8; p.rect(0, 0, W, H, [l, l, l]); if (t * 2.0) as u64 % 2 == 0 { p.rect(200, 200, 2, 16, [255; 3]); } p.grain((t * 10.0) as u32 + 1); });
    assert!(woke.is_empty(), "{woke:?}");
}
#[test] fn something_that_stops_moving_is_news() {
    let mut w = Watch::default();
    let spin = |t: f64, p: &mut Pic| { let k = (t * 5.0) as usize % 4; p.rect(260 + 60 * (k % 2), 130 + 60 * (k / 2), 60, 60, [240, 240, 240]); };
    play(&mut w, 0, 10.0, spin);
    let woke = play(&mut w, 10000, 4.0, |t, p| if t < 11.0 { spin(t, p) } else { p.rect(220, 100, 200, 160, [30, 160, 60]); });
    assert!(woke.iter().any(|w| (11000..12600).contains(&w.0)), "the result of the spinner was missed: {woke:?}");
}
#[test] fn a_hand_in_front_of_a_noisy_camera() {
    let mut w = Watch::default();
    let woke = play(&mut w, 0, 8.0, |t, p| { if t > 5.0 { p.rect(60, 120, 110, 150, [120, 170, 220]); } p.grain((t * 10.0) as u32 + 3); });
    assert_eq!(woke.len(), 1, "{woke:?}"); assert!((5000..5500).contains(&woke[0].0) && (woke[0].1.x - 115.0).abs() < 25.0);
}

/// Regression, December 16: hand signs shown in the same spot every few seconds were learned as ordinary movement, and one was missed.
#[test] fn repeated_gestures_in_one_place_are_each_news() {
    let mut w = Watch::default();
    let shown = |t: f64| t > 4.0 && (t - 4.0) % 6.0 < 4.0;
    let woke = play(&mut w, 0, 40.0, |t, p| {
        if shown(t) { let k = ((t - 4.0) / 6.0) as usize; let s = ((t * 4.0).sin() * 6.0) as i64; p.rect((60 + s) as usize, 100, 60 + k * 14, 170, [120, 170, 220]).rect((60 + s) as usize, 100, 30, 30 + k * 18, [30, 30, 200]); }
        p.grain((t * 10.0) as u32 + 9);
    });
    for k in 0..6 { let at = 4000 + k * 6000; assert!(woke.iter().any(|w| (at..at + 700).contains(&w.0)), "sign {k} at {at} ms was missed: {:?}", woke.iter().map(|w| w.0).collect::<Vec<_>>()); }
}

#[test] fn the_screen_is_told_once_and_small_buttons_count() {
    let mut w = Watch::screen();
    // A small button (about 40 by 16 pixels of 640) appears and stays.
    let woke = play(&mut w, 0, 8.0, |t, p| { if t > 4.0 { p.rect(300, 200, 40, 16, [240, 240, 240]); } });
    assert_eq!(woke.len(), 1, "{woke:?}"); assert!((4000..5200).contains(&woke[0].0), "{woke:?}");
    // A panel slides in over 0.8 s: told at the start, at most once more when it has arrived.
    let mut w = Watch::screen();
    let woke = play(&mut w, 0, 10.0, |t, p| { if t > 4.0 { let k = ((t - 4.0) / 0.8).min(1.0); p.rect(640 - (300.0 * k) as usize, 40, 300, 280, [230, 230, 240]); } });
    assert!((1..=2).contains(&woke.len()) && woke[0].0 < 4500, "{woke:?}");
    // A change that never stops moving is still told within three seconds.
    let mut w = Watch::screen(); play(&mut w, 0, 4.0, |_, _| ());
    let woke = play(&mut w, 4000, 8.0, |t, p| { let k = (t * 3.0) as usize % 5; p.rect(40 + k * 100, 60 + k * 30, 120, 120, [250, 250, 250]); });
    assert!(!woke.is_empty() && woke[0].0 < 7200, "{woke:?}");
}
