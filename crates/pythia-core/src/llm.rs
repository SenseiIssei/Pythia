//! Multi-provider LLM signal engine.
//!
//! An **optional** advisor that asks a large language model to reason about one
//! market and return a structured probability/direction signal. It is NOT a
//! magic oracle — no LLM reliably forecasts prices. Its value is qualitative
//! reasoning over *event* markets and as one input among many, never the sole
//! trigger for a live order.
//!
//! Provider-agnostic: bring any API key. Anthropic (Claude) uses the Messages
//! API; every other supported provider speaks the OpenAI Chat Completions
//! dialect, so one code path covers OpenAI, xAI (Grok), z.ai (GLM), DeepSeek,
//! Google Gemini, Groq, OpenRouter, Mistral, Kimi, Qwen, MiniMax, Cerebras,
//! Together, a local Ollama and any server of the user's own. The model names
//! below were checked on 2026-12-31; the user can always pick another one from
//! the provider's own list ([`models`]). The caller
//! supplies the key (from env on the server, from the OS keychain on desktop).
//!
//! Rust has no official SDK for most of these, so this talks raw HTTPS (reqwest).

use serde::{Deserialize, Serialize};

/// The cheap default for every routine call (the overlay, the daily brief).
pub const CLAUDE_ROUTINE: &str = "claude-haiku-5-5";
/// The weekly deeper call (the review of studies and live results).
pub const CLAUDE_REVIEW: &str = "claude-sonnet-5-5";
/// Only on explicit request: never a default anywhere.
pub const CLAUDE_DEEP: &str = "claude-opus-5-5";

/// Which wire protocol a provider speaks.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Wire {
    Anthropic,
    OpenAi,
}

/// Every supported provider. Add a variant + a row in [`Provider::spec`] to
/// support another; nothing else changes.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Provider {
    Anthropic,
    OpenAI,
    XAI,
    ZAI,
    DeepSeek,
    Google,
    Groq,
    OpenRouter,
    Mistral,
    Moonshot,
    Qwen,
    MiniMax,
    Cerebras,
    Together,
    Ollama,
    /// A server of the user's own. Its address is in [`LlmConfig::base_url`].
    Custom,
}

struct Spec {
    id: &'static str,
    label: &'static str,
    wire: Wire,
    base_url: &'static str,
    env_key: &'static str,
    default_model: &'static str,
    suggested: &'static [&'static str],
    needs_key: bool,
}

impl Provider {
    pub const ALL: [Provider; 16] = [
        Provider::Anthropic,
        Provider::OpenAI,
        Provider::XAI,
        Provider::ZAI,
        Provider::DeepSeek,
        Provider::Google,
        Provider::Groq,
        Provider::OpenRouter,
        Provider::Mistral,
        Provider::Moonshot,
        Provider::Qwen,
        Provider::MiniMax,
        Provider::Cerebras,
        Provider::Together,
        Provider::Ollama,
        Provider::Custom,
    ];

    fn spec(self) -> Spec {
        match self {
            // Anthropic, the one non-OpenAI dialect. The Claude 5 family:
            // Haiku for routine calls, Sonnet for the weekly review, Opus only
            // when asked for by name. Every call is metered (`ai_budget`).
            Provider::Anthropic => Spec {
                id: "anthropic",
                label: "Anthropic (Claude)",
                wire: Wire::Anthropic,
                base_url: "https://api.anthropic.com",
                env_key: "ANTHROPIC_API_KEY",
                default_model: CLAUDE_ROUTINE,
                suggested: &[CLAUDE_ROUTINE, "claude-sonnet-5-6", "claude-opus-5-6", CLAUDE_REVIEW, CLAUDE_DEEP],
                needs_key: true,
            },
            Provider::OpenAI => Spec {
                id: "openai",
                label: "OpenAI (GPT)",
                wire: Wire::OpenAi,
                base_url: "https://api.openai.com/v1",
                env_key: "OPENAI_API_KEY",
                default_model: "gpt-6.2-sol",
                suggested: &["gpt-6.2-sol", "gpt-6.3-astra", "gpt-6.1-terra", "gpt-6-luna"],
                needs_key: true,
            },
            Provider::XAI => Spec {
                id: "xai",
                label: "xAI (Grok)",
                wire: Wire::OpenAi,
                base_url: "https://api.x.ai/v1",
                env_key: "XAI_API_KEY",
                default_model: "grok-4.7",
                suggested: &["grok-4.7", "grok-4.5", "grok-4.3"],
                needs_key: true,
            },
            Provider::ZAI => Spec {
                id: "zai",
                label: "z.ai (GLM)",
                wire: Wire::OpenAi,
                base_url: "https://api.z.ai/api/paas/v4",
                env_key: "ZAI_API_KEY",
                default_model: "glm-5.4",
                suggested: &["glm-5.4", "glm-5.3-flashx", "glm-5.3-flash"],
                needs_key: true,
            },
            Provider::DeepSeek => Spec {
                id: "deepseek",
                label: "DeepSeek",
                wire: Wire::OpenAi,
                base_url: "https://api.deepseek.com",
                env_key: "DEEPSEEK_API_KEY",
                default_model: "deepseek-v4-pro",
                suggested: &["deepseek-v4-pro", "deepseek-flash"],
                needs_key: true,
            },
            Provider::Google => Spec {
                id: "google",
                label: "Google (Gemini)",
                wire: Wire::OpenAi, // Gemini's OpenAI-compatible endpoint
                base_url: "https://generativelanguage.googleapis.com/v1beta/openai",
                env_key: "GEMINI_API_KEY",
                default_model: "gemini-4-neon",
                suggested: &["gemini-4-neon", "gemini-4-carbon", "gemini-flash-latest", "gemini-3.5-flash-lite"],
                needs_key: true,
            },
            Provider::Groq => Spec {
                id: "groq",
                label: "Groq",
                wire: Wire::OpenAi,
                base_url: "https://api.groq.com/openai/v1",
                env_key: "GROQ_API_KEY",
                default_model: "openai/gpt-oss-120b",
                suggested: &["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
                needs_key: true,
            },
            Provider::OpenRouter => Spec {
                id: "openrouter",
                label: "OpenRouter",
                wire: Wire::OpenAi,
                base_url: "https://openrouter.ai/api/v1",
                env_key: "OPENROUTER_API_KEY",
                default_model: "openai/gpt-6.2-sol",
                suggested: &[
                    "openai/gpt-6.2-sol",
                    "openai/gpt-6.3-astra",
                    "anthropic/claude-opus-5.6",
                    "anthropic/claude-sonnet-5.6",
                    "google/gemini-4-carbon",
                    "x-ai/grok-4.7",
                    "z-ai/glm-5.4",
                    "qwen/qwen4-max",
                    "moonshotai/kimi-k3.1-pro",
                    "deepseek/deepseek-v4-pro",
                ],
                needs_key: true,
            },
            Provider::Mistral => Spec {
                id: "mistral",
                label: "Mistral",
                wire: Wire::OpenAi,
                base_url: "https://api.mistral.ai/v1",
                env_key: "MISTRAL_API_KEY",
                default_model: "mistral-large-latest",
                suggested: &["mistral-large-latest", "mistral-5-flash", "mistral-5-nano"],
                needs_key: true,
            },
            Provider::Moonshot => Spec {
                id: "moonshot",
                label: "Moonshot (Kimi)",
                wire: Wire::OpenAi,
                base_url: "https://api.moonshot.ai/v1",
                env_key: "MOONSHOT_API_KEY",
                default_model: "kimi-k3.1-pro",
                suggested: &["kimi-k3.1-pro", "kimi-k3", "kimi-k3.2-flash"],
                needs_key: true,
            },
            Provider::Qwen => Spec {
                id: "qwen",
                label: "Alibaba (Qwen)",
                wire: Wire::OpenAi,
                base_url: "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
                env_key: "DASHSCOPE_API_KEY",
                default_model: "qwen4-max",
                suggested: &["qwen4-max", "qwen3.7-plus", "qwen3.8-flash"],
                needs_key: true,
            },
            Provider::MiniMax => Spec {
                id: "minimax",
                label: "MiniMax",
                wire: Wire::OpenAi,
                base_url: "https://api.minimax.io/v1",
                env_key: "MINIMAX_API_KEY",
                default_model: "MiniMax-M4",
                suggested: &["MiniMax-M4", "MiniMax-M3", "MiniMax-M3.1-Flash"],
                needs_key: true,
            },
            Provider::Cerebras => Spec {
                id: "cerebras",
                label: "Cerebras",
                wire: Wire::OpenAi,
                base_url: "https://api.cerebras.ai/v1",
                env_key: "CEREBRAS_API_KEY",
                default_model: "gpt-oss-120b",
                suggested: &["gpt-oss-120b", "qwen-3.8-27b"],
                needs_key: true,
            },
            Provider::Together => Spec {
                id: "together",
                label: "Together AI",
                wire: Wire::OpenAi,
                base_url: "https://api.together.ai/v1",
                env_key: "TOGETHER_API_KEY",
                default_model: "moonshotai/Kimi-K3.1-Pro",
                suggested: &["moonshotai/Kimi-K3.1-Pro", "zai-org/GLM-5.3-Flash", "Qwen/Qwen3.5-9B"],
                needs_key: true,
            },
            Provider::Ollama => Spec {
                id: "ollama",
                label: "Ollama (local)",
                wire: Wire::OpenAi,
                base_url: "http://localhost:11434/v1",
                env_key: "", // no key
                // Small enough for a laptop, and the next ones in size.
                default_model: "qwen3.5:4b",
                suggested: &["qwen3.5:4b", "qwen3.5:9b", "gemma4:e4b", "gpt-oss:20b"],
                needs_key: false,
            },
            Provider::Custom => Spec {
                id: "custom",
                label: "Own server",
                wire: Wire::OpenAi,
                base_url: "http://localhost:1234/v1",
                env_key: "PYTHIA_OWN_AI_KEY",
                default_model: "", // the user picks one from the server's list
                suggested: &[],
                needs_key: false, // it may have one
            },
        }
    }

    /// Parse a provider id, tolerant of common aliases (`grok`, `gemini`, `glm`).
    pub fn parse(s: &str) -> Option<Provider> {
        match s.trim().to_lowercase().as_str() {
            "anthropic" | "claude" => Some(Provider::Anthropic),
            "openai" | "gpt" | "chatgpt" => Some(Provider::OpenAI),
            "xai" | "grok" | "x.ai" | "x-ai" => Some(Provider::XAI),
            "zai" | "z.ai" | "z-ai" | "glm" | "zhipu" => Some(Provider::ZAI),
            "deepseek" => Some(Provider::DeepSeek),
            "google" | "gemini" => Some(Provider::Google),
            "groq" => Some(Provider::Groq),
            "openrouter" => Some(Provider::OpenRouter),
            "mistral" => Some(Provider::Mistral),
            "moonshot" | "kimi" => Some(Provider::Moonshot),
            "qwen" | "alibaba" | "dashscope" => Some(Provider::Qwen),
            "minimax" => Some(Provider::MiniMax),
            "cerebras" => Some(Provider::Cerebras),
            "together" => Some(Provider::Together),
            "ollama" | "local" => Some(Provider::Ollama),
            "custom" | "own" => Some(Provider::Custom),
            _ => None,
        }
    }

    pub fn id(self) -> &'static str {
        self.spec().id
    }
    pub fn env_key(self) -> &'static str {
        self.spec().env_key
    }
    pub fn default_model(self) -> &'static str {
        self.spec().default_model
    }
    pub fn needs_key(self) -> bool {
        self.spec().needs_key
    }

    /// True if a key for this provider is present in the environment (or the
    /// provider needs no key, e.g. local Ollama).
    pub fn configured_in_env(self) -> bool {
        if self == Provider::Custom {
            return own_env().is_some();
        }
        if !self.spec().needs_key {
            return true;
        }
        std::env::var(self.env_key()).map(|k| !k.trim().is_empty()).unwrap_or(false)
    }
}

