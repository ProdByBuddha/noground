//! Feeds a camera recording through the gesture watcher and prints when it would look:
//! ffmpeg ... -vf scale=640:360,fps=12 -f rawvideo -pix_fmt bgra - | camwatch [high low still shortest longest]
//! With V set, also prints the motion value of every frame.
use noground::{vision::Frame, watch::Burst}; use std::{io::Read, sync::Arc};
fn main() {
    let a: Vec<f64> = std::env::args().skip(1).map(|s| s.parse().unwrap()).collect();
    let mut b = Burst::default();
    if a.len() == 5 { (b.high, b.low, b.still, b.shortest, b.longest) = (a[0] as f32, a[1] as f32, a[2], a[3], a[4]) }
    let (w, h) = (640, 360); let mut px = vec![0u8; w * h * 4]; let mut sin = std::io::stdin().lock(); let mut i = 0u64;
    while sin.read_exact(&mut px).is_ok() {
        let ms = i * 1000 / 12;
        if let Some((s, e)) = b.step(&Frame { w, h, t: ms, px: Arc::new(px.clone()) }, ms) { println!("fire {:.2} {s:.2} {e:.2}", ms as f64 / 1000.0) }
        if std::env::var("V").is_ok() { println!("m {:.2} {:.4} {:.3} {:.3}", ms as f64 / 1000.0, b.motion, b.centre.0, b.centre.1) }
        i += 1;
    }
}
