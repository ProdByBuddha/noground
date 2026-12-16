//! Everything that touches pixels: what the model is shown, where its points land, whether the
//! screen changed under a target, and finding a pattern again. Pure functions over frames.

use crate::grammar::P;
use std::sync::Arc;

/// One captured screen in native pixels, 4 bytes each (blue, green, red, unused).
#[derive(Clone)]
pub struct Frame { pub w: usize, pub h: usize, pub t: u64, pub px: Arc<Vec<u8>> }

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Pt { pub x: f64, pub y: f64 } // native pixels

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rect { pub x: usize, pub y: usize, pub w: usize, pub h: usize }

impl Frame {
    #[inline] pub fn at(&self, x: usize, y: usize) -> [u8; 3] { let i = (y * self.w + x) * 4; [self.px[i], self.px[i + 1], self.px[i + 2]] }
}

pub const GRID_W: usize = 768;
const OVER_H: usize = 560;
const CROP_H: usize = 288;
const GUTTER: usize = 4;

/// Says which part of the screen each part of the model's image shows.
#[derive(Clone, Debug, PartialEq)]
pub struct Map { pub w: usize, pub h: usize, pub over: Rect, pub crop: Rect, pub src: Rect, pub screen: (usize, usize),
    /// The model answers in thousandths of the image instead of its pixels (Qwen aims far better that way).
    pub thousandths: bool }

impl Map {
    pub fn layout(sw: usize, sh: usize, centre: Pt) -> Map {
        let s = (GRID_W as f64 / sw as f64).min(OVER_H as f64 / sh as f64).min(1.0);
        let (ow, oh) = (((sw as f64 * s).round() as usize).max(1), ((sh as f64 * s).round() as usize).max(1));
        let (cw, ch) = (GRID_W.min(sw), CROP_H.min(sh));
        let fit = |c: f64, len: usize, max: usize| ((c - len as f64 / 2.0).max(0.0) as usize).min(max - len);
        let src = Rect { x: fit(centre.x, cw, sw), y: fit(centre.y, ch, sh), w: cw, h: ch };
        Map { w: ow.max(cw), h: oh + GUTTER + ch, over: Rect { x: 0, y: 0, w: ow, h: oh }, crop: Rect { x: 0, y: oh + GUTTER, w: cw, h: ch }, src, screen: (sw, sh), thousandths: false }
    }
    /// Where a point in the image is on the screen. None for the gutter and beyond the edges.
    pub fn to_screen(&self, p: P) -> Option<Pt> {
        let (x, y) = if self.thousandths { ((p.x as usize * self.w + 500) / 1000, (p.y as usize * self.h + 500) / 1000) } else { (p.x as usize, p.y as usize) };
        let inside = |r: &Rect| x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h;
        if inside(&self.over) {
            Some(Pt { x: (x as f64 + 0.5) * self.screen.0 as f64 / self.over.w as f64, y: (y as f64 + 0.5) * self.screen.1 as f64 / self.over.h as f64 })
        } else if inside(&self.crop) {
            Some(Pt { x: (x - self.crop.x + self.src.x) as f64 + 0.5, y: (y - self.crop.y + self.src.y) as f64 + 0.5 })
        } else { None }
    }
    /// The overview position of a screen point, for drawing and for tests.
    pub fn to_overview(&self, p: Pt) -> P {
        let f = |v: f64, s: usize, o: usize| ((v * o as f64 / s as f64) as usize).min(o - 1) as u16;
        P { x: f(p.x, self.screen.0, self.over.w), y: f(p.y, self.screen.1, self.over.h) }
    }
}

