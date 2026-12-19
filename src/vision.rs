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
    /// A copy of part of the picture.
    pub fn crop(&self, r: Rect) -> Frame {
        let (w, h) = (r.w.min(self.w - r.x.min(self.w)), r.h.min(self.h - r.y.min(self.h)));
        let mut px = Vec::with_capacity(w * h * 4);
        for y in r.y..r.y + h { let o = (y * self.w + r.x) * 4; px.extend_from_slice(&self.px[o..o + w * 4]) }
        Frame { w, h, t: self.t, px: Arc::new(px) }
    }
    #[inline] pub fn at(&self, x: usize, y: usize) -> [u8; 3] { let i = (y * self.w + x) * 4; [self.px[i], self.px[i + 1], self.px[i + 2]] }
}

/// Where a password field is, from screen points (x, y, width, height, from the top left of the main display) to
/// pixels of a `w` by `h` frame with `scale` pixels per point. Grown by `pad` points on every side, because the field
/// may have moved a little since it was measured, and cut to the frame. None when no part of it is on the frame, or
/// when the numbers make no sense.
pub fn points_to_pixels(r: [f64; 4], scale: f64, pad: f64, w: usize, h: usize) -> Option<Rect> {
    if !r.iter().chain([&scale, &pad]).all(|v| v.is_finite()) || scale <= 0.0 || r[2] <= 0.0 || r[3] <= 0.0 { return None }
    let x0 = ((r[0] - pad) * scale).floor().max(0.0); let y0 = ((r[1] - pad) * scale).floor().max(0.0);
    let x1 = ((r[0] + r[2] + pad) * scale).ceil().min(w as f64); let y1 = ((r[1] + r[3] + pad) * scale).ceil().min(h as f64);
    (x1 > x0 && y1 > y0).then(|| Rect { x: x0 as usize, y: y0 as usize, w: (x1 - x0) as usize, h: (y1 - y0) as usize })
}

