//! Password fields are blacked out where a frame comes in, so nothing made from the frame can show them.
use noground::{engine::Hub, vision::*};
use proptest::prelude::*;

const WHITE: [u8; 4] = [255, 255, 255, 255];
const SECRET: [u8; 4] = [0, 255, 0, 255]; // bright green, a colour the pictures never add themselves

fn screen(w: usize, h: usize, field: Rect) -> Vec<u8> {
    let mut px = WHITE.repeat(w * h);
    for y in field.y..field.y + field.h { for x in field.x..field.x + field.w { px[(y * w + x) * 4..][..4].copy_from_slice(&SECRET) } }
    px
}
/// Any trace of the secret colour, even blended into its neighbours by shrinking (RGB, 3 bytes each).
fn shows_secret(rgb: &[u8]) -> bool { rgb.chunks_exact(3).any(|c| c[1] as i32 > c[0] as i32 + 40 && c[1] as i32 > c[2] as i32 + 40) }

#[test] fn points_become_pixels_at_the_screen_scale() {
    // A 200 by 30 point field at (100, 50): twice as many pixels on a Retina screen, the same number on a plain one.
    assert_eq!(points_to_pixels([100.0, 50.0, 200.0, 30.0], 2.0, 0.0, 3024, 1964), Some(Rect { x: 200, y: 100, w: 400, h: 60 }));
    assert_eq!(points_to_pixels([100.0, 50.0, 200.0, 30.0], 1.0, 0.0, 1920, 1080), Some(Rect { x: 100, y: 50, w: 200, h: 30 }));
    // Padding is in points too, and half points round outwards.
    assert_eq!(points_to_pixels([100.5, 50.0, 200.0, 30.0], 2.0, 4.0, 3024, 1964), Some(Rect { x: 193, y: 92, w: 416, h: 76 }));
    // Cut to the frame; nothing left when it is off the frame or makes no sense.
    assert_eq!(points_to_pixels([-10.0, 1960.0 / 2.0, 30.0, 20.0], 2.0, 0.0, 3024, 1964), Some(Rect { x: 0, y: 1960, w: 40, h: 4 }));
    assert_eq!(points_to_pixels([2000.0, 10.0, 30.0, 20.0], 2.0, 0.0, 3024, 1964), None);
    assert_eq!(points_to_pixels([f64::NAN, 10.0, 30.0, 20.0], 2.0, 0.0, 3024, 1964), None);
    assert_eq!(points_to_pixels([10.0, 10.0, 0.0, 20.0], 2.0, 0.0, 3024, 1964), None);
}

proptest! {
    /// Every pixel of the field in points is inside the blacked-out rectangle, at any scale.
    #[test] fn the_pixel_rectangle_covers_the_whole_field(x in 0.0f64..1500.0, y in 0.0f64..980.0, w in 0.5f64..400.0, h in 0.5f64..200.0, s in prop::sample::select(vec![1.0, 1.5, 2.0, 3.0])) {
        let (fw, fh) = ((1512.0 * s) as usize, (982.0 * s) as usize);
        let r = points_to_pixels([x, y, w, h], s, 0.0, fw, fh).unwrap();
        prop_assert!(r.x as f64 <= x * s && r.y as f64 <= y * s);
        prop_assert!((r.x + r.w) as f64 >= ((x + w) * s).min(fw as f64) && (r.y + r.h) as f64 >= ((y + h) * s).min(fh as f64));
        prop_assert!(r.x + r.w <= fw && r.y + r.h <= fh);
    }
}

#[test] fn masked_pixels_never_reach_the_picture_the_strip_or_the_jpeg() {
    let (w, h, scale) = (3024, 1964, 2.0);
    let field_pts = [700.0, 400.0, 220.0, 28.0];
    let field = Rect { x: 1400, y: 800, w: 440, h: 56 };
    let (hub, _rx) = Hub::new();
    // Without masking, the test can see the secret: otherwise it would prove nothing.
    hub.on_frame(w, h, screen(w, h, field));
    let f = hub.latest().unwrap();
    let m = Map::layout(f.w, f.h, Pt { x: 1500.0, y: 820.0 });
    assert!(shows_secret(&compose(&f, &m, None)) && shows_secret(&Thumb::of(&f).px));

    let r = points_to_pixels(field_pts, scale, 4.0, w, h).unwrap();
    hub.on_screen(w, h, screen(w, h, field), &[r]);
    let f = hub.latest().unwrap();
    assert!(!f.px.chunks_exact(4).any(|c| c == SECRET), "the kept frame itself is masked");
    // The overview, a full-size crop right on the field, and a compact picture.
    for m in [Map::layout(f.w, f.h, Pt { x: 1500.0, y: 820.0 }), Map::layout(f.w, f.h, Pt { x: 100.0, y: 100.0 }), Map::compact(f.w, f.h, Pt { x: 1500.0, y: 820.0 }, 1)] {
        let rgb = compose(&f, &m, None);
        assert!(!shows_secret(&rgb));
        // The JPEG is made from exactly the same picture as a screen where the field was black all along.
        let mut plain = screen(w, h, field); black_out(&mut plain, w, &[r]);
        let g = Frame { w, h, t: 0, px: std::sync::Arc::new(plain) };
        assert_eq!(jpeg(&rgb, m.w, m.h), jpeg(&compose(&g, &m, None), m.w, m.h));
    }
    assert!(!shows_secret(&Thumb::of(&f).px));
    let mut m = Map::layout(f.w, f.h, Pt { x: 1500.0, y: 820.0 }); let mut rgb = compose(&f, &m, None);
    let strip: Vec<_> = (0..STRIP).map(|_| Thumb::of(&f)).collect();
    assert!(add_strip(&mut rgb, &mut m, &strip) && !shows_secret(&rgb));
    // A cut-out for reading text is masked too.
    assert!(!f.crop(field).px.chunks_exact(4).any(|c| c == SECRET));
}

#[test] fn a_held_frame_is_never_kept_and_the_user_is_told() {
    let (w, h) = (400, 300);
    let (hub, _rx) = Hub::new();
    hub.on_screen(w, h, WHITE.repeat(w * h), &[]);
    let before = hub.frames.load(std::sync::atomic::Ordering::SeqCst);
    // A focused password field that cannot be measured: tell at once, but only once in a row.
    assert!(hub.hold_screen(true));
    assert!(!hub.hold_screen(true));
    assert_eq!(hub.frames.load(std::sync::atomic::Ordering::SeqCst), before, "nothing new reached the hub");
    assert!(!hub.latest().unwrap().px.chunks_exact(4).any(|c| c == SECRET));
    // Focus leaves the field: frames flow again, and a new pause is told again.
    hub.on_screen(w, h, WHITE.repeat(w * h), &[]);
    assert!(hub.hold_screen(true));
    // A slow app is not worth a caption at first.
    hub.on_screen(w, h, WHITE.repeat(w * h), &[]);
    assert!(!hub.hold_screen(false));
    std::thread::sleep(std::time::Duration::from_millis(550));
    assert!(hub.hold_screen(false));
    assert!(!hub.hold_screen(false));
}