/// Draws the model's image: the whole screen shrunk, then a full-size crop. RGB, 3 bytes per pixel.
pub fn compose(f: &Frame, m: &Map, pointer: Option<Pt>) -> Vec<u8> {
    let mut out = vec![0u8; m.w * m.h * 3];
    let (ow, oh) = (m.over.w, m.over.h);
    for oy in 0..oh {
        let (y0, y1) = (oy * f.h / oh, ((oy + 1) * f.h / oh).max(oy * f.h / oh + 1));
        for ox in 0..ow {
            let (x0, x1) = (ox * f.w / ow, ((ox + 1) * f.w / ow).max(ox * f.w / ow + 1));
            let (mut s, mut n) = ([0u32; 3], 0);
            for y in y0..y1 {
                let row = &f.px[(y * f.w + x0) * 4..(y * f.w + x1) * 4];
                for c in row.chunks_exact(4) { s[0] += c[0] as u32; s[1] += c[1] as u32; s[2] += c[2] as u32; n += 1 }
            }
            let i = (oy * m.w + ox) * 3;
            out[i] = (s[2] / n) as u8; out[i + 1] = (s[1] / n) as u8; out[i + 2] = (s[0] / n) as u8;
        }
    }
    for y in 0..GUTTER { for x in 0..m.w { let i = ((oh + y) * m.w + x) * 3; out[i..i + 3].copy_from_slice(&[255, 0, 0]) } }
    for y in 0..m.crop.h { for x in 0..m.crop.w {
        let c = f.at(m.src.x + x, m.src.y + y);
        let i = ((m.crop.y + y) * m.w + x) * 3;
        out[i..i + 3].copy_from_slice(&[c[2], c[1], c[0]]);
    } }
    let mut dot = |x: isize, y: isize, c: [u8; 3], r: &Rect| if x >= 0 && y >= 0 && (x as usize) < r.w && (y as usize) < r.h {
        let i = ((r.y + y as usize) * m.w + r.x + x as usize) * 3; out[i..i + 3].copy_from_slice(&c)
    };
    // Red box: which part of the overview the crop shows.
    let a = m.to_overview(Pt { x: m.src.x as f64, y: m.src.y as f64 });
    let b = m.to_overview(Pt { x: (m.src.x + m.src.w - 1) as f64, y: (m.src.y + m.src.h - 1) as f64 });
    for x in a.x..=b.x { dot(x as isize, a.y as isize, [255, 0, 0], &m.over); dot(x as isize, b.y as isize, [255, 0, 0], &m.over) }
    for y in a.y..=b.y { dot(a.x as isize, y as isize, [255, 0, 0], &m.over); dot(b.x as isize, y as isize, [255, 0, 0], &m.over) }
    if let Some(p) = pointer {
        let c = m.to_overview(p);
        for (r, col) in [(5.0f64, [255, 0, 255]), (6.0, [255, 255, 255])] { for k in 0..40 { let t = k as f64 * 0.157; dot(c.x as isize + (r * t.cos()).round() as isize, c.y as isize + (r * t.sin()).round() as isize, col, &m.over) } }
    }
    out
}

pub fn jpeg(rgb: &[u8], w: usize, h: usize) -> Vec<u8> {
    let mut v = vec![];
    jpeg_encoder::Encoder::new(&mut v, 80).encode(rgb, w as u16, h as u16, jpeg_encoder::ColorType::Rgb).expect("encoding to memory");
    v
}

#[inline] fn differs(a: [u8; 3], b: [u8; 3], by: u8) -> bool { (0..3).any(|i| a[i].abs_diff(b[i]) > by) }

/// Did enough of the screen change to be worth a look? Ignores a blinking caret or a ticking clock digit.
pub fn material_change(a: &Frame, b: &Frame) -> bool {
    if (a.w, a.h) != (b.w, b.h) { return true }
    if Arc::ptr_eq(&a.px, &b.px) { return false }
    let (mut n, mut diff) = (0u32, 0u32);
    for y in (3..a.h).step_by(6) { for x in (3..a.w).step_by(6) { n += 1; diff += differs(a.at(x, y), b.at(x, y), 24) as u32 } }
    diff * 3000 > n
}