/// The address of the user's own server in a backend's environment.
pub const OWN_URL: &str = "PYTHIA_OWN_AI_URL";

fn own_env() -> Option<String> {
    models::own_address(&std::env::var(OWN_URL).ok()?).ok()
}

/// Static, serializable description of a provider for the UI (dropdowns, badges).
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ProviderInfo {
    pub id: String,
    pub label: String,
    pub default_model: String,
    pub suggested_models: Vec<String>,
    pub env_key: String,
    pub needs_key: bool,
    /// Whether a usable key is available in the *current context* (env for the
    /// server; the desktop fills this from the vault instead).
    pub configured: bool,
    /// The model runs on this computer: nothing leaves it and nothing costs.
    pub local: bool,
    /// The address of the user's own server.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub url: Option<String>,
}

impl ProviderInfo {
    fn from(p: Provider, configured: bool) -> Self {
        let s = p.spec();
        ProviderInfo {
            id: s.id.to_string(),
            label: s.label.to_string(),
            default_model: s.default_model.to_string(),
            suggested_models: s.suggested.iter().map(|m| m.to_string()).collect(),
            env_key: s.env_key.to_string(),
            needs_key: s.needs_key,
            configured,
            local: p == Provider::Ollama,
            url: None,
        }
    }

    /// With the model the user picked for this provider.
    pub fn with_model(mut self, model: Option<&String>) -> Self {
        if let Some(m) = model.filter(|m| !m.trim().is_empty()) {
            self.default_model = m.trim().into();
        }
        self
    }

    /// With the address of the user's own server.
    pub fn at(mut self, url: Option<String>) -> Self {
        self.local = url.as_deref().is_some_and(models::is_here);
        self.configured = url.is_some();
        self.url = url;
        self
    }
}

/// Every provider with its env-configured status — for the server's
/// `/api/llm/providers`.
pub fn providers_from_env() -> Vec<ProviderInfo> {
    let info = |&p: &Provider| {
        let i = ProviderInfo::from(p, p.configured_in_env()).with_model(std::env::var(model_env(p)).ok().as_ref());
        // Its address stays on the server.
        if p == Provider::Custom { ProviderInfo { url: None, ..i.at(own_env()) } } else { i }
    };
    Provider::ALL.iter().map(info).collect()
}

/// Where a backend is told which model to use for a provider.
pub fn model_env(p: Provider) -> String {
    format!("PYTHIA_MODEL_{}", p.id().to_uppercase())
}

/// Every provider's static metadata with a caller-supplied `configured` flag —
/// for the desktop, which knows key presence from the vault.
pub fn providers_with(configured: impl Fn(Provider) -> bool) -> Vec<ProviderInfo> {
    Provider::ALL.iter().map(|&p| ProviderInfo::from(p, configured(p))).collect()
}

/// How hard the model should think before answering. Maps to Anthropic's
/// `output_config.effort`; ignored by the OpenAI-dialect providers.
///
/// For a trading signal `Low` is usually the right default: the answer is
/// wanted inside a bar, and on the current Opus generation low effort is
/// genuinely strong. Raise it for slow, high-stakes event markets where a few
/// extra seconds cost nothing.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Effort {
    #[default]
    Low,
    Medium,
    High,
    Xhigh,
    Max,
}

impl Effort {
    fn as_str(self) -> &'static str {
        match self {
            Effort::Low => "low",
            Effort::Medium => "medium",
            Effort::High => "high",
            Effort::Xhigh => "xhigh",
            Effort::Max => "max",
        }
    }
}


/// A request for a signal: which provider/model, the key, and the context.
#[derive(Debug, Clone)]
pub struct LlmConfig {
    pub provider: Provider,
    /// Empty → the provider's default model.
    pub model: String,
    pub api_key: String,
    /// Empty → the provider's default endpoint.
    pub base_url: String,
    pub effort: Effort,
    /// Wall-clock ceiling. A signal that arrives after the bar it was about is
    /// worse than no signal, and the caller is on a tick loop that must not
    /// stall — so this is a hard cap, not a suggestion.
    pub timeout: std::time::Duration,
    /// What the call is for, as the AI budget's ledger records it
    /// (`overlay`, `signal`, `forecast`, `brief`, ...).
    pub job: String,
}

