//! Stuck loops: the same lines again and again on a screen that does not change, or a run where everything is refused.
use noground::sched::{Cfg, Effect as F, Event as E, Mode, Ms, State, Verdict};

struct D { s: State, now: Ms, sent: Vec<String>, answered: usize }

impl D {
    fn new() -> D {
        let mut d = D { s: State::new(Cfg::default()), now: 0, sent: vec![], answered: 0 };
        d.go(E::Task("t".into()));
        d.go(E::Warm(0));
        d
    }
    fn go(&mut self, e: E) -> Vec<F> {
        let out = self.s.step(e, self.now);
        for f in &out { if let F::Send { status, .. } = f { self.sent.push(status.clone()) } }
        out
    }
    /// Waits for the next look, then the model answers with `reply`. Each action is checked with `verdict`;
    /// with `change`, the screen moves after each one. Returns everything the scheduler did during the turn.
    fn turn(&mut self, reply: &str, verdict: Verdict, change: bool) -> Vec<F> {
        for _ in 0..200 { if self.sent.len() > self.answered { break } self.now += 300; self.go(E::Tick); }
        assert!(self.sent.len() > self.answered, "no turn was sent");
        self.answered = self.sent.len();
        let mut all = self.go(E::Delta(0, reply.as_bytes().to_vec()));
        all.extend(self.go(E::End(0, true)));
        let mut i = 0;
        while i < all.len() {
            let f = all[i].clone();
            match f {
                F::Check(a) => { let o = self.go(E::Checked { act: a.id, fresh: true, verdict: verdict.clone() }); all.extend(o) }
                F::Inject(a) => {
                    self.now += 20;
                    if change { let o = self.go(E::Changed); all.extend(o) }
                    let o = self.go(E::Done(a.id)); all.extend(o)
                }
                _ => {}
            }
            i += 1;
        }
        all
    }
    fn last(&self) -> &str { self.sent.last().map_or("", |s| s.as_str()) }
}

fn checks(v: &[F]) -> usize { v.iter().filter(|f| matches!(f, F::Check(_))).count() }
fn stuck(v: &[F]) -> Option<String> { v.iter().find_map(|f| if let F::Stuck(t) = f { Some(t.clone()) } else { None }) }
fn finished(v: &[F]) -> bool { v.iter().any(|f| matches!(f, F::Finished(_))) }
const WARNING: &str = "same lines twice";

#[test] fn the_same_lines_three_times_on_a_still_screen_end_as_stuck() {
    let mut d = D::new();
    assert_eq!(checks(&d.turn("100100\n200200\n", Verdict::Allow, false)), 2);
    assert_eq!(checks(&d.turn("100100\n200200\n", Verdict::Allow, false)), 2);
    let third = d.turn("100100\n200200\n", Verdict::Allow, false);
    assert!(d.last().contains(WARNING), "the model was not warned: {}", d.last());
    assert_eq!(checks(&third), 0, "a skipped repeat still ran");
    assert_eq!(stuck(&third).as_deref(), Some("the same actions changed nothing three times"));
    assert!(!finished(&third));
    assert_eq!(d.s.mode, Mode::Idle);
}

#[test] fn a_skipped_repeat_never_finishes_as_done() {
    let mut d = D::new();
    for _ in 0..2 { let v = d.turn("100100\ndone\n", Verdict::Allow, false); assert!(!finished(&v) && stuck(&v).is_none()) }
    // Without the stuck rule, this third "done" would be believed.
    let v = d.turn("100100\ndone\n", Verdict::Allow, false);
    assert!(stuck(&v).is_some() && !finished(&v) && checks(&v) == 0);
    for _ in 0..20 { d.now += 300; assert!(!finished(&d.go(E::Tick))) }
}

#[test] fn repeats_that_change_the_screen_always_run() {
    let mut d = D::new();
    for _ in 0..12 {
        let v = d.turn("100100\n", Verdict::Allow, true);
        assert_eq!(checks(&v), 1);
        assert!(stuck(&v).is_none());
        assert!(!d.last().contains(WARNING));
    }
    assert_eq!(d.s.mode, Mode::Run);
}

