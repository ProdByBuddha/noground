//! Makes the pictures the model would get from a camera recording, without a model: one each time the gesture watcher would look.
//! ffmpeg ... -vf scale=640:360,fps=12 -f rawvideo -pix_fmt bgra - | camstrip OUT_DIR [FROM_S TO_S]
//! Writes OUT_DIR/SECONDS.jpg and prints the time of each picture and of its oldest camera view. CROP=3,0.25 and
//! PICS=12,0.4,1.2 override the watcher's crop, smallest crop, number of pictures, reach back and longest wait.
use noground::{vision::*, watch::Burst}; use std::{collections::VecDeque, io::Read, sync::Arc};
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let (from, to) = (a.get(1).map_or(0.0, |s| s.parse().unwrap()), a.get(2).map_or(1e9, |s| s.parse().unwrap()));
    let (w, h) = (640, 360); let mut px = vec![0u8; w * h * 4]; let mut sin = std::io::stdin().lock(); let mut i = 0u64;
    let mut eye = Burst::default();
    if let Ok(v) = std::env::var("CROP") { let v: Vec<f32> = v.split(',').map(|x| x.parse().unwrap()).collect(); (eye.crop, eye.smallest) = (v[0], v[1]) }
    if let Ok(v) = std::env::var("PICS") { let v: Vec<f64> = v.split(',').map(|x| x.parse().unwrap()).collect(); (eye.pictures, eye.before, eye.longest) = (v[0] as usize, v[1], v[2]) }
    let mut kept: VecDeque<Frame> = VecDeque::new();
    let blank = Frame { w: 1600, h: 900, t: 0, px: Arc::new([34u8, 34, 34, 255].repeat(1600 * 900)) };
    while sin.read_exact(&mut px).is_ok() {
        let ms = i * 1000 / 12; i += 1; let i = i - 1;
        let f = Frame { w, h, t: ms, px: Arc::new(px.clone()) };
        kept.push_back(f.clone()); while kept.front().is_some_and(|k| k.t + 2500 < ms) { kept.pop_front(); }
        let fired = eye.step(&f, ms);
        let t = ms as f64 / 1000.0;
        // With SPANS=a:b,c:d the pictures cover exactly those times instead, for checking what the model can see at best.
        let strip = if let Ok(s) = std::env::var("SPANS") {
            let Some(a) = s.split(',').map(|p| p.split(':').map(|x| x.parse::<f64>().unwrap()).collect::<Vec<_>>()).find(|p| (p[1] * 12.0).round() as u64 == i) else { continue };
            eye.strip_from(&kept, (a[0] * 1000.0) as u64)
        } else {
            let Some(span) = fired else { continue };
            if t < from || t > to { continue }
            eye.strip(&kept, Some(span), 2500)
        };
        let mut m = Map::compact(1600, 900, Pt { x: 800.0, y: 450.0 }, 1); let mut rgb = compose(&blank, &m, None);
        add_camera(&mut rgb, &mut m, &strip);
        std::fs::write(format!("{}/{t:.2}.jpg", a[0]), jpeg(&rgb, m.w, m.h)).unwrap();
        println!("{t:.2} {:.2}", strip[0].t as f64 / 1000.0);
    }
}
