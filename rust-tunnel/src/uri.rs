use crate::json::{parse_json, Json};
use std::collections::BTreeMap;

#[derive(Clone, Debug)]
pub struct NodeConfig {
    pub protocol: String, // "vless" | "trojan"
    pub name: String,
    pub address: String,
    pub port: u16,
    pub id_or_password: String,
    pub encryption: String, // vless encryption ("none" default)
    pub flow: String,       // e.g. "xtls-rprx-vision"
    pub network: String,    // tcp | grpc | ws | xhttp | splithttp | httpupgrade | kcp | http
    pub security: String,   // none | tls | reality
    pub sni: String,
    pub fp: String,
    pub alpn: Vec<String>,
    pub pbk: String,        // reality publicKey
    pub sid: String,        // reality shortId
    pub spx: String,        // reality spiderX
    pub host: String,       // ws/xhttp/http host
    pub path: String,       // ws/xhttp/http path
    pub service_name: String, // grpc serviceName
    pub grpc_mode: String,  // gun | multi
    pub xhttp_mode: String, // auto | packet-up | stream-up | stream-one
    pub allow_insecure: bool,
    pub header_type: String,
    pub country: String,    // 2-letter ISO code or ""
    pub raw_uri: String,
}

impl NodeConfig {
    pub fn subtitle(&self) -> String {
        let p = self.protocol.to_uppercase();
        let net = match self.network.as_str() {
            "splithttp" => "XHTTP",
            "httpupgrade" => "HTTPUPG",
            other => match other {
                "" => "TCP",
                _ => {
                    return format!(
                        "{} / {} / {}",
                        p,
                        other.to_uppercase(),
                        if self.security.is_empty() {
                            "NONE".to_string()
                        } else {
                            self.security.to_uppercase()
                        }
                    );
                }
            },
        };
        let sec = if self.security.is_empty() {
            "NONE".to_string()
        } else {
            self.security.to_uppercase()
        };
        format!("{} / {} / {}", p, net, sec)
    }

    pub fn to_json(&self) -> Json {
        let mut m = Json::obj();
        m.insert("protocol", Json::Str(self.protocol.clone()));
        m.insert("name", Json::Str(self.name.clone()));
        m.insert("address", Json::Str(self.address.clone()));
        m.insert("port", Json::Num(self.port as f64));
        m.insert("subtitle", Json::Str(self.subtitle()));
        m.insert("network", Json::Str(self.network.clone()));
        m.insert("security", Json::Str(self.security.clone()));
        m.insert("country", Json::Str(self.country.clone()));
        m.insert("raw_uri", Json::Str(self.raw_uri.clone()));
        m
    }
}

pub fn percent_decode(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let (Some(h1), Some(h2)) = (hex_val(bytes[i + 1]), hex_val(bytes[i + 2])) {
                out.push((h1 << 4) | h2);
                i += 3;
                continue;
            }
        }
        if bytes[i] == b'+' {
            out.push(b' ');
        } else {
            out.push(bytes[i]);
        }
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn hex_val(b: u8) -> Option<u8> {
    match b {
        b'0'..=b'9' => Some(b - b'0'),
        b'a'..=b'f' => Some(b - b'a' + 10),
        b'A'..=b'F' => Some(b - b'A' + 10),
        _ => None,
    }
}

pub fn base64_decode(input: &str) -> Result<Vec<u8>, String> {
    let mut cleaned = Vec::with_capacity(input.len());
    for &b in input.as_bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'+' | b'/' => cleaned.push(b),
            b'-' => cleaned.push(b'+'),
            b'_' => cleaned.push(b'/'),
            b'=' | b' ' | b'\r' | b'\n' | b'\t' | 0xef | 0xbb | 0xbf => {}
            _ => return Err("Invalid base64 character".into()),
        }
    }
    let val = |c: u8| -> u8 {
        match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => c - b'a' + 26,
            b'0'..=b'9' => c - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            _ => 0,
        }
    };
    let mut out = Vec::with_capacity(cleaned.len() * 3 / 4);
    let mut i = 0;
    while i < cleaned.len() {
        let rem = cleaned.len() - i;
        if rem == 1 {
            break;
        }
        let a = val(cleaned[i]);
        let b = val(cleaned[i + 1]);
        out.push((a << 2) | (b >> 4));
        if rem >= 3 {
            let c = val(cleaned[i + 2]);
            out.push(((b & 0x0f) << 4) | (c >> 2));
            if rem >= 4 {
                let d = val(cleaned[i + 3]);
                out.push(((c & 0x03) << 6) | d);
            }
        }
        i += 4;
    }
    Ok(out)
}

