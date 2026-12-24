//! A conversation in which the model may ask for tools, in the two dialects
//! the providers speak. Who runs the tools, and which there are, is decided by
//! the caller ([`crate::mcp::own`]).

use serde_json::{json, Value};

use super::*;
use crate::ai_budget::Budget;

/// A tool as the model sees it. The name is letters, digits, `_` and `-`.
#[derive(Debug, Clone)]
pub struct Tool {
    pub name: String,
    pub description: String,
    pub schema: Value,
}

/// What the model wants to have looked up.
#[derive(Debug, Clone, PartialEq)]
pub struct Call {
    pub id: String,
    pub name: String,
    pub arguments: Value,
}

/// One answer of the model. With calls it waits for their results.
#[derive(Debug, Default)]
pub struct Turn {
    pub text: String,
    pub calls: Vec<Call>,
    pub input_tokens: u64,
    pub output_tokens: u64,
    /// Known only where the AI budget counts.
    pub cost_usd: Option<f64>,
    /// It ran out of room. Its calls are left out: they may be half.
    pub cut: bool,
}

pub struct Talk {
    cfg: LlmConfig,
    system: String,
    tools: Vec<Value>,
    messages: Vec<Value>,
}

impl Talk {
    pub fn new(cfg: LlmConfig, system: String, tools: &[Tool]) -> Self {
        let blocks = cfg.provider == Provider::Anthropic;
        let tools = tools
            .iter()
            .map(|t| match blocks {
                true => json!({ "name": t.name, "description": t.description, "input_schema": t.schema }),
                false => json!({ "type": "function", "function": { "name": t.name, "description": t.description, "parameters": t.schema } }),
            })
            .collect();
        Talk { cfg, system, tools, messages: Vec::new() }
    }

    fn blocks(&self) -> bool {
        self.cfg.provider == Provider::Anthropic
    }

    pub fn user(&mut self, text: &str) {
        self.messages.push(json!({ "role": "user", "content": text }));
    }

    /// Something the model said in an earlier question.
    pub fn earlier(&mut self, text: &str) {
        self.messages.push(json!({ "role": "assistant", "content": text }));
    }

    /// What its calls gave: id, text, and whether it failed. All of one answer
    /// together.
    pub fn results(&mut self, mut results: Vec<(String, String, bool)>) {
        // A failure without a word is refused by some.
        results.iter_mut().filter(|r| r.1.trim().is_empty()).for_each(|r| r.1 = "(empty)".into());
        if self.blocks() {
            let blocks: Vec<Value> = results.into_iter().map(|(id, text, failed)| json!({ "type": "tool_result", "tool_use_id": id, "content": text, "is_error": failed })).collect();
            self.messages.push(json!({ "role": "user", "content": blocks }));
        } else {
            self.messages.extend(results.into_iter().map(|(id, text, _)| json!({ "role": "tool", "tool_call_id": id, "content": text })));
        }
    }

    /// Characters that would be sent, as a measure of the size.
    pub fn size(&self) -> usize {
        let len = |v: &[Value]| v.iter().map(|m| m.to_string().len()).sum::<usize>();
        self.system.len() + len(&self.tools) + len(&self.messages)
    }

    /// The model's next answer, kept in the conversation.
    pub async fn next(&mut self, budget: &Budget, max_tokens: u64) -> Result<Turn, LlmError> {
        if self.cfg.provider.needs_key() && self.cfg.api_key.trim().is_empty() {
            return Err(LlmError::NoKey(self.cfg.provider.id().into()));
        }
        if self.blocks() {
            self.next_blocks(budget, max_tokens).await
        } else {
            self.next_openai(max_tokens).await
        }
    }

