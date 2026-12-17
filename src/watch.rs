//! Decides when something worth a look has happened, and where. It learns what normally moves in each part of the picture (a spinner,
//! a clock, an ad, a fan) and ignores that. It never decides what to do about it: that is the model's job.
//! The constants were tuned on 28 made-up clips and tested on 42 others; see docs/RESULTS.md.

use crate::vision::{Frame, Pt};

const ACROSS: usize = 128;        // blocks across the picture; an area is 4 by 4 blocks
const T: f32 = 14.0;              // smallest difference that counts, out of 255
const K: f32 = 4.0;               // ...or this many times the block's usual flicker
const BUSY: f32 = 1.7;            // an area with more recent changes than this is "always moving"
const TAU: f32 = 10.0;            // seconds over which changes are forgotten
const CAP: f32 = 4.0;
const QUIET: f32 = 3.0;           // an area that stops for this many times its usual beat is news again
const HOLD: u32 = 2;              // looks at a difference twice before believing it
const SLOW: f64 = 1.5;            // seconds: something that changes less often than this is never "always moving"
const PLAIN: f32 = 60.0;          // a difference this large is believed at once
const AREAS: usize = 2;
// On a screen, unlike in a room, most news is large or stays put. Tuned on recordings of real apps; see docs/RESULTS.md.
const WIDE: usize = 4;            // this many areas at once are news...
const STAYS: u32 = 8;             // ...or AREAS of them that stay different for this many looks, such as a small button
const SETTLE: f64 = 0.35;         // seconds without movement before telling again, so that one change is told once,
const ENOUGH: f64 = 3.0;          // ...but never hold back for longer than this
const DRIFT: f32 = 4.0;           // seconds in which slow change is absorbed

type C = [f32; 3];

#[derive(Default)]
pub struct Watch {
    nx: usize, ny: usize, seen: Vec<C>, prev: Vec<C>, own: Vec<C>, noise: Vec<f32>,
    /// Width and height of the last thing reported, in the picture's pixels.
    pub size: (f64, f64),
    score: Vec<f32>, counted: Vec<bool>, last: Vec<f64>, beat: Vec<f64>, run: Vec<u32>, at: f64, quarter: i64,
    screen: bool, fired: f64,
}

fn blocks(f: &Frame, nx: usize, ny: usize) -> Vec<C> {
    let (bw, bh) = (f.w as f64 / nx as f64, f.h as f64 / ny as f64);
    let step = ((bw / 5.0) as usize).max(1);
    let mut v = Vec::with_capacity(nx * ny);
    for j in 0..ny { for i in 0..nx {
        let (x0, x1, y0, y1) = ((i as f64 * bw) as usize, (((i + 1) as f64 * bw) as usize).min(f.w), (j as f64 * bh) as usize, (((j + 1) as f64 * bh) as usize).min(f.h));
        let (mut s, mut n) = ([0u32; 3], 0u32);
        for y in (y0..y1.max(y0 + 1)).step_by(step) { for x in (x0..x1.max(x0 + 1)).step_by(step) { let c = f.at(x.min(f.w - 1), y.min(f.h - 1)); for k in 0..3 { s[k] += c[k] as u32 } n += 1 } }
        v.push(s.map(|s| s as f32 / n.max(1) as f32));
    } }
    v
}
fn light(c: &C) -> f32 { (c[0] + c[1] + c[2]) / 3.0 }
/// How much brighter the whole picture got. A light coming on is not news.
fn gain(a: &[C], r: &[C]) -> f32 {
    let mut g: Vec<f32> = a.iter().zip(r).map(|(a, r)| light(a) / light(r).max(8.0)).collect();
    let m = g.len() / 2; *g.select_nth_unstable_by(m, f32::total_cmp).1
}
fn far(a: &C, r: &C, g: f32) -> f32 { (0..3).map(|k| (a[k] - r[k] * g).abs()).fold(0.0, f32::max) }

impl Watch {
    /// For the computer's screen. `Watch::default()` is for the camera, where people move a lot and small movements matter.
    pub fn screen() -> Self { Watch { screen: true, ..Default::default() } }

    /// The model has just been shown this picture: from now on, only differences from it matter.
    pub fn looked(&mut self, f: &Frame) { if self.nx > 0 { self.seen = blocks(f, self.nx, self.ny); self.run.fill(0) } }

