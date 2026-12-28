//! What a US-listed company filed with the SEC lately: annual and quarterly
//! reports and current reports (8-K), for the chart of a share market.
//!
//! One keyless address, `data.sec.gov/submissions`, one request per company.
//! The SEC's fair access rules ask every program for a contact address in its
//! User-Agent and for at most 10 requests a second. So nothing is asked
//! without a contact, which the person running Chartaurus gives themselves
//! (`PYTHIA_SEC_CONTACT` on a server, the window's field in the desktop app)
//! and which goes to the SEC only; requests go one at a time, at most five a
//! second, and an answer is good for a minute.

use std::sync::{Arc, Mutex, OnceLock};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};

/// The newest filings kept per company.
const KEEP: usize = 40;
/// Quarterly numbers and reports are kept this long: the window estimates the next date from last year's.
const RESULTS_MS: i64 = 500 * 86_400_000;
/// Companies remembered for [`FRESH`].
const COMPANIES: usize = 16;
const FRESH: Duration = Duration::from_secs(60);
const PAUSE: Duration = Duration::from_millis(200);
const TIMEOUT: Duration = Duration::from_secs(15);
/// The busiest companies' files are about 200 kB.
const MAX_BYTES: usize = 4 * 1024 * 1024;

/// Reports a holder reads. The hundreds of insider forms and prospectus pages are left out.
const FORMS: [&str; 6] = ["8-K", "10-Q", "10-K", "6-K", "20-F", "40-F"];

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Filing {
    /// "8-K", or "10-Q/A" for a corrected one.
    pub form: String,
    /// When the SEC accepted it, epoch ms.
    pub t: i64,
    /// The item numbers of an 8-K, "2.02,9.01"; empty for the rest.
    pub items: String,
    /// The document on sec.gov.
    pub url: String,
}

#[derive(Debug, PartialEq, Eq)]
pub enum FilingsError {
    /// No contact address to give the SEC.
    NoContact,
    /// The SEC knows no such company.
    Unknown,
    /// The SEC asks for a pause, or does not accept the contact.
    Refused,
    Failed(String),
}

impl std::fmt::Display for FilingsError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::NoContact => write!(f, "no contact"),
            Self::Unknown => write!(f, "unknown company"),
            Self::Refused => write!(f, "refused"),
            Self::Failed(why) => write!(f, "failed: {why}"),
        }
    }
}

/// An address that can stand in a request header: something@somewhere.tld, plain characters only.
pub fn valid_contact(s: &str) -> bool {
    let ok = |p: &str| !p.is_empty() && p.bytes().all(|b| b.is_ascii_alphanumeric() || b"._%+-".contains(&b));
    let Some((name, host)) = s.split_once('@') else { return false };
    s.len() <= 100 && ok(name) && ok(host) && host.contains('.') && !host.starts_with('.') && !host.ends_with('.')
}

#[derive(Deserialize)]
struct Submissions {
    filings: Pages,
}
#[derive(Deserialize)]
struct Pages {
    recent: Columns,
}
/// The file is a table by columns; the ones not named here are skipped while reading.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Columns {
    accession_number: Vec<String>,
    acceptance_date_time: Vec<String>,
    form: Vec<String>,
    items: Vec<String>,
    primary_document: Vec<String>,
}

fn link(cik: u32, accession: &str, document: &str) -> Option<String> {
    let folder: String = accession.chars().filter(|c| *c != '-').collect();
    if folder.len() != 18 || !folder.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let plain = !document.is_empty() && !document.contains("..") && document.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-/".contains(&b));
    let page = if plain { document.to_string() } else { format!("{accession}-index.htm") };
    Some(format!("https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{page}"))
}

