# Languages

English is written in the sources. Every other language is one file in `lang/`: the English text on the left, the translation on the right.

- **Correct a translation:** change the right side in `lang/<language>.json`. Nothing else is needed.
- **Values:** `{0}`, `{1}` stand for numbers and names. They may move. A translation may leave one out when it only holds an English
  ending, but never add one.
- **One word, two meanings:** `"Stop|App.tsx"` counts for that one file (its path under `src/`), `"Stop"` for all others.
- **Find texts without a translation:** `npm run texts -- --missing de`, or for some files only: `npm run texts -- --missing de OrderTicket`.
- **Several forms after a number:** words like "coins" carry every form the language has for numbers other than one, in the order two,
  few, many, other, with `¦` between them: `"coins": "монеты¦монет"`.
- **Add a language:** a new file in `lang/` with the same texts, a line in `NAMES` in `t.ts`, and `docs/readme/<language>.json` for the
  README (`npm run readme` writes them all out). A language written from right to left also goes into `RTL` in `t.ts`.
- **Checks:** `npx vitest run scripts/i18n.test.ts` finds texts that are no longer in the app and values that do not fit.

How it works: while building, `scripts/i18n-plugin.ts` looks for texts the files know and puts a lookup around them. The pages stay in plain
English. A text no file knows keeps its code as it is, and shows in English.

What is stored or compared must not change with the language. A constant like that gets the comment `// i18n: data` above it, and `_t()` is
called where it shows; `// i18n: keep` leaves it out for good, and `// i18n: words` takes every single word in it, which are
otherwise left alone. Words in capitals that confirm real money are never translated.
