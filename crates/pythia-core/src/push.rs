//! The state on its way to a window or a browser: only what changed.
//!
//! A tick moves a few prices; most of the state (candle closes and their
//! times, journal, orders, strategies, passports) is the same as a second and
//! a half before. [`Changes`] writes the top-level parts of the state that
//! differ from the last push and names the others in `unchanged`; the reader
//! (`src/engine/push.ts`) keeps the ones it has. Of the candle closes and
//! their times only the markets that moved are sent, named in `merge`.

use crate::engine::EngineState;
use serde::ser::{Error as _, Impossible, SerializeStruct};
use serde::{Serialize, Serializer};
use std::collections::{BTreeMap, HashMap};
use std::hash::{DefaultHasher, Hasher};
use std::io::Write;

type Error = serde_json::Error;

/// What the last push carried, as a digest per part. A fresh one (`default`)
/// sends everything.
#[derive(Default)]
pub struct Changes {
    sent: HashMap<&'static str, u64>,
    /// The same per market, for `history` and `historyTs`.
    series: [HashMap<String, u64>; 2],
    /// How long the last push was, so the next one is not grown step by step.
    room: usize,
}

impl Changes {
    /// The push as JSON.
    pub fn json(&mut self, state: &EngineState) -> String {
        let mut out = Vec::with_capacity(self.room + self.room / 8 + 1024);
        out.push(b'{');
        let mut parts =
            Parts { out, state, sent: &mut self.sent, series: &mut self.series, unchanged: Vec::new(), merge: Vec::new() };
        if state.serialize(&mut parts).is_err() {
            // Cannot happen with this state; the whole of it is right in any case.
            self.sent.clear();
            return serde_json::to_string(state).unwrap_or_default();
        }
        let Parts { mut out, unchanged, merge, .. } = parts;
        for (name, keys) in [("unchanged", unchanged), ("merge", merge)] {
            if !keys.is_empty() {
                let _ = write!(out, "\"{name}\":{},", serde_json::json!(keys));
            }
        }
        if out.last() == Some(&b',') {
            out.pop();
        }
        out.push(b'}');
        self.room = out.len();
        String::from_utf8(out).unwrap_or_default()
    }
}

/// Serialises one struct, part by part.
struct Parts<'a> {
    out: Vec<u8>,
    state: &'a EngineState,
    sent: &'a mut HashMap<&'static str, u64>,
    series: &'a mut [HashMap<String, u64>; 2],
    unchanged: Vec<&'static str>,
    merge: Vec<&'static str>,
}

impl Parts<'_> {
    /// The markets of `all` that differ from the last push; all of them the
    /// first time and when one is gone.
    fn series<V: Serialize>(&mut self, key: &'static str, i: usize, all: &BTreeMap<String, Vec<V>>, bits: fn(&V) -> u64) -> Result<(), Error> {
        let sent = &mut self.series[i];
        let whole = self.sent.insert(key, 0).is_none() || sent.keys().any(|id| !all.contains_key(id));
        if whole {
            sent.clear();
        }
        let start = self.out.len();
        write!(self.out, "\"{key}\":{{").map_err(Error::io)?;
        let empty = self.out.len();
        for (id, values) in all {
            let mut h = DefaultHasher::new();
            values.iter().for_each(|v| h.write_u64(bits(v)));
            let now = h.finish();
            match sent.get_mut(id) {
                Some(before) if *before == now => continue,
                Some(before) => *before = now,
                None => {
                    sent.insert(id.clone(), now);
                }
            }
            if self.out.len() > empty {
                self.out.push(b',');
            }
            serde_json::to_writer(&mut self.out, id)?;
            self.out.push(b':');
            serde_json::to_writer(&mut self.out, values)?;
        }
        if !whole && self.out.len() == empty {
            self.out.truncate(start);
            self.unchanged.push(key);
            return Ok(());
        }
        self.out.extend_from_slice(b"},");
        if !whole {
            self.merge.push(key);
        }
        Ok(())
    }
}

impl SerializeStruct for &mut Parts<'_> {
    type Ok = ();
    type Error = Error;
    fn serialize_field<T: ?Sized + Serialize>(&mut self, key: &'static str, value: &T) -> Result<(), Error> {
        let state = self.state;
        match key {
            "history" => return self.series(key, 0, &state.history, |v| v.to_bits()),
            "historyTs" => return self.series(key, 1, &state.history_ts, |v| *v as u64),
            _ => {}
        }
        let start = self.out.len();
        serde_json::to_writer(&mut self.out, key)?;
        self.out.push(b':');
        serde_json::to_writer(&mut self.out, value)?;
        let mut h = DefaultHasher::new();
        h.write(&self.out[start..]);
        if self.sent.insert(key, h.finish()) == Some(h.finish()) {
            self.out.truncate(start);
            self.unchanged.push(key);
        } else {
            self.out.push(b',');
        }
        Ok(())
    }
    /// Left out of the whole state too: it has to come again when it is back.
    fn skip_field(&mut self, key: &'static str) -> Result<(), Error> {
        self.sent.remove(key);
        Ok(())
    }
    fn end(self) -> Result<(), Error> {
        Ok(())
    }
}

/// Everything but a struct is refused.
macro_rules! no {
    ($($name:ident($($t:ty),*) $(-> $r:ty)?;)*) => { $(no!(@ $name ($($t),*) $($r)?);)* };
    (@ $name:ident ($($t:ty),*)) => { fn $name(self $(, _: $t)*) -> Result<(), Error> { Err(Error::custom("not a state")) } };
    (@ $name:ident ($($t:ty),*) $r:ty) => { fn $name(self $(, _: $t)*) -> Result<$r, Error> { Err(Error::custom("not a state")) } };
}

