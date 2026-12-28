// Indicator lines over whole columns of candles, for drawing. Each function
// writes into the array it is given (NaN where there is not enough history
// yet), so a live chart computes on every tick without allocating.
//
// engine/indicators.ts answers "what is the value now" for the trading rules
// and mirrors the Rust engine; these are the textbook chart versions (Wilder
// smoothing for RSI and ATR), which is what people compare against elsewhere.

type Col = ArrayLike<number>;

/** Simple moving average of the last `len` values, from the first one that is a number. `out` must not be `x`. */
export function smaLine(x: Col, n: number, len: number, out: Float64Array, from = 0): void {
  let sum = 0;
  for (let i = 0; i < n; i++) {
    if (i < from) {
      out[i] = NaN;
      continue;
    }
    sum += x[i];
    if (i >= from + len) sum -= x[i - len];
    out[i] = i >= from + len - 1 ? sum / len : NaN;
  }
}

/** Bollinger Bands: the average, and `k` standard deviations of the same candles above and below it. */
export function bandLines(c: Col, n: number, len: number, k: number, mid: Float64Array, up: Float64Array, low: Float64Array): void {
  // Distances from one price in the middle of things: squares of whole prices would eat the digits that matter.
  const zero = n > 0 ? c[n - 1] : 0;
  let sum = 0;
  let sq = 0;
  for (let i = 0; i < n; i++) {
    const x = c[i] - zero;
    sum += x;
    sq += x * x;
    if (i >= len) {
      const y = c[i - len] - zero;
      sum -= y;
      sq -= y * y;
    }
    if (i < len - 1) {
      mid[i] = up[i] = low[i] = NaN;
      continue;
    }
    const m = sum / len;
    const d = k * Math.sqrt(Math.max(0, sq / len - m * m));
    mid[i] = zero + m;
    up[i] = mid[i] + d;
    low[i] = mid[i] - d;
  }
}

/** Stochastic: where the close is between the lowest and the highest price of `len` candles, 0 to 100, smoothed, and its own average. */
export function stochLines(h: Col, l: Col, c: Col, n: number, len: number, smooth: number, d: number, k: Float64Array, avg: Float64Array): void {
  // `avg` holds the raw line while it is smoothed into `k`.
  for (let i = 0; i < n; i++) {
    if (i < len - 1) {
      avg[i] = NaN;
      continue;
    }
    let hi = -Infinity;
    let lo = Infinity;
    for (let j = i - len + 1; j <= i; j++) {
      if (h[j] > hi) hi = h[j];
      if (l[j] < lo) lo = l[j];
    }
    // A price that never moved is neither at the top nor at the bottom.
    avg[i] = hi > lo ? (100 * (c[i] - lo)) / (hi - lo) : 50;
  }
  smaLine(avg, n, smooth, k, len - 1);
  smaLine(k, n, d, avg, len + smooth - 2);
}

/** Exponential moving average, started from the simple average of the first `len` values. */
export function emaLine(x: Col, n: number, len: number, out: Float64Array, from = 0): void {
  const k = 2 / (len + 1);
  let sum = 0;
  let e = NaN;
  for (let i = 0; i < n; i++) {
    const j = i - from;
    if (j < 0) {
      out[i] = NaN;
    } else if (j < len) {
      sum += x[i];
      e = j === len - 1 ? sum / len : NaN;
      out[i] = e;
    } else {
      e = x[i] * k + e * (1 - k);
      out[i] = e;
    }
  }
}

/** Relative strength index with Wilder's smoothing, 0 to 100. */
export function rsiLine(c: Col, n: number, len: number, out: Float64Array): void {
  let gain = 0;
  let loss = 0;
  for (let i = 0; i < n; i++) {
    if (i === 0) {
      out[0] = NaN;
      continue;
    }
    const d = c[i] - c[i - 1];
    const g = d > 0 ? d : 0;
    const s = d < 0 ? -d : 0;
    if (i <= len) {
      gain += g / len;
      loss += s / len;
      if (i < len) {
        out[i] = NaN;
        continue;
      }
    } else {
      gain = (gain * (len - 1) + g) / len;
      loss = (loss * (len - 1) + s) / len;
    }
    // No move at all is neither strong nor weak.
    out[i] = gain + loss === 0 ? 50 : (100 * gain) / (gain + loss);
  }
}

/** Average true range with Wilder's smoothing, in price units. */
export function atrLine(h: Col, l: Col, c: Col, n: number, len: number, out: Float64Array): void {
  let a = 0;
  for (let i = 0; i < n; i++) {
    const tr = i === 0 ? h[0] - l[0] : Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1]));
    if (i < len) {
      a += tr / len;
      out[i] = i === len - 1 ? a : NaN;
    } else {
      a = (a * (len - 1) + tr) / len;
      out[i] = a;
    }
  }
}

/** MACD: the gap between a fast and a slow average, its signal line and their difference. */
export function macdLines(c: Col, n: number, line: Float64Array, signal: Float64Array, hist: Float64Array, fast = 12, slow = 26, sig = 9): void {
  // `hist` holds the fast average while the slow one is computed into `line`.
  emaLine(c, n, fast, hist);
  emaLine(c, n, slow, line);
  for (let i = 0; i < n; i++) line[i] = hist[i] - line[i];
  emaLine(line, n, sig, signal, slow - 1);
  for (let i = 0; i < n; i++) hist[i] = line[i] - signal[i];
}

const DAY_MS = 86_400_000;

/**
 * Volume weighted average price of the day so far: what the average coin
 * traded at since 00:00 UTC, the day most crypto tools use. A day with no
 * volume yet falls back to the typical price of the candle.
 */
export function vwapLine(t: Col, h: Col, l: Col, c: Col, v: Col, n: number, out: Float64Array): void {
  let day = NaN;
  let pv = 0;
  let vol = 0;
  for (let i = 0; i < n; i++) {
    const d = Math.floor(t[i] / DAY_MS);
    if (d !== day) {
      day = d;
      pv = 0;
      vol = 0;
    }
    const typical = (h[i] + l[i] + c[i]) / 3;
    pv += typical * v[i];
    vol += v[i];
    out[i] = vol > 0 ? pv / vol : typical;
  }
}