/// The reports among a company's recent filings, newest first.
fn parse(cik: u32, body: &[u8]) -> Result<Vec<Filing>, String> {
    let c = serde_json::from_slice::<Submissions>(body).map_err(|_| "not the expected answer".to_string())?.filings.recent;
    let mut out: Vec<Filing> = c
        .form
        .iter()
        .enumerate()
        .filter(|(_, f)| FORMS.contains(&f.strip_suffix("/A").unwrap_or(f)))
        .filter_map(|(i, f)| {
            let t = chrono::DateTime::parse_from_rfc3339(c.acceptance_date_time.get(i)?).ok()?.timestamp_millis();
            let url = link(cik, c.accession_number.get(i)?, c.primary_document.get(i).map_or("", String::as_str))?;
            Some(Filing { form: f.clone(), t, items: c.items.get(i).cloned().unwrap_or_default(), url })
        })
        .collect();
    out.sort_by_key(|f| std::cmp::Reverse(f.t));
    let newest = out.first().map_or(0, |f| f.t);
    let mut n = 0;
    out.retain(|f| {
        n += 1;
        n <= KEEP || (f.t >= newest - RESULTS_MS && (matches!(f.form.as_str(), "10-Q" | "10-K") || f.items.split(',').any(|i| i.trim() == "2.02")))
    });
    Ok(out)
}

fn client() -> &'static reqwest::Client {
    static C: OnceLock<reqwest::Client> = OnceLock::new();
    C.get_or_init(|| reqwest::Client::builder().pool_idle_timeout(Duration::from_secs(30)).build().unwrap_or_default())
}

async fn ask(cik: u32, agent: &str) -> Result<Vec<Filing>, FilingsError> {
    let failed = |e: reqwest::Error| FilingsError::Failed(if e.is_connect() { "no connection".into() } else { "no full answer".into() });
    let url = format!("https://data.sec.gov/submissions/CIK{cik:010}.json");
    let mut r = client().get(url).header("User-Agent", agent).send().await.map_err(failed)?;
    match r.status().as_u16() {
        200 => {}
        404 => return Err(FilingsError::Unknown),
        403 | 429 => return Err(FilingsError::Refused),
        s => return Err(FilingsError::Failed(format!("HTTP {s}"))),
    }
    let mut body = Vec::new();
    while let Some(part) = r.chunk().await.map_err(failed)? {
        if body.len() + part.len() > MAX_BYTES {
            return Err(FilingsError::Failed("too long an answer".into()));
        }
        body.extend_from_slice(&part);
    }
    parse(cik, &body).map_err(FilingsError::Failed)
}

type Known = Vec<(u32, Instant, Arc<Vec<Filing>>)>;

fn known() -> &'static Mutex<Known> {
    static K: Mutex<Known> = Mutex::new(Vec::new());
    &K
}

fn remembered(cik: u32) -> Option<Arc<Vec<Filing>>> {
    let k = known().lock().unwrap();
    k.iter().find(|(c, at, _)| *c == cik && at.elapsed() < FRESH).map(|(_, _, f)| f.clone())
}

/// The newest reports of the company with this SEC number.
pub async fn recent(cik: u32, contact: &str) -> Result<Arc<Vec<Filing>>, FilingsError> {
    let contact = contact.trim();
    if !valid_contact(contact) {
        return Err(FilingsError::NoContact);
    }
    if cik == 0 {
        return Err(FilingsError::Unknown);
    }
    if let Some(f) = remembered(cik) {
        return Ok(f);
    }
    static ONE: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
    let work = async {
        let _one = ONE.lock().await;
        // Someone else may have asked for the same company meanwhile.
        if let Some(f) = remembered(cik) {
            return Ok(f);
        }
        let got = ask(cik, &format!("Chartaurus/{} {contact}", env!("CARGO_PKG_VERSION"))).await;
        tokio::time::sleep(PAUSE).await;
        let f = Arc::new(got?);
        let mut k = known().lock().unwrap();
        k.retain(|(c, at, _)| *c != cik && at.elapsed() < FRESH);
        if k.len() >= COMPANIES {
            k.remove(0);
        }
        k.push((cik, Instant::now(), f.clone()));
        Ok(f)
    };
    tokio::time::timeout(TIMEOUT, work).await.map_err(|_| FilingsError::Failed("no answer in time".into()))?
}

#[cfg(test)]
mod tests {
    use super::*;