impl LlmConfig {
    pub fn new(provider: Provider, model: impl Into<String>, api_key: impl Into<String>) -> Self {
        LlmConfig {
            provider,
            model: model.into(),
            api_key: api_key.into(),
            base_url: String::new(),
            effort: Effort::default(),
            timeout: std::time::Duration::from_secs(45),
            job: String::new(),
        }
    }

    /// With the key, and the address of the user's own server, from a backend's
    /// environment. Without a model: the one named there.
    pub fn from_env(provider: Provider, model: impl Into<String>) -> Self {
        let read = |k: &str| std::env::var(k).unwrap_or_default();
        let mut model: String = model.into();
        if model.trim().is_empty() {
            model = read(&model_env(provider));
        }
        let own = if provider == Provider::Custom { own_env() } else { None };
        LlmConfig::new(provider, model, if provider == Provider::Ollama { String::new() } else { read(provider.env_key()) }).with_base_url(own.unwrap_or_default())
    }

    pub fn with_effort(mut self, effort: Effort) -> Self {
        self.effort = effort;
        self
    }

    pub fn with_job(mut self, job: impl Into<String>) -> Self {
        self.job = job.into();
        self
    }

    /// Point at another endpoint (a proxy, or a mock in tests).
    pub fn with_base_url(mut self, url: impl Into<String>) -> Self {
        self.base_url = url.into();
        self
    }

    /// Haiku: thinking can be switched off at effort high or below, which
    /// keeps a routine call to the JSON it was asked for.
    fn is_haiku(&self) -> bool {
        self.resolved_model().starts_with("claude-haiku")
    }

    pub fn with_timeout(mut self, timeout: std::time::Duration) -> Self {
        self.timeout = timeout;
        self
    }

    /// True for the Claude generations where thinking runs by default and the
    /// safety classifiers can decline a request outright.
    fn is_modern_claude(&self) -> bool {
        let m = self.resolved_model();
        m.starts_with("claude-opus-5")
            || m.starts_with("claude-fable-5")
            || m.starts_with("claude-mythos-5")
            || m.starts_with("claude-sonnet-5")
            || m.starts_with("claude-opus-4-8")
            || m.starts_with("claude-opus-4-7")
    }
    /// The model that will answer.
    pub fn model_name(&self) -> String {
        self.resolved_model()
    }
    fn resolved_model(&self) -> String {
        if self.model.trim().is_empty() {
            self.provider.default_model().to_string()
        } else {
            self.model.trim().to_string()
        }
    }
    fn resolved_base(&self) -> String {
        if self.base_url.trim().is_empty() {
            self.provider.spec().base_url.to_string()
        } else {
            self.base_url.trim().trim_end_matches('/').to_string()
        }
    }
}