type Never = Impossible<(), Error>;

impl<'a, 'b> Serializer for &'a mut Parts<'b> {
    type Ok = ();
    type Error = Error;
    type SerializeSeq = Never;
    type SerializeTuple = Never;
    type SerializeTupleStruct = Never;
    type SerializeTupleVariant = Never;
    type SerializeMap = Never;
    type SerializeStruct = &'a mut Parts<'b>;
    type SerializeStructVariant = Never;
    fn serialize_struct(self, _: &'static str, _: usize) -> Result<Self::SerializeStruct, Error> {
        Ok(self)
    }
    no! {
        serialize_bool(bool);
        serialize_i8(i8);
        serialize_i16(i16);
        serialize_i32(i32);
        serialize_i64(i64);
        serialize_u8(u8);
        serialize_u16(u16);
        serialize_u32(u32);
        serialize_u64(u64);
        serialize_f32(f32);
        serialize_f64(f64);
        serialize_char(char);
        serialize_str(&str);
        serialize_bytes(&[u8]);
        serialize_none();
        serialize_unit();
        serialize_unit_struct(&'static str);
        serialize_unit_variant(&'static str, u32, &'static str);
        serialize_seq(Option<usize>) -> Never;
        serialize_tuple(usize) -> Never;
        serialize_tuple_struct(&'static str, usize) -> Never;
        serialize_tuple_variant(&'static str, u32, &'static str, usize) -> Never;
        serialize_map(Option<usize>) -> Never;
        serialize_struct_variant(&'static str, u32, &'static str, usize) -> Never;
    }
    fn serialize_some<T: ?Sized + Serialize>(self, _: &T) -> Result<(), Error> {
        Err(Error::custom("not a state"))
    }
    fn serialize_newtype_struct<T: ?Sized + Serialize>(self, _: &'static str, _: &T) -> Result<(), Error> {
        Err(Error::custom("not a state"))
    }
    fn serialize_newtype_variant<T: ?Sized + Serialize>(self, _: &'static str, _: u32, _: &'static str, _: &T) -> Result<(), Error> {
        Err(Error::custom("not a state"))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::engine::Engine;
    use serde_json::{Map, Value};

    /// The state as a reader has it who gets all of it.
    fn read(s: &EngineState) -> Value {
        serde_json::from_str(&serde_json::to_string(s).unwrap()).unwrap()
    }

    /// What the reader does with a push (`applyPush`).
    fn apply(have: &mut Map<String, Value>, push: &str) -> Vec<String> {
        let mut next: Map<String, Value> = serde_json::from_str(push).unwrap();
        let kept: Vec<String> = next.remove("unchanged").map_or(vec![], |u| serde_json::from_value(u).unwrap());
        let merge: Vec<String> = next.remove("merge").map_or(vec![], |u| serde_json::from_value(u).unwrap());
        for k in &merge {
            let Value::Object(new) = next[k].take() else { panic!("{k} is a table") };
            let mut all = have[k].as_object().unwrap().clone();
            all.extend(new);
            next.insert(k.clone(), Value::Object(all));
        }
        for k in &kept {
            assert!(!next.contains_key(k), "{k} is there and named unchanged");
            next.insert(k.clone(), have[k].clone());
        }
        *have = next;
        kept
    }

    #[test]
    fn the_reader_ends_up_with_the_whole_state_after_every_push() {
        let mut e = Engine::new();
        let (mut c, mut have) = (Changes::default(), Map::new());
        assert!(apply(&mut have, &c.json(&e.state())).is_empty(), "the first push is whole");
        for i in 0..12 {
            e.tick();
            if i == 5 {
                e.toggle_kill();
            }
            let s = e.state();
            apply(&mut have, &c.json(&s));
            // By value: a map has no order of its own.
            assert_eq!(Value::Object(have.clone()), read(&s), "push {i}");
        }
    }

    #[test]
    fn only_the_markets_that_moved_are_sent() {
        let mut s = Engine::new().state();
        let ids = ["a", "b", "c"].map(String::from);
        s.history = ids.iter().map(|i| (i.clone(), vec![1.0, 2.0])).collect();
        s.history_ts = ids.iter().map(|i| (i.clone(), vec![10, 20])).collect();
        let (mut c, mut have) = (Changes::default(), Map::new());
        apply(&mut have, &c.json(&s));
        s.history.insert("b".into(), vec![2.0, 3.0]);
        let push = c.json(&s);
        let v: Value = serde_json::from_str(&push).unwrap();
        assert_eq!(v["history"], serde_json::json!({ "b": [2.0, 3.0] }));
        assert_eq!(v["merge"], serde_json::json!(["history"]));
        apply(&mut have, &push);
        assert_eq!(Value::Object(have.clone()), read(&s));
        // One is gone: the table comes whole, so it is gone at the reader too.
        s.history.remove("a");
        apply(&mut have, &c.json(&s));
        assert_eq!(Value::Object(have), read(&s));
    }

    #[test]
    fn what_did_not_change_is_named_and_not_sent() {
        let e = Engine::new();
        let mut c = Changes::default();
        let whole = c.json(&e.state()).len();
        let again = c.json(&e.state());
        let named: Value = serde_json::from_str(&again).unwrap();
        for k in ["journal", "orders", "strategies", "history", "historyTs"] {
            assert!(named["unchanged"].as_array().unwrap().iter().any(|v| v == k), "{k}");
            assert!(named.get(k).is_none(), "{k}");
        }
        assert!(again.len() * 5 < whole, "{} of {whole} bytes", again.len());
    }
}
