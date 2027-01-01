//! Ollama through its own interface. The OpenAI dialect it speaks too cannot
//! say how much room a question and its answer need, and on most computers
//! Ollama then gives 4,096 tokens for both. A model that thinks first is cut
//! off in the middle of it.

use serde_json::{json, Value};

use super::*;

/// Ask, with a body in the OpenAI dialect, and give the answer back in it.
pub(super) async fn post(cfg: &LlmConfig, body: &Value) -> Result<Value, LlmError> {
    let base = cfg.resolved_base();
    let sent = http().post(format!("{}/api/chat", base.trim_end_matches("/v1"))).timeout(cfg.timeout).json(&request(body)).send().await;
    let resp = match sent {
        Err(e) if e.is_connect() => return Err(LlmError::Unsupported("Ollama does not answer. Start it on this computer first".into())),
        r => r?,
    };
    if resp.status().as_u16() == 404 {
        let m = cfg.resolved_model();
        return Err(LlmError::Unsupported(format!("Ollama does not have the model {m}. Pick one you have in Settings, or get this one with: ollama pull {m}")));
    }
    Ok(answer(openai_answer(cfg, resp).await?))
}

/// Tokens that question and answer need together. Steps of two, because a
/// model is loaded anew whenever this changes. Every token costs memory, so it
/// is no more than needed.
pub(super) fn room(body: &Value) -> u64 {
    let answer = body["max_tokens"].as_u64().unwrap_or(4_096);
    // Prices are nearly one token per digit, words one per four letters.
    (body.to_string().len() as u64 / 2 + answer).next_power_of_two().clamp(4_096, 131_072)
}

fn request(body: &Value) -> Value {
    let mut options = json!({ "num_ctx": room(body) });
    if let Some(n) = body["max_tokens"].as_u64() {
        options["num_predict"] = json!(n);
    }
    // Rather an error than a question that lost its beginning unnoticed.
    let mut r = json!({ "model": body["model"], "messages": body["messages"], "stream": false, "truncate": false, "shift": false, "options": options });
    match body["response_format"]["type"].as_str() {
        Some("json_schema") => r["format"] = body["response_format"]["json_schema"]["schema"].clone(),
        Some(_) => r["format"] = json!("json"),
        None => {}
    }
    if body["tools"].is_array() {
        r["tools"] = body["tools"].clone();
    }
    r
}

fn answer(mut v: Value) -> Value {
    let mut said = v["message"].take();
    for (i, c) in said["tool_calls"].as_array_mut().into_iter().flatten().enumerate() {
        // Older versions give a call no name to answer to.
        if c["id"].as_str().is_none_or(str::is_empty) {
            c["id"] = json!(format!("call_{i}"));
        }
    }
    json!({
        "model": v["model"],
        "choices": [{ "message": said, "finish_reason": v["done_reason"] }],
        "usage": { "prompt_tokens": v["prompt_eval_count"], "completion_tokens": v["eval_count"] }
    })
}

#[cfg(test)]
#[path = "llm_ollama_tests.rs"]
mod tests;
