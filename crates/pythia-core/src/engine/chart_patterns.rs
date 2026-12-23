//! Classic chart patterns (double bottoms, triangles, flags, harmonic patterns, levels, trend lines), a line by line
//! port of the research lab's `research/lab/lab/chartpatterns/shapes.py`, which holds the definitions in words.
//! `tests/fixtures/chart_patterns_parity.json` keeps the two equal; the output format is `docs/CHART-PATTERNS.md`.
//!
//! One pass over closed bars. A turning point counts only from the bar on which the price has moved `scale` average
//! true ranges away from it, a pattern is built from such points only, and its signal is a later (or that) bar's close
//! beyond the trigger. Nothing at bar `t` depends on a bar after `t`. The work per bar is constant and the state is
//! at most 16 turning points per scale plus one forming pattern per name, direction and scale.
//!
//! The patterns are a drawing aid. What each was worth in the lab's own test comes with it (`stats`).

use crate::marketdata::Ohlc;
use serde::{Deserialize, Serialize};
use std::borrow::Cow;
use std::sync::OnceLock;

pub const VERSION: u8 = 1;
pub const MIN_BARS: usize = 60;
const ATR_N: usize = 14;
const SCALES: [f64; 2] = [2.0, 4.0];
const MIN_LIFE: i64 = 10;
const MAX_LIFE: i64 = 60;
const POP_LIFE: i64 = 5;
const KEEP: usize = 16;
const LEVEL_LOOK: usize = 12;
const TREND_LOOK: usize = 5;
const PROJ_TOL: f64 = 0.15;

pub const NAMES: [&str; 31] = [
    "double_bottom",
    "double_top",
    "triple_bottom",
    "triple_top",
    "inverse_head_shoulders",
    "head_shoulders",
    "ascending_triangle",
    "descending_triangle",
    "falling_wedge",
    "rising_wedge",
    "cup_handle",
    "inverse_cup_handle",
    "volatility_contraction",
    "dragon",
    "symmetrical_triangle",
    "rectangle",
    "broadening",
    "flag",
    "pennant",
    "level_break",
    "level_bounce",
    "trend_break",
    "trend_bounce",
    "abcd",
    "gartley",
    "bat",
    "butterfly",
    "crab",
    "shark",
    "cypher",
    "pop_gun",
];

/// Name, range of AB/XA, D as a share of XA below A, range of CD/BC.
const HARMONIC: [(&str, f64, f64, f64, f64, f64); 5] = [
    ("gartley", 0.568, 0.668, 0.786, 1.13, 1.618),
    ("bat", 0.352, 0.53, 0.886, 1.618, 2.618),
    ("butterfly", 0.736, 0.836, 1.27, 1.618, 2.618),
    ("crab", 0.352, 0.648, 1.618, 2.0, 3.618),
    ("crab", 0.836, 0.936, 1.618, 2.0, 3.618),
];

/// How to read a market. `market` and `tf` only pick the lab's numbers for `stats` ("crypto", "etf" or "stocks";
/// "1h", "4h" or "1d"); empty means no numbers.
#[derive(Debug, Clone, Copy)]
pub struct ChartParams<'a> {
    /// Ended patterns to return, the newest ones; living ones are always returned.
    pub ended: usize,
    pub market: &'a str,
    pub tf: &'a str,
}

impl Default for ChartParams<'_> {
    fn default() -> Self {
        Self { ended: 20, market: "", tf: "" }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum State {
    Forming,
    Triggered,
    Target,
    Stopped,
    Failed,
    Expired,
    /// A newer forming pattern of the same name, direction and scale took its place; never returned.
    #[serde(skip)]
    Replaced,
}

/// The lab's out-of-sample numbers for one name and direction.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Stats {
    pub market: Cow<'static, str>,
    pub tf: Cow<'static, str>,
    pub n: u32,
    /// Share of cases that reached the target before the invalidation.
    pub hit: f64,
    /// The same share for random entries on the same bars with the same distances.
    pub random: f64,
    /// Mean result a trade after costs, in basis points.
    pub net_bps: f64,
}

#[derive(Deserialize)]
struct StatRow {
    name: String,
    dir: i8,
    #[serde(flatten)]
    stats: Stats,
}

fn stats_table() -> &'static [StatRow] {
    static T: OnceLock<Vec<StatRow>> = OnceLock::new();
    T.get_or_init(|| serde_json::from_str(include_str!("chart_pattern_stats.json")).unwrap_or_default())
}

