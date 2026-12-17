//! Keeps API keys away from every hosted model. Models run only on a subscription login or on the user's own computers.

const PASS: &[&str] = &["PATH", "HOME", "USER", "LOGNAME", "LANG", "TERM", "TMPDIR", "SSH_AUTH_SOCK",
    "CODEX_HOME", "CLAUDE_CONFIG_DIR"]; // where a login is kept, for people who moved it; the login itself is still checked

/// The whole environment a model process gets. Anything not on the short list is left out.
pub fn child_env(env: impl IntoIterator<Item = (String, String)>) -> Vec<(String, String)> { env.into_iter().filter(|(k, _)| PASS.contains(&k.as_str())).collect() }

/// Claude Code reports where its credentials came from. Only a login with no key is accepted.
pub fn claude_ok(init: &serde_json::Value) -> Result<(), String> {
    match init["apiKeySource"].as_str() { Some("none") => Ok(()), other => Err(format!("Claude Code is using an API key ({}); refusing to run", other.unwrap_or("source not reported"))) }
}
pub fn codex_ok(account: &serde_json::Value) -> Result<(), String> {
    match account["account"]["type"].as_str() { Some("chatgpt") => Ok(()), other => Err(format!("Codex is not on a ChatGPT login ({}); refusing to run", other.unwrap_or("signed out"))) }
}
/// Plain HTTP endpoints may only be on this computer, a private network, or Tailscale.
pub fn local_host_ok(host: &str) -> bool {
    if host == "localhost" { return true }
    match host.trim_matches(['[', ']']).parse::<std::net::IpAddr>() {
        Ok(std::net::IpAddr::V4(a)) => a.is_loopback() || a.is_private() || (a.octets()[0] == 100 && (64..128).contains(&a.octets()[1])),
        Ok(std::net::IpAddr::V6(a)) => a.is_loopback() || a.octets()[0] == 0xfd,
        Err(_) => false, // names can be pointed anywhere
    }
}
