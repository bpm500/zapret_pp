use crate::json::Json;
use crate::uri::NodeConfig;
use std::net::IpAddr;
use std::path::Path;

pub struct VpnSettings {
    pub fragment_enabled: bool,
    pub fragment_type: String,
    pub fragment_packets: String,
    pub fragment_length: String,
    pub fragment_interval: String,
    pub fragment_max_split: String,
    pub noise_enabled: bool,
    pub mux_enabled: bool,
    pub preferred_ip: String, // "IPv4" | "IPv6" | "Auto"
    pub socks_port: u16,
    pub http_port: u16,
    pub listen_addr: String,
    pub dns_server: String,
    pub system_proxy: bool,
}

impl Default for VpnSettings {
    fn default() -> Self {
        Self {
            fragment_enabled: true,
            fragment_type: "Xray".into(),
            fragment_packets: "tlshello".into(),
            fragment_length: "50-100".into(),
            fragment_interval: "10-20".into(),
            fragment_max_split: "100-200".into(),
            noise_enabled: false,
            mux_enabled: false,
            preferred_ip: "IPv4".into(),
            socks_port: 10808,
            http_port: 10809,
            listen_addr: "127.0.0.1".into(),
            dns_server: "1.1.1.1".into(),
            system_proxy: true,
        }
    }
}

impl VpnSettings {
    pub fn from_json(j: &Json) -> Self {
        let mut s = Self::default();
        if let Some(v) = j.get_bool("fragment_enabled") {
            s.fragment_enabled = v;
        }
        if let Some(v) = j.get_str("fragment_type") {
            s.fragment_type = v.to_string();
        }
        if let Some(v) = j.get_str("fragment_packets") {
            s.fragment_packets = v.to_string();
        }
        if let Some(v) = j.get_str("fragment_length") {
            if !v.trim().is_empty() {
                s.fragment_length = v.trim().to_string();
            }
        }
        if let Some(v) = j.get_str("fragment_interval") {
            if !v.trim().is_empty() {
                s.fragment_interval = v.trim().to_string();
            }
        }
        if let Some(v) = j.get_str("fragment_max_split") {
            if !v.trim().is_empty() {
                s.fragment_max_split = v.trim().to_string();
            }
        }
        if let Some(v) = j.get_bool("noise_enabled") {
            s.noise_enabled = v;
        }
        if let Some(v) = j.get_bool("mux_enabled") {
            s.mux_enabled = v;
        }
        if let Some(v) = j.get_str("preferred_ip") {
            s.preferred_ip = v.to_string();
        }
        if let Some(v) = j.get_i64("socks_port") {
            if (1..=65535).contains(&v) {
                s.socks_port = v as u16;
            }
        }
        if let Some(v) = j.get_i64("http_port") {
            if (1..=65535).contains(&v) {
                s.http_port = v as u16;
            }
        }
        if let Some(v) = j.get_str("listen_addr") {
            if !v.trim().is_empty() {
                s.listen_addr = v.trim().to_string();
            }
        }
        if let Some(v) = j.get_str("dns_server") {
            if !v.trim().is_empty() {
                s.dns_server = v.trim().to_string();
            }
        }
        if let Some(v) = j.get_bool("system_proxy") {
            s.system_proxy = v;
        }
        s
    }
}

pub struct TunnelSettings {
    pub mode: String, // "default" | "bypass" | "selected"
    pub apps: Vec<String>,
}

impl Default for TunnelSettings {
    fn default() -> Self {
        Self {
            mode: "default".into(),
            apps: Vec::new(),
        }
    }
}

impl TunnelSettings {
    pub fn from_json(j: &Json) -> Self {
        let mut t = Self::default();
        if let Some(v) = j.get_str("mode") {
            let m = v.to_ascii_lowercase();
            if matches!(m.as_str(), "default" | "bypass" | "selected") {
                t.mode = m;
            }
        }
        if let Some(arr) = j.get_arr("apps") {
            for item in arr {
                if let Some(path) = item.get_str("path") {
                    if !path.trim().is_empty() {
                        t.apps.push(path.trim().to_string());
                    }
                } else if let Json::Str(s) = item {
                    if !s.trim().is_empty() {
                        t.apps.push(s.trim().to_string());
                    }
                }
            }
        }
        t
    }
}

