"""Classic chart patterns from confirmed turning points, one causal pass over the bars.

This is the reference; `crates/pythia-core/src/engine/chart_patterns.rs` is a line by line port and
`export_fixture.py` keeps the two equal. The code is scalar on purpose: the same operations in the same
order give the same doubles in both languages.

Swings. `A` is Wilder's average true range (14). While a leg rises, its highest high is only a candidate; it
becomes a turning point on the bar whose low lies `scale` x A below it (`known`). Lows are the mirror, so
highs and lows alternate. Two scales, 2 and 4, run side by side.

Shapes are looked for on the bar that confirms a turning point, from confirmed turning points only. Each
pattern has corner points, a trigger (a price or a sloped line), an invalidation, a target and an expiry.
The signal is the bar whose CLOSE passes the trigger; the earliest entry is the next open. Up and down
versions are one definition on signed prices (d = +1 as written below, -1 with every price negated).

Definitions, h the pattern's height, all tolerances relative to a height or to A (so nothing depends on the
price level). H and L are turning points in time order, the last one is the newest.

  double bottom      H0 L1 H1 L2: lows within 0.15 h, H0 at least as high as H1. Trigger H1, invalid the lower
                     low, target H1 + h. Double top the mirror, as for every pair below.
  dragon             the same four points with a small hump: (H1 - L1) 33 to 55 % of (H0 - L1), lows within
                     10 % of it. Trigger the falling line H0-H1, target H1 + 0.27 (H1 - L2).
  triple bottom      three lows within 0.15 h, the two highs within 0.35 h, H0 above both. Trigger the higher high.
  inverse head and shoulders   L1 L2 L3 under the neckline H1-H2: shoulders 20 to 80 % of the head's depth and
                     within 30 % of it of each other, |H1 - H2| at most 40 %, the two halves within 1:3 in time.
                     Trigger the neckline, invalid the right shoulder, target the neckline + the head's depth.
  two lines          a least squares line through the highs and one through the lows of the last 6 (else 5)
                     turning points, every one within 0.1 w of its line, w the larger width. By how far each line
                     moves over the pattern, in w: flat within 0.12, clearly sloped from 0.2.
                     rectangle (both flat), ascending triangle (flat top, rising lows), descending triangle,
                     symmetrical triangle (falling highs, rising lows), broadening range (the opposite), rising and
                     falling wedge (both the same way, narrowing to 70 % or less). Trigger the line in the textbook
                     direction (rectangle, symmetrical and broadening: either), target the line + w, invalid the
                     last turning point on the other side; the break of the other line fails a directed one.
                     A narrowing pattern expires at 75 % of the way to its apex.
  flag, pennant      a pole L0-H1, then H1 L1 H2 L2 giving back at most half of it, no wider than half of it, the
                     highs not rising, and the pole not longer in time than the rest. Lines parallel within 0.35 w:
                     flag; narrowing to 65 % or less: pennant. Trigger the upper line, target the line + the pole.
  cup with handle    rims within 0.15 h, nothing between them closer than 0.1 h to the lower one, at least 20
                     bars, 60 % of its closes in the lower half (a V has 50 %), an advance of at least h before it, a
                     handle that gives back at most half. Trigger the right rim, invalid the handle's low.
  volatility contraction (up only)   three pullbacks, each at most 75 % of the one before, highs within 25 %
                     of the first pullback, an advance of at least the first pullback before. Trigger the last high,
                     target + the first pullback.
  level              three or more of the last 12 turning points within 0.25 x scale x A of the newest. Bounce:
                     signal at once, away from the level, invalid beyond it, target the turning point before.
                     Break: a close beyond all touches, target one swing further, invalid half a swing back.
  trend line         three or more lows on a rising line (highs on a falling one) within the same tolerance, no
                     low between them beyond it. Bounce and break as for a level.
  harmonic X A B C D ratios b = AB/XA, c = BC/AB and the zone for D; see HARMONIC. Trigger: the price has been
                     in the zone and a bar closes beyond the bar before it. Invalid X (or 0.15 XA beyond the zone's
                     centre when D lies beyond X), target 38.2 % of the way back to A (cypher: to C).
  pop gun            an inside bar, then a bar outside that one. Trigger a close beyond the outside bar within 5
                     bars, invalid its other end, target its range again.

A pattern lives for its own length in bars after it is known, at least 10, at most 60; a triggered one is
followed as long. Only the newest forming pattern of a name, direction and scale is kept. A bar without four
finite prices or with an impossible range is skipped as if it were not there.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

ATR_N = 14
SCALES = (2.0, 4.0)
MIN_LIFE, MAX_LIFE = 10, 60
POP_LIFE = 5
MIN_BARS = 60
KEEP = 16                 # turning points kept per scale
LEVEL_LOOK = 12
TREND_LOOK = 5

DIRECTED = {"double_bottom": 1, "double_top": -1, "triple_bottom": 1, "triple_top": -1,
            "inverse_head_shoulders": 1, "head_shoulders": -1, "ascending_triangle": 1, "descending_triangle": -1,
            "falling_wedge": 1, "rising_wedge": -1, "cup_handle": 1, "inverse_cup_handle": -1,
            "volatility_contraction": 1}
EITHER = ("dragon", "symmetrical_triangle", "rectangle", "broadening", "flag", "pennant", "level_break",
          "level_bounce", "trend_break", "trend_bounce", "abcd", "gartley", "bat", "butterfly", "crab", "shark",
          "cypher", "pop_gun")
SIGNALS = tuple((n, d) for n, d in DIRECTED.items()) + tuple((n, d) for n in EITHER for d in (1, -1))
NAMES = tuple(DIRECTED) + EITHER

# name: b range, zone of D as a share of XA below A (centre), range of CD/BC, tolerance already inside b
HARMONIC = (
    ("gartley", 0.568, 0.668, 0.786, 1.13, 1.618),
    ("bat", 0.352, 0.53, 0.886, 1.618, 2.618),
    ("butterfly", 0.736, 0.836, 1.27, 1.618, 2.618),
    ("crab", 0.352, 0.648, 1.618, 2.0, 3.618),
    ("crab", 0.836, 0.936, 1.618, 2.0, 3.618),
)
PROJ_TOL = 0.15


@dataclass
class Swing:
    i: int
    p: float
    kind: int             # +1 a high, -1 a low
    known: int


@dataclass
class Line:
    x: float
    y: float
    m: float

    def at(self, t: float) -> float:
        return self.y + self.m * (t - self.x)


@dataclass
class Pattern:
    name: str
    dir0: int             # the direction before the break (0: either)
    scale: int
    points: list          # (bar, price, label)
    known: int
    end: int              # last bar on which the trigger counts
    life: int             # bars it is followed after the trigger
    mode: str             # "price", "line", "band", "zone", "now"
    dir: int = 0
    trig: float = 0.0     # mode price: the level
    up: Line | None = None
    lo: Line | None = None
    line: Line | None = None
    inv: float | None = None
    target: float | None = None
    size: float = 0.0     # what the target adds to the trigger
    back: float = 0.0     # for breaks of a level or line: the invalidation's distance
    zone: tuple | None = None
    ref: float = 0.0      # harmonic: the point the target is measured to
    cap: float = 0.0      # harmonic: the price of C
    ext: float = math.nan  # harmonic: the furthest price since the zone was touched
    other: tuple = ()     # band: the last low and the last high
    state: str = "forming"
    t_trig: int = -1
    p_trig: float = 0.0   # the trigger's price on the trigger bar
    c_trig: float = 0.0
    t_end: int = -1
    lines: list = field(default_factory=list)      # (role, x0, Line)


def _line(a: Swing, b: Swing) -> Line:
    return Line(float(a.i), a.p, (b.p - a.p) / float(b.i - a.i))


def _fit(pts: list) -> Line:
    n = float(len(pts))
    mx = my = 0.0
    for s in pts:
        mx += float(s.i)
        my += s.p
    mx /= n
    my /= n
    sxy = sxx = 0.0
    for s in pts:
        dx = float(s.i) - mx
        sxy += dx * (s.p - my)
        sxx += dx * dx
    return Line(mx, my, sxy / sxx)


def _life(span: int) -> int:
    return max(MIN_LIFE, min(MAX_LIFE, span))


class _Scale:
    """The turning points of one scale, bar by bar."""

    def __init__(self, k: float):
        self.k = k
        self.dir = 0
        self.ext_i = self.opp_i = -1
        self.ext = self.opp = 0.0
        self.sw: list[Swing] = []

    def step(self, t: int, h: float, l: float, atr: float) -> bool:
        th = self.k * atr
        if self.dir == 0:
            if self.ext_i < 0:
                self.ext_i = self.opp_i = t
                self.ext, self.opp = h, l
                return False
            hit = 0
            if th > 0.0:
                if self.ext - l >= th:
                    hit = 1
                elif h - self.opp >= th:
                    hit = -1
            if hit == 1:
                self.sw.append(Swing(self.ext_i, self.ext, 1, t))
                self.dir, self.ext_i, self.ext, self.opp_i = -1, t, l, -1
                return True
            if hit == -1:
                self.sw.append(Swing(self.opp_i, self.opp, -1, t))
                self.dir, self.ext_i, self.ext, self.opp_i = 1, t, h, -1
                return True
            if h > self.ext:
                self.ext_i, self.ext = t, h
            if l < self.opp:
                self.opp_i, self.opp = t, l
            return False
        d = self.dir
        far, near = (h, l) if d > 0 else (l, h)
        if d * far > d * self.ext:
            self.ext_i, self.ext, self.opp_i = t, far, -1
            return False
        if self.opp_i < 0 or d * near < d * self.opp:
            self.opp_i, self.opp = t, near
        if th > 0.0 and d * (self.ext - near) >= th:
            self.sw.append(Swing(self.ext_i, self.ext, d, t))
            if len(self.sw) > KEEP:
                del self.sw[0]
            self.dir, self.ext_i, self.ext, self.opp_i = -d, self.opp_i, self.opp, -1
            return True
        return False


# ---------------------------------------------------------------- shapes on the newest turning point

def _pts(sw: list, labels: str) -> list:
    return [(s.i, s.p, x) for s, x in zip(sw, labels.split())]


def _reversals(sw: list, d: int, k: int, t: int, out: list) -> None:
    """The newest turning point is a low (d = +1; mirrored a high)."""
    if len(sw) >= 4:
        a, b, c, e = sw[-4:]
        va, vb, vc, ve = d * a.p, d * b.p, d * c.p, d * e.p
        low = min(vb, ve)
        h = vc - low
        span = e.i - b.i
        if h > 0.0 and span >= 8:
            if abs(vb - ve) <= 0.15 * h and va >= vc:
                out.append(Pattern("double_bottom" if d > 0 else "double_top", d, k, _pts([a, b, c, e], "0 1 2 3"), t,
                                   t + _life(span), _life(span), "price", d, trig=c.p, inv=d * low, size=h))
            leg = va - vb
            if leg > 0.0 and 0.33 <= (vc - vb) / leg <= 0.55 and abs(vb - ve) <= 0.1 * leg:
                ln = _line(a, c)
                out.append(Pattern("dragon", d, k, _pts([a, b, c, e], "head foot hump foot"), t, t + _life(span),
                                   _life(span), "line", d, line=ln, inv=d * low,
                                   target=d * (vc + 0.27 * (vc - ve)), lines=[("trend", a.i, ln)]))
    if len(sw) >= 6:
        a, l1, h1, l2, h2, l3 = sw[-6:]
        va, v1, w1, v2, w2, v3 = (d * s.p for s in (a, l1, h1, l2, h2, l3))
        low = min(v1, v2, v3)
        top = max(w1, w2)
        h = top - low
        span = l3.i - l1.i
        if h > 0.0 and max(v1, v2, v3) - low <= 0.15 * h and abs(w1 - w2) <= 0.35 * h and va >= top:
            out.append(Pattern("triple_bottom" if d > 0 else "triple_top", d, k,
                               _pts([a, l1, h1, l2, h2, l3], "0 1 2 3 4 5"), t, t + _life(span), _life(span), "price", d,
                               trig=d * top, inv=d * low, size=h))
        nl = _line(h1, h2)
        head = d * nl.at(float(l2.i)) - v2
        ls = d * nl.at(float(l1.i)) - v1
        rs = d * nl.at(float(l3.i)) - v3
        x, y = l2.i - l1.i, l3.i - l2.i
        if (head > 0.0 and 0.2 * head <= ls <= 0.8 * head and 0.2 * head <= rs <= 0.8 * head
                and abs(ls - rs) <= 0.3 * head and abs(w1 - w2) <= 0.4 * head and x <= 3 * y and y <= 3 * x
                and va >= d * nl.at(float(a.i))):
            out.append(Pattern("inverse_head_shoulders" if d > 0 else "head_shoulders", d, k,
                               _pts([a, l1, h1, l2, h2, l3], "0 LS N1 H N2 RS"), t, t + _life(span), _life(span), "line",
                               d, line=nl, inv=l3.p, size=head, lines=[("neckline", h1.i, nl)]))


def _cup(sw: list, d: int, k: int, t: int, c: list, out: list) -> None:
    n = len(sw)
    if n < 5:
        return
    e, r = sw[-1], sw[-2]
    ve, vr = d * e.p, d * r.p
    bottom = math.inf
    inner = -math.inf
    j = n - 4
    while j >= 1:
        rim = sw[j]
        vl = d * rim.p
        bottom = min(bottom, d * sw[j + 1].p)
        if j + 2 < n - 2:
            inner = max(inner, d * sw[j + 2].p)
        h = vr - bottom
        bars = r.i - rim.i
        if (h > 0.0 and abs(vl - vr) <= 0.15 * h and inner <= min(vl, vr) - 0.1 * h and bars >= 20
                and vr - ve <= 0.5 * h and e.i - r.i <= bars):
            before = d * sw[j - 1].p
            if j >= 3:
                before = min(before, d * sw[j - 3].p)
            half = bottom + 0.5 * h
            cnt = 0
            for q in range(rim.i, r.i + 1):
                if d * c[q] <= half:
                    cnt += 1
            if vl - before >= h and float(cnt) >= 0.6 * float(bars + 1):
                low = sw[j + 1]
                for q in range(j + 3, n - 2, 2):
                    if d * sw[q].p < d * low.p:
                        low = sw[q]
                span = e.i - rim.i
                out.append(Pattern("cup_handle" if d > 0 else "inverse_cup_handle", d, k,
                                   _pts([rim, low, r, e], "rim cup rim handle"), t, t + _life(span), _life(span), "price",
                                   d, trig=r.p, inv=e.p, size=h))
                return
        j -= 2


def _contraction(sw: list, k: int, t: int, out: list) -> None:
    if len(sw) < 7:
        return
    z, h1, l1, h2, l2, h3, l3 = sw[-7:]
    d1, d2, d3 = h1.p - l1.p, h2.p - l2.p, h3.p - l3.p
    if (d2 <= 0.75 * d1 and d3 <= 0.75 * d2 and max(h1.p, h2.p, h3.p) - min(h1.p, h2.p, h3.p) <= 0.25 * d1
            and h1.p - z.p >= d1):
        span = l3.i - h1.i
        out.append(Pattern("volatility_contraction", 1, k, _pts([h1, l1, h2, l2, h3, l3], "1 2 3 4 5 6"), t,
                           t + _life(span), _life(span), "price", 1, trig=h3.p, inv=l3.p, size=d1))


def _flag(sw: list, d: int, k: int, t: int, out: list) -> bool:
    if len(sw) < 5:
        return False
    z, h1, l1, h2, l2 = sw[-5:]
    up, lo = _line(h1, h2), _line(l1, l2)
    x0, x1 = float(h1.i), float(l2.i)
    wa = d * (up.at(x0) - lo.at(x0))
    wb = d * (up.at(x1) - lo.at(x1))
    if wa <= 0.0 or wb <= 0.0:
        return False
    w = max(wa, wb)
    pole = d * (h1.p - z.p)
    low = min(d * l1.p, d * l2.p)
    du = d * (up.at(x1) - up.at(x0)) / w
    dl = d * (lo.at(x1) - lo.at(x0)) / w
    span = l2.i - h1.i
    if not (pole >= 2.0 * w and d * h1.p - low <= 0.5 * pole and du <= 0.12 and h1.i - z.i <= span):
        return False
    if wb <= 0.65 * wa and du < 0.0:
        name = "pennant"
    elif abs(du - dl) <= 0.35:
        name = "flag"
    else:
        return False
    out.append(Pattern(name, d, k, _pts([z, h1, l1, h2, l2], "pole 1 2 3 4"), t, t + _life(span), _life(span), "line", d,
                       line=up, inv=d * low, size=pole,
                       lines=[("upper" if d > 0 else "lower", h1.i, up), ("lower" if d > 0 else "upper", h1.i, lo)]))
    return True


def _bands(sw: list, k: int, t: int, out: list) -> None:
    for n in (6, 5):
        if len(sw) < n:
            continue
        p = sw[-n:]
        hi = [s for s in p if s.kind > 0]
        lw = [s for s in p if s.kind < 0]
        up, lo = _fit(hi), _fit(lw)
        x0, x1 = float(p[0].i), float(p[-1].i)
        wa, wb = up.at(x0) - lo.at(x0), up.at(x1) - lo.at(x1)
        if wa <= 0.0 or wb <= 0.0:
            continue
        w = max(wa, wb)
        ok = True
        for s in hi:
            if abs(s.p - up.at(float(s.i))) > 0.1 * w:
                ok = False
        for s in lw:
            if abs(s.p - lo.at(float(s.i))) > 0.1 * w:
                ok = False
        if not ok:
            continue
        du, dl = (up.at(x1) - up.at(x0)) / w, (lo.at(x1) - lo.at(x0)) / w
        fu, fl = abs(du) <= 0.12, abs(dl) <= 0.12
        name, d = "", 0
        if fu and fl:
            name = "rectangle"
        elif fu and dl >= 0.2:
            name, d = "ascending_triangle", 1
        elif fl and du <= -0.2:
            name, d = "descending_triangle", -1
        elif du < -0.12 and dl > 0.12:
            name = "symmetrical_triangle"
        elif du > 0.12 and dl < -0.12:
            name = "broadening"
        elif du > 0.12 and dl > 0.12 and wb <= 0.7 * wa:
            name, d = "rising_wedge", -1
        elif du < -0.12 and dl < -0.12 and wb <= 0.7 * wa:
            name, d = "falling_wedge", 1
        if not name:
            continue
        span = p[-1].i - p[0].i
        end = t + _life(span)
        if wb < wa and name != "rectangle":
            apex = wb / (lo.m - up.m)
            end = min(end, p[-1].i + int(0.75 * apex))
            if end < t:
                continue
        out.append(Pattern(name, d, k, _pts(p, "1 2 3 4 5 6"), t, end, _life(span), "band", d, up=up, lo=lo, size=w,
                           other=(lw[-1].p, hi[-1].p), lines=[("upper", p[0].i, up), ("lower", p[0].i, lo)]))
        return


def _levels(sw: list, k: int, t: int, atr: float, c: float, out: list) -> None:
    s = sw[-1]
    if len(sw) < 4:
        return
    prev = sw[-2]
    tol = 0.25 * float(k) * atr
    swing = abs(s.p - prev.p)
    look = sw[-LEVEL_LOOK:]
    near = [q for q in look if abs(q.p - s.p) <= tol]
    d = s.kind                                            # the way a break of the level goes
    if len(near) >= 3:
        lo = min(q.p for q in near)
        hi = max(q.p for q in near)
        far, close = (hi, lo) if d > 0 else (lo, hi)
        pts = [(q.i, q.p, str(j + 1)) for j, q in enumerate(near)]
        span = s.i - near[0].i
        out.append(Pattern("level_break", d, k, pts, t, t + _life(span), _life(span), "price", d, trig=far, size=swing,
                           back=0.5 * swing, zone=(lo, hi)))
        out.append(Pattern("level_bounce", -d, k, pts, t, t, _life(span), "now", -d, trig=close, inv=far, target=prev.p,
                           zone=(lo, hi)))
    same = [q for q in sw if q.kind == s.kind][-TREND_LOOK:]
    if len(same) < 3:
        return
    for a in range(len(same) - 2):
        f = same[a]
        if d * (s.p - f.p) >= 0.0:                         # lows have to rise, highs to fall
            continue
        ln = _line(f, s)
        touch = [f]
        ok = True
        for q in same[a + 1:-1]:
            off = d * (q.p - ln.at(float(q.i)))
            if off > tol:
                ok = False
            elif off >= -tol:
                touch.append(q)
        if not ok or len(touch) < 2:
            continue
        touch.append(s)
        pts = [(q.i, q.p, str(j + 1)) for j, q in enumerate(touch)]
        span = s.i - f.i
        out.append(Pattern("trend_break", d, k, pts, t, t + _life(span), _life(span), "line", d, line=ln, size=swing,
                           back=0.5 * swing, lines=[("trend", f.i, ln)]))
        out.append(Pattern("trend_bounce", -d, k, pts, t, t, _life(span), "now", -d, trig=ln.at(float(t)), inv=s.p,
                           target=prev.p, lines=[("trend", f.i, ln)]))
        return


def _harmonic(sw: list, d: int, k: int, t: int, out: list) -> None:
    """The newest turning point is C, a high for a pattern that points up."""
    if len(sw) < 3:
        return
    a, b, c = sw[-3:]
    va, vb, vc = d * a.p, d * b.p, d * c.p
    ab, bc = va - vb, vc - vb
    if ab <= 0.0 or bc <= 0.0:
        return
    rc = bc / ab

    def add(name, pts, labels, centre, half, inv, ref, first):
        life = _life(c.i - first.i)
        z0, z1 = d * (centre - half), d * (centre + half)
        out.append(Pattern(name, d, k, _pts(pts, labels), t, t + life, life, "zone", d, inv=d * inv,
                           zone=(min(z0, z1), max(z0, z1)), ref=d * ref, cap=c.p))

    if 0.332 <= rc <= 0.936:
        add("abcd", [a, b, c], "A B C", vc - ab, 0.05 * ab, vc - 1.272 * ab, va, a)
    if len(sw) < 4:
        return
    x = sw[-4]
    vx = d * x.p
    xa = va - vx
    if xa <= 0.0:
        return
    rb = ab / xa
    pts = [x, a, b, c]
    if 0.332 <= rc <= 0.936:
        for name, b0, b1, r, p0, p1 in HARMONIC:
            if b0 <= rb <= b1:
                cen = va - r * xa
                proj = (vc - cen) / bc
                if p0 - PROJ_TOL <= proj <= p1 + PROJ_TOL:
                    add(name, pts, "X A B C", cen, 0.05 * xa, vx if r < 1.0 else cen - 0.15 * xa, va, x)
    if 0.382 <= rb <= 0.886 and 1.08 <= rc <= 1.668:
        cen = va - 1.008 * xa
        proj = (vc - cen) / bc
        if 1.618 - PROJ_TOL <= proj <= 2.24 + PROJ_TOL:
            add("shark", pts, "X A B C", cen, 0.122 * xa, va - 1.28 * xa, va, x)
    xc = vc - vx
    if 0.352 <= rb <= 0.648 and 1.222 <= xc / xa <= 1.464:
        add("cypher", pts, "X A B C", vc - 0.786 * xc, 0.05 * xa, vx, vc, x)


# ---------------------------------------------------------------- a pattern's life

def _fire(p: Pattern, t: int, d: int, price: float, c: float) -> None:
    p.dir, p.t_trig, p.p_trig, p.c_trig = d, t, price, c
    if p.target is None:
        p.target = price + d * p.size
    if p.inv is None:
        p.inv = price - d * p.back
    # A close already at the target or beyond the invalidation is no trade any more.
    if d * (p.target - c) <= 0.0 or d * (c - p.inv) <= 0.0:
        p.state, p.t_trig, p.t_end = "expired", -1, t
    else:
        p.state = "triggered"


def _forming(p: Pattern, t: int, h: float, l: float, c: float, ph: float, pl: float) -> None:
    """One bar for a pattern that waits for its trigger (ph, pl: the bar before)."""
    d = p.dir0
    if p.mode == "now":
        _fire(p, t, d, p.trig, c)
        return
    x = float(t)
    if p.mode == "band":
        u, v = p.up.at(x), p.lo.at(x)
        s = 1 if c > u else -1 if c < v else 0
        if s != 0:
            if d != 0 and s != d:
                p.state, p.t_end = "failed", t
                return
            p.inv = p.other[0] if s > 0 else p.other[1]
            _fire(p, t, s, u if s > 0 else v, c)
            return
    elif p.mode == "zone":
        far, near = (l, h) if d > 0 else (h, l)
        edge = p.zone[1] if d > 0 else p.zone[0]
        if d * (far - p.inv) < 0.0:
            p.state, p.t_end = "failed", t
            return
        if d * (far - edge) <= 0.0:
            if math.isnan(p.ext) or d * (far - p.ext) < 0.0:
                p.ext = far
        elif math.isnan(p.ext) and d * (near - p.cap) > 0.0:
            p.state, p.t_end = "failed", t
            return
        if not math.isnan(p.ext):
            if d * (far - p.ext) < 0.0:
                p.ext = far
            before = ph if d > 0 else pl
            if d * (c - before) > 0.0:
                p.target = p.ext + 0.382 * (p.ref - p.ext)
                _fire(p, t, d, before, c)
                return
    else:
        price = p.trig if p.mode == "price" else p.line.at(x)
        if p.inv is not None and d != 0 and d * (c - p.inv) < 0.0:
            p.state, p.t_end = "failed", t
            return
        if d == 0:                                          # pop gun: either end of the outside bar
            s = 1 if c > p.zone[1] else -1 if c < p.zone[0] else 0
            if s != 0:
                p.inv = p.zone[0] if s > 0 else p.zone[1]
                _fire(p, t, s, p.zone[1] if s > 0 else p.zone[0], c)
                return
        elif d * (c - price) > 0.0:
            _fire(p, t, d, price, c)
            return
    if t >= p.end:
        p.state, p.t_end = "expired", t


def _follow(p: Pattern, t: int, h: float, l: float) -> None:
    d = p.dir
    far, near = (l, h) if d > 0 else (h, l)
    if d * (far - p.inv) <= 0.0:
        p.state, p.t_end = "stopped", t
    elif d * (near - p.target) >= 0.0:
        p.state, p.t_end = "target", t
    elif t >= p.t_trig + p.life:
        p.state, p.t_end = "expired", t


def valid(o: float, h: float, l: float, c: float) -> bool:
    return (math.isfinite(o) and math.isfinite(h) and math.isfinite(l) and math.isfinite(c)
            and h >= max(o, c) and l <= min(o, c))


def run(h: list, l: list, c: list) -> list[Pattern]:
    """Every pattern on valid bars, in the order they became known; indices into these bars. A forming pattern
    that a newer one of its name, direction and scale replaced is left out."""
    n = len(c)
    scales = [_Scale(k) for k in SCALES]
    forming: list[Pattern] = []
    open_: list[Pattern] = []
    done: list[Pattern] = []
    atr = 0.0
    for t in range(n):
        ht, lt, ct = h[t], l[t], c[t]
        if t == 0:
            tr = ht - lt
        else:
            pc = c[t - 1]
            tr = max(ht, pc) - min(lt, pc)
        if t < ATR_N:
            atr += tr
            if t < ATR_N - 1:
                continue
            atr /= float(ATR_N)
        else:
            atr += (tr - atr) / float(ATR_N)
        ph, pl = h[t - 1], l[t - 1]
        if open_:
            for p in open_:
                _follow(p, t, ht, lt)
            if any(p.state != "triggered" for p in open_):
                open_ = [p for p in open_ if p.state == "triggered"]
        moved = False
        for p in forming:
            _forming(p, t, ht, lt, ct, ph, pl)
            moved = moved or p.state != "forming"
        new: list[Pattern] = []
        for z in scales:
            if not z.step(t, ht, lt, atr):
                continue
            sw, k = z.sw, int(z.k)
            d = -sw[-1].kind
            _reversals(sw, d, k, t, new)
            _cup(sw, d, k, t, c, new)
            if d > 0:
                _contraction(sw, k, t, new)
            if not _flag(sw, d, k, t, new):
                _bands(sw, k, t, new)
            _levels(sw, k, t, atr, ct, new)
            _harmonic(sw, -d, k, t, new)
        a = t - 2
        if a >= 0 and ph <= h[a] and pl >= l[a] and ht > ph and lt < pl:
            new.append(Pattern("pop_gun", 0, 0, [(a, h[a], "1"), (t - 1, ph, "2"), (t, ht, "3"), (t, lt, "4")], t,
                               t + POP_LIFE, MIN_LIFE, "price", 0, size=ht - lt, zone=(lt, ht)))
        for p in new:
            _forming(p, t, ht, lt, ct, ph, pl)
            for q in forming:
                if q.state == "forming" and q.name == p.name and q.dir0 == p.dir0 and q.scale == p.scale:
                    q.state = "replaced"
                    moved = True
            forming.append(p)
            moved = moved or p.state != "forming"
        if moved:
            for p in forming:
                if p.state == "triggered":
                    open_.append(p)
                    done.append(p)
                elif p.state not in ("forming", "replaced"):
                    done.append(p)
            forming = [p for p in forming if p.state == "forming"]
    out = done + forming
    out.sort(key=lambda p: p.known)                        # stable: the order found on one bar stays
    return out


__all__ = ["ATR_N", "DIRECTED", "EITHER", "HARMONIC", "Line", "MIN_BARS", "NAMES", "Pattern", "SCALES", "SIGNALS",
           "Swing", "run", "valid"]
