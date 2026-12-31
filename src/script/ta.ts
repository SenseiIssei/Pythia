// The indicators a script can call. Each takes its numbers in once per candle
// and gives one number back. The formulas are the public textbook ones; where
// books differ, the one TradingView documents is used, so results agree.

import { Before, srcOf, type Num, type Run, type Src, type Value } from "./run";
import type { At } from "./parse";

const ok = (n: number) => n === n;
const whole = (n: number) => (n >= 1 ? Math.floor(n) : NaN);

/** Over the last `len` numbers: `f` gets the column and the range [from, to). */
export function over(r: Run, s: Src, len: Num, at: At, f: (v: Float64Array, from: number, to: number) => number): Num {
  return () => {
    const n = s.n();
    const l = whole(len());
    if (!(n >= l)) return NaN;
    r.spend(l, at);
    return f(s.v, n - l, n);
  };
}

const sum = (v: Float64Array, a: number, b: number) => {
  let t = 0;
  for (let i = a; i < b; i++) t += v[i];
  return t;
};
const mean = (v: Float64Array, a: number, b: number) => sum(v, a, b) / (b - a);
const spread = (v: Float64Array, a: number, b: number) => {
  const m = mean(v, a, b);
  let t = 0;
  for (let i = a; i < b; i++) t += (v[i] - m) ** 2;
  return t / (b - a);
};
const top = (v: Float64Array, a: number, b: number) => {
  let m = -Infinity;
  for (let i = a; i < b; i++) if (v[i] > m) m = v[i];
  return m;
};
const low = (v: Float64Array, a: number, b: number) => {
  let m = Infinity;
  for (let i = a; i < b; i++) if (v[i] < m) m = v[i];
  return m;
};
const weighted = (v: Float64Array, a: number, b: number) => {
  let t = 0;
  let w = 0;
  for (let i = a; i < b; i++) {
    t += v[i] * (i - a + 1);
    w += i - a + 1;
  }
  return t / w;
};
/** The straight line through the numbers, `back` steps before the newest. */
const fit = (v: Float64Array, a: number, b: number, back: number) => {
  const n = b - a;
  if (n < 2) return v[a];
  let xy = 0;
  const y = sum(v, a, b);
  const x = (n * (n - 1)) / 2;
  const xx = (n * (n - 1) * (2 * n - 1)) / 6;
  for (let i = a; i < b; i++) xy += (i - a) * v[i];
  const k = (n * xy - x * y) / (n * xx - x * x);
  return (y - k * x) / n + k * (n - 1 - back);
};
const sorted = (v: Float64Array, a: number, b: number) => v.slice(a, b).sort();

/** Smoothing that starts from the plain average of its first `len` numbers. */
function smooth(r: Run, s: Src, len: Num, at: At, share: (l: number) => number): Num {
  const e = r.col(at);
  const b = new Before();
  return () => {
    const n = s.n();
    const x = s.x();
    const l = whole(len());
    const p = b.of(r.i);
    const was = p < 0 ? NaN : e[p];
    let now = was;
    if (ok(was)) {
      if (ok(x)) now = was + share(l) * (x - was);
    } else if (n >= l) {
      r.spend(l, at);
      now = mean(s.v, n - l, n);
    }
    return (e[r.i] = now);
  };
}
export const ema = (r: Run, s: Src, len: Num, at: At) => smooth(r, s, len, at, (l) => 2 / (l + 1));
export const rma = (r: Run, s: Src, len: Num, at: At) => smooth(r, s, len, at, (l) => 1 / l);
export const sma = (r: Run, s: Src, len: Num, at: At) => over(r, s, len, at, mean);

/** The value a number had when it was last worked out. */
function last(r: Run, x: Num, at: At): () => [number, number] {
  const c = r.col(at);
  const b = new Before();
  return () => {
    const p = b.of(r.i);
    const now = x();
    c[r.i] = now;
    return [now, p < 0 ? NaN : c[p]];
  };
}
/** A number that goes on from its own last value. */
function onward(r: Run, at: At, step: (was: number) => number): Num {
  const c = r.col(at);
  const b = new Before();
  return () => {
    const p = b.of(r.i);
    return (c[r.i] = step(p < 0 ? NaN : c[p]));
  };
}

