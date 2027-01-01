//! One question, one JSON object back, from any provider. Unlike a signal the
//! shape is the caller's.

use serde_json::{json, Value};

use super::*;
use crate::ai_budget::Budget;

#[derive(Debug)]
pub struct Said {
    pub value: Value,
    pub input_tokens: u64,
    pub output_tokens: u64,
    /// Known only where the AI budget counts.
    pub cost_usd: Option<f64>,
}

pub async fn object_in(budget: &Budget, cfg: &LlmConfig, system: &str, user: &str, schema: &Value, max_tokens: u64) -> Result<Said, LlmError> {
    if cfg.provider.needs_key() && cfg.api_key.trim().is_empty() {
        return Err(LlmError::NoKey(cfg.provider.id().into()));
    }
    let read = |text: &str, cut: bool| match parse_json_object(text) {
        _ if cut => Err(LlmError::Parse("the answer was cut because it got too long".into())),
        Ok(v) => Ok(v),
        Err(e) => Err(LlmError::Parse(e)),
    };
    if cfg.provider == Provider::Anthropic {
        let body = anthropic_body(cfg, system, user, Some(schema), max_tokens, false);
        let chars = system.len() + user.len() + schema.to_string().len();
        let (reservation, v) = post_counted(budget, cfg, &body, chars, max_tokens).await?;
        let bill = settle_bill(reservation, cfg, &v, false)?;
        let text = block(&v, "text").and_then(|b| b["text"].as_str()).unwrap_or_default();
        return Ok(Said {
            value: read(text, v["stop_reason"] == "max_tokens")?,
            input_tokens: bill.usage.input_tokens,
            output_tokens: bill.usage.output_tokens,
            cost_usd: Some(bill.cost_usd),
        });
    }
    // The others only promise that it is JSON, so the shape goes along in words.
    let mut body = json!({
        "model": cfg.resolved_model(),
        "messages": [
            { "role": "system", "content": format!("{system}\n\nAnswer with one JSON object and nothing else, in this JSON schema:\n{schema}") },
            { "role": "user", "content": user }
        ]
    });
    body[if cfg.provider == Provider::OpenAI { "max_completion_tokens" } else { "max_tokens" }] = json!(max_tokens);
    let room = ollama::room(&body);
    let v = models::post_json(cfg, body, Some(schema)).await?;
    let choice = &v["choices"][0];
    // Cut before it used up what it was allowed: the server gave it too little room.
    if choice["finish_reason"] == "length" && !cfg.provider.needs_key() && v["usage"]["completion_tokens"].as_u64().is_some_and(|n| n + 50 < max_tokens) {
        return Err(LlmError::Unsupported(format!("the model ran out of room in the middle of its answer. Give it a longer context in the settings of its server, {room} tokens")));
    }
    let text = choice["message"]["content"].as_str().ok_or_else(|| LlmError::NoContent(cfg.provider.id().into()))?;
    Ok(Said {
        value: read(text, choice["finish_reason"] == "length")?,
        input_tokens: v["usage"]["prompt_tokens"].as_u64().unwrap_or(0),
        output_tokens: v["usage"]["completion_tokens"].as_u64().unwrap_or(0),
        cost_usd: None,
    })
}