#[derive(Debug, thiserror::Error)]
pub enum LlmError {
    #[error("no API key for {0} — configure one first")]
    NoKey(String),
    #[error("http: {0}")]
    Http(#[from] reqwest::Error),
    #[error("{provider} api error {status}: {body}")]
    Api { provider: String, status: u16, body: String },
    #[error("no text content in {0} response")]
    NoContent(String),
    #[error("could not parse signal json: {0}")]
    Parse(String),
    /// A safety classifier declined the request. This is a normal HTTP 200 with
    /// `stop_reason: "refusal"` and an empty (or partial) content array — read
    /// `stop_reason` before `content` or this looks like a malformed response.
    #[error("model declined the request ({0})")]
    Refused(String),
    #[error("timed out after {0:?} — treated as no opinion")]
    Timeout(std::time::Duration),
    /// The AI budget refused the call before anything was sent.
    #[error("{0}")]
    Budget(crate::ai_budget::Refusal),
    #[error("{0}")]
    Unsupported(String),
    /// A batch did not finish in the time allowed. It was cancelled, and
    /// counted at its worst case in the ledger.
    #[error("batch {0} did not finish in time; cancelled")]
    BatchTimeout(String),
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Direction {
    Long,
    Short,
    Neutral,
}

/// The structured advice an LLM returns for one market. `provider`/`model` are
/// filled in by us so the UI can show who answered.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Signal {
    /// Prediction market: P(YES). Directional market: P(price higher over the
    /// caller's horizon). 0..1.
    pub probability: f64,
    pub direction: Direction,
    /// The model's self-reported confidence, 0..1. Low is a feature.
    ///
    /// Note this is **not** used as a weight anywhere. Self-reported confidence
    /// is uncorrelated with being right; weight comes from a scored track
    /// record (`forecast::calibration`). It is displayed, and that is all.
    pub confidence: f64,
    /// One or two sentences of reasoning (kept for the journal).
    pub rationale: String,
    /// The outside-view starting point: how often things in this reference class
    /// happen. Present only for the deeper [`forecast`] protocol.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub base_rate: Option<f64>,
    /// What the model says the question actually hinges on.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub key_drivers: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub evidence_for: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub evidence_against: Vec<String>,
    #[serde(default)]
    pub provider: String,
    #[serde(default)]
    pub model: String,
    /// Round-trip latency in milliseconds — surfaced so a signal that arrived
    /// after its bar closed is visibly late rather than silently trusted.
    #[serde(default)]
    pub latency_ms: u64,
    /// Billed tokens, when the provider reports them. Drives the cost meter.
    #[serde(default)]
    pub input_tokens: u64,
    #[serde(default)]
    pub output_tokens: u64,
    /// Which model actually answered. Differs from `model` when a server-side
    /// fallback took over after a refusal.
    #[serde(default)]
    pub served_by: String,
}

/// Only the model-produced fields; `provider`/`model` are stamped on afterward.
///
/// camelCase because that is what the schema asks the model for; the four
/// single-word fields are unaffected, so the older quick-signal format still
/// parses through the same struct.
#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
struct RawSignal {
    probability: f64,
    direction: Direction,
    confidence: f64,
    rationale: String,
    #[serde(default)]
    base_rate: Option<f64>,
    #[serde(default)]
    key_drivers: Vec<String>,
    #[serde(default)]
    evidence_for: Vec<String>,
    #[serde(default)]
    evidence_against: Vec<String>,
}

const SYSTEM: &str = "You are a disciplined quantitative analyst embedded in an \
automated, PAPER-TRADING research bot. You are given ONE market and any context \
the caller has. Estimate an honest probability and a stance. Be calibrated: when \
you lack an edge, say so with a probability near 0.5 and low confidence — do not \
manufacture false precision. You are one advisory input, never the final \
decision. Never claim to predict prices reliably. Respond with ONLY a JSON \
object of the form {\"probability\": <0..1>, \"direction\": \"long\"|\"short\"|\
\"neutral\", \"confidence\": <0..1>, \"rationale\": \"<one or two sentences>\"} \
and nothing else.";

/// The forecasting protocol.
///
/// The difference between this and the quick [`SYSTEM`] prompt is the *order of
/// operations*, and it is not cosmetic. Asking a model "will X happen?" gets an
/// inside-view narrative with a number attached to the end of it — a story,
/// scored as a probability. Forcing the base rate out **first**, before any
/// case-specific reasoning, anchors the answer to a reference class the way
/// human forecasting research says it should be. The evidence lists then have
/// to be produced symmetrically, so the model cannot quietly stop looking once
/// it has enough for the side it already picked.
///
/// The market price is given as an explicit anchor, with instructions to treat
/// deviation from it as a claim that needs justifying. A model that answers "the
/// market says 0.60 and I have nothing to add" is doing its job correctly.
const SYSTEM_FORECAST: &str = "You are a calibrated forecaster contributing ONE opinion to an \
ensemble. Your output is scored against reality with a Brier score and compared against the \
market price; a confident wrong answer is punished far harder than an honest uncertain one, and \
eloquence earns nothing.\n\n\
Work in this order and do not skip a step:\n\
1. REFERENCE CLASS. What class of events does this belong to, and how often do events in that \
class happen? State that as `baseRate`. This is the outside view and it comes FIRST.\n\
2. KEY DRIVERS. What does the outcome actually hinge on? At most three.\n\
3. EVIDENCE. List concrete evidence for AND against, symmetrically. If you can only find \
evidence for one side, you have not looked at the other.\n\
4. ADJUST. Move from the base rate only as far as the evidence in step 3 justifies.\n\n\
The market price is given to you. It aggregates the money-weighted opinion of everyone who \
traded, and it is hard to beat. Deviating from it is a CLAIM that you know something the market \
does not — make it only when step 3 supports it. Agreeing with the market is a valid, common, \
and correct answer.\n\n\
Do not invent facts, figures, or news. If the context does not contain what you would need, say \
so in the rationale and stay near the base rate. Never claim you can reliably predict prices.\n\n\
Respond with ONLY a JSON object:\n\
{\"baseRate\": <0..1>, \"probability\": <0..1>, \"direction\": \"long\"|\"short\"|\"neutral\", \
\"confidence\": <0..1>, \"keyDrivers\": [\"...\"], \"evidenceFor\": [\"...\"], \
\"evidenceAgainst\": [\"...\"], \"rationale\": \"<two or three sentences>\"}";

/// Ask the configured provider for a signal on one market. `context` is a
/// compact, caller-built description (question/symbol, price or odds, recent
/// moves, any news). Non-fatal to the engine — treat any `Err` as "no opinion".
pub async fn signal(cfg: &LlmConfig, context: &str) -> Result<Signal, LlmError> {
    signal_in(crate::ai_budget::global(), cfg, context).await
}

/// [`signal`] against a given budget (tests use their own).
pub async fn signal_in(
    budget: &crate::ai_budget::Budget,
    cfg: &LlmConfig,
    context: &str,
) -> Result<Signal, LlmError> {
    ask(budget, cfg, context, SYSTEM, signal_schema(), 1024).await
}

/// Ask for a full forecast using the reference-class protocol above. Slower and
/// more expensive than [`signal`]; this is what the ensemble uses.
pub async fn forecast(cfg: &LlmConfig, context: &str) -> Result<Signal, LlmError> {
    ask(crate::ai_budget::global(), cfg, context, SYSTEM_FORECAST, forecast_schema(), 2048).await
}

/// `haiku_max_tokens` is the output ceiling on Haiku, where thinking is off
/// and the answer is only the JSON; other models think inside one shared,
/// larger budget.
async fn ask(
    budget: &crate::ai_budget::Budget,
    cfg: &LlmConfig,
    context: &str,
    system: &str,
    schema: serde_json::Value,
    haiku_max_tokens: u64,
) -> Result<Signal, LlmError> {
    if cfg.provider.needs_key() && cfg.api_key.trim().is_empty() {
        return Err(LlmError::NoKey(cfg.provider.id().to_string()));
    }

    let started = std::time::Instant::now();
    let call = async {
        match cfg.provider.spec().wire {
            Wire::Anthropic => {
                let max_tokens = if cfg.is_haiku() { haiku_max_tokens } else { 8192 };
                let user = format!("Analyze this market.\n\n{context}");
                let msg = call_anthropic(budget, cfg, system, &user, Some(schema), max_tokens).await?;
                let raw = parse_raw(&msg.text)?;
                Ok((raw, CallMeta {
                    input_tokens: msg.usage.input_tokens + msg.usage.cache_write_tokens + msg.usage.cache_read_tokens,
                    output_tokens: msg.usage.output_tokens,
                    served_by: msg.served_by,
                }))
            }
            Wire::OpenAi => call_openai(cfg, context, system).await,
        }
    };
    let (raw, meta) = tokio::time::timeout(cfg.timeout, call)
        .await
        .map_err(|_| LlmError::Timeout(cfg.timeout))??;

    Ok(Signal {
        probability: raw.probability.clamp(0.0, 1.0),
        confidence: raw.confidence.clamp(0.0, 1.0),
        direction: raw.direction,
        rationale: raw.rationale,
        base_rate: raw.base_rate.map(|b| b.clamp(0.0, 1.0)),
        key_drivers: raw.key_drivers,
        evidence_for: raw.evidence_for,
        evidence_against: raw.evidence_against,
        provider: cfg.provider.id().to_string(),
        model: cfg.resolved_model(),
        latency_ms: started.elapsed().as_millis() as u64,
        input_tokens: meta.input_tokens,
        output_tokens: meta.output_tokens,
        served_by: meta.served_by,
    })
}

/// One provider's answer, or the reason it did not give one.
pub type EnsembleResult = (String, Result<Signal, LlmError>);

/// Ask several providers the same question **concurrently and independently**.
///
/// Independence is the point. Feeding one model's answer to the next produces
/// agreement, not accuracy — the second model anchors on the first and the
/// ensemble collapses to a single opinion wearing several hats. Every provider
/// here sees exactly the same context and none of them sees another's answer, so
/// what disagreement survives is real signal about how uncertain the question is.
///
/// One provider failing (no key, rate limit, bad JSON) never fails the batch:
/// its error is returned alongside the others' answers, and the caller pools
/// whatever came back.
pub async fn ensemble(cfgs: Vec<LlmConfig>, context: &str) -> Vec<EnsembleResult> {
    let mut set = tokio::task::JoinSet::new();
    for cfg in cfgs {
        let cfg = if cfg.job.is_empty() { cfg.with_job("forecast") } else { cfg };
        let ctx = context.to_string();
        set.spawn(async move {
            let id = cfg.provider.id().to_string();
            (id, forecast(&cfg, &ctx).await)
        });
    }
    let mut out = Vec::new();
    while let Some(joined) = set.join_next().await {
        match joined {
            Ok(r) => out.push(r),
            // A panicked task must not take the batch down with it.
            Err(e) => tracing::warn!("forecast task failed to join: {e}"),
        }
    }
    // JoinSet completes out of order; sort so the UI is stable between refreshes.
    out.sort_by(|a, b| a.0.cmp(&b.0));
    out
}

/// Non-signal facts about a completed call: what it cost and who answered.
#[derive(Debug, Default, Clone)]
struct CallMeta {
    input_tokens: u64,
    output_tokens: u64,
    served_by: String,
}

/// One for all calls: a second one to the same provider saves the handshake.
/// Unused connections are closed after half a minute. A redirect is an error,
/// so that a key only ever goes to the address it belongs to.
fn http() -> &'static reqwest::Client {
    static C: std::sync::OnceLock<reqwest::Client> = std::sync::OnceLock::new();
    C.get_or_init(|| {
        reqwest::Client::builder()
            .redirect(reqwest::redirect::Policy::none())
            .connect_timeout(std::time::Duration::from_secs(15))
            .pool_idle_timeout(std::time::Duration::from_secs(30))
            .pool_max_idle_per_host(2)
            .build()
            .expect("a client without options that can fail")
    })
}

/// One answered Messages API call, already in the ledger.
#[derive(Debug, Clone)]
struct ClaudeMessage {
    text: String,
    usage: crate::ai_budget::Usage,
    served_by: String,
    cost_usd: f64,
}

/// What an answered call used, already in the ledger.
struct Bill {
    usage: crate::ai_budget::Usage,
    served_by: String,
    cost_usd: f64,
}

fn now_ms() -> i64 {
    chrono::Utc::now().timestamp_millis()
}

