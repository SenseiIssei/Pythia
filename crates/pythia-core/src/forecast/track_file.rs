//! The ledger in the state file. The engine saves every minute, and written
//! out record by record (its names spelled out each time) the ledger was nine
//! tenths of the file. Here the names stand once, and the forecasts of one
//! question (one market at one moment) share a row:
//!
//! `[ms since the row before, horizon ms, market, class, code, reference price, market p, (settled at,) source, p, source, p, ...]`
//!
//! `code` is 0 for an outcome and 1 for a direction question, plus 2 when it
//! resolved to no and 4 when to yes. Only then `settled at` is there.

use super::{ForecastKind, ForecastRecord, ForecastStore};
use serde::de::{Error as _, SeqAccess, Visitor};
use serde::ser::SerializeSeq;
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use std::fmt;

struct Rows<'a>(&'a ForecastStore);
struct Row<'a>(i64, &'a [&'a ForecastRecord]);

fn same_question(a: &ForecastRecord, b: &ForecastRecord) -> bool {
    let key = |r: &ForecastRecord| (r.ts, r.resolve_at, r.resolved_at, r.market, r.category, r.kind, r.outcome);
    key(a) == key(b) && a.market_p.to_bits() == b.market_p.to_bits() && a.ref_price.to_bits() == b.ref_price.to_bits()
}

impl Serialize for Row<'_> {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        let r = self.1[0];
        let code = u8::from(r.kind == ForecastKind::Direction) + r.outcome.map_or(0, |y| if y { 4 } else { 2 });
        let mut q = s.serialize_seq(None)?;
        q.serialize_element(&(r.ts - self.0))?;
        q.serialize_element(&(r.resolve_at - r.ts))?;
        q.serialize_element(&r.market)?;
        q.serialize_element(&r.category)?;
        q.serialize_element(&code)?;
        q.serialize_element(&r.ref_price)?;
        q.serialize_element(&r.market_p)?;
        if r.is_resolved() {
            q.serialize_element(&r.resolved_at)?;
        }
        for r in self.1 {
            q.serialize_element(&r.source)?;
            q.serialize_element(&r.p)?;
        }
        q.end()
    }
}

impl Serialize for Rows<'_> {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        let mut q = s.serialize_seq(None)?;
        let mut row: Vec<&ForecastRecord> = Vec::new();
        let mut before = 0;
        for r in &self.0.records {
            if row.first().is_some_and(|f| !same_question(f, r)) {
                q.serialize_element(&Row(before, &row))?;
                before = row[0].ts;
                row.clear();
            }
            row.push(r);
        }
        if !row.is_empty() {
            q.serialize_element(&Row(before, &row))?;
        }
        q.end()
    }
}

impl Serialize for ForecastStore {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        #[derive(Serialize)]
        struct Out<'a> {
            names: Vec<&'a str>,
            rows: Rows<'a>,
            seq: u64,
            resolutions: u64,
        }
        let names = self.names.list.iter().map(|n| &**n).collect();
        Out { names, rows: Rows(self), seq: self.seq, resolutions: self.resolutions }.serialize(s)
    }
}

/// The rows read back, one record each.
#[derive(Default)]
struct Read(Vec<ForecastRecord>);

struct RowInto<'a>(&'a mut Vec<ForecastRecord>, &'a mut i64);

impl<'de> serde::de::DeserializeSeed<'de> for RowInto<'_> {
    type Value = ();
    fn deserialize<D: Deserializer<'de>>(self, d: D) -> Result<(), D::Error> {
        d.deserialize_seq(self)
    }
}

impl<'de> Visitor<'de> for RowInto<'_> {
    type Value = ();
    fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str("a row of forecasts")
    }
    fn visit_seq<A: SeqAccess<'de>>(self, mut q: A) -> Result<(), A::Error> {
        fn next<'de, T: Deserialize<'de>, A: SeqAccess<'de>>(q: &mut A) -> Result<T, A::Error> {
            q.next_element()?.ok_or_else(|| A::Error::custom("a forecast row is too short"))
        }
        *self.1 += next::<i64, _>(&mut q)?;
        let ts = *self.1;
        let resolve_at = ts + next::<i64, _>(&mut q)?;
        let (market, category, code) = (next(&mut q)?, next(&mut q)?, next::<u8, _>(&mut q)?);
        let (ref_price, market_p) = (next(&mut q)?, next(&mut q)?);
        let kind = if code & 1 == 1 { ForecastKind::Direction } else { ForecastKind::Outcome };
        let outcome = (code & 6 != 0).then_some(code & 4 != 0);
        let resolved_at = if outcome.is_some() { next(&mut q)? } else { 0 };
        while let Some(source) = q.next_element()? {
            let p = next(&mut q)?;
            self.0.push(ForecastRecord { ts, resolve_at, resolved_at, p, market_p, ref_price, market, source, category, kind, outcome });
        }
        Ok(())
    }
}

impl<'de> Deserialize<'de> for Read {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct V;
        impl<'de> Visitor<'de> for V {
            type Value = Read;
            fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                f.write_str("rows of forecasts")
            }
            fn visit_seq<A: SeqAccess<'de>>(self, mut q: A) -> Result<Read, A::Error> {
                let (mut out, mut ts) = (Vec::new(), 0);
                while q.next_element_seed(RowInto(&mut out, &mut ts))?.is_some() {}
                Ok(Read(out))
            }
        }
        d.deserialize_seq(V)
    }
}

/// A record as older saves have it.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Old {
    ts: i64,
    market_id: String,
    source: String,
    kind: ForecastKind,
    /// Missing in a ledger from before this existed: those sit in one bucket.
    #[serde(default = "unknown")]
    category: String,
    p: f64,
    market_p: f64,
    ref_price: f64,
    resolve_at: i64,
    outcome: Option<bool>,
    resolved_at: Option<i64>,
}

fn unknown() -> String {
    "unknown".to_string()
}

impl<'de> Deserialize<'de> for ForecastStore {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        #[derive(Deserialize)]
        struct In {
            #[serde(default)]
            names: Vec<String>,
            #[serde(default)]
            rows: Read,
            #[serde(default)]
            records: Vec<Old>,
            #[serde(default)]
            seq: u64,
            #[serde(default)]
            resolutions: u64,
        }
        let read = In::deserialize(d)?;
        let mut s = ForecastStore { seq: read.seq, resolutions: read.resolutions, ..Default::default() };
        let known = read.names.len() as u32;
        if read.rows.0.iter().any(|r| r.market.max(r.source).max(r.category) >= known) {
            return Err(D::Error::custom("a forecast names something the ledger does not list"));
        }
        s.records.reserve_exact(read.rows.0.len() + read.records.len());
        // Only the names still in use, so markets that came and went do not pile up.
        for mut r in read.rows.0 {
            for id in [&mut r.market, &mut r.source, &mut r.category] {
                *id = s.names.id(&read.names[*id as usize]);
            }
            s.push(r);
        }
        for o in read.records {
            let r = ForecastRecord {
                ts: o.ts,
                resolve_at: o.resolve_at,
                resolved_at: o.resolved_at.unwrap_or(0),
                p: o.p,
                market_p: o.market_p,
                ref_price: o.ref_price,
                market: s.names.id(&o.market_id),
                source: s.names.id(&o.source),
                category: s.names.id(&o.category),
                kind: o.kind,
                outcome: o.outcome,
            };
            s.push(r);
        }
        Ok(s)
    }
}