fn domain_strategy(preferred_ip: &str) -> &'static str {
    match preferred_ip.to_ascii_lowercase().as_str() {
        "ipv4" => "UseIPv4",
        "ipv6" => "UseIPv6",
        _ => "AsIs",
    }
}

fn is_ip_literal(s: &str) -> bool {
    s.trim().parse::<IpAddr>().is_ok()
}

pub fn build_proxy_outbound(
    node: &NodeConfig,
    settings: &VpnSettings,
    use_finalmask: bool,
) -> Json {
    let mut outbound = Json::obj();
    outbound.insert("tag", Json::Str("proxy".into()));
    outbound.insert("protocol", Json::Str(node.protocol.clone()));

    // Protocol settings (Xray 26+ flat schema for VLESS & Trojan)
    let mut psettings = Json::obj();
    if node.protocol == "vless" {
        psettings.insert("address", Json::Str(node.address.clone()));
        psettings.insert("port", Json::Num(node.port as f64));
        psettings.insert("id", Json::Str(node.id_or_password.clone()));
        psettings.insert(
            "encryption",
            Json::Str(if node.encryption.is_empty() {
                "none".into()
            } else {
                node.encryption.clone()
            }),
        );
        if !node.flow.is_empty() {
            psettings.insert("flow", Json::Str(node.flow.clone()));
        }
    } else if node.protocol == "trojan" {
        psettings.insert("address", Json::Str(node.address.clone()));
        psettings.insert("port", Json::Num(node.port as f64));
        psettings.insert("password", Json::Str(node.id_or_password.clone()));
    }
    outbound.insert("settings", psettings);

    // Stream settings
    let mut stream = Json::obj();
    let net = if node.network == "splithttp" {
        "xhttp"
    } else if node.network.is_empty() {
        "tcp"
    } else {
        node.network.as_str()
    };
    stream.insert("network", Json::Str(net.into()));
    stream.insert("security", Json::Str(node.security.clone()));

    if node.security == "reality" {
        let mut r = Json::obj();
        r.insert("show", Json::Bool(false));
        r.insert(
            "fingerprint",
            Json::Str(if node.fp.is_empty() {
                "chrome".into()
            } else {
                node.fp.clone()
            }),
        );
        r.insert("serverName", Json::Str(node.sni.clone()));
        r.insert("publicKey", Json::Str(node.pbk.clone()));
        r.insert("shortId", Json::Str(node.sid.clone()));
        if !node.spx.is_empty() {
            r.insert("spiderX", Json::Str(node.spx.clone()));
        }
        stream.insert("realitySettings", r);
    } else if node.security == "tls" {
        let mut t = Json::obj();
        if !node.sni.is_empty() {
            t.insert("serverName", Json::Str(node.sni.clone()));
        }
        if !node.fp.is_empty() {
            t.insert("fingerprint", Json::Str(node.fp.clone()));
        }
        if !node.alpn.is_empty() {
            let mut alpn = Json::arr();
            for a in &node.alpn {
                alpn.push(Json::Str(a.clone()));
            }
            t.insert("alpn", alpn);
        }
        if node.allow_insecure {
            t.insert("allowInsecure", Json::Bool(true));
        }
        stream.insert("tlsSettings", t);
    }

    match net {
        "ws" => {
            let mut ws = Json::obj();
            ws.insert(
                "path",
                Json::Str(if node.path.is_empty() {
                    "/".into()
                } else {
                    node.path.clone()
                }),
            );
            if !node.host.is_empty() {
                let mut headers = Json::obj();
                headers.insert("Host", Json::Str(node.host.clone()));
                ws.insert("headers", headers);
            }
            stream.insert("wsSettings", ws);
        }
        "grpc" => {
            let mut g = Json::obj();
            g.insert("serviceName", Json::Str(node.service_name.clone()));
            g.insert("multiMode", Json::Bool(node.grpc_mode == "multi"));
            stream.insert("grpcSettings", g);
        }
        "xhttp" => {
            let mut x = Json::obj();
            x.insert(
                "path",
                Json::Str(if node.path.is_empty() {
                    "/".into()
                } else {
                    node.path.clone()
                }),
            );
            if !node.host.is_empty() {
                x.insert("host", Json::Str(node.host.clone()));
            }
            x.insert(
                "mode",
                Json::Str(if node.xhttp_mode.is_empty() {
                    "auto".into()
                } else {
                    node.xhttp_mode.clone()
                }),
            );
            stream.insert("xhttpSettings", x);
        }
        "httpupgrade" => {
            let mut hu = Json::obj();
            hu.insert(
                "path",
                Json::Str(if node.path.is_empty() {
                    "/".into()
                } else {
                    node.path.clone()
                }),
            );
            if !node.host.is_empty() {
                hu.insert("host", Json::Str(node.host.clone()));
            }
            stream.insert("httpupgradeSettings", hu);
        }
        "tcp" => {
            if node.header_type == "http" {
                let mut tcp = Json::obj();
                let mut hdr = Json::obj();
                hdr.insert("type", Json::Str("http".into()));
                let mut req = Json::obj();
                let mut paths = Json::arr();
                paths.push(Json::Str(if node.path.is_empty() {
                    "/".into()
                } else {
                    node.path.clone()
                }));
                req.insert("path", paths);
                if !node.host.is_empty() {
                    let mut headers = Json::obj();
                    let mut hs = Json::arr();
                    hs.push(Json::Str(node.host.clone()));
                    headers.insert("Host", hs);
                    req.insert("headers", headers);
                }
                hdr.insert("request", req);
                tcp.insert("header", hdr);
                stream.insert("tcpSettings", tcp);
            }
        }
        _ => {}
    }

    // Inline Xray 26+ finalmask (no extra dialerProxy hop!)
    if use_finalmask && (settings.fragment_enabled || settings.noise_enabled) {
        let mut finalmask = Json::obj();
        if settings.fragment_enabled {
            let mut tcp_masks = Json::arr();
            let mut fm = Json::obj();
            fm.insert("type", Json::Str("fragment".into()));
            let mut fms = Json::obj();
            fms.insert("packets", Json::Str(settings.fragment_packets.clone()));
            fms.insert("length", Json::Str(settings.fragment_length.clone()));
            fms.insert("delay", Json::Str(settings.fragment_interval.clone()));
            if !settings.fragment_max_split.trim().is_empty() {
                fms.insert("maxSplit", Json::Str(settings.fragment_max_split.clone()));
            }
            fm.insert("settings", fms);
            tcp_masks.push(fm);
            finalmask.insert("tcp", tcp_masks);
        }
        if settings.noise_enabled {
            let mut udp_masks = Json::arr();
            let mut nm = Json::obj();
            nm.insert("type", Json::Str("noise".into()));
            let mut nms = Json::obj();
            let mut reset_arr = Json::arr();
            let mut r1 = Json::obj();
            r1.insert("rand", Json::Str("10-20".into()));
            r1.insert("delay", Json::Str("10-16".into()));
            reset_arr.push(r1);
            nms.insert("noise", reset_arr);
            nm.insert("settings", nms);
            udp_masks.push(nm);
            finalmask.insert("udp", udp_masks);
        }
        stream.insert("finalmask", finalmask);
    }

    // Sockopt (preferred IP + tcpNoDelay to avoid Nagle stalls on fragmented TLS handshakes)
    let mut sockopt = Json::obj();
    sockopt.insert(
        "domainStrategy",
        Json::Str(domain_strategy(&settings.preferred_ip).into()),
    );
    sockopt.insert("tcpNoDelay", Json::Bool(true));
    stream.insert("sockopt", sockopt);

    outbound.insert("streamSettings", stream);

    // Mux (never enable with XTLS Vision flow)
    if settings.mux_enabled && node.flow.is_empty() {
        let mut mux = Json::obj();
        mux.insert("enabled", Json::Bool(true));
        mux.insert("concurrency", Json::Num(8.0));
        outbound.insert("mux", mux);
    }

    outbound
}