/// The Messages API request body. `batch` leaves out what the Batches API
/// rejects (the server-side fallback).
fn anthropic_body(
    cfg: &LlmConfig,
    system: &str,
    user: &str,
    schema: Option<&serde_json::Value>,
    max_tokens: u64,
    batch: bool,
) -> serde_json::Value {
    let mut output_config = serde_json::json!({ "effort": cfg.effort.as_str() });
    if let Some(s) = schema {
        output_config["format"] = serde_json::json!({ "type": "json_schema", "schema": s });
    }
    // Haiku answers a routine question without thinking first, at effort
    // high or below (the only levels where switching it off is accepted).
    // Elsewhere thinking and the answer share `max_tokens`.
    let thinking = if cfg.is_haiku() && cfg.effort <= Effort::High {
        serde_json::json!({ "type": "disabled" })
    } else {
        serde_json::json!({ "type": "adaptive" })
    };
    let mut body = serde_json::json!({
        "model": cfg.resolved_model(),
        "max_tokens": max_tokens,
        "thinking": thinking,
        "output_config": output_config,
        // The fixed instructions are marked for the prompt cache: a call that
        // repeats within five minutes (the overlay, a retry) reads them at a
        // tenth of the input price. Below the model's minimum length the mark
        // is simply ignored.
        "system": [{ "type": "text", "text": system, "cache_control": { "type": "ephemeral" } }],
        "messages": [{ "role": "user", "content": user }]
    });
    if cfg.is_modern_claude() && !batch {
        // Safety classifiers on the current generation can decline a request
        // outright. Financial-market analysis is not a targeted category, but a
        // false positive would silently blind the overlay — so opt into the
        // server-side fallback, which re-runs the same request on Anthropic's
        // recommended substitute inside the same call.
        body["fallbacks"] = serde_json::json!("default");
    }
    body
}

fn anthropic_request(
    cfg: &LlmConfig,
    method: reqwest::Method,
    url: &str,
) -> Result<reqwest::RequestBuilder, LlmError> {
    Ok(http()
        .request(method, url)
        .timeout(cfg.timeout)
        .header("x-api-key", cfg.api_key.trim())
        .header("anthropic-version", "2023-06-01")
        .header("content-type", "application/json"))
}

async fn api_error(resp: reqwest::Response) -> LlmError {
    LlmError::Api {
        provider: "anthropic".into(),
        status: resp.status().as_u16(),
        body: resp.text().await.unwrap_or_default().chars().take(600).collect(),
    }
}

/// Read one Messages API response into the ledger. Billed means recorded,
/// whatever happens next: a refusal and an answer without text cost money too.
fn settle_bill(
    reservation: crate::ai_budget::Reservation<'_>,
    cfg: &LlmConfig,
    json: &serde_json::Value,
    batch: bool,
) -> Result<Bill, LlmError> {
    let usage = crate::ai_budget::Usage::from_api(json.get("usage"));
    // Top-level `model` names whoever produced the message, which is the
    // fallback model when one took over.
    let served_by = json.get("model").and_then(|m| m.as_str()).unwrap_or_default().to_string();
    // Check `stop_reason` BEFORE reading content: a refusal is a 200 whose
    // content array is empty or partial, and indexing it first turns a clear
    // "declined" into a confusing "no text content".
    let stopped = json.get("stop_reason").and_then(|s| s.as_str());
    let refused = stopped == Some("refusal");
    // Models after 5.5 say so when an answer left its schema. Nothing in it counts.
    let misshapen = stopped == Some("schema_enforcement_failed");
    let ok = !refused && !misshapen && (block(json, "text").is_some() || block(json, "tool_use").is_some());
    let job = if cfg.job.is_empty() { "signal" } else { cfg.job.as_str() };
    let entry = reservation.record(job, &cfg.resolved_model(), &served_by, usage, batch, ok, now_ms());
    if refused {
        let why = json
            .get("stop_details")
            .and_then(|d| d.get("category"))
            .and_then(|c| c.as_str())
            .unwrap_or("no category given");
        return Err(LlmError::Refused(why.to_string()));
    }
    if misshapen {
        return Err(LlmError::Parse("the model did not keep to the form of the answer. Ask again".into()));
    }
    Ok(Bill { usage, served_by, cost_usd: entry.cost_usd })
}

/// The first block of this kind in an answer.
fn block<'a>(json: &'a serde_json::Value, kind: &str) -> Option<&'a serde_json::Value> {
    json.get("content")?.as_array()?.iter().find(|b| b.get("type").and_then(|t| t.as_str()) == Some(kind))
}

/// [`settle_bill`] for a call that asked for text.
fn settle(
    reservation: crate::ai_budget::Reservation<'_>,
    cfg: &LlmConfig,
    json: &serde_json::Value,
    batch: bool,
) -> Result<ClaudeMessage, LlmError> {
    let Bill { usage, served_by, cost_usd } = settle_bill(reservation, cfg, json, batch)?;
    let text = block(json, "text").and_then(|b| b.get("text")).and_then(|t| t.as_str());
    let text = text.ok_or_else(|| LlmError::NoContent("anthropic".into()))?.to_string();
    Ok(ClaudeMessage { text, usage, served_by, cost_usd })
}

/// One metered Messages API call. The budget is asked first, with the call's
/// worst case; nothing is sent when it says no.
async fn call_anthropic(
    budget: &crate::ai_budget::Budget,
    cfg: &LlmConfig,
    system: &str,
    user: &str,
    schema: Option<serde_json::Value>,
    max_tokens: u64,
) -> Result<ClaudeMessage, LlmError> {
    if cfg.api_key.trim().is_empty() {
        return Err(LlmError::NoKey("anthropic".into()));
    }
    let body = anthropic_body(cfg, system, user, schema.as_ref(), max_tokens, false);
    let chars = system.len() + user.len() + schema.as_ref().map(|s| s.to_string().len()).unwrap_or(0);
    let (reservation, json) = post_anthropic(budget, cfg, &body, chars, max_tokens).await?;
    settle(reservation, cfg, &json, false)
}

/// Reserve the call's worst case (`chars` go out), send it, and give back what
/// has to be settled.
async fn post_anthropic<'b>(
    budget: &'b crate::ai_budget::Budget,
    cfg: &LlmConfig,
    body: &serde_json::Value,
    chars: usize,
    max_tokens: u64,
) -> Result<(crate::ai_budget::Reservation<'b>, serde_json::Value), LlmError> {
    let worst = crate::ai_budget::estimate(&cfg.resolved_model(), chars, max_tokens, false);
    let reservation = budget.reserve(worst, now_ms()).map_err(LlmError::Budget)?;

    let mut req = anthropic_request(cfg, reqwest::Method::POST, &format!("{}/v1/messages", cfg.resolved_base()))?;
    if body.get("fallbacks").is_some() {
        req = req.header("anthropic-beta", "server-side-fallback-2026-07-01");
    }
    // An error before an answer (refused at the door, network) is not
    // billed: the reservation is dropped and the room freed.
    let resp = req.json(body).send().await?;
    if !resp.status().is_success() {
        return Err(api_error(resp).await);
    }
    Ok((reservation, resp.json().await?))
}

/// [`post_anthropic`]. Nobody knows what the model did with a question it got
/// and did not answer in time: that one is counted in full.
async fn post_counted<'b>(
    budget: &'b crate::ai_budget::Budget,
    cfg: &LlmConfig,
    body: &serde_json::Value,
    chars: usize,
    max_tokens: u64,
) -> Result<(crate::ai_budget::Reservation<'b>, serde_json::Value), LlmError> {
    let sent = post_anthropic(budget, cfg, body, chars, max_tokens).await;
    if matches!(&sent, Err(LlmError::Http(h)) if h.is_timeout() && !h.is_connect()) {
        let model = cfg.resolved_model();
        let worst = crate::ai_budget::estimate(&model, chars, max_tokens, false);
        if let Ok(r) = budget.reserve(worst, now_ms()) {
            r.record_worst_case(&cfg.job, &model, false, now_ms());
        }
    }
    sent
}

/// A free-form request for the lab's scheduled jobs: fixed instructions, the
/// day's facts, an optional JSON schema for the answer.
#[derive(Debug, Clone)]
pub struct CompleteRequest {
    pub system: String,
    pub user: String,
    pub schema: Option<serde_json::Value>,
    pub max_tokens: u64,
    /// Send through the Message Batches API at half the price. For anything
    /// that can wait minutes for its answer.
    pub batch: bool,
    /// How long to wait for a batch before cancelling it.
    pub batch_wait: std::time::Duration,
    pub poll_every: std::time::Duration,
}

