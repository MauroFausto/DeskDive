//! Shared HTTP and image handling for the two visual model roles.
use base64::{Engine, engine::general_purpose::STANDARD};
use image::{ImageEncoder, RgbaImage, codecs::png::PngEncoder, imageops};
use serde_json::{Value, json};

use crate::models::{
    ModelError, ProfileConfig,
    brain::{
        deepseek, openai_compat,
        transport::{self, Transport},
    },
    exchange::{bounded::request_timeout, usage::Billing},
};

#[derive(Clone)]
pub struct Http {
    transport: Transport,
    pub(in crate::models) model: Option<String>,
    billing: Billing,
    timeout_secs: Option<u64>,
    pub vision_max_edge: Option<u32>,
    anthropic: bool,
    chat_path: &'static str,
    chat_options: Value,
}

impl Http {
    pub fn chat(profile: &ProfileConfig, key: Option<&str>) -> Result<Self, ModelError> {
        let mut client = Self::new(profile, key, profile.endpoint_url()?)?;
        if profile.adapter == "deepseek-chat" {
            deepseek::Mode::new(profile).configure(&mut client.chat_options);
        } else {
            if transport::disable_thinking(profile) {
                client.chat_options["chat_template_kwargs"] = json!({"enable_thinking":false});
            }
            if let Some(cache) = &profile.cache {
                openai_compat::cache(&mut client.chat_options, cache);
            }
        }
        Ok(client)
    }

    pub fn new(profile: &ProfileConfig, key: Option<&str>, base: &str) -> Result<Self, ModelError> {
        let mut endpoint = transport::parse_endpoint(base)?;
        if !matches!(endpoint.scheme(), "http" | "https") {
            return Err(ModelError::Config("Invalid HTTP vision endpoint".into()));
        }
        let adapter = profile.adapter.as_str();
        if endpoint.path() == "/" && !matches!(adapter, "ollama" | "deepseek-chat" | "gemini-http")
        {
            endpoint.set_path("/v1");
        }
        let header = match adapter {
            "anthropic" => "x-api-key",
            "gemini-http" => "x-goog-api-key",
            _ => "authorization",
        };
        // A compatible grounder may be configured with a complete custom URL.
        let chat_path = if adapter == "deepseek-chat"
            || endpoint.path().trim_end_matches('/').ends_with("/v1")
        {
            "/chat/completions"
        } else {
            ""
        };
        Ok(Self {
            transport: Transport::new(endpoint.as_str(), key, header)?,
            model: profile.model.clone(),
            billing: Billing::default(),
            timeout_secs: profile.timeout_secs,
            vision_max_edge: profile.vision_max_edge,
            anthropic: adapter == "anthropic",
            chat_path,
            chat_options: json!({"stream":false}),
        })
    }

    pub fn with_billing(mut self, billing: Billing) -> Self {
        if let Some(route) = billing.route() {
            self.vision_max_edge = route.vision_max_edge;
        }
        self.transport = self.transport.with_http_headers(&billing);
        self.billing = billing;
        self
    }

    pub fn accepts_decision_images(&self) -> bool {
        self.billing
            .route()
            .is_none_or(|route| route.capabilities.decision_vision)
    }

    pub async fn post(&self, path: &str, body: Value) -> Result<Value, ModelError> {
        tokio::time::timeout(
            request_timeout(&self.billing, self.timeout_secs),
            self.send(path, body),
        )
        .await
        .map_err(|_| ModelError::DeadlineExceeded)?
    }

    async fn send(&self, path: &str, body: Value) -> Result<Value, ModelError> {
        let mut request = self.transport.post(path);
        if self.anthropic {
            request = request.header("anthropic-version", "2023-06-01");
        }
        let _reservation = self.billing.reserve_http().await?;
        let response = request.json(&body).send().await.map_err(transport_error)?;
        let status = response.status();
        let body = response.json::<Value>().await;
        if let Ok(reply) = &body {
            self.billing.settle_json(reply);
        }
        if !status.is_success() {
            let message = format!("Vision HTTP {status}");
            return Err(match status.as_u16() {
                408 | 429 | 502..=504 => ModelError::Transport(message),
                _ => ModelError::Unavailable(message),
            });
        }
        let response = body.map_err(transport_error)?;
        if let Some(ms) = response
            .pointer("/usage/latency_ms")
            .and_then(Value::as_f64)
            && ms >= 0.
        {
            super::telemetry::record(|trace| trace.server_latency_ms = Some(ms));
        }
        Ok(response)
    }

    pub async fn structured(
        &self,
        prompt: String,
        images: Vec<String>,
    ) -> Result<Value, ModelError> {
        self.structured_with_limit(prompt, images, None).await
    }

    /// Grounding calls need a tight generation cap (local VLMs such as Deixis).
    pub async fn structured_grounding(
        &self,
        prompt: String,
        images: Vec<String>,
    ) -> Result<Value, ModelError> {
        self.structured_with_limit(prompt, images, Some(256)).await
    }

