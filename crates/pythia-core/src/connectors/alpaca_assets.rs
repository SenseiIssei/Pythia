//! Every US stock and ETF Alpaca trades, searchable without holding the list.
//!
//! `GET /v2/assets?status=active&asset_class=us_equity` answers with all of
//! them in one array, thousands of objects and megabytes of JSON. It is read
//! as a stream, one asset at a time, and only the tradable ones are written to
//! a small index file, one line each: `SYMBOL\tNAME\tEXCHANGE\tFLAGS`. A
//! search reads that file line by line and keeps the best few hits, so
//! neither the answer nor the list is ever held in memory as a whole.

use super::{sent_or_not, ConnectorError};
use serde::{Deserialize, Serialize};
use std::io::{BufRead, BufReader, BufWriter, Write};
use std::path::Path;

/// How old the index may get before it is read again: Alpaca lists new
/// shares and delists others from one day to the next.
pub const INDEX_MAX_AGE_MS: i64 = 86_400_000;

/// Hits a search returns at most.
pub const MAX_HITS: usize = 20;

/// One share or ETF a search found.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AssetHit {
    pub symbol: String,
    pub name: String,
    pub exchange: String,
    pub fractionable: bool,
    pub shortable: bool,
}

#[derive(Deserialize)]
struct RawAsset {
    #[serde(default)]
    symbol: String,
    #[serde(default)]
    name: String,
    #[serde(default)]
    exchange: String,
    #[serde(default)]
    status: String,
    #[serde(default)]
    tradable: bool,
    #[serde(default)]
    fractionable: bool,
    #[serde(default)]
    shortable: bool,
    #[serde(default)]
    class: String,
}

/// Cuts a JSON array that arrives in pieces into its top-level objects,
/// holding no more than the object being read.
#[derive(Default)]
pub struct ArraySplitter {
    depth: u32,
    in_str: bool,
    esc: bool,
    buf: Vec<u8>,
}

impl ArraySplitter {
    /// Feed the next piece; `each` gets every object completed in it.
    pub fn feed(&mut self, chunk: &[u8], mut each: impl FnMut(&[u8])) {
        for &b in chunk {
            if self.depth > 0 {
                self.buf.push(b);
            }
            if self.in_str {
                if self.esc {
                    self.esc = false;
                } else if b == b'\\' {
                    self.esc = true;
                } else if b == b'"' {
                    self.in_str = false;
                }
                continue;
            }
            match b {
                b'"' if self.depth > 0 => self.in_str = true,
                b'{' => {
                    if self.depth == 0 {
                        self.buf.clear();
                        self.buf.push(b);
                    }
                    self.depth += 1;
                }
                b'}' if self.depth > 0 => {
                    self.depth -= 1;
                    if self.depth == 0 {
                        each(&self.buf);
                        self.buf.clear();
                    }
                }
                _ => {}
            }
        }
    }
}

/// The index line of one asset object, or `None` when it cannot be traded:
/// inactive, not tradable, not a US share, or without a symbol.
pub fn index_line(obj: &[u8]) -> Option<String> {
    let a: RawAsset = serde_json::from_slice(obj).ok()?;
    let class_ok = a.class.is_empty() || a.class == "us_equity";
    let symbol = a.symbol.trim();
    if !a.tradable || !a.status.eq_ignore_ascii_case("active") || !class_ok || symbol.is_empty() {
        return None;
    }
    let clean = |s: &str| s.replace(['\t', '\n', '\r'], " ").trim().to_string();
    let flags = format!("{}{}", if a.fractionable { "f" } else { "" }, if a.shortable { "s" } else { "" });
    Some(format!("{}\t{}\t{}\t{flags}", clean(symbol), clean(&a.name), clean(&a.exchange)))
}

fn parse_line(line: &str) -> Option<AssetHit> {
    let mut parts = line.split('\t');
    let symbol = parts.next()?.to_string();
    let name = parts.next().unwrap_or_default().to_string();
    let exchange = parts.next().unwrap_or_default().to_string();
    let flags = parts.next().unwrap_or_default();
    (!symbol.is_empty()).then(|| AssetHit { symbol, name, exchange, fractionable: flags.contains('f'), shortable: flags.contains('s') })
}