pub fn parse_uri(raw: &str) -> Result<NodeConfig, String> {
    let uri = raw.trim();
    let (scheme, rest) = uri
        .split_once("://")
        .ok_or_else(|| "Missing scheme (expected vless:// or trojan://)".to_string())?;
    let protocol = scheme.to_ascii_lowercase();
    if protocol != "vless" && protocol != "trojan" {
        return Err(format!("Unsupported protocol: {}", protocol));
    }

    let (without_frag, frag) = match rest.split_once('#') {
        Some((a, b)) => (a, percent_decode(b)),
        None => (rest, String::new()),
    };
    let (authority_and_path, query_str) = match without_frag.split_once('?') {
        Some((a, b)) => (a, b),
        None => (without_frag, ""),
    };
    let authority = authority_and_path.split('/').next().unwrap_or("");
    let (userinfo, hostport) = authority
        .rsplit_once('@')
        .ok_or_else(|| "Missing user/UUID before '@'".to_string())?;
    let id_or_password = percent_decode(userinfo);

    let (address, port) = parse_host_port(hostport)?;

    let mut params: BTreeMap<String, String> = BTreeMap::new();
    for pair in query_str.split('&') {
        if pair.is_empty() {
            continue;
        }
        let (k, v) = match pair.split_once('=') {
            Some((k, v)) => (k.to_ascii_lowercase(), percent_decode(v)),
            None => (pair.to_ascii_lowercase(), String::new()),
        };
        params.insert(k, v);
    }

    let network = params
        .get("type")
        .or_else(|| params.get("net"))
        .map(|s| s.to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "tcp".to_string());

    let default_sec = if protocol == "trojan" { "tls" } else { "none" };
    let security = params
        .get("security")
        .map(|s| s.to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| default_sec.to_string());

    let alpn = params
        .get("alpn")
        .map(|s| {
            s.split(',')
                .map(|x| x.trim().to_string())
                .filter(|x| !x.is_empty())
                .collect()
        })
        .unwrap_or_default();

    let allow_insecure = params
        .get("allowinsecure")
        .or_else(|| params.get("insecure"))
        .map(|s| matches!(s.as_str(), "1" | "true" | "yes"))
        .unwrap_or(false);

    let name = if frag.trim().is_empty() {
        format!("{}:{}", address, port)
    } else {
        frag.trim().to_string()
    };

    let country = detect_country_code(&name, &address);

    Ok(NodeConfig {
        protocol,
        name,
        address,
        port,
        id_or_password,
        encryption: params
            .get("encryption")
            .cloned()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "none".to_string()),
        flow: params.get("flow").cloned().unwrap_or_default(),
        network,
        security,
        sni: params
            .get("sni")
            .or_else(|| params.get("peer"))
            .cloned()
            .unwrap_or_default(),
        fp: params
            .get("fp")
            .cloned()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "chrome".to_string()),
        alpn,
        pbk: params.get("pbk").cloned().unwrap_or_default(),
        sid: params.get("sid").cloned().unwrap_or_default(),
        spx: params.get("spx").cloned().unwrap_or_default(),
        host: params.get("host").cloned().unwrap_or_default(),
        path: params.get("path").cloned().unwrap_or_default(),
        service_name: params
            .get("servicename")
            .or_else(|| params.get("service_name"))
            .cloned()
            .unwrap_or_default(),
        grpc_mode: params
            .get("mode")
            .cloned()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "gun".to_string()),
        xhttp_mode: params
            .get("mode")
            .cloned()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "auto".to_string()),
        allow_insecure,
        header_type: params
            .get("headertype")
            .cloned()
            .unwrap_or_else(|| "none".to_string()),
        country,
        raw_uri: uri.to_string(),
    })
}

fn parse_host_port(hp: &str) -> Result<(String, u16), String> {
    if let Some(rest) = hp.strip_prefix('[') {
        let (host, after) = rest
            .split_once(']')
            .ok_or_else(|| "Invalid IPv6 host".to_string())?;
        let port_str = after
            .strip_prefix(':')
            .ok_or_else(|| "Missing port after IPv6 host".to_string())?;
        let port = port_str
            .parse::<u16>()
            .map_err(|_| format!("Invalid port: {}", port_str))?;
        Ok((host.to_string(), port))
    } else {
        let (host, port_str) = hp
            .rsplit_once(':')
            .ok_or_else(|| "Missing port in host:port".to_string())?;
        let port = port_str
            .parse::<u16>()
            .map_err(|_| format!("Invalid port: {}", port_str))?;
        Ok((host.to_string(), port))
    }
}

