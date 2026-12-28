// How many candles each indicator looks at. The usual numbers to begin with,
// the person's own if they set some; the same on every chart of a page.

export type AverageKind = "ema" | "sma";
export interface Average {
  kind: AverageKind;
  n: number;
}
export interface Lengths {
  ma1: Average;
  ma2: Average;
  /** Candles, and how many standard deviations the bands are away. */
  bands: { n: number; k: number };
  rsi: number;
  /** Candles, the smoothing of %K, and the average that makes %D. */
  stoch: { n: number; smooth: number; d: number };
  macd: { fast: number; slow: number; signal: number };
  atr: number;
}

export const USUAL: Lengths = {
  ma1: { kind: "ema", n: 50 },
  ma2: { kind: "sma", n: 200 },
  bands: { n: 20, k: 2 },
  rsi: 14,
  stoch: { n: 14, smooth: 3, d: 3 },
  macd: { fast: 12, slow: 26, signal: 9 },
  atr: 14,
};

/** The longest look back: more is another candle length, not another average. */
export const MAX_LEN = 400;
const MAX_STOCH = 200;

type Raw = Record<string, unknown> | undefined;
const whole = (v: unknown, usual: number, max = MAX_LEN, min = 1) => (typeof v === "number" && Number.isInteger(v) && v >= min && v <= max ? v : usual);

/** Whatever was stored, as lengths that can be drawn. */
export function cleanLengths(raw: unknown): Lengths {
  const v = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const [ma1, ma2, bands, stoch, macd] = [v.ma1, v.ma2, v.bands, v.stoch, v.macd].map((x) => (x && typeof x === "object" ? (x as Raw) : undefined));
  const average = (a: Raw, u: Average): Average => ({ kind: a?.kind === "ema" || a?.kind === "sma" ? a.kind : u.kind, n: whole(a?.n, u.n) });
  const m = { fast: whole(macd?.fast, 12), slow: whole(macd?.slow, 26), signal: whole(macd?.signal, 9) };
  const k = bands?.k;
  return {
    ma1: average(ma1, USUAL.ma1),
    ma2: average(ma2, USUAL.ma2),
    bands: { n: whole(bands?.n, 20, MAX_LEN, 2), k: typeof k === "number" && k >= 0.1 && k <= 10 ? k : 2 },
    rsi: whole(v.rsi, 14, MAX_LEN, 2),
    stoch: { n: whole(stoch?.n, 14, MAX_STOCH, 2), smooth: whole(stoch?.smooth, 3, 50), d: whole(stoch?.d, 3, 50) },
    macd: m.fast < m.slow ? m : USUAL.macd,
    atr: whole(v.atr, 14),
  };
}

export const averageName = (a: Average) => `${a.kind.toUpperCase()} ${a.n}`;

/** The names on the chart, with the numbers in use. */
export function nameOf(id: string, l: Lengths): string | null {
  switch (id) {
    case "ma1":
      return averageName(l.ma1);
    case "ma2":
      return averageName(l.ma2);
    case "bands":
      return `Bollinger ${l.bands.n}, ${l.bands.k}`;
    case "rsi":
      return `RSI ${l.rsi}`;
    case "stoch":
      return `Stochastic ${l.stoch.n}, ${l.stoch.smooth}, ${l.stoch.d}`;
    case "macd":
      return `MACD ${l.macd.fast}, ${l.macd.slow}, ${l.macd.signal}`;
    case "atr":
      return `ATR ${l.atr}`;
    default:
      return null;
  }
}