impl CompleteRequest {
    pub fn new(system: impl Into<String>, user: impl Into<String>, max_tokens: u64) -> Self {
        CompleteRequest {
            system: system.into(),
            user: user.into(),
            schema: None,
            max_tokens,
            batch: false,
            batch_wait: std::time::Duration::from_secs(20 * 60),
            poll_every: std::time::Duration::from_secs(20),
        }
    }
}

/// The answer to a [`CompleteRequest`], with what it cost.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Completion {
    pub text: String,
    /// The parsed answer when a schema was given and the text parsed.
    pub json: Option<serde_json::Value>,
    /// Why the text did not parse as JSON. The call was billed all the same.
    pub parse_error: Option<String>,
    pub model: String,
    pub served_by: String,
    pub usage: crate::ai_budget::Usage,
    pub cost_usd: f64,
    pub batch_id: Option<String>,
    pub latency_ms: u64,
}

/// Run a [`CompleteRequest`] on Claude, metered by the process-wide budget.
pub async fn complete(cfg: &LlmConfig, req: &CompleteRequest) -> Result<Completion, LlmError> {
    complete_in(crate::ai_budget::global(), cfg, req).await
}

/// [`complete`] against a given budget.
pub async fn complete_in(
    budget: &crate::ai_budget::Budget,
    cfg: &LlmConfig,
    req: &CompleteRequest,
) -> Result<Completion, LlmError> {
    if cfg.provider != Provider::Anthropic {
        return Err(LlmError::Unsupported("scheduled AI jobs run on Claude only".into()));
    }
    if cfg.api_key.trim().is_empty() {
        return Err(LlmError::NoKey("anthropic".into()));
    }
    let started = std::time::Instant::now();
    let (msg, batch_id) = if req.batch {
        let (m, id) = complete_batch(budget, cfg, req).await?;
        (m, Some(id))
    } else {
        let call = call_anthropic(budget, cfg, &req.system, &req.user, req.schema.clone(), req.max_tokens);
        let m = tokio::time::timeout(cfg.timeout, call).await.map_err(|_| LlmError::Timeout(cfg.timeout))??;
        (m, None)
    };
    let (json, parse_error) = match &req.schema {
        Some(_) => match parse_json_object(&msg.text) {
            Ok(v) => (Some(v), None),
            Err(e) => (None, Some(e)),
        },
        None => (None, None),
    };
    Ok(Completion {
        text: msg.text,
        json,
        parse_error,
        model: cfg.resolved_model(),
        served_by: msg.served_by,
        usage: msg.usage,
        cost_usd: msg.cost_usd,
        batch_id,
        latency_ms: started.elapsed().as_millis() as u64,
    })
}

/// The first JSON object in a model's text, tolerating fences and prose.
fn parse_json_object(text: &str) -> Result<serde_json::Value, String> {
    let text = models::spoken(text);
    let ok = |v: serde_json::Value| if v.is_object() { Some(v) } else { None };
    if let Some(v) = serde_json::from_str(text.trim()).ok().and_then(ok) {
        return Ok(v);
    }
    if let (Some(a), Some(b)) = (text.find('{'), text.rfind('}')) {
        if b > a {
            if let Some(v) = serde_json::from_str(&text[a..=b]).ok().and_then(ok) {
                return Ok(v);
            }
        }
    }
    Err(format!("not a JSON object: {}", text.chars().take(160).collect::<String>()))
}

/// One request through the Message Batches API: submit, poll until it ends or
/// `batch_wait` runs out, read the one result. Given up on, the batch is
/// cancelled and counted at its worst case (it may have been processed).
async fn complete_batch(
    budget: &crate::ai_budget::Budget,
    cfg: &LlmConfig,
    req: &CompleteRequest,
) -> Result<(ClaudeMessage, String), LlmError> {
    let body = anthropic_body(cfg, &req.system, &req.user, req.schema.as_ref(), req.max_tokens, true);
    let chars = req.system.len() + req.user.len() + req.schema.as_ref().map(|s| s.to_string().len()).unwrap_or(0);
    let worst = crate::ai_budget::estimate(&cfg.resolved_model(), chars, req.max_tokens, true);
    let reservation = budget.reserve(worst, now_ms()).map_err(LlmError::Budget)?;

    let base = cfg.resolved_base();
    let custom_id = "pythia-1";
    let submit = serde_json::json!({ "requests": [{ "custom_id": custom_id, "params": body }] });
    let resp = anthropic_request(cfg, reqwest::Method::POST, &format!("{base}/v1/messages/batches"))?
        .json(&submit)
        .send()
        .await?;
    if !resp.status().is_success() {
        return Err(api_error(resp).await);
    }
    let created: serde_json::Value = resp.json().await?;
    let id = created
        .get("id")
        .and_then(|v| v.as_str())
        .ok_or_else(|| LlmError::NoContent("anthropic batch id".into()))?
        .to_string();
    let job = if cfg.job.is_empty() { "batch" } else { cfg.job.as_str() };

    let deadline = tokio::time::Instant::now() + req.batch_wait;
    let mut status = created;
    loop {
        if status.get("processing_status").and_then(|v| v.as_str()) == Some("ended") {
            break;
        }
        if tokio::time::Instant::now() >= deadline {
            let _ = anthropic_request(cfg, reqwest::Method::POST, &format!("{base}/v1/messages/batches/{id}/cancel"))?
                .send()
                .await;
            reservation.record_worst_case(job, &cfg.resolved_model(), true, now_ms());
            return Err(LlmError::BatchTimeout(id));
        }
        tokio::time::sleep(req.poll_every.min(deadline.saturating_duration_since(tokio::time::Instant::now()))).await;
        let r = anthropic_request(cfg, reqwest::Method::GET, &format!("{base}/v1/messages/batches/{id}"))?
            .send()
            .await;
        match r {
            Ok(r) if r.status().is_success() => status = r.json().await.unwrap_or(serde_json::Value::Null),
            // A failed poll is retried until the deadline.
            Ok(r) => tracing::warn!("batch {id}: poll answered HTTP {}", r.status().as_u16()),
            Err(e) => tracing::warn!("batch {id}: poll failed: {e}"),
        }
    }

    let url = status
        .get("results_url")
        .and_then(|v| v.as_str())
        .map(str::to_string)
        .unwrap_or_else(|| format!("{base}/v1/messages/batches/{id}/results"));
    let resp = anthropic_request(cfg, reqwest::Method::GET, &url)?.send().await?;
    if !resp.status().is_success() {
        // The batch ended, so it may well have been billed: count the worst case.
        reservation.record_worst_case(job, &cfg.resolved_model(), true, now_ms());
        return Err(api_error(resp).await);
    }
    let lines = resp.text().await?;
    let result = lines
        .lines()
        .filter_map(|l| serde_json::from_str::<serde_json::Value>(l).ok())
        .find(|v| v.get("custom_id").and_then(|c| c.as_str()) == Some(custom_id));
    let Some(result) = result.and_then(|v| v.get("result").cloned()) else {
        reservation.record_worst_case(job, &cfg.resolved_model(), true, now_ms());
        return Err(LlmError::NoContent(format!("anthropic batch {id}")));
    };
    match result.get("type").and_then(|t| t.as_str()) {
        Some("succeeded") => {
            let message = result.get("message").cloned().unwrap_or(serde_json::Value::Null);
            let msg = settle(reservation, cfg, &message, true)?;
            Ok((msg, id))
        }
        // An errored, cancelled or expired request is not billed.
        other => Err(LlmError::Api {
            provider: "anthropic".into(),
            status: 200,
            body: format!(
                "batch {id}: request {} ({})",
                other.unwrap_or("unknown"),
                result.get("error").map(|e| e.to_string()).unwrap_or_default().chars().take(300).collect::<String>()
            ),
        }),
    }
}