pub fn parse_subscription_body(body: &str) -> Vec<NodeConfig> {
    let trimmed = body.trim().trim_start_matches('\u{feff}');
    let decoded = if trimmed.to_ascii_lowercase().contains("vless://")
        || trimmed.to_ascii_lowercase().contains("trojan://")
    {
        trimmed.to_string()
    } else {
        match base64_decode(trimmed) {
            Ok(bytes) => String::from_utf8_lossy(&bytes).into_owned(),
            Err(_) => trimmed.to_string(),
        }
    };

    let mut nodes = Vec::new();
    for line in decoded.lines() {
        let l = line.trim().trim_start_matches('\u{feff}');
        let low = l.to_ascii_lowercase();
        if low.starts_with("vless://") || low.starts_with("trojan://") {
            if let Ok(node) = parse_uri(l) {
                nodes.push(node);
            }
        }
    }
    nodes
}

fn percent_encode(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(b as char);
            }
            _ => out.push_str(&format!("%{:02X}", b)),
        }
    }
    out
}

impl NodeConfig {
    /// Serialize back into canonical vless:// or trojan:// URI.
    pub fn to_uri(&self) -> String {
        let host = if self.address.contains(':') && !self.address.starts_with('[') {
            format!("[{}]", self.address)
        } else {
            self.address.clone()
        };
        let mut qs: Vec<String> = Vec::new();
        if self.protocol == "vless" {
            qs.push(format!(
                "encryption={}",
                percent_encode(if self.encryption.is_empty() {
                    "none"
                } else {
                    &self.encryption
                })
            ));
            if !self.flow.is_empty() {
                qs.push(format!("flow={}", percent_encode(&self.flow)));
            }
        }
        if !self.security.is_empty() {
            qs.push(format!("security={}", percent_encode(&self.security)));
        }
        if !self.sni.is_empty() {
            qs.push(format!("sni={}", percent_encode(&self.sni)));
        }
        if !self.fp.is_empty() && self.security != "none" {
            qs.push(format!("fp={}", percent_encode(&self.fp)));
        }
        if !self.alpn.is_empty() {
            qs.push(format!("alpn={}", percent_encode(&self.alpn.join(","))));
        }
        if self.security == "reality" {
            if !self.pbk.is_empty() {
                qs.push(format!("pbk={}", percent_encode(&self.pbk)));
            }
            if !self.sid.is_empty() {
                qs.push(format!("sid={}", percent_encode(&self.sid)));
            }
            if !self.spx.is_empty() {
                qs.push(format!("spx={}", percent_encode(&self.spx)));
            }
        }
        if self.allow_insecure {
            qs.push("allowInsecure=1".into());
        }
        let net = if self.network.is_empty() {
            "tcp"
        } else {
            &self.network
        };
        qs.push(format!("type={}", percent_encode(net)));
        if net == "grpc" {
            if !self.service_name.is_empty() {
                qs.push(format!("serviceName={}", percent_encode(&self.service_name)));
            }
            if self.grpc_mode == "multi" {
                qs.push("mode=multi".into());
            }
        } else if net == "xhttp" || net == "splithttp" {
            if !self.path.is_empty() {
                qs.push(format!("path={}", percent_encode(&self.path)));
            }
            if !self.host.is_empty() {
                qs.push(format!("host={}", percent_encode(&self.host)));
            }
            if !self.xhttp_mode.is_empty() {
                qs.push(format!("mode={}", percent_encode(&self.xhttp_mode)));
            }
        } else if net == "ws" || net == "httpupgrade" {
            if !self.path.is_empty() {
                qs.push(format!("path={}", percent_encode(&self.path)));
            }
            if !self.host.is_empty() {
                qs.push(format!("host={}", percent_encode(&self.host)));
            }
        } else if net == "tcp" && self.header_type == "http" {
            qs.push("headerType=http".into());
            if !self.host.is_empty() {
                qs.push(format!("host={}", percent_encode(&self.host)));
            }
            if !self.path.is_empty() {
                qs.push(format!("path={}", percent_encode(&self.path)));
            }
        }
        format!(
            "{}://{}@{}:{}?{}#{}",
            self.protocol,
            percent_encode(&self.id_or_password),
            host,
            self.port,
            qs.join("&"),
            percent_encode(&self.name)
        )
    }
}

