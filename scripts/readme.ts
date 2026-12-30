// Writes README.md and docs/i18n/README.<language>.md from docs/readme/<language>.json: node scripts/readme.ts
// One layout, one text file for each language, so all of them say the same.

import { readFileSync, readdirSync, writeFileSync } from "node:fs";

const REPO = "https://github.com/SenseiIssei/Chartaurus";
const NAMES = Object.fromEntries([...readFileSync("src/i18n/t.ts", "utf8").split("} as const")[0].matchAll(/^ {2}"?([\w-]+)"?: "(.+)",$/gm)].map((m) => [m[1], m[2]]));
const RTL = ["ar", "fa", "he", "ur"];

type Text = typeof import("../docs/readme/en.json");

/** The languages with a README, in the order of the app's own list. */
export function readmeLanguages(): string[] {
  const have = new Set(readdirSync("docs/readme").map((f) => f.replace(/\.json$/, "")));
  return Object.keys(NAMES).filter((l) => have.has(l));
}

export const readmePath = (lang: string) => (lang === "en" ? "README.md" : `docs/i18n/README.${lang}.md`);

export function readme(lang: string): string {
  const t = JSON.parse(readFileSync(`docs/readme/${lang}.json`, "utf8")) as Text;
  const root = lang === "en" ? "" : "../../";
  const docs = lang === "en" ? "docs/" : "../";
  const link = (to: string) => (lang === "en" ? readmePath(to) : to === "en" ? "../../README.md" : `README.${to}.md`);
  const img = (name: string, alt: string) => `<img src="${docs}img/${name}" alt="${alt.replace(/"/g, "&quot;")}" width="100%">`;
  const count = readdirSync("src/i18n/lang").length + 1;
  const list = readmeLanguages().map((l) => (l === lang ? `**${NAMES[l]}**` : `[${NAMES[l]}](${link(l)})`));
  return `<!-- Written by scripts/readme.ts from docs/readme/${lang}.json. Change it there. -->
<div${RTL.includes(lang) ? ' dir="rtl"' : ""}>

# Chartaurus

**${t.tagline}**

${t.intro}

${t.free}

**[${t.download}](${REPO}/releases/latest)** · [${t.whatsNew}](${root}CHANGELOG.md)

<sub>${list.join(" · ")}</sub>

${img("hero.png", t.altHero)}

> ${t.warning.replace("{safety}", `[SAFETY.md](${root}SAFETY.md)`)}

## ${t.canTitle}

${t.can.map(([a, b]) => `**${a}**<br>\n${b}`).join("\n\n")}

<table>
  <tr>
    <td width="50%"><img src="${docs}img/app-trade.png" alt="${t.altTrade}"></td>
    <td width="50%"><img src="${docs}img/app-preview.png" alt="${t.altPreview}"></td>
  </tr>
  <tr>
    <td width="50%"><img src="${docs}img/app-scanner.png" alt="${t.altScanner}"></td>
    <td width="50%"><img src="${docs}img/app-connect.png" alt="${t.altConnect}"></td>
  </tr>
</table>

<sub>${t.practiceMoney}</sub>

## ${t.startTitle}

${t.start.map((s, i) => `${i + 1}. ${s}`).join("\n")}

${t.unsigned}

## ${t.safeTitle}

${t.safe.map((s) => `- ${s}`).join("\n")}

## ${t.honestTitle}

${t.honest.replace("{research}", `[docs/RESEARCH.md](${docs}RESEARCH.md)`)}

## ${t.languagesTitle}

${t.languages.replace("{count}", String(count)).replace("{tell}", `[${t.tell}](${REPO}/issues/new)`)}

## ${t.moreTitle}

[${t.more.tools}](${docs}DAYTRADING.md) · [${t.more.connect}](${docs}CONNECT.md) · [${t.more.safety}](${root}SAFETY.md) · [${t.more.research}](${docs}RESEARCH.md) · [${t.more.build}](${docs}BUILDING.md) · [${t.more.license}](${root}LICENSE) · [GitHub Sponsors](https://github.com/sponsors/SenseiIssei) · [PayPal](https://paypal.me/DevMercySF) · [Ko-fi](https://ko-fi.com/senseiissei)

</div>
`;
}

if (process.argv[1]?.replace(/\\/g, "/").endsWith("scripts/readme.ts")) for (const l of readmeLanguages()) writeFileSync(readmePath(l), readme(l));
