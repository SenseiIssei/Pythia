import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QUARTER, cleanTitle, fileUrls, newestQuarter, readLine, storiesAbout, storiesWide, type Headline } from "./news";
import { matters, subjectOf, wideOf } from "./newsWords";
import type { MarketRef } from "./feeds";

const NOW = Date.UTC(2026, 11, 23, 19, 22);
const hl = (symbol: string): MarketRef => ({ source: "hyperliquid", symbol });
const spot = (symbol: string): MarketRef => ({ source: "binance", symbol });
const row = (title: string, p: Record<string, unknown> = {}) =>
  JSON.stringify({ date: "2026-12-23T19:01:00.000Z", url: `https://www.site.com/${encodeURIComponent(title)}`, domain: "site.com", outletName: "The Site", title, image: "https://x/y.jpg", desc: "A text we do not keep.", lang: "en", ...p }).replaceAll('":', '": ');
const head = (title: string, t = NOW, site = "site.com"): Headline => ({ title, t, site, url: `https://${site}/${title}` });

describe("one line of a list", () => {
  it("becomes title, site, link and time, and nothing else", () => {
    expect(readLine(row("Bitcoin falls as rates rise again"), NOW)).toEqual({
      title: "Bitcoin falls as rates rise again",
      site: "site.com",
      url: "https://www.site.com/Bitcoin%20falls%20as%20rates%20rise%20again",
      t: Date.UTC(2026, 11, 23, 19, 1),
    });
  });
  it("is left out in other languages, broken, without a web address or when old", () => {
    const t = "Bitcoin falls as rates rise again";
    expect(readLine(row(t, { lang: "de" }), NOW)).toBeNull();
    expect(readLine(`{"lang": "en", "title`, NOW)).toBeNull();
    expect(readLine(row(t, { url: "javascript:alert(1)" }), NOW)).toBeNull();
    expect(readLine(row(t, { date: "2026-12-20T10:00:00.000Z" }), NOW)).toBeNull();
    expect(readLine(row(t, { domain: "digbycourier.ca" }), NOW)).toBeNull();
    expect(readLine("", NOW)).toBeNull();
  });
  it("never gets a time after the list it stands in", () => {
    expect(readLine(row("Bitcoin falls as rates rise again", { date: "2027-01-01T00:00:00.000Z" }), NOW)?.t).toBe(NOW);
    expect(readLine(row("Bitcoin falls as rates rise again", { date: "soon" }), NOW)?.t).toBe(NOW);
  });
  it("is left out when it is a tip, an advert or no article", () => {
    for (const t of [
      "Price Prediction: Meta Stock Could Hit $1,000 on This Date",
      "Prediction: Nvidia Stock Will Skyrocket in 2027",
      "Should you buy Bitcoin before the new year",
      "But Is the Stock a Buy at 430 Times Earnings?",
      "17 of the best Apple Black Friday deals right now",
      "AirPods Pro 3 at 40% Off Are Closing Out the Year",
      "BA Deadline Alert: Boeing Investors Reminded",
      "Boeing Share Price Live Today: News, Quotes & Chart",
      "Streetwise Professor and friends \u00bb Blockchain",
      "Ripple Archives",
    ])
      expect(readLine(row(t), NOW), t).toBeNull();
    for (const t of ["Boeing wins US$6.8bn jet order from EVA Air", "Nvidia hit by S&P downgrade amid export probes", "Judge approves class action against Tesla over range"]) expect(readLine(row(t), NOW), t).not.toBeNull();
  });
  it("loses the outlet's name behind the headline, not a part of the headline", () => {
    expect(cleanTitle("Tesla Europe Sales Soar 140% - AOL", "AOL.com", "aol.com")).toBe("Tesla Europe Sales Soar 140%");
    expect(cleanTitle("Bitcoin Exposure Falls 23% | EconoTimes | EconoTimes", "EconoTimes", "econotimes.com")).toBe("Bitcoin Exposure Falls 23%");
    expect(cleanTitle("UAE investors pull stake - The Boston Globe", "BostonGlobe.com", "bostonglobe.com")).toBe("UAE investors pull stake");
    expect(cleanTitle("Starlink limits defended- Moneycontrol.com", "moneycontrol", "moneycontrol.com")).toBe("Starlink limits defended");
    expect(cleanTitle("Trade war is back - and worse", "AOL.com", "aol.com")).toBe("Trade war is back - and worse");
    expect(cleanTitle("Bitcoin\u202e falls\n again", "", "x.com")).toBe("Bitcoin falls again");
  });
});