fn parse_outbound_json(obj: &Json, fallback_name: &str) -> Option<NodeConfig> {
    let proto = obj.get_str("protocol")?.to_ascii_lowercase();
    if proto != "vless" && proto != "trojan" {
        return None;
    }
    let settings = obj.get("settings")?;
    let (address, port, id_or_password, encryption, flow) = if proto == "vless" {
        if let Some(vnext) = settings.get_arr("vnext") {
            let srv = vnext.first()?;
            let addr = srv.get_str("address")?.to_string();
            let port = srv.get_i64("port")? as u16;
            let user = srv.get_arr("users")?.first()?;
            let id = user.get_str("id")?.to_string();
            let enc = user.get_str("encryption").unwrap_or("none").to_string();
            let fl = user.get_str("flow").unwrap_or("").to_string();
            (addr, port, id, enc, fl)
        } else {
            // Xray 26+ flat VLESS settings
            let addr = settings.get_str("address")?.to_string();
            let port = settings.get_i64("port")? as u16;
            let id = settings.get_str("id")?.to_string();
            let enc = settings.get_str("encryption").unwrap_or("none").to_string();
            let fl = settings.get_str("flow").unwrap_or("").to_string();
            (addr, port, id, enc, fl)
        }
    } else if let Some(servers) = settings.get_arr("servers") {
        let srv = servers.first()?;
        let addr = srv.get_str("address")?.to_string();
        let port = srv.get_i64("port")? as u16;
        let pw = srv.get_str("password")?.to_string();
        (addr, port, pw, "none".to_string(), String::new())
    } else {
        // Flat Trojan settings compatibility
        let addr = settings.get_str("address")?.to_string();
        let port = settings.get_i64("port")? as u16;
        let pw = settings.get_str("password")?.to_string();
        (addr, port, pw, "none".to_string(), String::new())
    };

    let stream = obj.get("streamSettings");
    let network = stream
        .and_then(|s| s.get_str("network"))
        .unwrap_or("tcp")
        .to_ascii_lowercase();
    let security = stream
        .and_then(|s| s.get_str("security"))
        .unwrap_or(if proto == "trojan" { "tls" } else { "none" })
        .to_ascii_lowercase();

    let mut sni = String::new();
    let mut fp = "chrome".to_string();
    let mut alpn: Vec<String> = Vec::new();
    let mut pbk = String::new();
    let mut sid = String::new();
    let mut spx = String::new();
    let mut allow_insecure = false;

    if let Some(st) = stream {
        if let Some(rs) = st.get("realitySettings") {
            if let Some(v) = rs.get_str("serverName") {
                sni = v.to_string();
            }
            if let Some(v) = rs.get_str("fingerprint") {
                if !v.is_empty() {
                    fp = v.to_string();
                }
            }
            if let Some(v) = rs.get_str("publicKey") {
                pbk = v.to_string();
            }
            if let Some(v) = rs.get_str("shortId") {
                sid = v.to_string();
            }
            if let Some(v) = rs.get_str("spiderX") {
                spx = v.to_string();
            }
        }
        if let Some(ts) = st.get("tlsSettings") {
            if sni.is_empty() {
                if let Some(v) = ts.get_str("serverName") {
                    sni = v.to_string();
                }
            }
            if let Some(v) = ts.get_str("fingerprint") {
                if !v.is_empty() {
                    fp = v.to_string();
                }
            }
            if let Some(arr) = ts.get_arr("alpn") {
                for a in arr {
                    if let Json::Str(s) = a {
                        alpn.push(s.clone());
                    }
                }
            }
            if let Some(v) = ts.get_bool("allowInsecure") {
                allow_insecure = v;
            }
        }
    }

    let mut host = String::new();
    let mut path = String::new();
    let mut service_name = String::new();
    let mut grpc_mode = "gun".to_string();
    let mut xhttp_mode = "auto".to_string();
    let mut header_type = "none".to_string();

    if let Some(st) = stream {
        if let Some(ws) = st.get("wsSettings") {
            path = ws.get_str("path").unwrap_or("").to_string();
            if let Some(h) = ws.get("headers").and_then(|hh| hh.get_str("Host")) {
                host = h.to_string();
            } else if let Some(h) = ws.get_str("host") {
                host = h.to_string();
            }
        }
        if let Some(g) = st.get("grpcSettings") {
            service_name = g.get_str("serviceName").unwrap_or("").to_string();
            if g.get_bool("multiMode").unwrap_or(false) {
                grpc_mode = "multi".to_string();
            }
        }
        if let Some(x) = st.get("xhttpSettings").or_else(|| st.get("splithttpSettings")) {
            path = x.get_str("path").unwrap_or("").to_string();
            host = x.get_str("host").unwrap_or("").to_string();
            if let Some(m) = x.get_str("mode") {
                xhttp_mode = m.to_string();
            }
        }
        if let Some(hu) = st.get("httpupgradeSettings") {
            path = hu.get_str("path").unwrap_or("").to_string();
            host = hu.get_str("host").unwrap_or("").to_string();
        }
        if let Some(tcp) = st.get("tcpSettings") {
            if let Some(hdr) = tcp.get("header") {
                if let Some(t) = hdr.get_str("type") {
                    header_type = t.to_ascii_lowercase();
                }
                if let Some(req) = hdr.get("request") {
                    if let Some(arr) = req.get_arr("path") {
                        if let Some(Json::Str(p)) = arr.first() {
                            path = p.clone();
                        }
                    }
                    if let Some(arr) = req.get("headers").and_then(|h| h.get_arr("Host")) {
                        if let Some(Json::Str(hv)) = arr.first() {
                            host = hv.clone();
                        }
                    }
                }
            }
        }
    }

    let tag_name = obj
        .get_str("tag")
        .filter(|t| !t.is_empty() && *t != "proxy")
        .unwrap_or(fallback_name);
    let name = if tag_name.trim().is_empty() {
        format!("{}:{}", address, port)
    } else {
        tag_name.trim().to_string()
    };
    let country = detect_country_code(&name, &address);

    let mut node = NodeConfig {
        protocol: proto,
        name,
        address,
        port,
        id_or_password,
        encryption,
        flow,
        network,
        security,
        sni,
        fp,
        alpn,
        pbk,
        sid,
        spx,
        host,
        path,
        service_name,
        grpc_mode,
        xhttp_mode,
        allow_insecure,
        header_type,
        country,
        raw_uri: String::new(),
    };
    node.raw_uri = node.to_uri();
    Some(node)
}

