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

/// Watches the camera for a burst of movement, such as a hand gesture, and says when it is over. Unlike `Watch`, it does not
/// learn what usually moves: a person's hand moves all the time, and what matters is when one quick movement starts and stops.
/// Tuned on IPN Hand recordings that are not used to test it; see docs/RESULTS.md.
#[derive(Clone, Debug)]
pub struct Burst {
    /// How much of the picture must change from one frame to the next for it to count as movement, and how little for stillness.
    pub high: f32, pub low: f32,
    /// Seconds of stillness that end a movement, the shortest movement worth telling, and how long steady movement may go on
    /// before it is told anyway (so that a gesture in the middle of pointing is not lost).
    pub still: f64, pub shortest: f64, pub longest: f64,
    /// The part of the picture shown is `crop` times the spread of the movement across, but at least `smallest` of it.
    pub crop: f32, pub smallest: f32,
    /// How many pictures to show, and how many seconds before the movement (or the last look) they reach back.
    pub pictures: usize, pub before: f64,
    prev: Vec<f32>, start: Option<f64>, last_moving: f64, told: f64,
    /// How much moved in recent frames, and where: time, amount, middle across and down, and the spread across and down
    /// (mean squared distance from the middle), all as shares of the picture.
    moves: std::collections::VecDeque<(f64, f32, [f32; 4])>,
    /// The share of the picture that moved in the last frame, and the middle of that movement as a share of width and height.
    pub motion: f32, pub centre: (f32, f32),
}
impl Default for Burst {
    fn default() -> Self { Burst { high: 0.03, low: 0.012, still: 0.25, shortest: 0.2, longest: 1.2, crop: 3.0, smallest: 0.25, pictures: 12, before: 0.4, prev: vec![], start: None, last_moving: 0.0, told: -1e9, moves: Default::default(), motion: 0.0, centre: (0.5, 0.5) } }
}
impl Burst {
    /// Call with every camera picture. Returns the start and end of a movement, in seconds on the same clock, once it is over.
    pub fn step(&mut self, f: &Frame, ms: u64) -> Option<(f64, f64)> {
        const NX: usize = 64;
        let now = ms as f64 / 1000.0;
        let ny = (NX * f.h / f.w.max(1)).max(1);
        let (bw, bh) = (f.w / NX, f.h / ny);
        let mut g = Vec::with_capacity(NX * ny);
        for j in 0..ny { for i in 0..NX {
            let mut s = 0u32;
            for y in (j * bh..(j + 1) * bh).step_by(3) { for x in (i * bw..(i + 1) * bw).step_by(3) { let c = f.at(x, y); s += c[0] as u32 + c[1] as u32 + 2 * c[2] as u32 } }
            g.push(s as f32 / (4 * bh.div_ceil(3) * bw.div_ceil(3)).max(1) as f32);
        } }
        let prev = std::mem::replace(&mut self.prev, g);
        if prev.len() != self.prev.len() { return None }
        // The share of the picture that changed, after taking out an overall change in brightness.
        let mut d: Vec<f32> = self.prev.iter().zip(&prev).map(|(a, b)| a - b).collect();
        let mid = { let mut s = d.clone(); let m = s.len() / 2; *s.select_nth_unstable_by(m, f32::total_cmp).1 };
        for x in d.iter_mut() { *x -= mid }
        let moved: Vec<usize> = (0..d.len()).filter(|i| d[*i].abs() > 10.0).collect();
        self.motion = moved.len() as f32 / d.len() as f32;
        let n = moved.len().max(1) as f32;
        self.centre = (moved.iter().map(|i| (i % NX) as f32 + 0.5).sum::<f32>() / n / NX as f32, moved.iter().map(|i| (i / NX) as f32 + 0.5).sum::<f32>() / n / ny as f32);
        if self.motion > self.low {
            self.last_moving = now;
            let (cx, cy) = self.centre;
            let sx = moved.iter().map(|i| ((i % NX) as f32 + 0.5) / NX as f32 - cx).map(|d| d * d).sum::<f32>() / n;
            let sy = moved.iter().map(|i| ((i / NX) as f32 + 0.5) / ny as f32 - cy).map(|d| d * d).sum::<f32>() / n;
            self.moves.push_back((now, self.motion, [cx, cy, sx, sy]));
        }
        while self.moves.front().is_some_and(|b| b.0 < now - 4.0) { self.moves.pop_front(); }
        match self.start {
            None if self.motion > self.high => { self.start = Some(now); None }
            None => None,
            Some(s) if now - self.last_moving >= self.still => {
                self.start = None;
                let (from, end) = (s.max(self.told), self.last_moving);
                (end - from >= self.shortest).then(|| { self.told = now; (from, end) })
            }
            Some(s) if now - s.max(self.told) >= self.longest => { let from = s.max(self.told); self.told = now; Some((from, now)) }
            Some(_) => None,
        }
    }
    /// The part of the picture to show for what moved since `from` (seconds): its middle across and down, and its size, as shares
    /// of the picture. Weighted by how much moved, so a hand that moves a lot counts for more than a head that moves a little.
    /// None if nothing moved.
    pub fn area(&self, from: f64) -> Option<(f32, f32, f32)> {
        let m: Vec<_> = self.moves.iter().filter(|b| b.0 >= from).collect();
        let all: f32 = m.iter().map(|b| b.1).sum();
        if all <= 0.0 { return None }
        let (cx, cy) = (m.iter().map(|b| b.1 * b.2[0]).sum::<f32>() / all, m.iter().map(|b| b.1 * b.2[1]).sum::<f32>() / all);
        let sx = m.iter().map(|b| b.1 * (b.2[2] + (b.2[0] - cx).powi(2))).sum::<f32>() / all;
        let sy = m.iter().map(|b| b.1 * (b.2[3] + (b.2[1] - cy).powi(2))).sum::<f32>() / all;
        Some((cx, cy, (self.crop * sx.sqrt().max(sy.sqrt())).clamp(self.smallest, 1.0)))
    }
    /// Eight camera pictures for the model, oldest first, from the pictures kept (oldest first) and the last movement told. They reach back to a little before the last movement started, or the
    /// last look, so that a gesture cut in two by one look is seen whole in the next. They show only the part of the room where
    /// something moved, with room around it, so that a hand stays large enough to read.
    pub fn strip(&self, c: &std::collections::VecDeque<Frame>, span: Option<(f64, f64)>, keep: u64) -> Vec<Frame> {
        let Some(end) = c.back().map(|f| f.t) else { return vec![] };
        let span = span.filter(|s| (s.1 * 1000.0) as u64 + 1500 > end);
        let from = span.map_or(end.saturating_sub(1500), |s| ((s.0 - self.before).max(0.0) * 1000.0) as u64).min(end.saturating_sub(1000));
        self.strip_from(c, from.max(end.saturating_sub(keep)))
    }
    /// Pictures from `from` (milliseconds) to the newest, evenly spread, around where things moved.
    pub fn strip_from(&self, c: &std::collections::VecDeque<Frame>, from: u64) -> Vec<Frame> {
        let Some(end) = c.back().map(|f| f.t) else { return vec![] };
        let from = from.max(c[0].t).min(end);
        let crop = self.area(from as f64 / 1000.0).map(|(cx, cy, w)| {
            let f = &c[0];
            let (x0, y0) = ((cx - w / 2.0).clamp(0.0, 1.0 - w), (cy - w / 2.0).clamp(0.0, 1.0 - w));
            crate::vision::Rect { x: (x0 * f.w as f32) as usize, y: (y0 * f.h as f32) as usize, w: (w * f.w as f32) as usize, h: (w * f.h as f32) as usize }
        });
        let n = self.pictures as u64;
        (0..n).map(|i| { let t = from + (end - from) * i / (n - 1); let f = c.iter().min_by_key(|f| f.t.abs_diff(t)).unwrap(); crop.map_or_else(|| f.clone(), |r| f.crop(r)) }).collect()
    }
}
