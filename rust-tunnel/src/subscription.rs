use crate::json::Json;
use crate::uri::{base64_decode, parse_any_config};
use std::os::windows::process::CommandExt;
use std::process::Command;

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct FetchAttempt {
    headers: String,
    body: String,
    title: String,
    update_interval_h: i64,
    upload: u64,
    download: u64,
    total: u64,
    expire: u64,
    announce: String,
    support_url: String,
}

fn fetch_once(url: &str, user_agent: &str) -> Result<FetchAttempt, String> {
    let out = Command::new("curl.exe")
        .args([
            "-sS",
            "-L",
            "-i",
            "--compressed",
            "--max-time",
            "20",
            "-A",
            user_agent,
            url,
        ])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| format!("curl.exe failed: {}", e))?;

    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() {
            "Failed to fetch subscription".into()
        } else {
            err
        });
    }

    let raw = String::from_utf8_lossy(&out.stdout).into_owned();
    // Strip all HTTP response header blocks (handles redirects & 100 Continue)
    let mut rest = raw.as_str();
    let mut last_headers = "";
    loop {
        if rest.starts_with("HTTP/") {
            if let Some(idx) = rest.find("\r\n\r\n") {
                last_headers = &rest[..idx];
                rest = &rest[idx + 4..];
                continue;
            } else if let Some(idx) = rest.find("\n\n") {
                last_headers = &rest[..idx];
                rest = &rest[idx + 2..];
                continue;
            }
        }
        break;
    }

    let mut att = FetchAttempt {
        headers: last_headers.to_string(),
        body: rest.trim_start_matches('\u{feff}').to_string(),
        title: String::new(),
        update_interval_h: 0,
        upload: 0,
        download: 0,
        total: 0,
        expire: 0,
        announce: String::new(),
        support_url: String::new(),
    };

    for line in att.headers.lines() {
        if let Some((k, v)) = line.split_once(':') {
            let key = k.trim().to_ascii_lowercase();
            let val = v.trim();
            match key.as_str() {
                "profile-title" => {
                    att.title = decode_header_value(val);
                }
                "profile-update-interval" => {
                    att.update_interval_h = val.parse::<i64>().unwrap_or(0);
                }
                "subscription-userinfo" => {
                    for part in val.split(';') {
                        if let Some((pk, pv)) = part.trim().split_once('=') {
                            let n = pv.trim().parse::<u64>().unwrap_or(0);
                            match pk.trim().to_ascii_lowercase().as_str() {
                                "upload" => att.upload = n,
                                "download" => att.download = n,
                                "total" => att.total = n,
                                "expire" => att.expire = n,
                                _ => {}
                            }
                        }
                    }
                }
                "announce" => att.announce = decode_header_value(val),
                "support-url" => att.support_url = val.to_string(),
                _ => {}
            }
        }
    }

    Ok(att)
}

pub fn fetch_subscription(url: &str) -> Result<Json, String> {
    // Try standard unencrypted VLESS/Trojan clients FIRST (many Happ/Remnawave panels
    // return encrypted happ:// links if User-Agent starts with "Happ", whereas v2rayN
    // returns standard Base64 vless:// / trojan:// links OR Xray JSON!).
    let user_agents = [
        "v2rayN/7.12.0",
        "xray/26.12.22",
        "Happ/1.0 zapret++/2.0",
    ];

    let mut best_meta: Option<FetchAttempt> = None;
    let mut last_err: Option<String> = None;
    let mut last_preview = String::new();
    let mut parsed_nodes = Vec::new();

    for ua in user_agents {
        match fetch_once(url, ua) {
            Ok(att) => {
                let preview: String = att
                    .body
                    .trim()
                    .chars()
                    .take(140)
                    .map(|c| if c == '\r' || c == '\n' { ' ' } else { c })
                    .collect();
                if !preview.is_empty() {
                    last_preview = preview;
                }

                // Keep richest metadata headers from whichever attempt provided them
                if best_meta.is_none() {
                    best_meta = Some(FetchAttempt {
                        headers: String::new(),
                        body: String::new(),
                        title: att.title.clone(),
                        update_interval_h: att.update_interval_h,
                        upload: att.upload,
                        download: att.download,
                        total: att.total,
                        expire: att.expire,
                        announce: att.announce.clone(),
                        support_url: att.support_url.clone(),
                    });
                } else if let Some(ref mut bm) = best_meta {
                    if bm.title.is_empty() && !att.title.is_empty() {
                        bm.title = att.title.clone();
                    }
                    if bm.update_interval_h == 0 && att.update_interval_h != 0 {
                        bm.update_interval_h = att.update_interval_h;
                    }
                    if bm.total == 0 && att.total != 0 {
                        bm.total = att.total;
                    }
                    if bm.upload == 0 && att.upload != 0 {
                        bm.upload = att.upload;
                    }
                    if bm.download == 0 && att.download != 0 {
                        bm.download = att.download;
                    }
                    if bm.expire == 0 && att.expire != 0 {
                        bm.expire = att.expire;
                    }
                    if bm.announce.is_empty() && !att.announce.is_empty() {
                        bm.announce = att.announce.clone();
                    }
                    if bm.support_url.is_empty() && !att.support_url.is_empty() {
                        bm.support_url = att.support_url.clone();
                    }
                }

                if let Ok((kind, nodes)) = parse_any_config(&att.body) {
                    if kind == "nodes" && !nodes.is_empty() {
                        parsed_nodes = nodes;
                        break;
                    }
                }
            }
            Err(e) => {
                last_err = Some(e);
            }
        }
    }

    let Some(meta) = best_meta else {
        return Err(last_err.unwrap_or_else(|| "Failed to fetch subscription".into()));
    };

    let title = if meta.title.is_empty() {
        url.split("://")
            .nth(1)
            .unwrap_or(url)
            .split('/')
            .next()
            .unwrap_or("Subscription")
            .to_string()
    } else {
        meta.title
    };

    let mut node_arr = Json::arr();
    for n in &parsed_nodes {
        node_arr.push(n.to_json());
    }

    let mut res = Json::obj();
    res.insert("ok", Json::Bool(true));
    res.insert("title", Json::Str(title));
    res.insert("url", Json::Str(url.to_string()));
    res.insert("update_interval_hours", Json::Num(meta.update_interval_h as f64));
    res.insert("upload", Json::Num(meta.upload as f64));
    res.insert("download", Json::Num(meta.download as f64));
    res.insert("total", Json::Num(meta.total as f64));
    res.insert("expire", Json::Num(meta.expire as f64));
    res.insert("announce", Json::Str(meta.announce));
    res.insert("support_url", Json::Str(meta.support_url));
    if parsed_nodes.is_empty() && !last_preview.is_empty() {
        res.insert("warning", Json::Str(format!("No VLESS/Trojan nodes parsed. Preview: {}", last_preview)));
    }
    res.insert("nodes", node_arr);
    Ok(res)
}

fn decode_header_value(val: &str) -> String {
    if let Some(b64) = val.strip_prefix("base64:") {
        if let Ok(bytes) = base64_decode(b64.trim()) {
            return String::from_utf8_lossy(&bytes).trim().to_string();
        }
    }
    val.to_string()
}