    const BODY: &str = r#"{"cik":"0001045810","name":"NVIDIA CORP","filings":{"recent":{
        "accessionNumber":["0001045810-26-000001","0001045810-26-000002","0001045810-26-000003","bad","0001045810-26-000005"],
        "filingDate":["2026-12-01","2026-12-09","2026-12-09","2026-12-09","2026-12-10"],
        "acceptanceDateTime":["2026-12-01T21:00:00.000Z","2026-12-09T21:39:34.000Z","2026-12-09T21:41:29.000Z","2026-12-09T21:41:29.000Z","2026-12-10T21:00:00.000Z"],
        "form":["8-K","8-K/A","10-Q","10-K","4"],
        "items":["2.02,9.01","5.02","","",""],
        "size":[1,2,3,4,5],
        "primaryDocument":["a.htm","../x.htm","nvda-20261025.htm","b.htm","xsl/form4.xml"]},"files":[]}}"#;

    #[test]
    fn keeps_the_reports_newest_first_with_safe_links() {
        let f = parse(1045810, BODY.as_bytes()).unwrap();
        assert_eq!(f.iter().map(|x| x.form.as_str()).collect::<Vec<_>>(), ["10-Q", "8-K/A", "8-K"]);
        assert_eq!(f[0].t, 1_796_852_489_000);
        assert_eq!(f[0].url, "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000003/nvda-20261025.htm");
        // A strange document name leads to the filing's own overview instead.
        assert_eq!(f[1].url, "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000002/0001045810-26-000002-index.htm");
        assert_eq!(f[2].items, "2.02,9.01");
    }

    #[test]
    fn older_results_stay_for_the_estimate() {
        let day = |d: i64| (chrono::DateTime::UNIX_EPOCH + chrono::Duration::days(20_000 - d)).to_rfc3339();
        let col = |f: &dyn Fn(i64) -> String| (0..700).map(|d| format!("\"{}\"", f(d))).collect::<Vec<_>>().join(",");
        let body = format!(
            r#"{{"filings":{{"recent":{{"accessionNumber":[{}],"acceptanceDateTime":[{}],"form":[{}],"items":[{}],"primaryDocument":[{}]}}}}}}"#,
            col(&|d| format!("0001045810-26-{d:06}")),
            col(&day),
            col(&|_| "8-K".into()),
            col(&|d| if d % 90 == 50 { "2.02,9.01".into() } else { "8.01".into() }),
            col(&|_| "a.htm".into())
        );
        let f = parse(1, body.as_bytes()).unwrap();
        assert_eq!(f.len(), KEEP + 6);
        assert!(f[KEEP..].iter().all(|x| x.items.starts_with("2.02")));
    }

    #[test]
    fn a_strange_answer_is_an_error_not_a_panic() {
        assert!(parse(1, b"<html>").is_err());
        assert!(parse(1, br#"{"filings":{}}"#).is_err());
        let short = r#"{"filings":{"recent":{"accessionNumber":[],"acceptanceDateTime":[],"form":["8-K"],"items":[],"primaryDocument":[]}}}"#;
        assert_eq!(parse(1, short.as_bytes()).unwrap(), vec![]);
    }

    #[test]
    fn the_contact_must_be_an_address_and_cannot_break_out_of_the_header() {
        for good in ["me@example.com", "a.b+c@mail.example.org"] {
            assert!(valid_contact(good), "{good}");
        }
        for bad in ["", "me", "@example.com", "me@", "me@host", "me@.com", "me@example.", "me@a@example.com", "me@example.com\r\nX: 1", "mé@example.com", "me @example.com"] {
            assert!(!valid_contact(bad), "{bad}");
        }
        assert!(!valid_contact(&format!("{}@example.com", "a".repeat(100))));
    }

    #[tokio::test]
    async fn nothing_is_asked_without_a_contact() {
        assert_eq!(recent(1045810, " ").await, Err(FilingsError::NoContact));
        assert_eq!(recent(0, "me@example.com").await, Err(FilingsError::Unknown));
    }

    /// Asks the real SEC: `cargo test -p pythia-core filings_live -- --ignored --nocapture`.
    #[tokio::test]
    #[ignore = "asks the real SEC"]
    async fn filings_live() {
        for cik in [1045810, 1046179] {
            let t = Instant::now();
            let f = ask(cik, "Chartaurus/0.4").await.unwrap();
            println!("{cik}: {} in {:?}, newest {:?}", f.len(), t.elapsed(), f.first());
            assert!(!f.is_empty() && f.windows(2).all(|w| w[0].t >= w[1].t));
        }
        assert_eq!(ask(4_000_000_000, "Chartaurus/0.4").await, Err(FilingsError::Unknown));
    }
}
