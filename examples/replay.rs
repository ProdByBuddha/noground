//! Feeds a recorded video through a rule's watcher: ffmpeg ... -f rawvideo -pix_fmt bgra - | replay W H x y w h FPS
use noground::vision::{Frame, Rect, Trigger}; use std::{io::Read, sync::Arc};
fn main() {
    let a: Vec<usize> = std::env::args().skip(1).map(|s| s.parse().unwrap()).collect();
    let (w, h, r) = (a[0], a[1], Rect { x: a[2], y: a[3], w: a[4], h: a[5] });
    let mut t = None; let mut i = 0; let mut b = vec![0u8; w * h * 4]; let mut sin = std::io::stdin().lock();
    while sin.read_exact(&mut b).is_ok() {
        let f = Frame { w, h, t: 0, px: Arc::new(b.clone()) };
        let t = t.get_or_insert_with(|| Trigger::new(&f, r, false).unwrap());
        if t.step(&f) { println!("{:.2} fired", i as f64 / a[6] as f64) }
        if std::env::var("V").is_ok() { println!("{:.2} {}", i as f64 / a[6] as f64, t.state()) }
        i += 1;
    }
}