pub fn build_full_config(
    node: &NodeConfig,
    settings: &VpnSettings,
    tunnel: &TunnelSettings,
    wintun_available: bool,
) -> Json {
    let mut root = Json::obj();

    // Log directly to runtime/xray.log (never inherits parent pipe handles!)
    let mut log = Json::obj();
    log.insert("loglevel", Json::Str("warning".into()));
    let log_path = crate::process::log_file_path()
        .to_string_lossy()
        .replace('\\', "/");
    log.insert("error", Json::Str(log_path));
    root.insert("log", log);

    // DNS: always prioritize fast plain UDP IP resolvers so DoH can never deadlock boot/TUN
    let mut dns = Json::obj();
    let mut dns_servers = Json::arr();
    let primary_dns = settings.dns_server.trim();
    let is_legacy_default_doh = primary_dns == "https://1.1.1.1/dns-query";
    if !primary_dns.is_empty() && !is_legacy_default_doh {
        dns_servers.push(Json::Str(primary_dns.into()));
    }
    if primary_dns != "1.1.1.1" || is_legacy_default_doh {
        dns_servers.push(Json::Str("1.1.1.1".into()));
    }
    if primary_dns != "8.8.8.8" {
        dns_servers.push(Json::Str("8.8.8.8".into()));
    }
    dns.insert("servers", dns_servers);
    dns.insert(
        "queryStrategy",
        Json::Str(domain_strategy(&settings.preferred_ip).into()),
    );
    root.insert("dns", dns);

    // Inbounds
    let mut inbounds = Json::arr();

    let mut sniffing = Json::obj();
    sniffing.insert("enabled", Json::Bool(true));
    let mut dest_ovr = Json::arr();
    dest_ovr.push(Json::Str("http".into()));
    dest_ovr.push(Json::Str("tls".into()));
    dest_ovr.push(Json::Str("quic".into()));
    sniffing.insert("destOverride", dest_ovr);
    sniffing.insert("routeOnly", Json::Bool(true));

    // SOCKS5 inbound
    let mut socks = Json::obj();
    socks.insert("tag", Json::Str("socks-in".into()));
    socks.insert("listen", Json::Str(settings.listen_addr.clone()));
    socks.insert("port", Json::Num(settings.socks_port as f64));
    socks.insert("protocol", Json::Str("socks".into()));
    let mut socks_s = Json::obj();
    socks_s.insert("auth", Json::Str("noauth".into()));
    socks_s.insert("udp", Json::Bool(true));
    socks.insert("settings", socks_s);
    socks.insert("sniffing", sniffing.clone());
    inbounds.push(socks);

    // HTTP inbound
    let mut http = Json::obj();
    http.insert("tag", Json::Str("http-in".into()));
    http.insert("listen", Json::Str(settings.listen_addr.clone()));
    http.insert("port", Json::Num(settings.http_port as f64));
    http.insert("protocol", Json::Str("http".into()));
    let mut http_s = Json::obj();
    http_s.insert("allowTransparent", Json::Bool(false));
    http.insert("settings", http_s);
    http.insert("sniffing", sniffing.clone());
    inbounds.push(http);

    // Native Xray 26+ TUN inbound — strictly coupled to Tunnel mode!
    // default           -> System Proxy mode (socks/http only, no TUN conflict)
    // selected / bypass -> Per-App TUN mode (when wintun.dll is available)
    let want_tun = tunnel.mode == "bypass" || tunnel.mode == "selected";
    let tun_active = want_tun && wintun_available;
    if tun_active {
        let mut tun = Json::obj();
        tun.insert("tag", Json::Str("tun-in".into()));
        tun.insert("protocol", Json::Str("tun".into()));
        let mut ts = Json::obj();
        ts.insert("name", Json::Str("xray_tun".into()));
        ts.insert("mtu", Json::Num(1420.0));
        let mut gw = Json::arr();
        gw.push(Json::Str("10.0.85.1/30".into()));
        ts.insert("gateway", gw);
        // Official Xray 26 docs: set adapter DNS servers & bridge port 53 to dns-out
        let mut tun_dns = Json::arr();
        tun_dns.push(Json::Str("1.1.1.1".into()));
        tun_dns.push(Json::Str("8.8.8.8".into()));
        ts.insert("dns", tun_dns);
        let mut rt = Json::arr();
        rt.push(Json::Str("0.0.0.0/0".into()));
        ts.insert("autoSystemRoutingTable", rt);
        ts.insert("autoOutboundsInterface", Json::Str("auto".into()));
        tun.insert("settings", ts);
        tun.insert("sniffing", sniffing);
        inbounds.push(tun);
    }

    root.insert("inbounds", inbounds);

    // Outbounds (proxy MUST be first — default outbound)
    let mut outbounds = Json::arr();
    outbounds.push(build_proxy_outbound(node, settings, true));

    let mut direct = Json::obj();
    direct.insert("tag", Json::Str("direct".into()));
    direct.insert("protocol", Json::Str("freedom".into()));
    direct.insert("settings", Json::obj());
    let mut d_stream = Json::obj();
    let mut d_sockopt = Json::obj();
    d_sockopt.insert(
        "domainStrategy",
        Json::Str(domain_strategy(&settings.preferred_ip).into()),
    );
    d_sockopt.insert("tcpNoDelay", Json::Bool(true));
    d_stream.insert("sockopt", d_sockopt);
    direct.insert("streamSettings", d_stream);
    outbounds.push(direct);

    if tun_active {
        let mut dns_out = Json::obj();
        dns_out.insert("tag", Json::Str("dns-out".into()));
        dns_out.insert("protocol", Json::Str("dns".into()));
        outbounds.push(dns_out);
    }

    root.insert("outbounds", outbounds);

    // Routing (AsIs avoids extra blocking local DNS lookup for every unknown domain!)
    let mut routing = Json::obj();
    routing.insert("domainStrategy", Json::Str("AsIs".into()));
    let mut rules = Json::arr();

    // 1. Always bypass Xray itself & controller (loop prevention)
    let mut self_rule = Json::obj();
    self_rule.insert("type", Json::Str("field".into()));
    let mut self_procs = Json::arr();
    self_procs.push(Json::Str("self/".into()));
    self_procs.push(Json::Str("xray".into()));
    self_procs.push(Json::Str("rust-tunnel".into()));
    self_procs.push(Json::Str("zapret++".into()));
    self_rule.insert("process", self_procs);
    self_rule.insert("outboundTag", Json::Str("direct".into()));
    rules.push(self_rule);

    // 2. Intercept DNS (port 53) from TUN and bridge to Xray's internal dns-out
    if tun_active {
        let mut tun_tags = Json::arr();
        tun_tags.push(Json::Str("tun-in".into()));
        let mut dns_rule = Json::obj();
        dns_rule.insert("type", Json::Str("field".into()));
        dns_rule.insert("inboundTag", tun_tags);
        dns_rule.insert("port", Json::Str("53".into()));
        dns_rule.insert("outboundTag", Json::Str("dns-out".into()));
        rules.push(dns_rule);
    }

    // 3. Always bypass proxy server's own address/domain so upstream traffic never loops
    let srv_addr = node.address.trim();
    if !srv_addr.is_empty() {
        let mut srv_rule = Json::obj();
        srv_rule.insert("type", Json::Str("field".into()));
        if is_ip_literal(srv_addr) {
            let mut ips = Json::arr();
            ips.push(Json::Str(srv_addr.into()));
            srv_rule.insert("ip", ips);
        } else {
            let mut doms = Json::arr();
            doms.push(Json::Str(format!("full:{}", srv_addr)));
            srv_rule.insert("domain", doms);
        }
        srv_rule.insert("outboundTag", Json::Str("direct".into()));
        rules.push(srv_rule);
    }

    // 4. Local / private networks direct
    let mut priv_rule = Json::obj();
    priv_rule.insert("type", Json::Str("field".into()));
    let mut priv_ips = Json::arr();
    priv_ips.push(Json::Str("127.0.0.0/8".into()));
    priv_ips.push(Json::Str("10.0.0.0/8".into()));
    priv_ips.push(Json::Str("172.16.0.0/12".into()));
    priv_ips.push(Json::Str("192.168.0.0/16".into()));
    priv_ips.push(Json::Str("::1/128".into()));
    priv_rule.insert("ip", priv_ips);
    priv_rule.insert("outboundTag", Json::Str("direct".into()));
    rules.push(priv_rule);

    // 5. Per-app tunnel routing scoped strictly to tun-in
    // Official xtls.github.io docs: Windows absolute paths MUST use forward slashes `/`!
    if tun_active && (tunnel.mode == "bypass" || tunnel.mode == "selected") {
        let mut procs = Json::arr();
        let mut seen_lower: Vec<String> = Vec::new();
        for app in &tunnel.apps {
            for entry in expand_process_entries(app) {
                let low = entry.to_ascii_lowercase();
                if !seen_lower.contains(&low) {
                    seen_lower.push(low);
                    procs.push(Json::Str(entry));
                }
            }
        }
        let mut tun_tags = Json::arr();
        tun_tags.push(Json::Str("tun-in".into()));
        if matches!(&procs, Json::Arr(a) if !a.is_empty()) {
            let mut app_rule = Json::obj();
            app_rule.insert("type", Json::Str("field".into()));
            app_rule.insert("inboundTag", tun_tags.clone());
            app_rule.insert("process", procs);
            if tunnel.mode == "bypass" {
                app_rule.insert("outboundTag", Json::Str("direct".into()));
                rules.push(app_rule);
                let mut rest = Json::obj();
                rest.insert("type", Json::Str("field".into()));
                rest.insert("inboundTag", tun_tags);
                rest.insert("network", Json::Str("tcp,udp".into()));
                rest.insert("outboundTag", Json::Str("proxy".into()));
                rules.push(rest);
            } else {
                app_rule.insert("outboundTag", Json::Str("proxy".into()));
                rules.push(app_rule);
                let mut rest = Json::obj();
                rest.insert("type", Json::Str("field".into()));
                rest.insert("inboundTag", tun_tags);
                rest.insert("network", Json::Str("tcp,udp".into()));
                rest.insert("outboundTag", Json::Str("direct".into()));
                rules.push(rest);
            }
        } else if tunnel.mode == "selected" {
            let mut rest = Json::obj();
            rest.insert("type", Json::Str("field".into()));
            rest.insert("inboundTag", tun_tags);
            rest.insert("network", Json::Str("tcp,udp".into()));
            rest.insert("outboundTag", Json::Str("direct".into()));
            rules.push(rest);
        }
    }

    routing.insert("rules", rules);
    root.insert("routing", routing);

    root
}