const trueRange = (r: Run, first: boolean): Num => () => {
  const { h, l, c } = r.s;
  const i = r.i;
  if (i === 0) return first ? h[0] - l[0] : NaN;
  return Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1]));
};
const atrOf = (r: Run, len: Num, at: At) => rma(r, srcOf(r, trueRange(r, true)), len, at);

type Kind = "src" | "num" | "bool";
interface Spec {
  /** Names of the values; `?` may be left out. */
  a: [string, Kind][];
  /** Takes the values in order; those left out are missing. */
  make: (r: Run, at: At, a: Arg[]) => () => Value;
  bool?: boolean;
  /** How many results it gives, when more than one. */
  many?: number;
}
export interface Arg {
  src: () => Src;
  num: Num;
  fixed: boolean;
  given: boolean;
}

const S: [string, Kind] = ["source", "src"];
const L: [string, Kind] = ["length", "num"];
const lengthOr = (a: Arg, n: number): Num => (a.given ? a.num : () => n);

const window = (f: (v: Float64Array, a: number, b: number) => number): Spec => ({ a: [S, L], make: (r, at, [s, l]) => over(r, s.src(), l.num, at, f) });

/** highest(20) and highest(high, 20) both work. */
const extreme = (up: boolean, bars: boolean): Spec => ({
  a: [S, ["length?", "num"]],
  make: (r, at, [s, l]) => {
    const col = up ? r.s.h : r.s.l;
    const src = l.given ? s.src() : srcOf(r, () => col[r.i], col);
    return over(r, src, l.given ? l.num : s.num, at, (v, a, b) => {
      const best = (up ? top : low)(v, a, b);
      if (!bars) return best;
      for (let i = b - 1; i >= a; i--) if (v[i] === best) return i - b + 1;
      return NaN;
    });
  },
});

const change = (rel: 0 | 1 | 2): Spec => ({
  a: [S, ["length?", "num"]],
  make: (_r, _at, [s, l]) => {
    const src = s.src();
    const len = lengthOr(l, 1);
    return () => {
      const n = src.n();
      const k = whole(len());
      if (!(n > k) || !ok(src.x())) return NaN;
      const was = src.v[n - 1 - k];
      const d = src.v[n - 1] - was;
      return rel ? (100 * d) / was : d;
    };
  },
});

const cross = (dir: 0 | 1 | -1): Spec => ({
  a: [["source1", "num"], ["source2", "num"]],
  bool: true,
  make: (r, at, [x, y]) => {
    const a = last(r, x.num, at);
    const b = last(r, y.num, at);
    return () => {
      const [a0, a1] = a();
      const [b0, b1] = b();
      const over = a0 > b0 && a1 <= b1;
      const under = a0 < b0 && a1 >= b1;
      return dir > 0 ? over : dir < 0 ? under : over || under;
    };
  },
});

const pivot = (up: boolean): Spec => ({
  a: [S, ["leftbars", "num"], ["rightbars?", "num"]],
  make: (r, at, [a, b, c]) => {
    const col = up ? r.s.h : r.s.l;
    const src = c.given ? a.src() : srcOf(r, () => col[r.i], col);
    const left = c.given ? b.num : a.num;
    const right = c.given ? c.num : b.num;
    return () => {
      const n = src.n();
      const l = Math.floor(left());
      const g = Math.floor(right());
      const k = n - 1 - g;
      if (!(k - l >= 0)) return NaN;
      r.spend(l + g, at);
      const x = src.v[k];
      for (let i = k - l; i < n; i++) if (i !== k && (up ? (i < k ? src.v[i] > x : src.v[i] >= x) : i < k ? src.v[i] < x : src.v[i] <= x)) return NaN;
      return x;
    };
  },
});

const run = (up: boolean): Spec => ({
  a: [S, L],
  bool: true,
  make: (r, at, [s, l]) => {
    const src = s.src();
    return () => {
      const n = src.n();
      const k = whole(l.num());
      if (!(n > k)) return false;
      r.spend(k, at);
      const x = src.v[n - 1];
      for (let i = n - 1 - k; i < n - 1; i++) if (up ? src.v[i] >= x : src.v[i] <= x) return false;
      return true;
    };
  },
});