describe("which headlines belong to a market", () => {
  const about = (m: MarketRef, t: string) => storiesAbout([head(t)], subjectOf(m)!).length === 1;
  it("knows coins on both exchanges, also in bundles of a thousand", () => {
    expect(subjectOf(spot("BTCUSDT"))?.name).toBe("Bitcoin");
    expect(subjectOf(hl("kPEPE"))?.name).toBe("Pepe");
    expect(subjectOf(hl("KAS"))?.name).toBe("Kaspa");
    expect(about(spot("ETHUSDT"), "What is holding ETH back this week")).toBe(true);
    expect(about(spot("ETHUSDT"), "New methods for research at ETHZ")).toBe(false);
    expect(about(spot("BTCUSDT"), "Bitcoins and other old coins found")).toBe(false);
    expect(about(spot("NEARUSDT"), "Fire near the harbour is out")).toBe(false);
  });
  it("wants a business word for companies", () => {
    expect(about(hl("xyz:NVDA"), "Nvidia hit by S&P downgrade amid export probes")).toBe(true);
    expect(about(hl("xyz:NVDA"), "NVIDIA shows a new driver for old cards")).toBe(false);
    expect(about(hl("xyz:TSLA"), "Tesla plots five-date Las Vegas Residency at House of Blues")).toBe(false);
    expect(about(hl("xyz:ARM"), "Man hurt his arm after lawsuit")).toBe(false);
    expect(about(hl("xyz:HIMS"), "Hims shares fall after FDA letter")).toBe(true);
  });
  it("does not need one for metals, oil and indices", () => {
    expect(about(hl("xyz:CL"), "Brent and WTI slip after talks")).toBe(true);
    expect(about(hl("xyz:CL"), "Pedestrian injured in crude bomb explosion")).toBe(false);
    expect(about(hl("xyz:GOLD"), "Women win gold in Air Rifle final")).toBe(false);
    expect(about(hl("xyz:GOLD"), "Spot gold slips below $3,600/oz")).toBe(true);
  });
  it("never guesses a market it does not know", () => {
    expect(subjectOf(spot("NOPEUSDT"))).toBeNull();
    expect(subjectOf(hl("xyz:NOPE"))).toBeNull();
    expect([wideOf(spot("NOPEUSDT")), wideOf(hl("NOPE")), wideOf(hl("xyz:NOPE"))]).toEqual(["crypto", "crypto", "economy"]);
  });
  it("keeps while reading whatever any market could show", () => {
    for (const t of ["Nvidia hit by downgrade", "Bittensor halves its supply", "Fed holds rates steady today", "Palladium at a new low", "Micron sells more chips"]) expect(matters(t), t).toBe(true);
    expect(matters("Christmas storm snarls holiday travel")).toBe(false);
  });
});

describe("stories", () => {
  it("count the same headline once, with the earliest link and the other sites", () => {
    const t = "UAE investors pull stake in crypto firm";
    const got = storiesWide([head(t, NOW, "b.com"), head(`${t}!`, NOW - 60_000, "a.com"), head(t, NOW - 5, "b.com")], "crypto", null);
    expect(got).toHaveLength(1);
    expect(got[0]).toMatchObject({ site: "a.com", others: 1 });
  });
  it("do not show the market's own headlines among the general ones", () => {
    const list = [head("Bitcoin falls below the line"), head("Ethereum gets an upgrade soon")];
    expect(storiesWide(list, "crypto", subjectOf(spot("BTCUSDT"))).map((s) => s.title)).toEqual(["Ethereum gets an upgrade soon"]);
  });
});

describe("the files", () => {
  it("are asked for once a quarter is five minutes old", () => {
    expect(newestQuarter(Date.UTC(2026, 11, 23, 19, 19))).toBe(Date.UTC(2026, 11, 23, 19, 0));
    expect(newestQuarter(Date.UTC(2026, 11, 23, 19, 20))).toBe(Date.UTC(2026, 11, 23, 19, 15));
    expect(fileUrls(Date.UTC(2026, 11, 23, 19, 15)).map((u) => u.slice(-26))).toEqual(["20261223191600.gal.json.gz", "20261223191700.gal.json.gz"]);
  });

  describe("read over the network", () => {
    const asked: string[] = [];
    let answer: (url: string) => Response;
    beforeEach(() => {
      vi.resetModules();
      asked.length = 0;
      vi.stubGlobal("fetch", (u: string, init?: RequestInit) => {
        init?.signal?.throwIfAborted();
        asked.push(u.slice(-26, -14));
        return Promise.resolve(answer(u));
      });
    });
    afterEach(() => vi.unstubAllGlobals());
    const packed = (...lines: string[]) => new Response(new Response(lines.join("\n")).body!.pipeThrough(new CompressionStream("gzip")));
    const live = () => new AbortController().signal;

    it("come newest first, each only once, and a hole is tried again while it is fresh", async () => {
      const news = await import("./news");
      answer = (u) => (u.includes("20261223191") ? new Response("", { status: 404 }) : packed(row(`Bitcoin story of ${u.slice(-26, -14)}`), row("Storm over the coast tonight")));
      await news.readNews(matters, live(), NOW);
      expect(asked).toEqual(["202612231916", "202612231917", "202612231901", "202612231902", "202612231846", "202612231847", "202612231831", "202612231832"]);
      expect(news.newsState()).toMatchObject({ busy: false, failed: false, list: { length: 6 } });
      expect([...news.newsState().missing]).toEqual([newestQuarter(NOW)]);
      asked.length = 0;
      await news.readNews(matters, live(), NOW + 60_000);
      expect(asked).toEqual(["202612231916", "202612231917"]);
      news.lookFurther();
      asked.length = 0;
      answer = () => packed(row("Bitcoin again and again"));
      await news.readNews(matters, live(), NOW + 60_000);
      expect(asked).toHaveLength(10);
      expect(news.newsState().missing.size).toBe(0);
    });
    it("say so when they fail, keep what was there, and a look that was called off leaves no trace", async () => {
      const news = await import("./news");
      answer = () => packed(row("Bitcoin falls as rates rise again"));
      await news.readNews(matters, live(), NOW);
      expect(news.newsState().list).toHaveLength(1);
      answer = () => new Response("busy", { status: 503 });
      await news.readNews(matters, live(), NOW + QUARTER);
      expect(news.newsState()).toMatchObject({ failed: true, busy: false, list: { length: 1 } });
      const off = new AbortController();
      off.abort();
      asked.length = 0;
      await news.readNews(matters, off.signal, NOW + QUARTER);
      expect(asked).toEqual([]);
      answer = () => new Response("this is not packed");
      await news.readNews(matters, live(), NOW + QUARTER);
      expect(news.newsState().failed).toBe(true);
    });
  });
});