pub fn parse_xray_json(text: &str) -> Result<Vec<NodeConfig>, String> {
    let val = parse_json(text)?;
    let mut nodes = Vec::new();
    match &val {
        Json::Arr(arr) => {
            for item in arr {
                let rem = item
                    .get_str("remarks")
                    .or_else(|| item.get_str("name"))
                    .unwrap_or("");
                if let Some(outs) = item.get_arr("outbounds") {
                    for o in outs {
                        if let Some(n) = parse_outbound_json(o, rem) {
                            nodes.push(n);
                        }
                    }
                } else if let Some(n) = parse_outbound_json(item, rem) {
                    nodes.push(n);
                }
            }
        }
        Json::Obj(_) => {
            let rem = val
                .get_str("remarks")
                .or_else(|| val.get_str("name"))
                .unwrap_or("");
            if let Some(outs) = val.get_arr("outbounds") {
                for o in outs {
                    if let Some(n) = parse_outbound_json(o, rem) {
                        nodes.push(n);
                    }
                }
            } else if let Some(n) = parse_outbound_json(&val, rem) {
                nodes.push(n);
            }
        }
        _ => return Err("JSON is not a valid Xray config or outbound list".into()),
    }
    if nodes.is_empty() {
        return Err("No VLESS/Trojan outbounds found in JSON".into());
    }
    Ok(nodes)
}