/// Is the square around `p` the same in both frames? `half` is half its side, in native pixels.
pub fn patch_same(a: &Frame, b: &Frame, p: Pt, half: usize) -> bool {
    if (a.w, a.h) != (b.w, b.h) { return false }
    if Arc::ptr_eq(&a.px, &b.px) { return true }
    let (cx, cy) = (p.x as usize, p.y as usize);
    let (x0, x1, y0, y1) = (cx.saturating_sub(half), (cx + half).min(a.w), cy.saturating_sub(half), (cy + half).min(a.h));
    let (mut n, mut diff) = (0u32, 0u32);
    for y in y0..y1 { for x in x0..x1 { n += 1; diff += differs(a.at(x, y), b.at(x, y), 20) as u32 } }
    diff * 100 <= n * 15
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fresh { Yes, Stale, Wait }

/// Decides whether a target still looks the way the model saw it, allowing for changes our own clicks made.
pub struct Guard { basis: Frame, scale: f64, touched: Vec<(Pt, u64, Option<Frame>)> }
const REACH: f64 = 48.0; // points around our own click that we expect to change
const SETTLE: u64 = 50;

impl Guard {
    pub fn new(basis: Frame, scale: f64) -> Self { Guard { basis, scale, touched: vec![] } }
    /// The frame the model was shown.
    pub fn basis(&self) -> &Frame { &self.basis }
    pub fn acted(&mut self, p: Pt, t: u64) { self.touched.push((p, t, None)) }
    pub fn seen(&mut self, f: &Frame) { for (_, t, b) in &mut self.touched { if b.is_none() && f.t >= *t + SETTLE { *b = Some(f.clone()) } } }
    pub fn check(&mut self, now: &Frame, p: Pt) -> Fresh {
        self.seen(now);
        let r = REACH * self.scale;
        let near = self.touched.iter().rev().find(|(q, ..)| (q.x - p.x).hypot(q.y - p.y) <= r);
        let base = match near { Some((_, _, None)) => return Fresh::Wait, Some((_, _, Some(b))) => b, None => &self.basis };
        if patch_same(base, now, p, (16.0 * self.scale) as usize) { Fresh::Yes } else { Fresh::Stale }
    }
}

/// A picture to look for, and the local code that finds it. The model picks the picture; nothing here decides what to click.
///
/// The search runs on a shrunk screen, so a target can fall between grid steps. Four copies of the pattern, each cut at a
/// different offset within one step, cover that: one of them is always within a quarter step of the truth.
pub struct Pattern { k: usize, w: usize, h: usize, cuts: Vec<(usize, usize, Vec<[i16; 3]>)>, full: (usize, usize) }

fn shrink(f: &Frame, r: Rect, k: usize) -> (usize, usize, Vec<[i16; 3]>) {
    let (w, h) = (r.w / k, r.h / k);
    let mut v = Vec::with_capacity(w * h);
    // Four samples per cell are enough for flat interface graphics and keep this fast.
    let (a, b) = (k / 4, (k * 3 / 4).min(k - 1));
    for y in 0..h { for x in 0..w {
        let (x0, y0) = (r.x + x * k, r.y + y * k);
        let s = [f.at(x0 + a, y0 + a), f.at(x0 + b, y0 + a), f.at(x0 + a, y0 + b), f.at(x0 + b, y0 + b)];
        v.push([0, 1, 2].map(|c| (s.iter().map(|p| p[c] as i16).sum::<i16>()) / 4));
    } }
    (w, h, v)
}

impl Pattern {
    pub fn new(f: &Frame, r: Rect) -> Option<Pattern> {
        if r.w < 6 || r.h < 6 || r.x + r.w > f.w || r.y + r.h > f.h { return None }
        let k = (r.w.min(r.h) / 8).max(1);
        let (w, h) = (r.w / k - 1, r.h / k - 1); // one cell smaller, so shifted cuts stay inside the box
        let half = k / 2;
        let cuts: Vec<_> = if half == 0 { vec![(0, 0)] } else { vec![(0, 0), (half, 0), (0, half), (half, half)] }.into_iter()
            .map(|(dx, dy)| (dx, dy, shrink(f, Rect { x: r.x + dx, y: r.y + dy, w: w * k, h: h * k }, k).2)).collect();
        // A flat patch would match every empty area on the screen.
        let (lo, hi) = cuts[0].2.iter().fold(([255i16; 3], [0i16; 3]), |(l, h), p| ([0, 1, 2].map(|i| l[i].min(p[i])), [0, 1, 2].map(|i| h[i].max(p[i]))));
        if (0..3).all(|i| hi[i] - lo[i] < 24) { return None }
        Some(Pattern { k, w, h, cuts, full: (r.w, r.h) })
    }
    /// Centre of the best match, if it is close enough to the pattern.
    pub fn find(&self, f: &Frame) -> Option<Pt> {
        let (sw, sh, s) = shrink(f, Rect { x: 0, y: 0, w: f.w, h: f.h }, self.k);
        if sw < self.w || sh < self.h { return None }
        // Misalignment of up to half a cell blurs edges, so the limit is loose per cell but tight for a different colour.
        let limit = (self.w * self.h * 3) as i32 * 26;
        let (cx, cy) = (self.w / 2, self.h / 2);
        let mut best = (limit, None);
        for (dx, dy, px) in &self.cuts {
            let mid = px[cy * self.w + cx];
            for y in 0..=sh - self.h { for x in 0..=sw - self.w {
                let c = s[(y + cy) * sw + x + cx];
                if (0..3).any(|i| (c[i] - mid[i]).abs() > 60) { continue } // cheap reject on the middle cell
                let mut sum = 0i32;
                for ty in 0..self.h {
                    let (a, b) = (&s[(y + ty) * sw + x..][..self.w], &px[ty * self.w..][..self.w]);
                    for (p, q) in a.iter().zip(b) { sum += ((p[0] - q[0]).abs() + (p[1] - q[1]).abs() + (p[2] - q[2]).abs()) as i32 }
                    if sum >= best.0 { break }
                }
                if sum < best.0 { best = (sum, Some(Pt { x: (x * self.k) as f64 - *dx as f64 + self.full.0 as f64 / 2.0, y: (y * self.k) as f64 - *dy as f64 + self.full.1 as f64 / 2.0 })) }
            } }
        }
        best.1
    }
}
