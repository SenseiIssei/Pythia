// What our own tests say about day trading, next to the tools for it. Plain
// numbers from the lab (research/lab/results), no verdict on anyone's plans.

import { Button, Card } from "../design";
import { More } from "../pagekit";
import { openPage } from "../navigate";

export function HonestNote() {
  return (
    <Card>
      <More title="Good to know: what our own tests found">
        <div className="space-y-2.5 text-[14px] leading-relaxed text-muted">
          <p>These tools help you see the market, size a trade and keep a record. They do not tell you what will happen next.</p>
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              <span className="text-ink">Coins:</span> 164 day trading rules on 379 coins, tested on 2025 and the first half of 2026. None passed. A typical rule made about nothing
              before costs and lost 0.11 % per trade after them.
            </li>
            <li>
              <span className="text-ink">US shares:</span> opening range and learned rules on 41 large companies, 2024 to mid 2026. None passed, and none beat simply holding the S&amp;P
              500 fund.
            </li>
            <li>
              <span className="text-ink">Candle patterns:</span> 74 classic patterns. None predicted the next candles better than chance on data it had not seen. On 1 hour coin candles
              hammers, engulfing candles and stars reached their target as often as random entries (engulfing: 28.1 % against 28.1 %).
            </li>
            <li>
              <span className="text-ink">Chart patterns:</span> 31 kinds, from double bottoms to triangles. They reached their target about as often as random entries (coins, 1 hour
              candles: 42.1 % against 41.8 %). None earned money after costs in a way that held up.
            </li>
            <li>
              <span className="text-ink">Volume on a breakout:</span> with high volume, breakouts in coins reached their target 35.5 % of the time, random entries 34.0 % (1 hour candles).
              That small lead did not turn into money after costs, and in US shares high volume made it worse.
            </li>
          </ul>
          <p>So costs decide a lot: a round trip on a cheap venue costs about 0.12 %, and it is paid on every trade, won or lost. Try an idea with practice money first.</p>
          <Button variant="secondary" size="sm" onClick={() => openPage("research")}>
            Open Research
          </Button>
        </div>
      </More>
    </Card>
  );
}
