//! The camera, as raw 640x360 BGRA pictures from any program that can write them. Off unless asked for.

use crate::engine::Hub;
use std::{io::Read, process::{Command, Stdio}, sync::Arc};

const W: usize = 640;
const H: usize = 360;

fn default_command() -> String {
    let pre = "ffmpeg -hide_banner -loglevel error -nostdin";
    let post = "-vf scale=640:360:force_original_aspect_ratio=increase,crop=640:360,fps=12 -f rawvideo -pix_fmt bgra -";
    if cfg!(target_os = "linux") { format!("{pre} -f v4l2 -i /dev/video0 {post}") } else { format!("{pre} -i '{}' {post}", std::env::var("NOGROUND_CAMERA_FILE").unwrap_or_default()) }
}

pub fn start(hub: Arc<Hub>, what: &str) {
    if what == "default" && cfg!(target_os = "macos") && std::env::var("NOGROUND_CAMERA_FILE").is_err() { #[cfg(target_os = "macos")] crate::mac::Mac::camera(); return }
    let c = if what == "default" { default_command() } else { what.into() };
    std::thread::spawn(move || {
        let path = format!("{}:/opt/homebrew/bin:/usr/local/bin", std::env::var("PATH").unwrap_or_default());
        let mut p = match Command::new("/bin/sh").args(["-c", &format!("exec {c}")]).env("PATH", path).stdin(Stdio::null()).stdout(Stdio::piped()).spawn() { Ok(p) => p, Err(e) => return eprintln!("camera: {e}") };
        let mut o = p.stdout.take().unwrap();
        let mut b = vec![0u8; W * H * 4];
        while o.read_exact(&mut b).is_ok() { hub.on_camera(W, H, b.clone()) }
        eprintln!("the camera stopped");
    });
}
