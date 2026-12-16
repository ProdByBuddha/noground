use noground::grammar::{Action::*, *};
use proptest::prelude::*;

fn p(x: u16, y: u16) -> P { P { x, y } }
fn all(s: &[u8]) -> Vec<Line> { let mut q = Parser::default(); let mut v = q.feed(s); v.extend(q.finish(true)); v }
fn one(s: &str) -> Line { let v = all(s.as_bytes()); assert_eq!(v.len(), 1, "{s}"); v[0].clone() }

#[test] fn every_line_kind() {
    for (s, a) in [
        ("123456", Click(p(123, 456), 1)), ("123,456", Click(p(123, 456), 1)), ("123456*5", Click(p(123, 456), 5)),
        ("d001002", Double(p(1, 2))), ("r001002", Right(p(1, 2))), ("m001002", Move(p(1, 2))), ("z640120", Look(p(640, 120))),
        ("g100200300200", Drag(vec![p(100, 200), p(300, 200)])), ("s123456+3", Scroll(p(123, 456), 3, 0)), ("s123456-3+2", Scroll(p(123, 456), -3, 2)),
        ("t hi there", Type("hi there".into())), ("t  x", Type(" x".into())), (r"t k cmd+q\nC:\\new", Type("k cmd+q\nC:\\new".into())),
        ("c Export as PDF", Name("Export as PDF".into())), ("p 1000", Pause(1000)), ("at 7", At(70)), ("at 59.5", At(595)), ("see Done", See("Done".into())), ("w", Wait(None)), ("w 800", Wait(Some(800))), ("w 25000", Wait(Some(25000))), ("w 999999", Wait(Some(60000))), ("until 123456 20000", Until(p(123, 456), 20000)), ("until 123456", Until(p(123, 456), 5000)), ("until 123456 900", Until(p(123, 456), 900)),
        ("hit 300200340240 50 20", Hit { a: p(300, 200), b: p(340, 240), max: 50, secs: 20 }), ("hit 300200340240", Hit { a: p(300, 200), b: p(340, 240), max: 20, secs: 10 }),
        ("off", Off), ("free", Free), ("say hi", Say("hi".into())), ("mark 612388 Send", Mark(p(612, 388), "Send".into())),
        ("box 001002003004 x", Box(p(1, 2), p(3, 4), "x".into())), ("ask ok?", Ask("ok?".into())), ("note n", Note("n".into())), ("done", Done("".into())), ("done all", Done("all".into())),
    ] { assert_eq!(one(s), Line::Act(a), "{s}"); }
    let Line::Act(Keys(k)) = one("k cmd+shift+s up left*3 \\") else { panic!() };
    assert_eq!((k.len(), k[0].cmd, k[0].shift, k[0].key.as_str(), k[2].times, k[3].key.as_str()), (4, true, true, "s", 3, "\\"));
}
#[test] fn bad_lines_are_refused() {
    for s in ["clck 123456", "12345", "1234567", "123456*0", "123456*51", "t", "t ", "c", "c  ", "p", "at", "at 60", "at 5.55", "at x", "see", r"t \x", r"t end\", "k", "k hyper+x", "k cmd+", "g123456", "s123456", "s123456+", "s123456+99999", "hit 300200100100", "w x", "free now", "é", "dé"] {
        assert!(matches!(one(s), Line::Bad(_)), "{s:?} should be refused");
    }
    assert!(matches!(all(&[b't', b' ', 0xff, b'\n'])[0], Line::Bad(_)));
    assert!(matches!(all(&vec![b'9'; MAX_LINE * 3])[0], Line::Bad(_)));
}
#[test] fn thinking_out_loud_is_skipped_but_garbled_actions_are_not() {
    for s in ["The pointer is on the circle, so I'll click it.", "I can see 3 buttons"] { assert_eq!(one(s), Line::Prose, "{s}"); }
    for s in ["T rm it all", "Say hello to them", "Click 123456", "click the red one", "Hit 100100200200 5 5", "123456 and then 200200"] { assert!(matches!(one(s), Line::Bad(_)), "{s}"); }
}
#[test] fn worked_example_from_the_design() {
    let mut q = Parser::default();
    assert!(q.feed(b"1234").is_empty());
    assert_eq!(q.feed(b"56\n7"), [Line::Act(Click(p(123, 456), 1))]);
    assert_eq!(q.feed(b"89012\nt he"), [Line::Act(Click(p(789, 12), 1))]);
    assert!(q.feed(b"llo\\nwor").is_empty());
    assert_eq!(q.feed(b"ld\n"), [Line::Act(Type("hello\nworld".into()))]);
}
#[test] fn a_cut_off_line_never_runs() {
    let mut q = Parser::default();
    assert!(q.feed(b"t rm -rf ~/Do").is_empty());
    assert_eq!(q.finish(false), None);
    assert_eq!(q.feed(b"123456\n"), [Line::Act(Click(p(123, 456), 1))]); // nothing leaks into the next reply
}
/// Every string of up to 7 symbols: cutting it anywhere gives the same lines, and a prefix gives exactly its complete lines.
#[test] fn exhaustive_chunking() {
    const A: &[u8] = b"12*t \\\ndw";
    fn go(s: &mut Vec<u8>, left: usize) {
        let whole = Parser::default().feed(s);
        let lines = s.split(|b| *b == b'\n').count() - 1;
        let solo: Vec<_> = s.split(|b| *b == b'\n').take(lines).flat_map(all).collect();
        assert_eq!(whole, solo);
        for cut in 0..=s.len() { let mut q = Parser::default(); let mut v = q.feed(&s[..cut]); v.extend(q.feed(&s[cut..])); assert_eq!(v, whole); }
        if left > 0 { for c in A { s.push(*c); go(s, left - 1); s.pop(); } }
    }
    go(&mut vec![], if cfg!(debug_assertions) { 5 } else { 7 });
}
fn pt() -> impl Strategy<Value = P> { (0u16..1000, 0u16..1000).prop_map(|(x, y)| P { x, y }) }
fn act() -> impl Strategy<Value = Action> {
    prop_oneof![(pt(), 1u16..=50).prop_map(|(a, n)| Click(a, n)), pt().prop_map(Double), pt().prop_map(Right), pt().prop_map(Look),
        prop::collection::vec(pt(), 2..9).prop_map(Drag), (pt(), -9999i32..=9999, -9999i32..=9999).prop_map(|(a, y, x)| Scroll(a, y, x)),
        "(?s).{1,80}".prop_map(Type), "(?s).{1,40}".prop_map(Say), (pt(), "(?s).{0,20}").prop_map(|(a, s)| Mark(a, s))]
}
proptest! {
    #![proptest_config(ProptestConfig::with_cases(3000))]
    #[test] fn encode_then_parse_is_identity(a in act()) { prop_assert_eq!(one(&a.encode()), Line::Act(a)); }
    #[test] fn escapes_round_trip(s in "(?s).{0,200}") { let e = escape(&s); prop_assert!(!e.contains('\n')); prop_assert_eq!(unescape(&e), Some(s)); }
    #[test] fn any_bytes_any_chunks(b in prop::collection::vec(any::<u8>(), 0..300), cuts in prop::collection::vec(0usize..300, 0..8)) {
        let whole = all(&b); let mut c: Vec<_> = cuts.into_iter().map(|c| c.min(b.len())).collect(); c.sort(); c.push(b.len());
        let (mut q, mut v, mut at) = (Parser::default(), vec![], 0);
        for c in c { v.extend(q.feed(&b[at..c])); at = c }
        v.extend(q.finish(true)); prop_assert_eq!(v, whole);
    }
}