/** Counts price changes only on days with more, or less, volume than before. */
const volumeIndex = (d: number): Spec => ({
  a: [],
  make: (r, at) => onward(r, at, (was) => { const { c, v } = r.s; const i = r.i; return !i ? 1 : (v[i] - v[i - 1]) * d > 0 ? was * (c[i] / c[i - 1]) : was; }),
});

export const TA: Record<string, Spec> = {
  sma: window(mean),
  wma: window(weighted),
  stdev: { a: [S, L, ["biased?", "bool"]], make: (r, at, [s, l, b]) => over(r, s.src(), l.num, at, (v, x, y) => Math.sqrt((spread(v, x, y) * (y - x)) / (b.given && !b.num() ? y - x - 1 : y - x))) },
  variance: { a: [S, L, ["biased?", "bool"]], make: (r, at, [s, l, b]) => over(r, s.src(), l.num, at, (v, x, y) => (spread(v, x, y) * (y - x)) / (b.given && !b.num() ? y - x - 1 : y - x)) },
  dev: window((v, a, b) => {
    const m = mean(v, a, b);
    let t = 0;
    for (let i = a; i < b; i++) t += Math.abs(v[i] - m);
    return t / (b - a);
  }),
  median: window((v, a, b) => {
    const s = sorted(v, a, b);
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }),
  range: window((v, a, b) => top(v, a, b) - low(v, a, b)),
  sum: window(sum),
  percentrank: {
    a: [S, L],
    make: (r, at, [s, l]) =>
      over(r, s.src(), () => l.num() + 1, at, (v, a, b) => {
        let k = 0;
        for (let i = a; i < b - 1; i++) if (v[i] <= v[b - 1]) k++;
        return (100 * k) / (b - 1 - a);
      }),
  },
  percentile_nearest_rank: {
    a: [S, L, ["percentage", "num"]],
    make: (r, at, [s, l, p]) =>
      over(r, s.src(), l.num, at, (v, a, b) => {
        const x = sorted(v, a, b);
        return x[Math.max(0, Math.ceil((p.num() / 100) * x.length) - 1)];
      }),
  },
  linreg: { a: [S, L, ["offset?", "num"]], make: (r, at, [s, l, o]) => over(r, s.src(), l.num, at, (v, a, b) => fit(v, a, b, o.given ? o.num() : 0)) },
  ema: { a: [S, L], make: (r, at, [s, l]) => ema(r, s.src(), l.num, at) },
  rma: { a: [S, L], make: (r, at, [s, l]) => rma(r, s.src(), l.num, at) },
  swma: { a: [S], make: (r, at, [s]) => over(r, s.src(), () => 4, at, (v, a) => (v[a] + 2 * v[a + 1] + 2 * v[a + 2] + v[a + 3]) / 6) },
  hma: {
    a: [S, L],
    make: (r, at, [s, l]) => {
      const src = s.src();
      const half = over(r, src, () => Math.floor(l.num() / 2), at, weighted);
      const full = over(r, src, l.num, at, weighted);
      return over(r, srcOf(r, () => 2 * half() - full()), () => Math.floor(Math.sqrt(l.num())), at, weighted);
    },
  },
  vwma: {
    a: [S, L],
    make: (r, at, [s, l]) => {
      const src = s.src();
      const v = r.s.v;
      const pv = sma(r, srcOf(r, () => (src.n(), src.x() * v[r.i])), l.num, at);
      const vol = sma(r, srcOf(r, () => v[r.i], v), l.num, at);
      return () => pv() / vol();
    },
  },
  alma: {
    a: [S, L, ["offset", "num"], ["sigma", "num"]],
    make: (r, at, [s, l, o, g]) =>
      over(r, s.src(), l.num, at, (v, a, b) => {
        const n = b - a;
        const m = o.num() * (n - 1);
        const w = n / g.num();
        let t = 0;
        let all = 0;
        for (let i = 0; i < n; i++) {
          const k = Math.exp(-((i - m) ** 2) / (2 * w * w));
          t += v[a + i] * k;
          all += k;
        }
        return t / all;
      }),
  },
  rsi: {
    a: [S, L],
    make: (r, at, [s, l]) => {
      const src = s.src();
      let d = NaN;
      const step = () => {
        const n = src.n();
        d = n > 1 && ok(src.x()) ? src.v[n - 1] - src.v[n - 2] : NaN;
        return Math.max(d, 0);
      };
      const up = rma(r, srcOf(r, step), l.num, at);
      const down = rma(r, srcOf(r, () => Math.max(-d, 0)), l.num, at);
      return () => {
        const u = up();
        const w = down();
        return !ok(u) ? NaN : w === 0 ? 100 : u === 0 ? 0 : 100 - 100 / (1 + u / w);
      };
    },
  },
  macd: {
    a: [S, ["fastlen", "num"], ["slowlen", "num"], ["siglen", "num"]],
    many: 3,
    make: (r, at, [s, f, w, g]) => {
      const src = s.src();
      const a = ema(r, src, f.num, at);
      const b = ema(r, src, w.num, at);
      let line = NaN;
      const sig = ema(r, srcOf(r, () => (line = a() - b())), g.num, at);
      return () => {
        const k = sig();
        return [line, k, line - k];
      };
    },
  },
  stoch: {
    a: [S, ["high", "src"], ["low", "src"], L],
    make: (r, at, [s, h, w, l]) => {
      const up = over(r, h.src(), l.num, at, top);
      const down = over(r, w.src(), l.num, at, low);
      return () => {
        const b = down();
        const t = up();
        return (100 * (s.num() - b)) / (t - b);
      };
    },
  },
  cci: {
    a: [S, L],
    make: (r, at, [s, l]) =>
      over(r, s.src(), l.num, at, (v, a, b) => {
        const m = mean(v, a, b);
        let t = 0;
        for (let i = a; i < b; i++) t += Math.abs(v[i] - m);
        return (v[b - 1] - m) / ((0.015 * t) / (b - a));
      }),
  },
  cmo: {
    a: [S, L],
    make: (r, at, [s, l]) =>
      over(r, s.src(), () => l.num() + 1, at, (v, a, b) => {
        let up = 0;
        let down = 0;
        for (let i = a + 1; i < b; i++) v[i] > v[i - 1] ? (up += v[i] - v[i - 1]) : (down += v[i - 1] - v[i]);
        return (100 * (up - down)) / (up + down);
      }),
  },
  mfi: {
    a: [S, L],
    make: (r, at, [s, l]) => {
      const src = s.src();
      const vol = r.s.v;
      const flow = srcOf(r, () => {
        const n = src.n();
        return n < 2 ? NaN : Math.sign(src.v[n - 1] - src.v[n - 2]) * vol[r.i] * src.v[n - 1];
      });
      return over(r, flow, l.num, at, (v, a, b) => {
        let up = 0;
        let down = 0;
        for (let i = a; i < b; i++) v[i] > 0 ? (up += v[i]) : (down -= v[i]);
        return down === 0 ? 100 : 100 - 100 / (1 + up / down);
      });
    },
  },
  tsi: {
    a: [S, ["short_length", "num"], ["long_length", "num"]],
    make: (r, at, [s, a, b]) => {
      const src = s.src();
      let d = NaN;
      const x = ema(r, srcOf(r, ema(r, srcOf(r, () => ((d = src.n() > 1 ? src.v[src.n() - 1] - src.v[src.n() - 2] : NaN), d)), b.num, at)), a.num, at);
      const y = ema(r, srcOf(r, ema(r, srcOf(r, () => Math.abs(d)), b.num, at)), a.num, at);
      return () => x() / y();
    },
  },
  tr: { a: [["handle_na?", "bool"]], make: (r, _at, [f]) => trueRange(r, f.given && !!f.num()) },
  atr: { a: [L], make: (r, at, [l]) => atrOf(r, l.num, at) },
  bb: {
    a: [S, L, ["mult", "num"]],
    many: 3,
    make: (r, at, [s, l, k]) => {
      const src = s.src();
      const mid = over(r, src, l.num, at, mean);
      const dev = over(r, src, l.num, at, (v, a, b) => Math.sqrt(spread(v, a, b)));
      return () => {
        const m = mid();
        const d = dev() * k.num();
        return [m, m + d, m - d];
      };
    },
  },
  bbw: {
    a: [S, L, ["mult", "num"]],
    make: (r, at, [s, l, k]) => over(r, s.src(), l.num, at, (v, a, b) => (200 * k.num() * Math.sqrt(spread(v, a, b))) / mean(v, a, b)),
  },
  kc: {
    a: [S, L, ["mult", "num"], ["useTrueRange?", "bool"]],
    many: 3,
    make: (r, at, [s, l, k, t]) => {
      const mid = ema(r, s.src(), l.num, at);
      const plain = t.given && t.fixed && !t.num();
      const wide = ema(r, srcOf(r, plain ? () => r.s.h[r.i] - r.s.l[r.i] : trueRange(r, true)), l.num, at);
      return () => {
        const m = mid();
        const d = wide() * k.num();
        return [m, m + d, m - d];
      };
    },
  },
  dmi: {
    a: [["diLength", "num"], ["adxSmoothing", "num"]],
    many: 3,
    make: (r, at, [l, g]) => {
      const { h, l: lo } = r.s;
      const moves = (up: boolean) => () => {
        const i = r.i;
        if (i === 0) return NaN;
        const a = h[i] - h[i - 1];
        const b = lo[i - 1] - lo[i];
        return up ? (a > b && a > 0 ? a : 0) : b > a && b > 0 ? b : 0;
      };
      const plus = rma(r, srcOf(r, moves(true)), l.num, at);
      const minus = rma(r, srcOf(r, moves(false)), l.num, at);
      const wide = rma(r, srcOf(r, trueRange(r, false)), l.num, at);
      let p = NaN;
      let m = NaN;
      const adx = rma(
        r,
        srcOf(r, () => {
          const w = wide();
          p = (100 * plus()) / w;
          m = (100 * minus()) / w;
          return Math.abs(p - m) / (p + m === 0 ? 1 : p + m);
        }),
        g.num,
        at,
      );
      return () => {
        const x = 100 * adx();
        return [p, m, x];
      };
    },
  },
  supertrend: {
    a: [["factor", "num"], ["atrPeriod", "num"]],
    many: 2,
    make: (r, at, [f, l]) => {
      const { h, l: lo, c } = r.s;
      const atr = atrOf(r, l.num, at);
      const up = r.col(at);
      const down = r.col(at);
      const dir = r.col(at);
      const b = new Before();
      return () => {
        const i = r.i;
        const p = b.of(i);
        const a = atr();
        const mid = (h[i] + lo[i]) / 2;
        const wasUp = p < 0 ? NaN : up[p];
        const wasDown = p < 0 ? NaN : down[p];
        const lower = mid - f.num() * a;
        const upper = mid + f.num() * a;
        down[i] = !ok(wasDown) || lower > wasDown || c[p] < wasDown ? lower : wasDown;
        up[i] = !ok(wasUp) || upper < wasUp || c[p] > wasUp ? upper : wasUp;
        const was = p < 0 ? NaN : dir[p];
        dir[i] = !ok(a) ? NaN : !ok(was) ? 1 : was > 0 ? (c[i] > up[i] ? -1 : 1) : c[i] < down[i] ? 1 : -1;
        return [!ok(a) ? NaN : dir[i] < 0 ? down[i] : up[i], ok(dir[i]) ? dir[i] : 1];
      };
    },
  },
  sar: {
    a: [["start", "num"], ["inc", "num"], ["max", "num"]],
    make: (r, at, [a, b, m]) => {
      const { h, l } = r.s;
      const sar = r.col(at);
      const best = r.col(at);
      const speed = r.col(at);
      const up = r.col(at);
      return () => {
        const i = r.i;
        if (i === 0) return NaN;
        if (i === 1 || !ok(sar[i - 1])) {
          up[i] = r.s.c[i] > r.s.c[i - 1] ? 1 : 0;
          best[i] = up[i] ? Math.max(h[i], h[i - 1]) : Math.min(l[i], l[i - 1]);
          speed[i] = a.num();
          return (sar[i] = up[i] ? Math.min(l[i], l[i - 1]) : Math.max(h[i], h[i - 1]));
        }
        let x = sar[i - 1] + speed[i - 1] * (best[i - 1] - sar[i - 1]);
        let e = best[i - 1];
        let k = speed[i - 1];
        let u = up[i - 1];
        // Never inside the last two candles.
        x = u ? Math.min(x, l[i - 1], l[Math.max(0, i - 2)]) : Math.max(x, h[i - 1], h[Math.max(0, i - 2)]);
        if (u ? l[i] < x : h[i] > x) {
          x = u ? Math.max(e, h[i]) : Math.min(e, l[i]);
          u = u ? 0 : 1;
          e = u ? h[i] : l[i];
          k = a.num();
        } else if (u ? h[i] > e : l[i] < e) {
          e = u ? h[i] : l[i];
          k = Math.min(m.num(), k + b.num());
        }
        up[i] = u;
        best[i] = e;
        speed[i] = k;
        return (sar[i] = x);
      };
    },
  },
  vwap: {
    a: [["source?", "src"]],
    make: (r, at, [s]) => {
      const { h, l, c, v, t } = r.s;
      const x: Num = s.given ? s.num : () => (h[r.i] + l[r.i] + c[r.i]) / 3;
      const fresh = () => r.i === 0 || Math.floor(t[r.i] / 86_400_000) !== Math.floor(t[r.i - 1] / 86_400_000);
      const pv = onward(r, at, (was) => (fresh() || !ok(was) ? 0 : was) + x() * v[r.i]);
      const vol = onward(r, at, (was) => (fresh() || !ok(was) ? 0 : was) + v[r.i]);
      return () => pv() / vol();
    },
  },
  obv: { a: [], make: (r, at) => onward(r, at, (was) => (ok(was) ? was : 0) + (r.i ? Math.sign(r.s.c[r.i] - r.s.c[r.i - 1]) * r.s.v[r.i] : 0)) },
  accdist: {
    a: [],
    make: (r, at) =>
      onward(r, at, (was) => {
        const { h, l, c, v } = r.s;
        const i = r.i;
        return (ok(was) ? was : 0) + (h[i] === l[i] ? 0 : ((2 * c[i] - l[i] - h[i]) / (h[i] - l[i])) * v[i]);
      }),
  },
  wpr: {
    a: [L],
    make: (r, at, [l]) => {
      const { h, l: lo, c } = r.s;
      const a = over(r, srcOf(r, () => 0, h), l.num, at, top);
      const b = over(r, srcOf(r, () => 0, lo), l.num, at, low);
      return () => {
        const t = a();
        return (100 * (c[r.i] - t)) / (t - b());
      };
    },
  },
  highest: extreme(true, false),
  lowest: extreme(false, false),
  highestbars: extreme(true, true),
  lowestbars: extreme(false, true),
  change: change(0),
  mom: change(0),
  roc: change(1),
  cross: cross(0),
  crossover: cross(1),
  crossunder: cross(-1),
  rising: run(true),
  falling: run(false),
  pivothigh: pivot(true),
  pivotlow: pivot(false),
  cum: { a: [S], make: (r, at, [s]) => onward(r, at, (was) => (ok(was) ? was : 0) + (ok(s.num()) ? s.num() : 0)) },
  barssince: {
    a: [["condition", "bool"]],
    make: (r, at, [c]) => {
      const hit = onward(r, at, (was) => (c.num() ? r.i : was));
      return () => r.i - hit();
    },
  },
  valuewhen: {
    a: [["condition", "bool"], ["source", "num"], ["occurrence", "num"]],
    make: (r, _at, [c, x, k]) => {
      const src = srcOf(r, () => {
        const v = x.num();
        return c.num() ? v : NaN;
      });
      return () => {
        const n = src.n() - 1 - Math.floor(k.num());
        return n >= 0 ? src.v[n] : NaN;
      };
    },
  },
  max: { a: [S], make: (r, at, [s]) => onward(r, at, (was) => (ok(s.num()) ? (ok(was) ? Math.max(was, s.num()) : s.num()) : was)) },
  min: { a: [S], make: (r, at, [s]) => onward(r, at, (was) => (ok(s.num()) ? (ok(was) ? Math.min(was, s.num()) : s.num()) : was)) },
  mode: window((v, a, b) => {
    const s = sorted(v, a, b);
    let best = s[0];
    let most = 0;
    for (let i = 0, n = 0; i < s.length; i++) {
      n = s[i] === s[i - 1] ? n + 1 : 1;
      if (n > most) {
        most = n;
        best = s[i];
      }
    }
    return best;
  }),
  percentile_linear_interpolation: {
    a: [S, L, ["percentage", "num"]],
    make: (r, at, [s, l, p]) =>
      over(r, s.src(), l.num, at, (v, a, b) => {
        const x = sorted(v, a, b);
        const k = Math.min(x.length - 1, Math.max(0, (p.num() / 100) * x.length - 0.5));
        const i = Math.floor(k);
        return x[i] + (k - i) * ((x[i + 1] ?? x[i]) - x[i]);
      }),
  },
  /** The centre of gravity. */
  cog: window((v, a, b) => {
    let t = 0;
    for (let i = a; i < b; i++) t += v[i] * (b - i);
    return -t / sum(v, a, b);
  }),
  /** How well the order of the values agrees with the order of time. */
  rci: window((v, a, b) => {
    const n = b - a;
    let d = 0;
    for (let i = a; i < b; i++) {
      let above = 0;
      let same = 0;
      for (let k = a; k < b; k++) {
        if (v[k] > v[i]) above++;
        else if (v[k] === v[i]) same++;
      }
      d += (b - i - (above + (same + 1) / 2)) ** 2;
    }
    return (1 - (6 * d) / (n * (n * n - 1))) * 100;
  }),
  kcw: {
    a: [S, L, ["mult", "num"], ["useTrueRange?", "bool"]],
    make: (r, at, args) => {
      const f = TA.kc.make(r, at, args) as () => number[];
      return () => {
        const [m, u, l] = f();
        return (u - l) / m;
      };
    },
  },
  iii: { a: [], make: (r) => () => { const { h, l, c, v } = r.s; const i = r.i; return (2 * c[i] - h[i] - l[i]) / ((h[i] - l[i]) * v[i]); } },
  pvt: { a: [], make: (r, at) => onward(r, at, (was) => (ok(was) ? was : 0) + (r.i ? (r.s.c[r.i] / r.s.c[r.i - 1] - 1) * r.s.v[r.i] : 0)) },
  nvi: volumeIndex(-1),
  pvi: volumeIndex(1),
  wad: {
    a: [],
    make: (r, at) =>
      onward(r, at, (was) => {
        const { h, l, c } = r.s;
        const i = r.i;
        if (!i) return 0;
        const d = c[i] - c[i - 1];
        return was + (d > 0 ? c[i] - Math.min(l[i], c[i - 1]) : d < 0 ? c[i] - Math.max(h[i], c[i - 1]) : 0);
      }),
  },
  wvad: { a: [], make: (r) => () => { const { o, h, l, c, v } = r.s; const i = r.i; return ((c[i] - o[i]) / (h[i] - l[i])) * v[i]; } },
  correlation: {
    a: [["source1", "src"], ["source2", "src"], L],
    make: (r, at, [x, y, l]) => {
      const a = x.src();
      const b = y.src();
      return () => {
        const n = Math.min(a.n(), b.n());
        const k = whole(l.num());
        if (!(n >= k)) return NaN;
        r.spend(k, at);
        const ma = mean(a.v, n - k, n);
        const mb = mean(b.v, n - k, n);
        let ab = 0;
        let aa = 0;
        let bb = 0;
        for (let i = n - k; i < n; i++) {
          ab += (a.v[i] - ma) * (b.v[i] - mb);
          aa += (a.v[i] - ma) ** 2;
          bb += (b.v[i] - mb) ** 2;
        }
        return ab / Math.sqrt(aa * bb);
      };
    },
  },
};