    async fn structured_with_limit(
        &self,
        prompt: String,
        images: Vec<String>,
        max_tokens: Option<u32>,
    ) -> Result<Value, ModelError> {
        let mut content = vec![json!({"type": "text", "text": prompt})];
        content.extend(
            images
                .into_iter()
                .map(|url| json!({"type":"image_url", "image_url":{"url":url}})),
        );
        let mut body = self.chat_options.clone();
        body["messages"] = json!([{"role":"user","content":content}]);
        body["response_format"] = json!({"type":"json_object"});
        body["temperature"] = json!(0);
        if let Some(limit) = max_tokens {
            body["max_tokens"] = json!(limit);
        }
        if let Some(model) = &self.model {
            body["model"] = json!(model);
        }
        let response = self.post(self.chat_path, body).await?;
        if response.get("choices").is_none() {
            // Some local endpoints return the requested JSON object directly.
            return Ok(response);
        }
        let choice = &response["choices"][0];
        if !choice["message"]["refusal"].is_null() {
            return Err(ModelError::Protocol("Incomplete vision answer".into()));
        }
        let message = &choice["message"];
        let combined = assistant_text(message);
        if combined.trim().is_empty() {
            return Err(ModelError::Protocol("Missing vision answer".into()));
        }
        let parsed = parse_json(&combined)?;
        let reason = choice["finish_reason"].as_str();
        if let Some(reason) = reason
            && reason != "stop"
            && reason != "length"
        {
            return Err(ModelError::Protocol("Incomplete vision answer".into()));
        }
        Ok(parsed)
    }
}

fn assistant_text(message: &Value) -> String {
    let mut combined = String::new();
    if let Some(text) = message["content"].as_str() {
        combined.push_str(text);
    }
    if let Some(reasoning) = message["reasoning"].as_str() {
        combined.push_str(reasoning);
    }
    combined
}

pub fn parse_json(text: &str) -> Result<Value, ModelError> {
    let text = text.trim();
    let text = text
        .strip_prefix("<think>")
        .and_then(|body| body.split_once("</think>"))
        .map_or(text, |(_, answer)| answer.trim_start());
    let text = text
        .strip_prefix("```json")
        .or_else(|| text.strip_prefix("```"))
        .and_then(|s| s.strip_suffix("```"))
        .unwrap_or(text)
        .trim();
    if let Ok(value) = serde_json::from_str::<Value>(text) {
        return Ok(value);
    }
    extracted_json_object(text).ok_or_else(|| {
        ModelError::Protocol("Expected a JSON vision answer".into())
    })
}

fn extracted_json_object(text: &str) -> Option<Value> {
    let start = text.find('{')?;
    let slice = &text[start..];
    let mut depth = 0usize;
    for (offset, ch) in slice.char_indices() {
        match ch {
            '{' => depth += 1,
            '}' => {
                depth = depth.checked_sub(1)?;
                if depth == 0 {
                    return serde_json::from_str(&slice[..=offset]).ok();
                }
            }
            _ => {}
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_json_from_reasoning_block() {
        let text = r#"Thinking... ```json
{"x":12,"y":34,"space":"norm1000"}
``` extra"#;
        let v = parse_json(text).unwrap();
        assert_eq!(v["x"], 12);
        assert_eq!(v["space"], "norm1000");
    }

    #[test]
    fn parse_json_extracts_embedded_object() {
        let text = r#"prefix {"x": 1, "y": 2} suffix"#;
        let v = parse_json(text).unwrap();
        assert_eq!(v["x"], 1);
    }
}

fn transport_error(err: reqwest::Error) -> ModelError {
    if err.is_decode() {
        ModelError::Protocol("Invalid vision JSON".into())
    } else if err.is_connect() && !err.is_timeout() {
        ModelError::Unavailable("Cannot connect to vision endpoint".into())
    } else {
        ModelError::Transport(err.without_url().to_string())
    }
}

pub fn png_url(frame: &RgbaImage, limit: u32) -> Result<(String, (u32, u32)), ModelError> {
    let edge = frame.width().max(frame.height());
    let resized;
    let frame = if edge > limit {
        let scale = |n| (f64::from(n) * f64::from(limit) / f64::from(edge)).round() as u32;
        resized = imageops::resize(
            frame,
            scale(frame.width()).max(1),
            scale(frame.height()).max(1),
            imageops::FilterType::Triangle,
        );
        &resized
    } else {
        frame
    };
    let mut encoded = Vec::new();
    PngEncoder::new(&mut encoded)
        .write_image(
            frame,
            frame.width(),
            frame.height(),
            image::ExtendedColorType::Rgba8,
        )
        .map_err(|_| ModelError::Config("Cannot encode observation as PNG".into()))?;
    let mut data = String::from("data:image/png;base64,");
    STANDARD.encode_string(encoded, &mut data);
    Ok((data, frame.dimensions()))
}