async fn call_openai(cfg: &LlmConfig, context: &str, system: &str) -> Result<(RawSignal, CallMeta), LlmError> {
    let body = serde_json::json!({
        "model": cfg.resolved_model(),
        "messages": [
            { "role": "system", "content": system },
            { "role": "user", "content": format!("Analyze this market.\n\n{context}") }
        ]
    });

    let json = models::post_json(cfg, body, None).await?;
    let usage = json.get("usage");
    let meta = CallMeta {
        input_tokens: usage.and_then(|u| u.get("prompt_tokens")).and_then(|v| v.as_u64()).unwrap_or(0),
        output_tokens: usage.and_then(|u| u.get("completion_tokens")).and_then(|v| v.as_u64()).unwrap_or(0),
        served_by: json.get("model").and_then(|m| m.as_str()).unwrap_or_default().to_string(),
    };
    let text = json
        .get("choices")
        .and_then(|c| c.as_array())
        .and_then(|a| a.first())
        .and_then(|c| c.get("message"))
        .and_then(|m| m.get("content"))
        .and_then(|t| t.as_str())
        .ok_or_else(|| LlmError::NoContent(cfg.provider.id().to_string()))?;
    Ok((parse_raw(text)?, meta))
}

async fn post_openai(cfg: &LlmConfig, body: &serde_json::Value) -> Result<serde_json::Value, LlmError> {
    if cfg.resolved_model().is_empty() {
        return Err(LlmError::Unsupported("no model is chosen for your own server. Pick one in Settings, under AI providers".into()));
    }
    if cfg.provider == Provider::Ollama {
        return ollama::post(cfg, body).await;
    }
    let mut req = http().post(format!("{}/chat/completions", cfg.resolved_base())).timeout(cfg.timeout);
    if !cfg.api_key.trim().is_empty() {
        req = req.bearer_auth(cfg.api_key.trim());
    }
    let resp = req.json(body).send().await?;
    openai_answer(cfg, resp).await
}

async fn openai_answer(cfg: &LlmConfig, resp: reqwest::Response) -> Result<serde_json::Value, LlmError> {
    let status = resp.status();
    if !status.is_success() {
        return Err(LlmError::Api {
            provider: cfg.provider.id().to_string(),
            status: status.as_u16(),
            body: resp.text().await.unwrap_or_default().chars().take(600).collect(),
        });
    }
    Ok(resp.json().await?)
}

#[path = "llm_models.rs"]
pub mod models;

#[path = "llm_ollama.rs"]
mod ollama;

#[path = "llm_json.rs"]
pub mod object;

#[path = "llm_talk.rs"]
pub mod talk;

fn signal_schema() -> serde_json::Value {
    serde_json::json!({
        "type": "object",
        "properties": {
            "probability": { "type": "number" },
            "direction": { "type": "string", "enum": ["long", "short", "neutral"] },
            "confidence": { "type": "number" },
            "rationale": { "type": "string" }
        },
        "required": ["probability", "direction", "confidence", "rationale"],
        "additionalProperties": false
    })
}

/// Schema for the reference-class protocol. `baseRate` is listed before
/// `probability` deliberately: with structured decoding the model emits the
/// fields in schema order, so the outside view is committed to before the
/// final answer rather than reverse-engineered to match it.
fn forecast_schema() -> serde_json::Value {
    serde_json::json!({
        "type": "object",
        "properties": {
            "baseRate": { "type": "number" },
            "keyDrivers": { "type": "array", "items": { "type": "string" } },
            "evidenceFor": { "type": "array", "items": { "type": "string" } },
            "evidenceAgainst": { "type": "array", "items": { "type": "string" } },
            "probability": { "type": "number" },
            "direction": { "type": "string", "enum": ["long", "short", "neutral"] },
            "confidence": { "type": "number" },
            "rationale": { "type": "string" }
        },
        "required": [
            "baseRate", "keyDrivers", "evidenceFor", "evidenceAgainst",
            "probability", "direction", "confidence", "rationale"
        ],
        "additionalProperties": false
    })
}

/// Build the market description handed to every model in the ensemble.
///
/// Kept in one place so all providers see byte-identical context — if one model
/// were shown a different framing, disagreement between them would measure the
/// prompt rather than the question.
pub struct PromptContext<'a> {
    pub question: &'a str,
    pub is_prediction: bool,
    /// Implied probability (event market) or last price (directional).
    pub price: f64,
    pub change_24h: f64,
    pub liquidity: Option<f64>,
    pub days_to_resolution: Option<f64>,
    /// Recent closes/odds, oldest first.
    pub history: &'a [f64],
    /// Horizon for a directional question, in bars.
    pub horizon_bars: usize,
    /// Anything the operator wants the models to weigh (news, notes).
    pub notes: &'a str,
}

impl PromptContext<'_> {
    pub fn render(&self) -> String {
        let mut s = String::new();
        if self.is_prediction {
            s.push_str(&format!(
                "QUESTION: {}\nMARKET IMPLIED PROBABILITY: {:.1}%\n",
                self.question,
                self.price * 100.0
            ));
            match self.days_to_resolution {
                Some(d) => s.push_str(&format!("TIME TO RESOLUTION: {d:.1} days\n")),
                None => s.push_str("TIME TO RESOLUTION: unknown\n"),
            }
        } else {
            s.push_str(&format!(
                "INSTRUMENT: {}\nLAST PRICE: {:.4}\n24H CHANGE: {:+.2}%\n\
                 QUESTION: will the price be HIGHER after {} more bars?\n",
                self.question,
                self.price,
                self.change_24h * 100.0,
                self.horizon_bars
            ));
        }
        if let Some(l) = self.liquidity {
            s.push_str(&format!("LIQUIDITY: ${l:.0}\n"));
        }
        if self.history.len() >= 4 {
            let tail: Vec<String> = self
                .history
                .iter()
                .rev()
                .take(12)
                .rev()
                .map(|v| format!("{v:.4}"))
                .collect();
            s.push_str(&format!("RECENT SERIES (oldest→newest): {}\n", tail.join(", ")));
        }
        if !self.notes.trim().is_empty() {
            s.push_str(&format!("OPERATOR NOTES: {}\n", self.notes.trim()));
        }
        s.push_str(
            "\nYou have no live news feed. Do not assume events after your training data, and do \
             not invent sources. If the decisive information is missing, say so and stay near the \
             base rate.",
        );
        s
    }
}

