//! Finding something on the screen by the words on it. Exact rules, no guessing: if two things fit equally well, nothing is clicked.

#[derive(Clone, Debug, PartialEq)]
pub struct Word { pub s: String, pub x: f64, pub y: f64, pub w: f64, pub h: f64, pub line: u32 } // native pixels

#[derive(Clone, Debug, PartialEq)]
pub enum Found { One(f64, f64), Many(usize), None }

fn norm(s: &str) -> Vec<String> {
    s.to_lowercase().replace(['\u{2019}', '\u{2018}'], "'").split(|c: char| !(c.is_alphanumeric() || "'+#%$&@".contains(c))).filter(|w| !w.is_empty()).map(Into::into).collect()
}

/// Looks for `label` as a run of whole words. A line that says exactly this beats a longer line that contains it.
pub fn locate(words: &[Word], label: &str) -> Found {
    let want = norm(label);
    if want.is_empty() { return Found::None }
    let mut lines: std::collections::BTreeMap<u32, Vec<&Word>> = Default::default();
    for w in words { lines.entry(w.line).or_default().push(w) }
    let (mut exact, mut part) = (vec![], vec![]);
    for l in lines.values() {
        // One recognised word can hold several real ones ("Save...", "File/Edit"), so match on the pieces and keep their boxes.
        let bits: Vec<(String, &Word)> = l.iter().flat_map(|w| norm(&w.s).into_iter().map(move |b| (b, *w))).collect();
        for i in 0..bits.len().saturating_sub(want.len() - 1) {
            let run = &bits[i..i + want.len()];
            if run.iter().zip(&want).any(|(a, b)| a.0 != *b) { continue }
            let (x0, x1) = run.iter().fold((f64::MAX, f64::MIN), |(a, b), r| (a.min(r.1.x), b.max(r.1.x + r.1.w)));
            let (y0, y1) = run.iter().fold((f64::MAX, f64::MIN), |(a, b), r| (a.min(r.1.y), b.max(r.1.y + r.1.h)));
            let at = ((x0 + x1) / 2.0, (y0 + y1) / 2.0);
            if bits.len() == want.len() { exact.push(at) } else { part.push(at) }
        }
    }
    let v = if exact.is_empty() { part } else { exact };
    match v[..] { [] => Found::None, [(x, y)] => Found::One(x, y), _ => Found::Many(v.len()) }
}

/// The words on the thing at a point: the line of text there, as far as its words belong together. For buttons whose app does not name them.
/// `scale` is pixels per screen point.
pub fn words_at(words: &[Word], x: f64, y: f64, scale: f64) -> Option<String> {
    let (up, side) = (16.0 * scale, 60.0 * scale);
    let gap = |w: &Word| ((w.x - x).max(x - w.x - w.w).max(0.0), (w.y - y).max(y - w.y - w.h).max(0.0));
    let near = words.iter().filter(|w| { let (dx, dy) = gap(w); dx <= side && dy <= up }).min_by(|a, b| { let d = |w: &Word| { let (dx, dy) = gap(w); dx + dy * 2.0 }; d(a).total_cmp(&d(b)) })?;
    let mut l: Vec<&Word> = words.iter().filter(|w| w.line == near.line).collect(); l.sort_by(|a, b| a.x.total_cmp(&b.x));
    let i = l.iter().position(|w| std::ptr::eq(*w, near))?;
    let joined = |a: &Word, b: &Word| b.x - (a.x + a.w) < near.h * 1.2; // a wider gap is another button
    let (mut a, mut b) = (i, i);
    while a > 0 && joined(l[a - 1], l[a]) { a -= 1 } while b + 1 < l.len() && joined(l[b], l[b + 1]) { b += 1 }
    Some(l[a..=b].iter().map(|w| w.s.as_str()).collect::<Vec<_>>().join(" "))
}
