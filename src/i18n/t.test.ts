import { afterEach, describe, expect, it, vi } from "vitest";
import { hash } from "./hash";

/** `t.ts` with made-up language files in place of the real ones. */
async function withTexts(lang: string, texts: Record<string, string>) {
  vi.resetModules();
  const t = await import("./t");
  const table = Object.fromEntries(Object.entries(texts).map(([k, v]) => [hash(k), v]));
  await t.loadLanguage(lang as never, async () => table);
  return t;
}

afterEach(() => vi.resetModules());

describe("a number and its word", () => {
  it("English has two forms", async () => {
    const { _n } = await import("./t");
    expect([0, 1, 2, 1.5].map((n) => _n(n, "coin", "coins"))).toEqual(["coins", "coin", "coins", "coins"]);
  });

  it("Russian has one, few and many", async () => {
    const { _n } = await withTexts("ru", { coin: "монета", coins: "монеты¦монет" });
    expect([1, 2, 5, 11, 21, 24, 0, 1.5].map((n) => _n(n, "coin", "coins"))).toEqual(["монета", "монеты", "монет", "монет", "монета", "монеты", "монет", "монет"]);
  });

  it("Arabic has two, few, many and other, and nought takes the last", async () => {
    const { _n } = await withTexts("ar", { coin: "1", coins: "two¦few¦many¦other" });
    expect([1, 2, 3, 11, 100, 0].map((n) => _n(n, "coin", "coins"))).toEqual(["1", "two", "few", "many", "other", "other"]);
  });
});

describe("a value in a text", () => {
  it("keeps its own direction from right to left, and is left alone elsewhere", async () => {
    expect((await withTexts("ar", { "Loss {0}": "خسارة {0}" }))._t("Loss {0}", "-5 %")).toBe("خسارة \u2068-5 %\u2069");
    expect((await withTexts("de", { "Loss {0}": "Verlust {0}" }))._t("Loss {0}", "-5 %")).toBe("Verlust -5 %");
  });
});

describe("the browser's language", () => {
  it("finds the nearest one there is", async () => {
    const { matchLanguage, LANGUAGES } = await import("./t");
    const has = (l: string) => LANGUAGES.some((x) => x.id === l);
    expect(matchLanguage(["de-AT", "en"])).toBe("de");
    expect(matchLanguage(["xx", "zh"])).toBe("zh-CN");
    expect(matchLanguage(["zh-HK"])).toBe(has("zh-TW") ? "zh-TW" : "en");
    expect(matchLanguage(["en-GB", "de"])).toBe("en");
    expect(matchLanguage([])).toBe("en");
  });
});