#[test] fn one_change_starts_the_count_again() {
    let mut d = D::new();
    d.turn("100100\n", Verdict::Allow, false);
    d.turn("100100\n", Verdict::Allow, false);
    // Something on the screen moves before the next look, so the third try is not a blind repeat.
    d.now += 50; d.go(E::Changed);
    assert_eq!(checks(&d.turn("100100\n", Verdict::Allow, false)), 1);
    assert!(!d.last().contains(WARNING));
    // The third and fourth tries both change nothing, so the fifth look warns and a fifth repeat is skipped.
    assert_eq!(checks(&d.turn("100100\n", Verdict::Allow, false)), 1);
    let v = d.turn("100100\n", Verdict::Allow, false);
    assert!(d.last().contains(WARNING));
    assert!(stuck(&v).is_some() && checks(&v) == 0);
}

#[test] fn a_different_third_try_runs() {
    let mut d = D::new();
    d.turn("100100\n", Verdict::Allow, false);
    d.turn("100100\n", Verdict::Allow, false);
    let v = d.turn("100100\n300300\n", Verdict::Allow, false);
    assert_eq!(checks(&v), 2, "the first line repeated, the second did not, so both must run in order");
    assert!(stuck(&v).is_none() && d.s.mode == Mode::Run);
}

#[test] fn a_change_while_the_lines_wait_lets_them_run() {
    let mut d = D::new();
    d.turn("100100\n", Verdict::Allow, false);
    d.turn("100100\n", Verdict::Allow, false);
    for _ in 0..200 { if d.sent.len() > d.answered { break } d.now += 300; d.go(E::Tick); }
    assert!(d.last().contains(WARNING));
    assert!(checks(&d.go(E::Delta(0, b"100100\n".to_vec()))) == 0, "a warned repeat ran before the reply ended");
    assert_eq!(checks(&d.go(E::Changed)), 1, "the screen changed, so the held line should run");
    assert!(stuck(&d.go(E::End(0, true))).is_none());
}

#[test] fn waiting_and_watching_may_repeat() {
    let mut d = D::new();
    for r in ["w\n", "w\n", "w\n", "w 2\n", "w 2\n", "w 2\n", "w\n"] { let v = d.turn(r, Verdict::Allow, false); assert!(stuck(&v).is_none(), "{r}") }
    assert_eq!(d.s.mode, Mode::Run);
}

#[test] fn three_turns_of_refusals_stop_the_run() {
    let mut d = D::new();
    let no = || Verdict::Refuse("password".into());
    assert!(stuck(&d.turn("100100\n200200\n", no(), false)).is_none());
    assert!(stuck(&d.turn("300300\n", no(), false)).is_none());
    assert_eq!(d.s.mode, Mode::Run);
    let v = d.turn("400400\n", no(), false);
    assert_eq!(stuck(&v).as_deref(), Some("every action was refused"));
    assert!(!finished(&v) && d.s.mode == Mode::Idle);
}

#[test] fn an_action_that_gets_through_resets_the_refusals() {
    let mut d = D::new();
    let no = || Verdict::Refuse("password".into());
    d.turn("100100\n", no(), false);
    d.turn("200200\n", no(), false);
    d.turn("300300\n", Verdict::Allow, true);
    d.turn("100100\n", no(), false);
    assert!(stuck(&d.turn("200200\n", no(), false)).is_none());
    // A refusal after an allowed action in the same turn does not count either.
    assert!(stuck(&d.turn("300300\n100100\n", Verdict::Allow, true)).is_none());
    assert_eq!(d.s.mode, Mode::Run);
}

#[test] fn a_new_task_forgets_the_refusals() {
    let mut d = D::new();
    let no = || Verdict::Refuse("password".into());
    d.turn("100100\n", no(), false);
    d.turn("200200\n", no(), false);
    d.go(E::Task("another".into()));
    assert!(stuck(&d.turn("100100\n", no(), false)).is_none());
}