pub fn stats_for(name: &str, dir: i8, market: &str, tf: &str) -> Option<Stats> {
    if market.is_empty() || tf.is_empty() {
        return None;
    }
    stats_table()
        .iter()
        .find(|r| r.dir == dir && r.name == name && r.stats.market == market && r.stats.tf == tf)
        .map(|r| r.stats.clone())
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Point {
    pub ts: i64,
    pub price: f64,
    pub label: &'static str,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Segment {
    pub role: &'static str,
    pub ts0: i64,
    pub p0: f64,
    pub ts1: i64,
    pub p1: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Trigger {
    pub price: Option<f64>,
    pub ts: Option<i64>,
    pub close: Option<f64>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct ChartPattern {
    pub id: String,
    pub name: &'static str,
    pub dir: i8,
    pub scale: u8,
    pub state: State,
    pub points: Vec<Point>,
    pub lines: Vec<Segment>,
    pub zone: Option<[f64; 2]>,
    pub known_ts: i64,
    pub trigger: Trigger,
    pub invalid: Option<f64>,
    pub target: Option<f64>,
    pub expires_ts: i64,
    pub end_ts: Option<i64>,
    pub stats: Option<Stats>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Scan {
    pub v: u8,
    pub bars: usize,
    pub last_ts: Option<i64>,
    pub patterns: Vec<ChartPattern>,
}

#[derive(Debug, Clone, Copy)]
struct Swing {
    i: i64,
    p: f64,
    /// +1 a high, -1 a low.
    kind: i8,
}

#[derive(Debug, Clone, Copy)]
struct Line {
    x: f64,
    y: f64,
    m: f64,
}

impl Line {
    fn at(&self, t: f64) -> f64 {
        self.y + self.m * (t - self.x)
    }

    fn through(a: &Swing, b: &Swing) -> Self {
        Line { x: a.i as f64, y: a.p, m: (b.p - a.p) / (b.i - a.i) as f64 }
    }

    /// Least squares through the turning points of one kind.
    fn fit(pts: &[Swing], kind: i8) -> Self {
        let (mut n, mut mx, mut my) = (0.0, 0.0, 0.0);
        for s in pts.iter().filter(|s| s.kind == kind) {
            n += 1.0;
            mx += s.i as f64;
            my += s.p;
        }
        mx /= n;
        my /= n;
        let (mut sxy, mut sxx) = (0.0, 0.0);
        for s in pts.iter().filter(|s| s.kind == kind) {
            let dx = s.i as f64 - mx;
            sxy += dx * (s.p - my);
            sxx += dx * dx;
        }
        Line { x: mx, y: my, m: sxy / sxx }
    }
}

/// What a pattern waits for.
#[derive(Debug, Clone, Copy)]
enum Mode {
    /// A close beyond a price.
    Price(f64),
    /// A close beyond a sloped line.
    Line(Line),
    /// A close outside two lines (upper, lower), with the last low and the last high.
    Band { up: Line, lo: Line, low: f64, high: f64 },
    /// The price in the zone, then a close beyond the bar before; `cap` is C, `reference` what the target is measured
    /// to, `ext` the furthest price since the zone was touched.
    Zone { reference: f64, cap: f64, ext: f64 },
    /// Nothing: the signal is the bar it became known, away from this price.
    Now(f64),
    /// A close outside the zone, either way (pop gun).
    Either,
}

#[derive(Debug, Clone)]
pub(super) struct Pattern {
    pub(super) name: &'static str,
    pub(super) dir0: i8,
    pub(super) dir: i8,
    pub(super) scale: u8,
    pub(super) points: Vec<(i64, f64, &'static str)>,
    pub(super) known: i64,
    pub(super) end: i64,
    pub(super) life: i64,
    mode: Mode,
    pub(super) inv: Option<f64>,
    pub(super) target: Option<f64>,
    size: f64,
    back: f64,
    zone: Option<[f64; 2]>,
    pub(super) state: State,
    pub(super) t_trig: i64,
    pub(super) p_trig: f64,
    c_trig: f64,
    pub(super) t_end: i64,
    lines: Vec<(&'static str, i64, Line)>,
}

impl Pattern {
    #[allow(clippy::too_many_arguments)]
    fn new(name: &'static str, d: i8, scale: u8, points: Vec<(i64, f64, &'static str)>, t: i64, span: i64, mode: Mode) -> Self {
        let life = life(span);
        Pattern {
            name,
            dir0: d,
            dir: d,
            scale,
            points,
            known: t,
            end: t + life,
            life,
            mode,
            inv: None,
            target: None,
            size: 0.0,
            back: 0.0,
            zone: None,
            state: State::Forming,
            t_trig: -1,
            p_trig: 0.0,
            c_trig: 0.0,
            t_end: -1,
            lines: Vec::new(),
        }
    }

    fn close(&mut self, state: State, t: i64) {
        self.state = state;
        self.t_end = t;
    }

    fn fire(&mut self, t: i64, dir: i8, price: f64, c: f64) {
        let d = f64::from(dir);
        self.dir = dir;
        self.p_trig = price;
        self.c_trig = c;
        let target = *self.target.get_or_insert(price + d * self.size);
        let inv = *self.inv.get_or_insert(price - d * self.back);
        // A close already at the target or beyond the invalidation is no trade any more.
        if d * (target - c) <= 0.0 || d * (c - inv) <= 0.0 {
            self.close(State::Expired, t);
        } else {
            self.t_trig = t;
            self.state = State::Triggered;
        }
    }

    /// One bar for a pattern that waits for its trigger; `before` is the bar before.
    fn forming(&mut self, t: i64, bar: &Ohlc, before: &Ohlc) {
        let (dir, d) = (self.dir0, f64::from(self.dir0));
        let (h, l, c) = (bar.high, bar.low, bar.close);
        let x = t as f64;
        match self.mode {
            Mode::Now(price) => return self.fire(t, dir, price, c),
            Mode::Band { up, lo, low, high } => {
                let (u, v) = (up.at(x), lo.at(x));
                let s = side(c, u, v);
                if s != 0 {
                    if dir != 0 && s != dir {
                        return self.close(State::Failed, t);
                    }
                    self.inv = Some(if s > 0 { low } else { high });
                    return self.fire(t, s, if s > 0 { u } else { v }, c);
                }
            }
            Mode::Zone { reference, cap, mut ext } => {
                let (far, near) = if dir > 0 { (l, h) } else { (h, l) };
                let z = self.zone.unwrap_or_default();
                let edge = if dir > 0 { z[1] } else { z[0] };
                if d * (far - self.inv.unwrap_or(f64::NAN)) < 0.0 {
                    return self.close(State::Failed, t);
                }
                if d * (far - edge) <= 0.0 {
                    if ext.is_nan() || d * (far - ext) < 0.0 {
                        ext = far;
                    }
                } else if ext.is_nan() && d * (near - cap) > 0.0 {
                    return self.close(State::Failed, t);
                }
                if !ext.is_nan() {
                    if d * (far - ext) < 0.0 {
                        ext = far;
                    }
                    let gate = if dir > 0 { before.high } else { before.low };
                    if d * (c - gate) > 0.0 {
                        self.target = Some(ext + 0.382 * (reference - ext));
                        return self.fire(t, dir, gate, c);
                    }
                }
                self.mode = Mode::Zone { reference, cap, ext };
            }
            Mode::Either => {
                let z = self.zone.unwrap_or_default();
                let s = side(c, z[1], z[0]);
                if s != 0 {
                    self.inv = Some(if s > 0 { z[0] } else { z[1] });
                    return self.fire(t, s, if s > 0 { z[1] } else { z[0] }, c);
                }
            }
            Mode::Price(_) | Mode::Line(_) => {
                let price = match self.mode {
                    Mode::Line(g) => g.at(x),
                    Mode::Price(p) => p,
                    _ => f64::NAN,
                };
                if self.inv.is_some_and(|inv| d * (c - inv) < 0.0) {
                    return self.close(State::Failed, t);
                }
                if d * (c - price) > 0.0 {
                    return self.fire(t, dir, price, c);
                }
            }
        }
        if t >= self.end {
            self.close(State::Expired, t);
        }
    }

    /// One bar for a triggered pattern; the invalidation comes first when a bar holds both.
    fn follow(&mut self, t: i64, h: f64, l: f64) {
        let d = f64::from(self.dir);
        let (far, near) = if self.dir > 0 { (l, h) } else { (h, l) };
        if d * (far - self.inv.unwrap_or(f64::NAN)) <= 0.0 {
            self.close(State::Stopped, t);
        } else if d * (near - self.target.unwrap_or(f64::NAN)) >= 0.0 {
            self.close(State::Target, t);
        } else if t >= self.t_trig + self.life {
            self.close(State::Expired, t);
        }
    }

    /// Trigger, invalidation and target as far as they are known on bar `last`.
    fn now(&self, last: i64) -> (Option<f64>, Option<f64>, Option<f64>) {
        if self.t_trig >= 0 {
            return (Some(self.p_trig), self.inv, self.target);
        }
        if self.dir0 == 0 {
            return (None, None, None);
        }
        let d = f64::from(self.dir0);
        let x = if self.t_end < 0 { last } else { self.t_end } as f64;
        let price = match self.mode {
            Mode::Band { up, lo, low, high } => {
                let price = if self.dir0 > 0 { up } else { lo }.at(x);
                return (Some(price), Some(if self.dir0 > 0 { low } else { high }), Some(price + d * self.size));
            }
            Mode::Zone { reference, .. } => {
                let z = self.zone.unwrap_or_default();
                let mid = 0.5 * (z[0] + z[1]);
                return (Some(if self.dir0 > 0 { z[1] } else { z[0] }), self.inv, Some(mid + 0.382 * (reference - mid)));
            }
            Mode::Line(g) => g.at(x),
            Mode::Price(p) | Mode::Now(p) => p,
            Mode::Either => return (None, None, None),
        };
        (Some(price), self.inv.or(Some(price - d * self.back)), self.target.or(Some(price + d * self.size)))
    }
}

/// 1 above `up`, -1 below `lo`, else 0.
fn side(c: f64, up: f64, lo: f64) -> i8 {
    if c > up {
        1
    } else if c < lo {
        -1
    } else {
        0
    }
}

fn life(span: i64) -> i64 {
    span.clamp(MIN_LIFE, MAX_LIFE)
}

fn pts(sw: &[Swing], labels: &[&'static str]) -> Vec<(i64, f64, &'static str)> {
    sw.iter().zip(labels).map(|(s, &x)| (s.i, s.p, x)).collect()
}

const NUMBERS: [&str; 12] = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"];

fn numbered(sw: &[Swing]) -> Vec<(i64, f64, &'static str)> {
    pts(sw, &NUMBERS)
}

/// The turning points of one scale, bar by bar.
struct Swings {
    k: f64,
    dir: i8,
    ext: (i64, f64),
    opp: (i64, f64),
    sw: Vec<Swing>,
}

impl Swings {
    fn new(k: f64) -> Self {
        Swings { k, dir: 0, ext: (-1, 0.0), opp: (-1, 0.0), sw: Vec::with_capacity(KEEP + 1) }
    }

    /// True when bar `t` confirmed a turning point.
    fn step(&mut self, t: i64, h: f64, l: f64, atr: f64) -> bool {
        let th = self.k * atr;
        if self.dir == 0 {
            if self.ext.0 < 0 {
                self.ext = (t, h);
                self.opp = (t, l);
                return false;
            }
            if th > 0.0 && self.ext.1 - l >= th {
                self.sw.push(Swing { i: self.ext.0, p: self.ext.1, kind: 1 });
                (self.dir, self.ext, self.opp.0) = (-1, (t, l), -1);
                return true;
            }
            if th > 0.0 && h - self.opp.1 >= th {
                self.sw.push(Swing { i: self.opp.0, p: self.opp.1, kind: -1 });
                (self.dir, self.ext, self.opp.0) = (1, (t, h), -1);
                return true;
            }
            if h > self.ext.1 {
                self.ext = (t, h);
            }
            if l < self.opp.1 {
                self.opp = (t, l);
            }
            return false;
        }
        let d = f64::from(self.dir);
        let (far, near) = if self.dir > 0 { (h, l) } else { (l, h) };
        if d * far > d * self.ext.1 {
            self.ext = (t, far);
            self.opp.0 = -1;
            return false;
        }
        if self.opp.0 < 0 || d * near < d * self.opp.1 {
            self.opp = (t, near);
        }
        if th > 0.0 && d * (self.ext.1 - near) >= th {
            self.sw.push(Swing { i: self.ext.0, p: self.ext.1, kind: self.dir });
            if self.sw.len() > KEEP {
                self.sw.remove(0);
            }
            self.dir = -self.dir;
            self.ext = self.opp;
            self.opp.0 = -1;
            return true;
        }
        false
    }
}

/// The last `N` turning points.
fn tail<const N: usize>(sw: &[Swing]) -> Option<&[Swing; N]> {
    sw.last_chunk::<N>()
}

/// The newest turning point is a low (dir = 1; mirrored a high).
fn reversals(sw: &[Swing], dir: i8, k: u8, t: i64, out: &mut Vec<Pattern>) {
    let d = f64::from(dir);
    let up = dir > 0;
    if let Some(p @ [a, b, c, e]) = tail::<4>(sw) {
        let (va, vb, vc, ve) = (d * a.p, d * b.p, d * c.p, d * e.p);
        let low = vb.min(ve);
        let h = vc - low;
        let span = e.i - b.i;
        if h > 0.0 && span >= 8 {
            if (vb - ve).abs() <= 0.15 * h && va >= vc {
                let name = if up { "double_bottom" } else { "double_top" };
                let mut q = Pattern::new(name, dir, k, pts(p, &["0", "1", "2", "3"]), t, span, Mode::Price(c.p));
                (q.inv, q.size) = (Some(d * low), h);
                out.push(q);
            }
            let leg = va - vb;
            let hump = (vc - vb) / leg;
            if leg > 0.0 && (0.33..=0.55).contains(&hump) && (vb - ve).abs() <= 0.1 * leg {
                let g = Line::through(a, c);
                let mut q = Pattern::new("dragon", dir, k, pts(p, &["head", "foot", "hump", "foot"]), t, span, Mode::Line(g));
                q.inv = Some(d * low);
                q.target = Some(d * (vc + 0.27 * (vc - ve)));
                q.lines.push(("trend", a.i, g));
                out.push(q);
            }
        }
    }
    let Some(p @ [a, l1, h1, l2, h2, l3]) = tail::<6>(sw) else { return };
    let (va, v1, w1, v2, w2, v3) = (d * a.p, d * l1.p, d * h1.p, d * l2.p, d * h2.p, d * l3.p);
    let low = v1.min(v2).min(v3);
    let top = w1.max(w2);
    let h = top - low;
    let span = l3.i - l1.i;
    if h > 0.0 && v1.max(v2).max(v3) - low <= 0.15 * h && (w1 - w2).abs() <= 0.35 * h && va >= top {
        let name = if up { "triple_bottom" } else { "triple_top" };
        let mut q = Pattern::new(name, dir, k, pts(p, &["0", "1", "2", "3", "4", "5"]), t, span, Mode::Price(d * top));
        (q.inv, q.size) = (Some(d * low), h);
        out.push(q);
    }
    let nl = Line::through(h1, h2);
    let head = d * nl.at(l2.i as f64) - v2;
    let ls = d * nl.at(l1.i as f64) - v1;
    let rs = d * nl.at(l3.i as f64) - v3;
    let (x, y) = (l2.i - l1.i, l3.i - l2.i);
    let shoulder = |s: f64| 0.2 * head <= s && s <= 0.8 * head;
    if head > 0.0
        && shoulder(ls)
        && shoulder(rs)
        && (ls - rs).abs() <= 0.3 * head
        && (w1 - w2).abs() <= 0.4 * head
        && x <= 3 * y
        && y <= 3 * x
        && va >= d * nl.at(a.i as f64)
    {
        let name = if up { "inverse_head_shoulders" } else { "head_shoulders" };
        let mut q = Pattern::new(name, dir, k, pts(p, &["0", "LS", "N1", "H", "N2", "RS"]), t, span, Mode::Line(nl));
        (q.inv, q.size) = (Some(l3.p), head);
        q.lines.push(("neckline", h1.i, nl));
        out.push(q);
    }
}

fn cup(sw: &[Swing], dir: i8, k: u8, t: i64, bars: &[Ohlc], out: &mut Vec<Pattern>) {
    let n = sw.len();
    if n < 5 {
        return;
    }
    let d = f64::from(dir);
    let (e, r) = (sw[n - 1], sw[n - 2]);
    let (ve, vr) = (d * e.p, d * r.p);
    let (mut bottom, mut inner) = (f64::INFINITY, f64::NEG_INFINITY);
    let mut j = n - 4;
    loop {
        let rim = sw[j];
        let vl = d * rim.p;
        bottom = bottom.min(d * sw[j + 1].p);
        if j + 2 < n - 2 {
            inner = inner.max(d * sw[j + 2].p);
        }
        let h = vr - bottom;
        let len = r.i - rim.i;
        if h > 0.0
            && (vl - vr).abs() <= 0.15 * h
            && inner <= vl.min(vr) - 0.1 * h
            && len >= 20
            && vr - ve <= 0.5 * h
            && e.i - r.i <= len
        {
            let mut before = d * sw[j - 1].p;
            if j >= 3 {
                before = before.min(d * sw[j - 3].p);
            }
            let half = bottom + 0.5 * h;
            if vl - before >= h {
                let inside = &bars[rim.i as usize..=r.i as usize];
                let cnt = inside.iter().filter(|b| d * b.close <= half).count();
                if cnt as f64 >= 0.6 * (len + 1) as f64 {
                    let mut low = sw[j + 1];
                    for q in (j + 3..n - 2).step_by(2) {
                        if d * sw[q].p < d * low.p {
                            low = sw[q];
                        }
                    }
                    let name = if dir > 0 { "cup_handle" } else { "inverse_cup_handle" };
                    let corners = pts(&[rim, low, r, e], &["rim", "cup", "rim", "handle"]);
                    let mut q = Pattern::new(name, dir, k, corners, t, e.i - rim.i, Mode::Price(r.p));
                    (q.inv, q.size) = (Some(e.p), h);
                    out.push(q);
                    return;
                }
            }
        }
        if j < 3 {
            return;
        }
        j -= 2;
    }
}

fn contraction(sw: &[Swing], k: u8, t: i64, out: &mut Vec<Pattern>) {
    let Some([z, h1, l1, h2, l2, h3, l3]) = tail::<7>(sw) else { return };
    let (d1, d2, d3) = (h1.p - l1.p, h2.p - l2.p, h3.p - l3.p);
    let spread = h1.p.max(h2.p).max(h3.p) - h1.p.min(h2.p).min(h3.p);
    if d2 <= 0.75 * d1 && d3 <= 0.75 * d2 && spread <= 0.25 * d1 && h1.p - z.p >= d1 {
        let corners = numbered(&[*h1, *l1, *h2, *l2, *h3, *l3]);
        let mut q = Pattern::new("volatility_contraction", 1, k, corners, t, l3.i - h1.i, Mode::Price(h3.p));
        (q.inv, q.size) = (Some(l3.p), d1);
        out.push(q);
    }
}

fn flag(sw: &[Swing], dir: i8, k: u8, t: i64, out: &mut Vec<Pattern>) -> bool {
    let Some(p @ [z, h1, l1, h2, l2]) = tail::<5>(sw) else { return false };
    let d = f64::from(dir);
    let (up, lo) = (Line::through(h1, h2), Line::through(l1, l2));
    let (x0, x1) = (h1.i as f64, l2.i as f64);
    let wa = d * (up.at(x0) - lo.at(x0));
    let wb = d * (up.at(x1) - lo.at(x1));
    if wa <= 0.0 || wb <= 0.0 {
        return false;
    }
    let w = wa.max(wb);
    let pole = d * (h1.p - z.p);
    let low = (d * l1.p).min(d * l2.p);
    let du = d * (up.at(x1) - up.at(x0)) / w;
    let dl = d * (lo.at(x1) - lo.at(x0)) / w;
    let span = l2.i - h1.i;
    if !(pole >= 2.0 * w && d * h1.p - low <= 0.5 * pole && du <= 0.12 && h1.i - z.i <= span) {
        return false;
    }
    let name = if wb <= 0.65 * wa && du < 0.0 {
        "pennant"
    } else if (du - dl).abs() <= 0.35 {
        "flag"
    } else {
        return false;
    };
    let mut q = Pattern::new(name, dir, k, pts(p, &["pole", "1", "2", "3", "4"]), t, span, Mode::Line(up));
    (q.inv, q.size) = (Some(d * low), pole);
    let (first, second) = if dir > 0 { ("upper", "lower") } else { ("lower", "upper") };
    q.lines.push((first, h1.i, up));
    q.lines.push((second, h1.i, lo));
    out.push(q);
    true
}

fn bands(sw: &[Swing], k: u8, t: i64, out: &mut Vec<Pattern>) {
    for n in [6, 5] {
        if sw.len() < n {
            continue;
        }
        let p = &sw[sw.len() - n..];
        let (up, lo) = (Line::fit(p, 1), Line::fit(p, -1));
        let (first, last) = (p[0].i, p[n - 1].i);
        let (x0, x1) = (first as f64, last as f64);
        let (wa, wb) = (up.at(x0) - lo.at(x0), up.at(x1) - lo.at(x1));
        if wa <= 0.0 || wb <= 0.0 {
            continue;
        }
        let w = wa.max(wb);
        let line = |s: &Swing| if s.kind > 0 { up } else { lo };
        if p.iter().any(|s| (s.p - line(s).at(s.i as f64)).abs() > 0.1 * w) {
            continue;
        }
        let du = (up.at(x1) - up.at(x0)) / w;
        let dl = (lo.at(x1) - lo.at(x0)) / w;
        let (fu, fl) = (du.abs() <= 0.12, dl.abs() <= 0.12);
        let narrow = wb <= 0.7 * wa;
        let (name, dir) = if fu && fl {
            ("rectangle", 0)
        } else if fu && dl >= 0.2 {
            ("ascending_triangle", 1)
        } else if fl && du <= -0.2 {
            ("descending_triangle", -1)
        } else if du < -0.12 && dl > 0.12 {
            ("symmetrical_triangle", 0)
        } else if du > 0.12 && dl < -0.12 {
            ("broadening", 0)
        } else if du > 0.12 && dl > 0.12 && narrow {
            ("rising_wedge", -1)
        } else if du < -0.12 && dl < -0.12 && narrow {
            ("falling_wedge", 1)
        } else {
            continue;
        };
        let (low, high) = if p[n - 1].kind > 0 { (p[n - 2].p, p[n - 1].p) } else { (p[n - 1].p, p[n - 2].p) };
        let mut q = Pattern::new(name, dir, k, numbered(p), t, last - first, Mode::Band { up, lo, low, high });
        if wb < wa && name != "rectangle" {
            let apex = wb / (lo.m - up.m);
            q.end = q.end.min(last.saturating_add((0.75 * apex) as i64));
            if q.end < t {
                continue;
            }
        }
        q.size = w;
        q.lines.push(("upper", first, up));
        q.lines.push(("lower", first, lo));
        out.push(q);
        return;
    }
}

fn levels(sw: &[Swing], k: u8, t: i64, atr: f64, out: &mut Vec<Pattern>) {
    let n = sw.len();
    if n < 4 {
        return;
    }
    let (s, prev) = (sw[n - 1], sw[n - 2]);
    let tol = 0.25 * f64::from(k) * atr;
    let swing = (s.p - prev.p).abs();
    let (dir, d) = (s.kind, f64::from(s.kind)); // the way a break of the level goes
    let near: Vec<Swing> = sw[n.saturating_sub(LEVEL_LOOK)..].iter().filter(|q| (q.p - s.p).abs() <= tol).copied().collect();
    if near.len() >= 3 {
        let lo = near.iter().map(|q| q.p).fold(f64::INFINITY, f64::min);
        let hi = near.iter().map(|q| q.p).fold(f64::NEG_INFINITY, f64::max);
        let (far, close) = if dir > 0 { (hi, lo) } else { (lo, hi) };
        let span = s.i - near[0].i;
        let mut q = Pattern::new("level_break", dir, k, numbered(&near), t, span, Mode::Price(far));
        (q.size, q.back, q.zone) = (swing, 0.5 * swing, Some([lo, hi]));
        out.push(q);
        let mut q = Pattern::new("level_bounce", -dir, k, numbered(&near), t, span, Mode::Now(close));
        (q.end, q.inv, q.target, q.zone) = (t, Some(far), Some(prev.p), Some([lo, hi]));
        out.push(q);
    }
    let mut same: Vec<Swing> = sw.iter().rev().filter(|q| q.kind == s.kind).take(TREND_LOOK).copied().collect();
    same.reverse();
    for a in 0..same.len().saturating_sub(2) {
        let f = same[a];
        if d * (s.p - f.p) >= 0.0 {
            continue; // lows have to rise, highs to fall
        }
        let g = Line::through(&f, &s);
        let mut touch = vec![f];
        let mut ok = true;
        for q in &same[a + 1..same.len() - 1] {
            let off = d * (q.p - g.at(q.i as f64));
            if off > tol {
                ok = false;
            } else if off >= -tol {
                touch.push(*q);
            }
        }
        if !ok || touch.len() < 2 {
            continue;
        }
        touch.push(s);
        let span = s.i - f.i;
        let mut q = Pattern::new("trend_break", dir, k, numbered(&touch), t, span, Mode::Line(g));
        (q.size, q.back) = (swing, 0.5 * swing);
        q.lines.push(("trend", f.i, g));
        out.push(q);
        let mut q = Pattern::new("trend_bounce", -dir, k, numbered(&touch), t, span, Mode::Now(g.at(t as f64)));
        (q.end, q.inv, q.target) = (t, Some(s.p), Some(prev.p));
        q.lines.push(("trend", f.i, g));
        out.push(q);
        return;
    }
}

/// The newest turning point is C, a high for a pattern that points up.
fn harmonic(sw: &[Swing], dir: i8, k: u8, t: i64, out: &mut Vec<Pattern>) {
    let Some(abc @ [a, b, c]) = tail::<3>(sw) else { return };
    let d = f64::from(dir);
    let (va, vb, vc) = (d * a.p, d * b.p, d * c.p);
    let (ab, bc) = (va - vb, vc - vb);
    if ab <= 0.0 || bc <= 0.0 {
        return;
    }
    let rc = bc / ab;
    let mut add = |name, p: &[Swing], labels: &[&'static str], centre: f64, half: f64, inv: f64, to: f64| {
        let (z0, z1) = (d * (centre - half), d * (centre + half));
        let mode = Mode::Zone { reference: d * to, cap: c.p, ext: f64::NAN };
        let mut q = Pattern::new(name, dir, k, pts(p, labels), t, c.i - p[0].i, mode);
        (q.inv, q.zone) = (Some(d * inv), Some([z0.min(z1), z0.max(z1)]));
        out.push(q);
    };
    let retraced = (0.332..=0.936).contains(&rc);
    if retraced {
        add("abcd", abc, &["A", "B", "C"], vc - ab, 0.05 * ab, vc - 1.272 * ab, va);
    }
    let Some(p @ [x, ..]) = tail::<4>(sw) else { return };
    let vx = d * x.p;
    let xa = va - vx;
    if xa <= 0.0 {
        return;
    }
    let rb = ab / xa;
    let labels = &["X", "A", "B", "C"];
    if retraced {
        for (name, b0, b1, r, p0, p1) in HARMONIC {
            if (b0..=b1).contains(&rb) {
                let cen = va - r * xa;
                let proj = (vc - cen) / bc;
                if p0 - PROJ_TOL <= proj && proj <= p1 + PROJ_TOL {
                    add(name, p, labels, cen, 0.05 * xa, if r < 1.0 { vx } else { cen - 0.15 * xa }, va);
                }
            }
        }
    }
    if (0.382..=0.886).contains(&rb) && (1.08..=1.668).contains(&rc) {
        let cen = va - 1.008 * xa;
        let proj = (vc - cen) / bc;
        if (1.618 - PROJ_TOL..=2.24 + PROJ_TOL).contains(&proj) {
            add("shark", p, labels, cen, 0.122 * xa, va - 1.28 * xa, va);
        }
    }
    let xc = vc - vx;
    if (0.352..=0.648).contains(&rb) && (1.222..=1.464).contains(&(xc / xa)) {
        add("cypher", p, labels, vc - 0.786 * xc, 0.05 * xa, vx, vc);
    }
}

fn valid(b: &Ohlc) -> bool {
    b.open.is_finite()
        && b.high.is_finite()
        && b.low.is_finite()
        && b.close.is_finite()
        && b.high >= b.open.max(b.close)
        && b.low <= b.open.min(b.close)
}

/// Bars without four finite prices or with an impossible range are left out; nothing is copied when all are good.
pub(super) fn clean(bars: &[Ohlc]) -> Cow<'_, [Ohlc]> {
    if bars.iter().all(valid) {
        Cow::Borrowed(bars)
    } else {
        Cow::Owned(bars.iter().filter(|b| valid(b)).copied().collect())
    }
}

/// Every pattern on clean bars, by the bar it became known.
pub(super) fn run(bars: &[Ohlc]) -> Vec<Pattern> {
    let mut out: Vec<Pattern> = Vec::new();
    if bars.len() < MIN_BARS {
        return out;
    }
    let mut scales = SCALES.map(Swings::new);
    let mut forming: Vec<Pattern> = Vec::new();
    let mut open: Vec<Pattern> = Vec::new();
    let mut new: Vec<Pattern> = Vec::new();
    // Triggered patterns leave `forming` for `open` and take their place in the result by `rank`.
    let mut ranks: Vec<usize> = Vec::new();
    let mut open_ranks: Vec<usize> = Vec::new();
    let mut rank = 0;
    let mut atr = 0.0;
    for (i, b) in bars.iter().enumerate() {
        let t = i as i64;
        let tr = if i == 0 {
            b.high - b.low
        } else {
            let pc = bars[i - 1].close;
            b.high.max(pc) - b.low.min(pc)
        };
        if i < ATR_N {
            atr += tr;
            if i < ATR_N - 1 {
                continue;
            }
            atr /= ATR_N as f64;
        } else {
            atr += (tr - atr) / ATR_N as f64;
        }
        let before = &bars[i - 1];
        let mut q = 0;
        while q < open.len() {
            open[q].follow(t, b.high, b.low);
            if open[q].state == State::Triggered {
                q += 1;
            } else {
                out.push(open.remove(q));
                ranks.push(open_ranks.remove(q));
            }
        }
        for p in &mut forming {
            p.forming(t, b, before);
        }
        for z in &mut scales {
            if !z.step(t, b.high, b.low, atr) {
                continue;
            }
            let (sw, k) = (z.sw.as_slice(), z.k as u8);
            let dir = -sw[sw.len() - 1].kind;
            reversals(sw, dir, k, t, &mut new);
            cup(sw, dir, k, t, bars, &mut new);
            if dir > 0 {
                contraction(sw, k, t, &mut new);
            }
            if !flag(sw, dir, k, t, &mut new) {
                bands(sw, k, t, &mut new);
            }
            levels(sw, k, t, atr, &mut new);
            harmonic(sw, -dir, k, t, &mut new);
        }
        let m = &bars[i - 2];
        if before.high <= m.high && before.low >= m.low && b.high > before.high && b.low < before.low {
            let corners = vec![(t - 2, m.high, "1"), (t - 1, before.high, "2"), (t, b.high, "3"), (t, b.low, "4")];
            let mut p = Pattern::new("pop_gun", 0, 0, corners, t, MIN_LIFE, Mode::Either);
            (p.end, p.size, p.zone) = (t + POP_LIFE, b.high - b.low, Some([b.low, b.high]));
            new.push(p);
        }
        for mut p in new.drain(..) {
            p.forming(t, b, before);
            for q in &mut forming {
                if q.state == State::Forming && q.name == p.name && q.dir0 == p.dir0 && q.scale == p.scale {
                    q.state = State::Replaced;
                }
            }
            forming.push(p);
        }
        let mut q = 0;
        while q < forming.len() {
            match forming[q].state {
                State::Forming => q += 1,
                State::Replaced => {
                    forming.remove(q);
                }
                State::Triggered => {
                    open.push(forming.remove(q));
                    open_ranks.push(rank);
                    rank += 1;
                }
                _ => {
                    out.push(forming.remove(q));
                    ranks.push(rank);
                    rank += 1;
                }
            }
        }
    }
    out.append(&mut open);
    ranks.append(&mut open_ranks);
    ranks.extend(rank..rank + forming.len());
    out.append(&mut forming);
    let mut order: Vec<(i64, usize, Pattern)> = out.into_iter().zip(ranks).map(|(p, r)| (p.known, r, p)).collect();
    order.sort_by_key(|x| (x.0, x.1));
    order.into_iter().map(|x| x.2).collect()
}

/// The living patterns of a market's closed candles (oldest first) and its newest ended ones.
pub fn scan(bars: &[Ohlc], params: &ChartParams) -> Scan {
    let bars = clean(bars);
    let n = bars.len();
    let mut pats: Vec<(usize, Pattern)> = run(&bars).into_iter().enumerate().collect();
    let mut over: Vec<(i64, usize)> = pats.iter().filter(|(_, p)| p.t_end >= 0).map(|(i, p)| (p.t_end, *i)).collect();
    over.sort_unstable();
    over.truncate(over.len().saturating_sub(params.ended));
    pats.retain(|(i, p)| p.t_end < 0 || over.binary_search(&(p.t_end, *i)).is_err());
    let step = if n > 1 { (bars[n - 1].ts - bars[0].ts) as f64 / (n - 1) as f64 } else { 0.0 };
    Scan {
        v: VERSION,
        bars: n,
        last_ts: bars.last().map(|b| b.ts),
        patterns: pats.into_iter().map(|(_, p)| present(p, &bars, step, params)).collect(),
    }
}

fn present(p: Pattern, bars: &[Ohlc], step: f64, params: &ChartParams) -> ChartPattern {
    let last = bars.len() as i64 - 1;
    let at = |i: i64| {
        if i <= last {
            bars[i as usize].ts
        } else {
            bars[last as usize].ts + ((i - last) as f64 * step).floor() as i64
        }
    };
    let fired = p.t_trig >= 0;
    let upto = if fired {
        p.t_trig
    } else if p.t_end >= 0 {
        p.t_end
    } else {
        last
    };
    let (price, invalid, target) = p.now(last);
    let first = p.points[0].0;
    let level = |role, v| Segment { role, ts0: at(first), p0: v, ts1: at(upto), p1: v };
    let lines = match (p.mode, p.zone) {
        (Mode::Either, Some(z)) => vec![level("upper", z[1]), level("lower", z[0])],
        (Mode::Price(v), _) => vec![level("trigger", v)],
        _ => (p.lines.iter())
            .map(|&(role, i, g)| Segment { role, ts0: at(i), p0: g.at(i as f64), ts1: at(upto), p1: g.at(upto as f64) })
            .collect(),
    };
    let dir = if fired { p.dir } else { p.dir0 };
    ChartPattern {
        id: format!("{}:{}:{}:{}", p.name, p.dir0, p.scale, at(first)),
        name: p.name,
        dir,
        scale: p.scale,
        state: p.state,
        points: p.points.iter().map(|&(i, price, label)| Point { ts: at(i), price, label }).collect(),
        lines,
        zone: if matches!(p.mode, Mode::Either) { None } else { p.zone },
        known_ts: at(p.known),
        trigger: Trigger { price, ts: fired.then(|| at(p.t_trig)), close: fired.then_some(p.c_trig) },
        invalid,
        target,
        expires_ts: at(if fired { p.t_trig + p.life } else { p.end }),
        end_ts: (p.t_end >= 0).then(|| at(p.t_end)),
        stats: stats_for(p.name, dir, params.market, params.tf),
    }
}