/// Build minimal ephemeral Xray config for via-Proxy latency probing.
pub fn build_ping_config(node: &NodeConfig, settings: &VpnSettings, local_port: u16) -> Json {
    let mut root = Json::obj();
    let mut log = Json::obj();
    log.insert("loglevel", Json::Str("none".into()));
    root.insert("log", log);

    let mut inbounds = Json::arr();
    let mut socks = Json::obj();
    socks.insert("tag", Json::Str("socks-ping".into()));
    socks.insert("listen", Json::Str("127.0.0.1".into()));
    socks.insert("port", Json::Num(local_port as f64));
    socks.insert("protocol", Json::Str("socks".into()));
    let mut s = Json::obj();
    s.insert("auth", Json::Str("noauth".into()));
    s.insert("udp", Json::Bool(false));
    socks.insert("settings", s);
    inbounds.push(socks);
    root.insert("inbounds", inbounds);

    let mut outbounds = Json::arr();
    outbounds.push(build_proxy_outbound(node, settings, false));
    let mut direct = Json::obj();
    direct.insert("tag", Json::Str("direct".into()));
    direct.insert("protocol", Json::Str("freedom".into()));
    outbounds.push(direct);
    root.insert("outbounds", outbounds);

    root
}

fn expand_process_entries(raw: &str) -> Vec<String> {
    let p = raw.trim();
    if p.is_empty() {
        return Vec::new();
    }
    let mut out = Vec::new();
    if p.contains('\\') || p.contains('/') {
        // Per xtls.github.io: absolute Windows paths MUST use forward slashes '/'
        let fwd = p.replace('\\', "/");
        out.push(fwd);
        // Also add bare exe name (without .exe) so auto-updating apps & helpers still match
        if let Some(stem) = Path::new(p).file_stem().and_then(|s| s.to_str()) {
            if !stem.is_empty() {
                out.push(stem.to_string());
            }
        }
    } else if let Some(stem) = Path::new(p).file_stem().and_then(|s| s.to_str()) {
        out.push(stem.to_string());
    } else {
        out.push(p.to_string());
    }
    out
}
