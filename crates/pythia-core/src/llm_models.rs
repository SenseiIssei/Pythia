//! Any model, not only the ones suggested here: the list a provider itself
//! gives for a key, and servers of the user's own (LM Studio, llama.cpp, vLLM,
//! Jan or anything else that speaks the OpenAI dialect).

use std::net::IpAddr;

use serde_json::Value;

use super::*;

/// Names of models that do not answer questions in text.
const OTHER: &[&str] = &["embed", "whisper", "tts", "audio", "realtime", "image", "dall-e", "moderation", "transcri", "rerank", "sora", "veo-", "imagen", "speech", "lyria"];
const MOST: usize = 600;

/// The models this key, or this server, can use. The newest first where the
/// provider says how old they are.
pub async fn models(cfg: &LlmConfig) -> Result<Vec<String>, LlmError> {
    if cfg.provider.needs_key() && cfg.api_key.trim().is_empty() {
        return Err(LlmError::NoKey(cfg.provider.id().into()));
    }
    let v: Value = if cfg.provider == Provider::Anthropic {
        let r = anthropic_request(cfg, reqwest::Method::GET, &format!("{}/v1/models?limit=1000", cfg.resolved_base()))?.send().await?;
        if !r.status().is_success() {
            return Err(api_error(r).await);
        }
        r.json().await?
    } else {
        let mut r = http().get(format!("{}/models", cfg.resolved_base())).timeout(cfg.timeout);
        if !cfg.api_key.trim().is_empty() {
            r = r.bearer_auth(cfg.api_key.trim());
        }
        openai_answer(cfg, r.send().await?).await?
    };
    Ok(names(&v))
}

fn names(v: &Value) -> Vec<String> {
    // Most say `data`; some answer with the bare list.
    let rows = v["data"].as_array().or(v.as_array()).map(Vec::as_slice).unwrap_or_default();
    let mut found: Vec<(i64, String)> = rows
        .iter()
        .filter_map(|m| {
            // Gemini puts `models/` in front, and takes the name without it too.
            let id = m["id"].as_str()?.trim_start_matches("models/").to_string();
            let low = id.to_lowercase();
            let fits = !id.is_empty() && id.len() <= 200 && id.chars().all(|c| c.is_ascii_graphic()) && !OTHER.iter().any(|w| low.contains(w));
            fits.then(|| (m["created"].as_i64().unwrap_or(0), id))
        })
        .collect();
    found.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    found.dedup();
    found.truncate(MOST);
    found.into_iter().map(|m| m.1).collect()
}

/// The address of a server of the user's own, as it is used. Outside the user's
/// own network it has to be https: a key and the questions go there.
pub fn own_address(s: &str) -> Result<String, String> {
    let mut u = reqwest::Url::parse(s.trim()).map_err(|_| "this is no web address. It looks like http://localhost:1234/v1")?;
    if !matches!(u.scheme(), "http" | "https") || u.host_str().is_none() || u.as_str().len() > 500 {
        return Err("this is no web address. It looks like http://localhost:1234/v1".into());
    }
    if !u.username().is_empty() || u.password().is_some() || u.query().is_some() || u.fragment().is_some() {
        return Err("put no name, password, key or question mark into the address".into());
    }
    if u.scheme() == "http" && !near(&u) {
        return Err("outside your own network the address has to start with https://".into());
    }
    let path = u.path().trim_end_matches('/').trim_end_matches("/chat/completions").trim_end_matches("/models").to_string();
    u.set_path(if path.is_empty() { "/v1" } else { &path });
    Ok(u.to_string())
}

/// Whether an address is this computer.
pub fn is_here(url: &str) -> bool {
    reqwest::Url::parse(url).is_ok_and(|u| u.host_str() == Some("localhost") || address(&u).is_some_and(|a| a.is_loopback()))
}

fn address(u: &reqwest::Url) -> Option<IpAddr> {
    u.host_str()?.trim_matches(['[', ']']).parse().ok()
}

/// This computer or the user's own network.
fn near(u: &reqwest::Url) -> bool {
    match address(u) {
        Some(IpAddr::V4(a)) => a.is_loopback() || a.is_private() || a.is_link_local(),
        Some(IpAddr::V6(a)) => a.is_loopback() || a.is_unique_local() || a.is_unicast_link_local(),
        None => u.host_str().is_some_and(|h| !h.contains('.') || [".local", ".lan", ".home.arpa", ".internal", ".localhost"].iter().any(|e| h.ends_with(e))),
    }
}

/// What a model says apart from what it thought. Models at home often write
/// their thoughts into the answer.
pub(super) fn spoken(text: &str) -> &str {
    let t = text.trim_start();
    match t.strip_prefix("<think>").and_then(|r| r.split_once("</think>")) {
        Some((_, said)) => said.trim_start(),
        None => text,
    }
}

/// Ask for JSON. Not every server knows each way to ask for it, so one that
/// turns the request down is asked once more without: the shape stands in the
/// instructions anyway. A request that is turned down costs nothing.
pub(super) async fn post_json(cfg: &LlmConfig, mut body: Value, schema: Option<&Value>) -> Result<Value, LlmError> {
    body["response_format"] = match schema {
        // At home the shape can be forced, which small models need most.
        Some(s) if !cfg.provider.needs_key() => serde_json::json!({ "type": "json_schema", "json_schema": { "name": "answer", "strict": true, "schema": s } }),
        _ => serde_json::json!({ "type": "json_object" }),
    };
    match post_openai(cfg, &body).await {
        Err(LlmError::Api { status: 400 | 422, body: why, .. }) if !cfg.provider.needs_key() || why.contains("response_format") => {
            body.as_object_mut().expect("an object").remove("response_format");
            post_openai(cfg, &body).await
        }
        other => other,
    }
}

#[cfg(test)]
#[path = "llm_models_tests.rs"]
pub(crate) mod tests;