/// How well a line matches `q` (upper case): lower is better. The symbol
/// itself, then a symbol that starts so, then a word of the name that starts
/// so, then the name anywhere.
fn score(symbol: &str, name: &str, q: &str) -> Option<u8> {
    if symbol.eq_ignore_ascii_case(q) {
        return Some(0);
    }
    if symbol.get(..q.len()).is_some_and(|p| p.eq_ignore_ascii_case(q)) {
        return Some(1);
    }
    let name = name.to_ascii_uppercase();
    if name.split(|c: char| !c.is_ascii_alphanumeric()).any(|w| w.starts_with(q)) {
        return Some(2);
    }
    name.contains(q).then_some(3)
}

/// Search the index file for `query` (a symbol or a part of a name), best
/// first, at most `limit` hits. Reads the file line by line and keeps only
/// the hits. An empty query finds nothing.
pub fn search_index(path: &Path, query: &str, limit: usize) -> std::io::Result<Vec<AssetHit>> {
    let q = query.trim().to_ascii_uppercase();
    let limit = limit.clamp(1, MAX_HITS);
    if q.is_empty() {
        return Ok(Vec::new());
    }
    // (score, symbol length, line): the line starts with the symbol, so
    // equal scores and lengths sort by symbol.
    let mut best: Vec<(u8, usize, String)> = Vec::with_capacity(limit + 1);
    let mut line = String::new();
    let mut r = BufReader::new(std::fs::File::open(path)?);
    while {
        line.clear();
        r.read_line(&mut line)? > 0
    } {
        let l = line.trim_end_matches(['\n', '\r']);
        let mut parts = l.splitn(3, '\t');
        let (Some(sym), Some(name)) = (parts.next(), parts.next()) else { continue };
        let Some(s) = score(sym, name, &q) else { continue };
        let key = (s, sym.len(), l);
        if best.len() == limit && best.last().is_some_and(|b| (b.0, b.1, b.2.as_str()) <= key) {
            continue;
        }
        let at = best.partition_point(|b| (b.0, b.1, b.2.as_str()) <= key);
        best.insert(at, (s, sym.len(), l.to_string()));
        best.truncate(limit);
    }
    Ok(best.iter().filter_map(|b| parse_line(&b.2)).collect())
}

/// Is the index at `path` missing or older than [`INDEX_MAX_AGE_MS`]?
pub fn index_stale(path: &Path) -> bool {
    let age = std::fs::metadata(path).and_then(|m| m.modified()).ok().and_then(|t| t.elapsed().ok());
    age.is_none_or(|a| a.as_millis() as i64 > INDEX_MAX_AGE_MS)
}