    async fn next_blocks(&mut self, budget: &Budget, max_tokens: u64) -> Result<Turn, LlmError> {
        let mut body = anthropic_body(&self.cfg, &self.system, "", None, max_tokens, false);
        body["messages"] = json!(self.messages);
        body["tools"] = json!(self.tools);
        let (reservation, v) = match post_anthropic(budget, &self.cfg, &body, self.size(), max_tokens).await {
            Ok(v) => v,
            Err(e) => {
                // Nobody knows what it did with a question it got: counted in full.
                if matches!(&e, LlmError::Http(h) if h.is_timeout() && !h.is_connect()) {
                    let model = self.cfg.resolved_model();
                    let worst = crate::ai_budget::estimate(&model, self.size(), max_tokens, false);
                    if let Ok(r) = budget.reserve(worst, now_ms()) {
                        r.record_worst_case(&self.cfg.job, &model, false, now_ms());
                    }
                }
                return Err(e);
            }
        };
        let bill = settle_bill(reservation, &self.cfg, &v, false)?;
        let blocks = v["content"].as_array().cloned().unwrap_or_default();
        let text = |b: &Value| (b["type"] == "text").then(|| b["text"].as_str().unwrap_or_default().to_string());
        let call = |b: &Value| {
            (b["type"] == "tool_use").then(|| Call {
                id: b["id"].as_str().unwrap_or_default().into(),
                name: b["name"].as_str().unwrap_or_default().into(),
                arguments: b["input"].clone(),
            })
        };
        let cut = v["stop_reason"] == "max_tokens";
        let turn = Turn {
            text: blocks.iter().filter_map(text).collect::<Vec<_>>().join("\n"),
            calls: if cut { Vec::new() } else { blocks.iter().filter_map(call).collect() },
            input_tokens: bill.usage.input_tokens,
            output_tokens: bill.usage.output_tokens,
            cost_usd: Some(bill.cost_usd),
            cut,
        };
        // Unchanged, with the blocks it thought in: the interface asks for it.
        self.messages.push(json!({ "role": "assistant", "content": blocks }));
        Ok(turn)
    }

    async fn next_openai(&mut self, max_tokens: u64) -> Result<Turn, LlmError> {
        let mut messages = vec![json!({ "role": "system", "content": self.system })];
        messages.extend(self.messages.iter().cloned());
        let mut body = json!({ "model": self.cfg.resolved_model(), "messages": messages });
        // OpenAI itself refuses the old name on its newer models.
        body[if self.cfg.provider == Provider::OpenAI { "max_completion_tokens" } else { "max_tokens" }] = json!(max_tokens);
        if !self.tools.is_empty() {
            body["tools"] = json!(self.tools);
        }
        let v = post_openai(&self.cfg, &body).await?;
        let choice = &v["choices"][0];
        let said = &choice["message"];
        if !said.is_object() {
            return Err(LlmError::NoContent(self.cfg.provider.id().into()));
        }
        let cut = choice["finish_reason"] == "length";
        let calls = said["tool_calls"].as_array().into_iter().flatten().map(|c| Call {
            id: c["id"].as_str().unwrap_or_default().into(),
            name: c["function"]["name"].as_str().unwrap_or_default().into(),
            // Text that should be JSON. What is not, the tool refuses.
            arguments: match &c["function"]["arguments"] {
                Value::String(s) if s.trim().is_empty() => json!({}),
                Value::String(s) => serde_json::from_str(s).unwrap_or(Value::Null),
                other => other.clone(),
            },
        });
        let turn = Turn {
            text: said["content"].as_str().unwrap_or_default().into(),
            calls: if cut { Vec::new() } else { calls.collect() },
            input_tokens: v["usage"]["prompt_tokens"].as_u64().unwrap_or(0),
            output_tokens: v["usage"]["completion_tokens"].as_u64().unwrap_or(0),
            cost_usd: None,
            cut,
        };
        // Only the fields that providers take back; some refuse any other.
        let mut keep = json!({ "role": "assistant", "content": said["content"] });
        for k in ["tool_calls", "reasoning_content"] {
            if !said[k].is_null() {
                keep[k] = said[k].clone();
            }
        }
        self.messages.push(keep);
        Ok(turn)
    }
}