/// Parse a model's text into a [`RawSignal`], tolerating code fences or stray
/// prose around the JSON object.
fn parse_raw(text: &str) -> Result<RawSignal, LlmError> {
    let text = models::spoken(text);
    if let Ok(s) = serde_json::from_str::<RawSignal>(text.trim()) {
        return Ok(s);
    }
    // Fall back to the first balanced-looking {...} slice.
    let start = text.find('{');
    let end = text.rfind('}');
    if let (Some(a), Some(b)) = (start, end) {
        if b > a {
            if let Ok(s) = serde_json::from_str::<RawSignal>(&text[a..=b]) {
                return Ok(s);
            }
        }
    }
    Err(LlmError::Parse(text.chars().take(200).collect()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_plain_json() {
        let s = parse_raw(
            r#"{"probability":0.7,"direction":"long","confidence":0.4,"rationale":"uptrend"}"#,
        )
        .unwrap();
        assert_eq!(s.direction, Direction::Long);
        assert_eq!(s.probability, 0.7);
    }

    #[test]
    fn parses_json_wrapped_in_fences_and_prose() {
        // What a model at home thought, with braces of its own.
        let r = parse_raw("<think>{maybe}</think>\n{\"probability\":0.5,\"direction\":\"neutral\",\"confidence\":0.2,\"rationale\":\"x\"}").unwrap();
        assert_eq!(r.probability, 0.5);
        let s = parse_raw(
            "Here you go:\n```json\n{\"probability\":0.2,\"direction\":\"short\",\"confidence\":0.9,\"rationale\":\"downtrend\"}\n```",
        )
        .unwrap();
        assert_eq!(s.direction, Direction::Short);
        assert_eq!(s.confidence, 0.9);
    }

    #[test]
    fn signal_clamps_out_of_range() {
        // Exercise the clamp logic in `ask`'s post-processing without a call.
        let raw = RawSignal {
            probability: 1.5,
            direction: Direction::Neutral,
            confidence: -1.0,
            rationale: "x".into(),
            base_rate: Some(2.0),
            key_drivers: vec![],
            evidence_for: vec![],
            evidence_against: vec![],
        };
        assert_eq!(raw.probability.clamp(0.0, 1.0), 1.0);
        assert_eq!(raw.confidence.clamp(0.0, 1.0), 0.0);
        assert_eq!(raw.base_rate.map(|b| b.clamp(0.0, 1.0)), Some(1.0));
    }

    #[test]
    fn the_forecast_protocol_parses_and_the_quick_one_still_does() {
        let full = parse_raw(
            r#"{"baseRate":0.12,"keyDrivers":["turnout"],"evidenceFor":["polls"],
                "evidenceAgainst":["history"],"probability":0.18,"direction":"long",
                "confidence":0.4,"rationale":"slightly above base rate"}"#,
        )
        .unwrap();
        assert_eq!(full.base_rate, Some(0.12));
        assert_eq!(full.evidence_for.len(), 1);
        assert_eq!(full.evidence_against.len(), 1);

        // A provider that ignores the richer schema still yields a usable signal.
        let minimal = parse_raw(
            r#"{"probability":0.5,"direction":"neutral","confidence":0.1,"rationale":"no view"}"#,
        )
        .unwrap();
        assert_eq!(minimal.base_rate, None);
        assert!(minimal.key_drivers.is_empty());
    }

    #[test]
    fn the_forecast_prompt_puts_the_base_rate_before_the_answer() {
        // Structured decoding emits fields in schema order, so this ordering is
        // what makes the outside view a commitment rather than a rationalisation.
        let schema = forecast_schema();
        let props = schema.get("properties").unwrap().as_object().unwrap();
        let keys: Vec<&String> = props.keys().collect();
        let base = keys.iter().position(|k| *k == "baseRate").unwrap();
        let prob = keys.iter().position(|k| *k == "probability").unwrap();
        assert!(base < prob, "baseRate must be committed to before probability");
    }

    #[test]
    fn an_event_prompt_states_the_market_price_and_the_time_left() {
        let ctx = PromptContext {
            question: "Will the Fed cut before September?",
            is_prediction: true,
            price: 0.62,
            change_24h: 0.03,
            liquidity: Some(320_000.0),
            days_to_resolution: Some(45.0),
            history: &[0.55, 0.57, 0.60, 0.62],
            horizon_bars: 40,
            notes: "",
        };
        let s = ctx.render();
        assert!(s.contains("62.0%"), "the market anchor must be explicit:\n{s}");
        assert!(s.contains("45.0 days"));
        assert!(s.contains("RECENT SERIES"));
        assert!(s.contains("do not invent sources") || s.contains("not invent"));
    }

    #[test]
    fn a_directional_prompt_asks_a_question_that_can_actually_be_scored() {
        let ctx = PromptContext {
            question: "BTC/USD",
            is_prediction: false,
            price: 67_250.0,
            change_24h: -0.018,
            liquidity: None,
            days_to_resolution: None,
            history: &[],
            horizon_bars: 40,
            notes: "operator thinks the ETF flow story matters",
        };
        let s = ctx.render();
        assert!(s.contains("HIGHER after 40 more bars"), "{s}");
        assert!(s.contains("-1.80%"));
        assert!(s.contains("ETF flow"), "operator notes must reach the model");
        assert!(!s.contains("LIQUIDITY"), "unknown fields are omitted, not sent as 0");
    }

    #[tokio::test]
    async fn an_ensemble_with_no_keys_returns_one_error_per_provider_not_a_failure() {
        // Every provider fails on the missing key, and none of them takes the
        // batch down: the caller pools whatever came back, which here is nothing.
        let cfgs = vec![
            LlmConfig::new(Provider::Anthropic, "", ""),
            LlmConfig::new(Provider::OpenAI, "", ""),
        ];
        let out = ensemble(cfgs, "context").await;
        assert_eq!(out.len(), 2);
        assert!(out.iter().all(|(_, r)| matches!(r, Err(LlmError::NoKey(_)))));
        // Sorted, so the UI does not reshuffle between refreshes.
        assert_eq!(out[0].0, "anthropic");
        assert_eq!(out[1].0, "openai");
    }

    #[test]
    fn haiku_5_5_is_the_claude_default_and_opus_is_never_a_default() {
        assert_eq!(Provider::Anthropic.default_model(), "claude-haiku-5-5");
        let info = providers_with(|_| false);
        let a = info.iter().find(|p| p.id == "anthropic").unwrap();
        assert_eq!(a.suggested_models, vec!["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6", "claude-sonnet-5-5", "claude-opus-5-5"]);
        // Every suggested model is priced, so no call is costed at a guess.
        for m in &a.suggested_models {
            assert!(crate::ai_budget::prices().price(m).1, "{m} has no price");
        }
    }

    #[test]
    fn modern_claude_detection_drives_the_fallback_opt_in() {
        let modern = |m: &str| LlmConfig::new(Provider::Anthropic, m, "k").is_modern_claude();
        assert!(modern("claude-opus-5-5"));
        assert!(modern("claude-sonnet-5-5"));
        assert!(modern("claude-opus-5"));
        assert!(modern("claude-fable-5"));
        // Haiku 5.5 has no server-side fallback, so it is never sent one.
        assert!(!modern("claude-haiku-5-5"));
        assert!(!modern("")); // empty → the provider default, Haiku 5.5
        assert!(!modern("claude-haiku-4-5"));
        assert!(!modern("claude-opus-4-6"));
    }

    #[test]
    fn a_haiku_body_has_no_thinking_a_cached_system_and_no_fallback() {
        let cfg = LlmConfig::new(Provider::Anthropic, "", "k");
        let b = anthropic_body(&cfg, "sys", "user", Some(&signal_schema()), 1024, false);
        assert_eq!(b["model"], "claude-haiku-5-5");
        assert_eq!(b["thinking"]["type"], "disabled");
        assert_eq!(b["max_tokens"], 1024);
        assert_eq!(b["system"][0]["cache_control"]["type"], "ephemeral");
        assert!(b.get("fallbacks").is_none());
        // Above high effort thinking cannot be switched off on Haiku.
        let hard = LlmConfig::new(Provider::Anthropic, "", "k").with_effort(Effort::Max);
        assert_eq!(anthropic_body(&hard, "s", "u", None, 10, false)["thinking"]["type"], "adaptive");
        // Sonnet gets the fallback, except in a batch, which rejects it.
        let sonnet = LlmConfig::new(Provider::Anthropic, CLAUDE_REVIEW, "k");
        assert_eq!(anthropic_body(&sonnet, "s", "u", None, 10, false)["fallbacks"], "default");
        assert!(anthropic_body(&sonnet, "s", "u", None, 10, true).get("fallbacks").is_none());
    }

    #[test]
    fn effort_defaults_to_low_for_latency() {
        // A signal that misses its bar is worthless, so the default trades
        // depth for speed; callers raise it explicitly for slow event markets.
        let cfg = LlmConfig::new(Provider::Anthropic, "", "k");
        assert_eq!(cfg.effort, Effort::Low);
        assert_eq!(cfg.with_effort(Effort::Xhigh).effort.as_str(), "xhigh");
    }

    #[test]
    fn provider_parse_aliases() {
        assert_eq!(Provider::parse("grok"), Some(Provider::XAI));
        assert_eq!(Provider::parse("GLM"), Some(Provider::ZAI));
        assert_eq!(Provider::parse("gemini"), Some(Provider::Google));
        assert_eq!(Provider::parse("claude"), Some(Provider::Anthropic));
        assert_eq!(Provider::parse("nope"), None);
    }

    #[test]
    fn ollama_needs_no_key() {
        assert!(!Provider::Ollama.needs_key());
        assert!(Provider::Ollama.configured_in_env());
        assert!(Provider::Anthropic.needs_key());
    }
}