/// Fills rectangles of a frame's pixels (4 bytes each, `w` wide) with black.
pub fn black_out(px: &mut [u8], w: usize, rects: &[Rect]) {
    let h = if w == 0 { 0 } else { px.len() / 4 / w };
    for r in rects {
        let (x1, y1) = ((r.x + r.w).min(w), (r.y + r.h).min(h));
        if r.x >= x1 { continue }
        for y in r.y..y1 { for c in px[(y * w + r.x) * 4..(y * w + x1) * 4].chunks_exact_mut(4) { c.copy_from_slice(&[0, 0, 0, 255]) } }
    }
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
    /// A picture a third of the size, for when little has changed: the whole screen small on the left, the part that changed on the right.
    /// `zoom` is how many screen pixels go into one picture pixel on the right: 2 on a Retina screen, 1 otherwise.
    pub fn compact(sw: usize, sh: usize, centre: Pt, zoom: usize) -> Map {
        let (hw, h) = ((GRID_W - GUTTER) / 2, CROP_H);
        let s = (hw as f64 / sw as f64).min(h as f64 / sh as f64);
        let (ow, oh) = (((sw as f64 * s) as usize).max(1), ((sh as f64 * s) as usize).max(1));
        let (cw, ch) = ((hw * zoom).min(sw), (h * zoom).min(sh));
        let fit = |c: f64, len: usize, max: usize| ((c - len as f64 / 2.0).max(0.0) as usize).min(max - len);
        let src = Rect { x: fit(centre.x, cw, sw), y: fit(centre.y, ch, sh), w: cw, h: ch };
        Map { w: GRID_W, h, over: Rect { x: 0, y: 0, w: ow, h: oh }, crop: Rect { x: hw + GUTTER, y: 0, w: cw / zoom, h: ch / zoom }, src, screen: (sw, sh), thousandths: false }
    }
    /// Where a point in the image is on the screen. None for the gutter and beyond the edges.
    pub fn to_screen(&self, p: P) -> Option<Pt> {
        let (x, y) = if self.thousandths { ((p.x as usize * self.w + 500) / 1000, (p.y as usize * self.h + 500) / 1000) } else { (p.x as usize, p.y as usize) };
        // One past the last pixel is how the model writes "to the edge".
        let (x, y) = (if x == self.w { x - 1 } else { x }, if y == self.h { y - 1 } else { y });
        let inside = |r: &Rect| x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h;
        if inside(&self.over) {
            Some(Pt { x: (x as f64 + 0.5) * self.screen.0 as f64 / self.over.w as f64, y: (y as f64 + 0.5) * self.screen.1 as f64 / self.over.h as f64 })
        } else if inside(&self.crop) {
            Some(Pt { x: self.src.x as f64 + (x - self.crop.x) as f64 * self.src.w as f64 / self.crop.w as f64 + 0.5 * self.src.w as f64 / self.crop.w as f64,
                y: self.src.y as f64 + (y - self.crop.y) as f64 * self.src.h as f64 / self.crop.h as f64 + 0.5 * self.src.h as f64 / self.crop.h as f64 })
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
    let side = m.crop.x > 0; // compact pictures are split left and right
    for y in 0..if side { m.h } else { GUTTER } { for x in 0..if side { GUTTER } else { m.w } { let i = if side { y * m.w + m.crop.x - GUTTER + x } else { (oh + y) * m.w + x } * 3; out[i..i + 3].copy_from_slice(&[255, 0, 0]) } }
    let zoom = (m.src.w / m.crop.w.max(1)).max(1);
    for y in 0..m.crop.h { for x in 0..m.crop.w {
        let mut c = f.at(m.src.x + x * zoom, m.src.y + y * zoom);
        if zoom > 1 { let d = [f.at(m.src.x + x * zoom + 1, m.src.y + y * zoom), f.at(m.src.x + x * zoom, m.src.y + y * zoom + 1), f.at(m.src.x + x * zoom + 1, m.src.y + y * zoom + 1)]; for k in 0..3 { c[k] = ((c[k] as u32 + d.iter().map(|p| p[k] as u32).sum::<u32>()) / 4) as u8 } }
        let i = ((m.crop.y + y) * m.w + m.crop.x + x) * 3;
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

/// A small picture of the screen at one moment, for the motion strip.
#[derive(Clone)]
pub struct Thumb { pub t: u64, pub w: usize, pub h: usize, pub px: Arc<Vec<u8>> }
pub const STRIP: usize = 4;
/// How long ago each picture in the strip was taken, oldest first, in milliseconds.
pub const STRIP_AGES: [u64; STRIP] = [900, 600, 300, 100];

impl Thumb {
    pub fn of(f: &Frame) -> Thumb {
        let w = GRID_W / STRIP; let h = (w * f.h / f.w).max(1);
        let mut px = Vec::with_capacity(w * h * 3);
        for y in 0..h { for x in 0..w {
            // Four samples per pixel: enough to see things move, cheap enough to do on every frame.
            let at = |i: usize, j: usize| f.at(((x * 2 + i) * f.w / (w * 2)).min(f.w - 1), ((y * 2 + j) * f.h / (h * 2)).min(f.h - 1));
            let s = [at(0, 0), at(1, 0), at(0, 1), at(1, 1)];
            for c in [2, 1, 0] { px.push((s.iter().map(|p| p[c] as u32).sum::<u32>() / 4) as u8) }
        } }
        Thumb { t: f.t, w, h, px: Arc::new(px) }
    }
}

/// Picks what the screen showed at each of `STRIP_AGES`. Nothing is returned unless the screen was moving steadily.
pub fn strip(seen: &std::collections::VecDeque<Thumb>, now: u64) -> Option<Vec<Thumb>> {
    // Steady movement brings a new picture about every tenth of a second. A thing that jumped once or twice, such as
    // a target after a click, is clear from the newest picture alone, and the strip would only add tokens.
    if seen.iter().filter(|t| t.t + 1000 >= now).count() < 6 { return None }
    // Frames arrive only on change, so the screen at time T is the newest frame from before T.
    let v: Vec<Thumb> = STRIP_AGES.iter().filter_map(|a| seen.iter().rev().find(|t| t.t + a <= now).or(seen.front()).cloned()).collect();
    (v.len() == STRIP && v.windows(2).all(|w| !Arc::ptr_eq(&w[0].px, &w[1].px))).then_some(v)
}

/// Adds the strip under the picture. Returns false, changing nothing, if the result would be too tall for three-digit points.
pub fn add_strip(rgb: &mut Vec<u8>, m: &mut Map, s: &[Thumb]) -> bool {
    let h = s.iter().map(|t| t.h).max().unwrap_or(0);
    if h == 0 || m.h + GUTTER + h > 999 || m.w != GRID_W { return false }
    let top = m.h;
    rgb.extend([255, 0, 0].repeat(m.w * GUTTER));
    rgb.resize(rgb.len() + m.w * h * 3, 0);
    for (i, t) in s.iter().enumerate() { for y in 0..t.h {
        let o = ((top + GUTTER + y) * m.w + i * t.w) * 3;
        rgb[o..o + t.w * 3].copy_from_slice(&t.px[y * t.w * 3..(y + 1) * t.w * 3]);
        if i > 0 { rgb[o..o + 3].copy_from_slice(&[255, 0, 0]) } // a thin line between pictures
    } }
    m.h += GUTTER + h;
    true
}

/// The camera, under the picture: views in time order, four to a row, read like text, oldest top left and newest bottom right.
pub fn add_camera(rgb: &mut Vec<u8>, m: &mut Map, frames: &[Frame]) -> bool {
    let (w, h) = (GRID_W / 4, GRID_W / 4 * 9 / 16);
    let rows = frames.len().div_ceil(4);
    let all = rows * (h + 2) - 2;
    if m.w != GRID_W || m.h + GUTTER + all > 999 || frames.iter().any(|f| f.w == 0 || f.h == 0) { return false }
    let top = m.h + GUTTER;
    rgb.extend([0, 160, 255].repeat(m.w * GUTTER)); // blue line: what follows is the room, not the screen
    rgb.resize(rgb.len() + m.w * all * 3, 0);
    for (k, f) in frames.iter().enumerate() {
        let (x0, y0) = (k % 4 * w, k / 4 * (h + 2));
        for y in 0..h { for x in 0..w {
            let c = f.at(x * f.w / w, y * f.h / h); let o = ((top + y0 + y) * GRID_W + x0 + x) * 3;
            rgb[o..o + 3].copy_from_slice(&if x == 0 && x0 > 0 { [0, 160, 255] } else { [c[2], c[1], c[0]] })
        } }
    }
    m.h += GUTTER + all;
    true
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

/// The area that differs between two frames, with some room around it. None if nothing does, or if the sizes differ.
pub fn changed_area(a: &Frame, b: &Frame, room: usize) -> Option<Rect> {
    if (a.w, a.h) != (b.w, b.h) || Arc::ptr_eq(&a.px, &b.px) { return None }
    let (mut x0, mut y0, mut x1, mut y1) = (usize::MAX, usize::MAX, 0, 0);
    for y in (2..a.h).step_by(5) { for x in (2..a.w).step_by(5) { if differs(a.at(x, y), b.at(x, y), 20) { x0 = x0.min(x); x1 = x1.max(x); y0 = y0.min(y); y1 = y1.max(y) } } }
    if x0 == usize::MAX { return None }
    let (x0, y0) = (x0.saturating_sub(room), y0.saturating_sub(room));
    Some(Rect { x: x0, y: y0, w: (x1 + room).min(a.w) - x0, h: (y1 + room).min(a.h) - y0 })
}
/// The separate areas that changed, the most changed first, with the share of the screen they cover together.
pub fn changed_spots(a: &Frame, b: &Frame, cell: usize) -> (Vec<Rect>, f64) {
    if (a.w, a.h) != (b.w, b.h) || cell == 0 { return (vec![Rect { x: 0, y: 0, w: b.w, h: b.h }], 1.0) }
    if Arc::ptr_eq(&a.px, &b.px) { return (vec![], 0.0) }
    let (nx, ny) = (a.w.div_ceil(cell), a.h.div_ceil(cell));
    let mut n = vec![0u32; nx * ny];
    for y in (2..a.h).step_by(6) { for x in (2..a.w).step_by(6) { if differs(a.at(x, y), b.at(x, y), 24) { n[y / cell * nx + x / cell] += 1 } } }
    let covered = n.iter().filter(|c| **c > 1).count() as f64 / n.len() as f64;
    let mut spots = vec![];
    for i in 0..n.len() {
        if n[i] < 2 { continue }
        let (mut todo, mut sum, mut r) = (vec![i], 0, (nx, ny, 0, 0));
        sum += std::mem::take(&mut n[i]);
        while let Some(k) = todo.pop() {
            let (x, y) = (k % nx, k / nx);
            r = (r.0.min(x), r.1.min(y), r.2.max(x), r.3.max(y));
            for (dx, dy) in [(-1i32, 0i32), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)] {
                let (u, v) = (x as i32 + dx, y as i32 + dy);
                if u < 0 || v < 0 || u >= nx as i32 || v >= ny as i32 { continue }
                let j = v as usize * nx + u as usize;
                if n[j] > 0 { sum += std::mem::take(&mut n[j]); todo.push(j) }
            }
        }
        let (x, y) = (r.0 * cell, r.1 * cell);
        spots.push((sum, Rect { x, y, w: ((r.2 + 1) * cell).min(a.w) - x, h: ((r.3 + 1) * cell).min(a.h) - y }));
    }
    spots.sort_by_key(|s| std::cmp::Reverse(s.0));
    (spots.into_iter().map(|s| s.1).collect(), covered)
}
pub fn cut(f: &Frame, r: Rect) -> Frame {
    let mut px = Vec::with_capacity(r.w * r.h * 4);
    for y in r.y..r.y + r.h { px.extend_from_slice(&f.px[(y * f.w + r.x) * 4..(y * f.w + r.x + r.w) * 4]) }
    Frame { w: r.w, h: r.h, t: f.t, px: Arc::new(px) }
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
    pub fn find(&self, f: &Frame) -> Option<Pt> { self.search(f, Rect { x: 0, y: 0, w: f.w, h: f.h }).first().copied() }

    /// Centre of the only match inside `area`. None if there are two lookalikes: guessing between them is the model's job.
    pub fn find_only(&self, f: &Frame, area: Rect) -> Option<Pt> { match self.search(f, area)[..] { [p] => Some(p), _ => None } }

    /// The best match, then the best one that does not overlap it.
    fn search(&self, f: &Frame, area: Rect) -> Vec<Pt> {
        let (sw, sh, s) = shrink(f, area, self.k);
        if sw < self.w || sh < self.h { return vec![] }
        // Misalignment of up to half a cell blurs edges, so the limit is loose per cell but tight for a different colour.
        let limit = (self.w * self.h * 3) as i32 * 26;
        let (cx, cy) = (self.w / 2, self.h / 2);
        let mut hits: Vec<(i32, Pt)> = vec![];
        let (ox, oy) = (self.full.0 as f64 / 2.0 + area.x as f64, self.full.1 as f64 / 2.0 + area.y as f64);
        let apart = (self.full.0.min(self.full.1) as f64 / 2.0).max(self.k as f64 * 2.0);
        for (dx, dy, px) in &self.cuts {
            let mid = px[cy * self.w + cx];
            for y in 0..=sh - self.h { for x in 0..=sw - self.w {
                let c = s[(y + cy) * sw + x + cx];
                if (0..3).any(|i| (c[i] - mid[i]).abs() > 60) { continue } // cheap reject on the middle cell
                let mut sum = 0i32;
                for ty in 0..self.h {
                    let (a, b) = (&s[(y + ty) * sw + x..][..self.w], &px[ty * self.w..][..self.w]);
                    for (p, q) in a.iter().zip(b) { sum += ((p[0] - q[0]).abs() + (p[1] - q[1]).abs() + (p[2] - q[2]).abs()) as i32 }
                    if sum >= limit { break }
                }
                if sum >= limit { continue }
                let at = Pt { x: (x * self.k) as f64 - *dx as f64 + ox, y: (y * self.k) as f64 - *dy as f64 + oy };
                // Keep the best hit of each spot, and at most two spots.
                if let Some(h) = hits.iter_mut().find(|h| (h.1.x - at.x).hypot(h.1.y - at.y) < apart) { if sum < h.0 { *h = (sum, at) } }
                else { hits.push((sum, at)); hits.sort_by_key(|h| h.0); hits.truncate(2) }
            } }
        }
        hits.sort_by_key(|h| h.0);
        hits.into_iter().map(|h| h.1).collect()
    }
}

/// The thing the model pointed at has moved. Finds where it went, if it still looks the same and nothing nearby looks like it.
pub fn follow(basis: &Frame, now: &Frame, p: Pt, scale: f64) -> Option<Pt> {
    if (basis.w, basis.h) != (now.w, now.h) { return None }
    let reach = (400.0 * scale) as usize;
    let cut = |c: f64, half: usize, max: usize| { let a = (c as usize).saturating_sub(half); (a, (c as usize + half).min(max)) };
    // Start small. Grow until the patch holds something recognisable instead of plain colour.
    for half in [24.0, 40.0, 64.0].map(|h: f64| (h * scale) as usize) {
        let ((x0, x1), (y0, y1)) = (cut(p.x, half, basis.w), cut(p.y, half, basis.h));
        let Some(pat) = Pattern::new(basis, Rect { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }) else { continue };
        let ((ax, bx), (ay, by)) = (cut(p.x, reach, now.w), cut(p.y, reach, now.h));
        let Some(q) = pat.find_only(now, Rect { x: ax, y: ay, w: bx - ax, h: by - ay }) else { continue };
        // The point need not be the middle of the patch, when the patch was cut off by a screen edge.
        let q = Pt { x: q.x + p.x - (x0 + x1) as f64 / 2.0, y: q.y + p.y - (y0 + y1) as f64 / 2.0 };
        // A large patch can match on its surroundings alone, so the spot itself must match too.
        return settle(basis, p, now, q, (16.0 * scale) as isize, pat.k as isize + 2);
    }
    None
}

/// Lines up the small square around `p` in the old frame with the new one near `q`, pixel by pixel. None if it looks different.
fn settle(a: &Frame, p: Pt, b: &Frame, q: Pt, half: isize, slack: isize) -> Option<Pt> {
    let (px, py, qx, qy) = (p.x as isize, p.y as isize, q.x as isize, q.y as isize);
    let mut best = (u32::MAX, 0, 0);
    for oy in -slack..=slack { for ox in -slack..=slack {
        let (mut n, mut d) = (0u32, 0u32);
        for y in (-half..half).step_by(2) { for x in (-half..half).step_by(2) {
            let (ax, ay, bx, by) = (px + x, py + y, qx + ox + x, qy + oy + y);
            if ax < 0 || ay < 0 || bx < 0 || by < 0 || ax >= a.w as isize || bx >= b.w as isize || ay >= a.h as isize || by >= b.h as isize { continue }
            n += 1; d += differs(a.at(ax as usize, ay as usize), b.at(bx as usize, by as usize), 20) as u32;
        } }
        if n == 0 { continue }
        // Among equally good fits, the nearest one wins.
        let score = d * 10000 / n + (ox.abs() + oy.abs()) as u32;
        if score < best.0 { best = (score, ox, oy) }
    } }
    (best.0 <= 1500).then(|| Pt { x: q.x + best.1 as f64, y: q.y + best.2 as f64 })
}

/// Watches one box of the screen for a rule. Two ways:
/// - repeated: fires each time something enters the box, and again only after it has left;
/// - once: fires when the box looks different from how it did in the picture.
pub struct Trigger { r: Rect, once: bool, basis: Vec<[u8; 3]>, size: (usize, usize), dom: [u8; 3], ring: [u8; 3], still: Vec<bool>, on: bool, empty: u8 }
const INK: i32 = 60;      // how different a pixel must be from the background to count as something
const ENTER: f64 = 0.02;  // share of the box that must be filled to fire
const LEFT_: f64 = 0.01;  // ...and below which it counts as empty again

fn differ(a: [u8; 3], b: [u8; 3]) -> bool { (0..3).any(|i| (a[i] as i32 - b[i] as i32).abs() > INK) }
fn samples(f: &Frame, r: Rect) -> Vec<[u8; 3]> {
    let (sx, sy) = ((r.w / 96).max(1), (r.h / 96).max(1));
    (r.y..r.y + r.h).step_by(sy).flat_map(|y| (r.x..r.x + r.w).step_by(sx).map(move |x| (x, y))).map(|(x, y)| f.at(x, y)).collect()
}
/// The most common colour.
fn main_colour(v: impl Iterator<Item = [u8; 3]>) -> [u8; 3] {
    let mut n = vec![(0u32, [0u32; 3]); 4096];
    for p in v { let b = &mut n[(p[0] as usize >> 4) << 8 | (p[1] as usize >> 4) << 4 | p[2] as usize >> 4]; b.0 += 1; for i in 0..3 { b.1[i] += p[i] as u32 } }
    let b = n.iter().max_by_key(|b| b.0).unwrap(); if b.0 == 0 { [0; 3] } else { b.1.map(|c| (c / b.0) as u8) }
}

impl Trigger {
    pub fn new(f: &Frame, r: Rect, once: bool) -> Option<Trigger> {
        if r.w < 3 || r.h < 3 || r.x + r.w > f.w || r.y + r.h > f.h { return None }
        let basis = samples(f, r); let dom = main_colour(basis.iter().copied());
        let still = basis.iter().map(|p| differ(*p, dom)).collect();
        Some(Trigger { r, once, size: (f.w, f.h), dom, ring: Self::around(f, r), still, basis, on: false, empty: 0 })
    }
    /// The main colour of a wide area around the box, so that one large thing passing through is never taken for the background.
    fn around(f: &Frame, r: Rect) -> [u8; 3] {
        let m = (r.w.max(r.h) * 3).max(f.h / 4);
        let (x, y, x2, y2) = (r.x.saturating_sub(m), r.y.saturating_sub(m), (r.x + r.w + m).min(f.w), (r.y + r.h + m).min(f.h));
        let (sx, sy) = (((x2 - x) / 60).max(1), ((y2 - y) / 60).max(1));
        main_colour((y..y2).step_by(sy).flat_map(|j| (x..x2).step_by(sx).map(move |i| f.at(i, j))))
    }
    pub fn state(&self) -> String { format!("on {} background {:?} around {:?} scenery {}", self.on, self.dom, self.ring, self.still.iter().filter(|s| **s).count()) }
    pub fn step(&mut self, f: &Frame) -> bool {
        if (f.w, f.h) != self.size { return false }
        let v = samples(f, self.r); let n = v.len() as f64;
        if self.once {
            let share = v.iter().zip(&self.basis).filter(|(a, b)| differ(**a, **b)).count() as f64 / n;
            return share >= ENTER && !std::mem::replace(&mut self.on, true);
        }
        // The whole area changed colour (day to night, a theme switch): that is a new background, not a visitor.
        let ring = Self::around(f, self.r);
        if ring != self.ring { if !differ(self.dom, self.ring) { self.dom = ring } self.ring = ring }
        let mut new = 0;
        for (p, s) in v.iter().zip(&mut self.still) { let ink = differ(*p, self.dom); if ink && !*s { new += 1 } *s &= ink } // what was always there is scenery
        let share = new as f64 / n;
        // Two empty pictures in a row: a half-drawn one must not make the same thing count twice.
        self.empty = if share < LEFT_ { (self.empty + 1).min(2) } else { 0 };
        if self.empty == 2 { self.on = false }
        share >= ENTER && !std::mem::replace(&mut self.on, true)
    }
}