/// Parse ANY supported input: URL, vless:// / trojan:// URI(s), Xray JSON, or Base64.
/// Returns `Ok((kind, nodes))` where `kind` is `"url"` or `"nodes"`.
pub fn parse_any_config(text: &str) -> Result<(String, Vec<NodeConfig>), String> {
    let trimmed = text.trim().trim_start_matches('\u{feff}');
    if trimmed.is_empty() {
        return Err("Empty input".into());
    }
    // Single HTTP(S) subscription URL
    if (trimmed.starts_with("http://") || trimmed.starts_with("https://"))
        && !trimmed.contains('\n')
        && !trimmed.contains(' ')
    {
        return Ok(("url".into(), Vec::new()));
    }
    // JSON object or array
    if trimmed.starts_with('{') || trimmed.starts_with('[') {
        let nodes = parse_xray_json(trimmed)?;
        return Ok(("nodes".into(), nodes));
    }
    // Raw vless:// or trojan:// links (case-insensitive)
    let low_t = trimmed.to_ascii_lowercase();
    if low_t.contains("vless://") || low_t.contains("trojan://") {
        let nodes = parse_subscription_body(trimmed);
        if !nodes.is_empty() {
            return Ok(("nodes".into(), nodes));
        }
    }
    // Try Base64 decoding -> could contain URIs OR Xray JSON
    if let Ok(bytes) = base64_decode(trimmed) {
        let decoded = String::from_utf8_lossy(&bytes).into_owned();
        let dtrim = decoded.trim();
        if dtrim.starts_with('{') || dtrim.starts_with('[') {
            if let Ok(nodes) = parse_xray_json(dtrim) {
                return Ok(("nodes".into(), nodes));
            }
        }
        let nodes = parse_subscription_body(dtrim);
        if !nodes.is_empty() {
            return Ok(("nodes".into(), nodes));
        }
    }
    Err("Unrecognized format (expected URL, vless://, trojan://, Xray JSON, or Base64)".into())
}