impl super::AlpacaConnector {
    /// Read every active US share from Alpaca as a stream and write the
    /// tradable ones to the index at `path` (through a temporary file, so a
    /// search never sees half of it). Returns how many were written.
    /// Read-only at Alpaca.
    pub async fn write_asset_index(&self, path: &Path) -> Result<usize, ConnectorError> {
        let rb = self.req(reqwest::Method::GET, "/v2/assets?status=active&asset_class=us_equity")?;
        let mut resp = rb.send().await.map_err(sent_or_not)?;
        let code = resp.status().as_u16();
        if !resp.status().is_success() {
            return Err(match code {
                401 | 403 => ConnectorError::Auth(format!("HTTP {code} on the asset list")),
                _ => ConnectorError::Network(format!("Alpaca {code} on the asset list")),
            });
        }
        let io = |e: std::io::Error| ConnectorError::Network(format!("asset index not written: {e}"));
        let tmp = path.with_extension("tmp");
        let mut out = BufWriter::new(std::fs::File::create(&tmp).map_err(io)?);
        let (mut split, mut n, mut failed) = (ArraySplitter::default(), 0usize, None);
        loop {
            let chunk = match resp.chunk().await {
                Ok(Some(c)) => c,
                Ok(None) => break,
                Err(e) => {
                    let _ = std::fs::remove_file(&tmp);
                    return Err(ConnectorError::Network(format!("asset list cut off: {e}")));
                }
            };
            split.feed(&chunk, |obj| {
                if let Some(l) = index_line(obj) {
                    match writeln!(out, "{l}") {
                        Ok(()) => n += 1,
                        Err(e) => failed = Some(e),
                    }
                }
            });
            if let Some(e) = failed.take() {
                let _ = std::fs::remove_file(&tmp);
                return Err(io(e));
            }
        }
        if n == 0 || split.depth != 0 {
            let _ = std::fs::remove_file(&tmp);
            return Err(ConnectorError::Network("the asset list was empty or incomplete".into()));
        }
        out.flush().map_err(io)?;
        drop(out);
        std::fs::rename(&tmp, path).map_err(io)?;
        Ok(n)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn obj(sym: &str, name: &str, extra: &str) -> String {
        format!(r#"{{"id":"x","class":"us_equity","exchange":"NASDAQ","symbol":"{sym}","name":"{name}","status":"active","tradable":true,"fractionable":true,"shortable":false{extra}}}"#)
    }

    #[test]
    fn the_array_is_cut_into_objects_whatever_the_pieces() {
        let body = format!("[{},{},{}]", obj("AAPL", "Apple Inc. {quoted \\\" brace}", ""), obj("X", "a } b", r#","attributes":["a","b"]"#), obj("SPY", "SPDR S&P 500 ETF Trust", ""));
        for size in [1, 3, 7, 4096] {
            let (mut s, mut got) = (ArraySplitter::default(), Vec::new());
            for piece in body.as_bytes().chunks(size) {
                s.feed(piece, |o| got.push(index_line(o).unwrap()));
            }
            assert_eq!(got.len(), 3, "pieces of {size}");
            assert!(got[0].starts_with("AAPL\tApple Inc."));
            assert!(got[2].starts_with("SPY\tSPDR"));
        }
    }

    #[test]
    fn only_what_can_be_traded_goes_in() {
        assert!(index_line(obj("A", "n", "").as_bytes()).is_some());
        assert!(index_line(obj("A", "n", "").replace("\"tradable\":true", "\"tradable\":false").as_bytes()).is_none());
        assert!(index_line(obj("A", "n", "").replace("active", "inactive").as_bytes()).is_none());
        assert!(index_line(obj("BTC/USD", "n", "").replace("us_equity", "crypto").as_bytes()).is_none());
        assert_eq!(index_line(obj("A", "two\\tparts", "").as_bytes()).unwrap(), "A\ttwo parts\tNASDAQ\tf");
    }

    fn index(lines: &[&str]) -> std::path::PathBuf {
        let p = std::env::temp_dir().join(format!("pythia-assets-{}-{}.tsv", std::process::id(), lines.len()));
        std::fs::write(&p, lines.join("\n")).unwrap();
        p
    }

    #[test]
    fn the_symbol_comes_first_then_names() {
        let p = index(&["APPF\tAppFolio\tNASDAQ\tf", "AAPL\tApple Inc. Common Stock\tNASDAQ\tfs", "APLE\tApple Hospitality REIT\tNYSE\tf", "SPY\tSPDR S&P 500 ETF Trust\tARCA\tfs", "A\tAgilent\tNYSE\tf"]);
        let hits = search_index(&p, "aapl", 5).unwrap();
        assert_eq!(hits[0].symbol, "AAPL");
        assert!(hits[0].fractionable && hits[0].shortable);
        let apple: Vec<_> = search_index(&p, "apple", 5).unwrap().into_iter().map(|h| h.symbol).collect();
        assert_eq!(apple, ["AAPL", "APLE"], "a word of the name");
        assert_eq!(search_index(&p, "a", 2).unwrap().iter().map(|h| h.symbol.as_str()).collect::<Vec<_>>(), ["A", "AAPL"], "best two only");
        assert_eq!(search_index(&p, "500 etf", 5).unwrap()[0].symbol, "SPY", "anywhere in the name");
        assert!(search_index(&p, "  ", 5).unwrap().is_empty());
        let _ = std::fs::remove_file(p);
    }

    #[test]
    fn a_search_through_thousands_is_quick() {
        let lines: Vec<String> = (0..12_000).map(|i| format!("S{i:05}\tCompany number {i} Holdings Inc.\tNYSE\tf")).collect();
        let refs: Vec<&str> = lines.iter().map(String::as_str).collect();
        let p = index(&refs);
        let t = std::time::Instant::now();
        let hits = search_index(&p, "holdings", 20).unwrap();
        let took = t.elapsed();
        assert_eq!(hits.len(), 20);
        eprintln!("search over 12,000 lines ({} KB): {took:?}", std::fs::metadata(&p).unwrap().len() / 1024);
        assert!(took < std::time::Duration::from_millis(500), "{took:?}");
        let _ = std::fs::remove_file(p);
    }
}