    /// Call about ten times a second with the newest picture. Returns the middle of what is new, in the picture's pixels.
    pub fn step(&mut self, f: &Frame, ms: u64) -> Option<Pt> {
        let now = ms as f64 / 1000.0;
        let (nx, ny) = (ACROSS, (ACROSS * f.h / f.w.max(1) / 4).max(1) * 4);
        let x = blocks(f, nx, ny);
        let (n, an) = (nx * ny, nx * ny / 16);
        if (self.nx, self.ny) != (nx, ny) {
            *self = Watch { nx, ny, seen: x.clone(), prev: x.clone(), own: x, noise: vec![1.0; n], size: (0.0, 0.0), score: vec![0.0; an], counted: vec![false; an], last: vec![-1e9; an], beat: vec![0.0; an], run: vec![0; an], at: now, quarter: -1, screen: self.screen, fired: -1e9 };
            return None;
        }
        let dt = (now - self.at).clamp(0.02, 1.0) as f32; self.at = now;
        // Bring the brightness of the whole picture back to what it was, within limits, before comparing.
        let g = |a: &[C], r: &[C]| gain(a, r).clamp(0.8, 1.25);
        let (gp, go, gs) = (g(&x, &self.prev), g(&x, &self.own), g(&x, &self.seen));
        let area = |i: usize| (i / nx / 4) * (nx / 4) + i % nx / 4;
        let (mut moved, mut differs, mut plain) = (vec![false; an], vec![false; an], vec![0u8; an]);
        let mut diff = vec![false; n];
        for i in 0..n {
            let limit = T.max(K * self.noise[i]);
            let s = far(&x[i], &self.prev[i], gp);
            if s < limit { self.noise[i] += (s - self.noise[i]) * dt }
            if far(&x[i], &self.own[i], go) > limit { self.own[i] = x[i]; moved[area(i)] = true }
            else { for k in 0..3 { self.own[i][k] += (x[i][k] - self.own[i][k]) * dt / DRIFT } }
            let d = far(&x[i], &self.seen[i], gs);
            if d > limit { diff[i] = true; differs[area(i)] = true; if d > PLAIN.max(limit) { plain[area(i)] += 1 } }
            else { for k in 0..3 { self.seen[i][k] += (x[i][k] - self.seen[i][k]) * dt / DRIFT } }
        }
        self.prev = x;
        let q = (now * 4.0) as i64;
        if q != self.quarter { self.quarter = q; self.counted.fill(false) } // at most four changes a second count
        let mut hits = vec![false; an];
        for a in 0..an {
            self.score[a] *= (-dt / TAU).exp();
            if moved[a] {
                let gap = now - self.last[a];
                if !self.counted[a] { self.score[a] = (self.score[a] + 1.0).min(CAP); if gap < 5.0 { self.beat[a] = (self.beat[a] * 0.7).max(gap) } }
                self.counted[a] = true; self.last[a] = now;
            }
            let busy = self.score[a] > BUSY && self.beat[a] < SLOW && now - self.last[a] < (QUIET as f64 * self.beat[a]).max(0.4);
            self.run[a] = if differs[a] && !busy { self.run[a] + if plain[a] >= 3 { HOLD } else { 1 } } else { 0 };
            hits[a] = self.run[a] >= HOLD;
        }
        if self.screen {
            if hits.iter().filter(|h| **h).count() < WIDE {
                let stays: Vec<bool> = self.run.iter().map(|r| *r >= STAYS).collect();
                if stays.iter().filter(|s| **s).count() < AREAS { return None }
                for a in 0..an { hits[a] |= stays[a] }
            }
            let moving = (0..an).filter(|&a| hits[a] && now - self.last[a] < SETTLE).count();
            if now - self.fired < ENOUGH && moving >= WIDE { return None }
            self.fired = now;
        } else if hits.iter().filter(|h| **h).count() < AREAS { return None }
        let (mut x0, mut y0, mut x1, mut y1) = (usize::MAX, usize::MAX, 0, 0);
        for i in (0..n).filter(|i| diff[*i] && hits[area(*i)]) { let (u, v) = (i % nx, i / nx); x0 = x0.min(u); x1 = x1.max(u + 1); y0 = y0.min(v); y1 = y1.max(v + 1) }
        self.run.fill(0); self.seen = self.prev.clone();
        self.size = ((x1 - x0) as f64 * f.w as f64 / nx as f64, (y1 - y0) as f64 * f.h as f64 / ny as f64);
        Some(Pt { x: (x0 + x1) as f64 / 2.0 * f.w as f64 / nx as f64, y: (y0 + y1) as f64 / 2.0 * f.h as f64 / ny as f64 })
    }
}