/// Detect 2-letter ISO country code from flag emoji (Regional Indicator Symbols),
/// Russian/English country/city names, or explicit prefix tokens.
pub fn detect_country_code(name: &str, _address: &str) -> String {
    // 1. Flag emoji (two consecutive regional indicator chars U+1F1E6..=U+1F1FF)
    let mut prev_ri: Option<u8> = None;
    for ch in name.chars() {
        let cp = ch as u32;
        if (0x1F1E6..=0x1F1FF).contains(&cp) {
            let letter = (cp - 0x1F1E6) as u8 + b'a';
            if let Some(first) = prev_ri {
                let code = format!("{}{}", first as char, letter as char);
                return code;
            } else {
                prev_ri = Some(letter);
            }
        } else {
            prev_ri = None;
        }
    }

    // 2. City/Country keywords (Russian + English)
    let lower = name.to_lowercase();
    let table: &[(&[&str], &str)] = &[
        (&["германи", "франкфурт", "берлин", "мюнхен", "дюссельдорф", "germany", "frankfurt", "berlin", "munich", "nuremberg", "falkenstein"], "de"),
        (&["нидерланд", "амстердам", "голланди", "netherlands", "amsterdam", "rotterdam"], "nl"),
        (&["франци", "париж", "марсел", "france", "paris", "strasbourg", "gravelines"], "fr"),
        (&["польш", "варшав", "краков", "poland", "warsaw", "krakow", "gdansk"], "pl"),
        (&["гонконг", "hong kong", "hongkong"], "hk"),
        (&["сша", "америк", "нью-йорк", "майами", "лос-анджелес", "даллас", "чикаго", "сиэтл", "usa", "united states", "new york", "miami", "los angeles", "dallas", "chicago", "seattle", "ashburn"], "us"),
        (&["росси", "москв", "питер", "санкт-петербург", "новосибирск", "екатеринбург", "kazan", "russia", "moscow", "spb"], "ru"),
        (&["великобритани", "англи", "лондон", "uk", "united kingdom", "london", "manchester"], "gb"),
        (&["финлянди", "хельсинки", "finland", "helsinki"], "fi"),
        (&["швеци", "стокгольм", "sweden", "stockholm"], "se"),
        (&["швейцари", "цюрих", "женев", "switzerland", "zurich", "geneva"], "ch"),
        (&["австри", "вен", "austria", "vienna"], "at"),
        (&["турци", "стамбул", "анкар", "turkey", "türkiye", "istanbul", "ankara"], "tr"),
        (&["япони", "токио", "осак", "japan", "tokyo", "osaka"], "jp"),
        (&["сингапур", "singapore"], "sg"),
        (&["коре", "сеул", "korea", "seoul"], "kr"),
        (&["казахстан", "алмат", "астан", "kazakhstan", "almaty", "astana"], "kz"),
        (&["беларус", "минск", "belarus", "minsk"], "by"),
        (&["украин", "киев", "ukraine", "kyiv", "kiev"], "ua"),
        (&["испани", "мадрид", "барселон", "spain", "madrid", "barcelona"], "es"),
        (&["итали", "милан", "рим", "italy", "milan", "rome"], "it"),
        (&["чехи", "праг", "czech", "prague"], "cz"),
        (&["латви", "риг", "latvia", "riga"], "lv"),
        (&["литв", "вильнюс", "lithuania", "vilnius"], "lt"),
        (&["эстони", "таллин", "estonia", "tallinn"], "ee"),
        (&["норвеги", "осло", "norway", "oslo"], "no"),
        (&["дани", "копенгаген", "denmark", "copenhagen"], "dk"),
        (&["канад", "торонто", "монреаль", "canada", "toronto", "montreal", "vancouver"], "ca"),
        (&["бразили", "сан-паулу", "brazil", "sao paulo"], "br"),
        (&["аргентин", "буэнос", "argentina", "buenos aires"], "ar"),
        (&["оаэ", "дубай", "абу-даби", "uae", "dubai", "abu dhabi"], "ae"),
        (&["инди", "мумба", "india", "mumbai", "delhi", "bangalore"], "in"),
        (&["австрали", "сидней", "мельбурн", "australia", "sydney", "melbourne"], "au"),
        (&["израиль", "тель-авив", "israel", "tel aviv"], "il"),
        (&["румыни", "бухарест", "romania", "bucharest"], "ro"),
        (&["болгари", "софи", "bulgaria", "sofia"], "bg"),
        (&["серби", "белград", "serbia", "belgrade"], "rs"),
        (&["венгри", "будапешт", "hungary", "budapest"], "hu"),
        (&["ирланди", "дублин", "ireland", "dublin"], "ie"),
        (&["португали", "лиссабон", "portugal", "lisbon"], "pt"),
        (&["армени", "ереван", "armenia", "yerevan"], "am"),
        (&["грузи", "тбилиси", "georgia", "tbilisi"], "ge"),
        (&["узбекистан", "ташкент", "uzbekistan", "tashkent"], "uz"),
        (&["молдов", "кишинев", "moldova", "chisinau"], "md"),
        (&["тайван", "taiwan", "taipei"], "tw"),
        (&["таиланд", "бангкок", "thailand", "bangkok"], "th"),
        (&["вьетнам", "vietnam", "hanoi", "ho chi minh"], "vn"),
        (&["бельги", "брюссел", "belgium", "brussels"], "be"),
        (&["греци", "афин", "greece", "athens"], "gr"),
        (&["кипр", "cyprus", "limassol", "nicosia"], "cy"),
        (&["люксембург", "luxembourg"], "lu"),
        (&["исланд", "рейкьявик", "iceland", "reykjavik"], "is"),
        (&["мексик", "mexico"], "mx"),
        (&["юар", "south africa", "johannesburg"], "za"),
        (&["словаки", "братислав", "slovakia", "bratislava"], "sk"),
        (&["словени", "любян", "slovenia", "ljubljana"], "si"),
        (&["хорвати", "загреб", "croatia", "zagreb"], "hr"),
        (&["албани", "тиран", "albania", "tirana"], "al"),
        (&["китай", "china", "shanghai", "beijing"], "cn"),
        (&["европ", "europe"], "eu"),
    ];
    for (keywords, code) in table {
        for kw in *keywords {
            if lower.contains(kw) {
                return (*code).to_string();
            }
        }
    }

    // 3. Standalone 2-letter code token at start (e.g. "DE | Frankfurt")
    let tokens: Vec<&str> = name
        .split(|c: char| !c.is_ascii_alphabetic())
        .filter(|t| t.len() == 2)
        .collect();
    if let Some(tok) = tokens.first() {
        let lower_tok = tok.to_ascii_lowercase();
        let known = [
            "de", "nl", "fr", "pl", "hk", "us", "ru", "gb", "uk", "fi", "se", "ch", "at", "tr",
            "jp", "sg", "kr", "kz", "by", "ua", "es", "it", "cz", "lv", "lt", "ee", "no", "dk",
            "ca", "br", "ar", "ae", "in", "au", "il", "ro", "bg", "rs", "hu", "ie", "pt", "am",
            "ge", "uz", "md", "tw", "th", "vn", "be", "gr", "cy", "lu", "is", "mx", "za", "sk",
            "si", "hr", "al", "cn", "eu",
        ];
        if known.contains(&lower_tok.as_str()) {
            return lower_tok;
        }
    }

    String::new()
}
