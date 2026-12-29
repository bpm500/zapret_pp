mod json;
mod ping;
mod process;
mod subscription;
mod uri;
mod win_proxy;
mod xray_config;

use json::{parse_json, Json};
use std::env;
use std::fs;
use std::io::Write;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::thread;

fn print_err(msg: &str) {
    let mut j = Json::obj();
    j.insert("ok", Json::Bool(false));
    j.insert("error", Json::Str(msg.to_string()));
    println!("{}", j.to_json_string());
}

fn arg_val(args: &[String], flag: &str) -> Option<String> {
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1).cloned())
}

fn load_json_file(path: Option<String>) -> Option<Json> {
    let p = path?;
    let txt = fs::read_to_string(p).ok()?;
    parse_json(&txt).ok()
}

fn load_settings_and_tunnel(args: &[String]) -> (xray_config::VpnSettings, xray_config::TunnelSettings) {
    if let Some(vpn_json) = load_json_file(arg_val(args, "--vpn-json")) {
        let settings = vpn_json
            .get("settings")
            .map(xray_config::VpnSettings::from_json)
            .unwrap_or_default();
        let tunnel = vpn_json
            .get("tunnel")
            .map(xray_config::TunnelSettings::from_json)
            .unwrap_or_default();
        return (settings, tunnel);
    }
    let settings = load_json_file(arg_val(args, "--settings"))
        .map(|j| xray_config::VpnSettings::from_json(&j))
        .unwrap_or_default();
    let tunnel = load_json_file(arg_val(args, "--tunnel"))
        .map(|j| xray_config::TunnelSettings::from_json(&j))
        .unwrap_or_default();
    (settings, tunnel)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if let Some(rt) = arg_val(&args, "--runtime-dir") {
        process::set_runtime_dir(PathBuf::from(rt));
    }
    let cmd = args.get(1).map(|s| s.as_str()).unwrap_or("status");

    match cmd {
        "status" => cmd_status(),
        "connect" => cmd_connect(&args),
        "disconnect" => cmd_disconnect(),
        "fetch-sub" => cmd_fetch_sub(&args),
        "import" => cmd_import(&args),
        "parse-uri" => cmd_parse_uri(&args),
        "generate-config" => cmd_generate_config(&args),
        "ping" => cmd_ping(&args),
        "version" => {
            let mut j = Json::obj();
            j.insert("ok", Json::Bool(true));
            j.insert("version", Json::Str(env!("CARGO_PKG_VERSION").into()));
            j.insert("engine", Json::Str("rust-tunnel".into()));
            println!("{}", j.to_json_string());
        }
        _ => print_err(&format!("Unknown command: {}", cmd)),
    }
}

fn cmd_status() {
    let (running, pid) = process::is_xray_running();
    let xray = process::find_xray_exe();
    let wintun = process::has_wintun_dll();
    let proxy_on = win_proxy::is_system_proxy_enabled();

    let mut j = Json::obj();
    j.insert("ok", Json::Bool(true));
    j.insert("running", Json::Bool(running));
    match pid {
        Some(p) => j.insert("pid", Json::Num(p as f64)),
        None => j.insert("pid", Json::Null),
    }
    j.insert("xray_found", Json::Bool(xray.is_some()));
    j.insert(
        "xray_path",
        xray.map(|p| Json::Str(p.to_string_lossy().into_owned()))
            .unwrap_or(Json::Null),
    );
    j.insert("wintun_found", Json::Bool(wintun));
    j.insert("system_proxy_enabled", Json::Bool(proxy_on));

    if running {
        if let Ok(state_txt) = fs::read_to_string(process::state_file()) {
            if let Ok(st) = parse_json(&state_txt) {
                if let Some(n) = st.get("server_name") {
                    j.insert("server_name", n.clone());
                }
                if let Some(id) = st.get("server_id") {
                    j.insert("server_id", id.clone());
                }
            }
        }
    }
    println!("{}", j.to_json_string());
}

fn cmd_connect(args: &[String]) {
    let uri_str = match arg_val(args, "--uri") {
        Some(u) => u,
        None => {
            if let Some(uf) = arg_val(args, "--uri-file") {
                match fs::read_to_string(uf) {
                    Ok(s) => s.trim().to_string(),
                    Err(e) => return print_err(&format!("Failed reading uri-file: {}", e)),
                }
            } else {
                return print_err("Missing --uri or --uri-file");
            }
        }
    };

    let node = match uri::parse_uri(&uri_str) {
        Ok(n) => n,
        Err(e) => return print_err(&format!("Invalid URI: {}", e)),
    };

    let (settings, tunnel) = load_settings_and_tunnel(args);

    let xray_exe = match process::find_xray_exe() {
        Some(p) => p,
        None => {
            return print_err(
                "xray.exe not found in rust-tunnel/. Place xray.exe next to rust-tunnel.exe or run download_core.ps1",
            )
        }
    };

    // Stop any previous managed or orphan xray instance cleanly
    process::stop_xray(true);
    let _ = win_proxy::disable_system_proxy();

    let wintun = process::has_wintun_dll();
    let per_app_tun = wintun && (tunnel.mode == "bypass" || tunnel.mode == "selected");
    let cfg = xray_config::build_full_config(&node, &settings, &tunnel, wintun);
    let cfg_path = process::runtime_dir().join("active_config.json");
    if let Err(e) = fs::write(&cfg_path, cfg.to_json_pretty()) {
        return print_err(&format!("Failed writing config: {}", e));
    }

    let pid = match process::start_xray(&xray_exe, &cfg_path) {
        Ok(p) => p,
        Err(e) => return print_err(&e),
    };

    // Poll briefly so immediate config/wintun errors are surfaced quickly
    for _ in 0..4 {
        std::thread::sleep(std::time::Duration::from_millis(180));
        if !process::is_pid_alive(pid) {
            let log_path = process::runtime_dir().join("xray.log");
            let log_txt = fs::read_to_string(&log_path).unwrap_or_default();
            let tail: String = log_txt
                .lines()
                .rev()
                .take(5)
                .collect::<Vec<_>>()
                .into_iter()
                .rev()
                .collect::<Vec<_>>()
                .join(" | ");
            return print_err(&format!(
                "xray.exe exited immediately{}",
                if tail.is_empty() {
                    String::new()
                } else {
                    format!(": {}", tail)
                }
            ));
        }
    }

    // In per-app TUN mode (selected/bypass), do NOT enable Windows system proxy
    // so bypassed/non-selected apps aren't forced through http-in!
    let mut proxy_set = false;
    if !per_app_tun && settings.system_proxy {
        if win_proxy::enable_system_proxy(&settings.listen_addr, settings.http_port).is_ok() {
            proxy_set = true;
        }
    }

    let mut state = Json::obj();
    state.insert("server_name", Json::Str(node.name.clone()));
    state.insert(
        "server_id",
        Json::Str(arg_val(args, "--server-id").unwrap_or_default()),
    );
    state.insert("socks_port", Json::Num(settings.socks_port as f64));
    state.insert("http_port", Json::Num(settings.http_port as f64));
    state.insert("tun_active", Json::Bool(per_app_tun));
    let _ = fs::write(process::state_file(), state.to_json_pretty());

    let mut j = Json::obj();
    j.insert("ok", Json::Bool(true));
    j.insert("pid", Json::Num(pid as f64));
    j.insert("server_name", Json::Str(node.name));
    j.insert("socks_port", Json::Num(settings.socks_port as f64));
    j.insert("http_port", Json::Num(settings.http_port as f64));
    j.insert("system_proxy", Json::Bool(proxy_set));
    j.insert("wintun_found", Json::Bool(wintun));
    j.insert("per_app_tun_active", Json::Bool(per_app_tun));
    j.insert("tunnel_mode", Json::Str(tunnel.mode));
    println!("{}", j.to_json_string());
}

fn cmd_disconnect() {
    process::stop_xray(true);
    let _ = win_proxy::disable_system_proxy();
    let mut j = Json::obj();
    j.insert("ok", Json::Bool(true));
    j.insert("running", Json::Bool(false));
    println!("{}", j.to_json_string());
}

fn cmd_fetch_sub(args: &[String]) {
    let url = match arg_val(args, "--url") {
        Some(u) => u,
        None => return print_err("Missing --url"),
    };
    match subscription::fetch_subscription(&url) {
        Ok(res) => println!("{}", res.to_json_string()),
        Err(e) => print_err(&e),
    }
}

fn cmd_import(args: &[String]) {
    let raw = if let Some(path) = arg_val(args, "--input-file") {
        match fs::read_to_string(path) {
            Ok(s) => s,
            Err(e) => return print_err(&format!("Failed reading input file: {}", e)),
        }
    } else if let Some(txt) = arg_val(args, "--input") {
        txt
    } else {
        return print_err("Missing --input-file or --input");
    };

    match uri::parse_any_config(&raw) {
        Ok((kind, nodes)) => {
            if kind == "url" {
                let url = raw.trim();
                match subscription::fetch_subscription(url) {
                    Ok(mut res) => {
                        res.insert("kind", Json::Str("subscription".into()));
                        println!("{}", res.to_json_string());
                    }
                    Err(e) => print_err(&e),
                }
            } else {
                let mut arr = Json::arr();
                for n in &nodes {
                    arr.push(n.to_json());
                }
                let mut j = Json::obj();
                j.insert("ok", Json::Bool(true));
                j.insert("kind", Json::Str("nodes".into()));
                j.insert("nodes", arr);
                println!("{}", j.to_json_string());
            }
        }
        Err(e) => print_err(&e),
    }
}

fn cmd_parse_uri(args: &[String]) {
    let raw = match arg_val(args, "--uri") {
        Some(u) => u,
        None => return print_err("Missing --uri"),
    };
    match uri::parse_uri(&raw) {
        Ok(node) => {
            let mut j = Json::obj();
            j.insert("ok", Json::Bool(true));
            j.insert("node", node.to_json());
            println!("{}", j.to_json_string());
        }
        Err(e) => print_err(&e),
    }
}

fn cmd_generate_config(args: &[String]) {
    let raw = match arg_val(args, "--uri") {
        Some(u) => u,
        None => return print_err("Missing --uri"),
    };
    let node = match uri::parse_uri(&raw) {
        Ok(n) => n,
        Err(e) => return print_err(&e),
    };
    let (settings, tunnel) = load_settings_and_tunnel(args);
    let cfg = xray_config::build_full_config(&node, &settings, &tunnel, process::has_wintun_dll());
    if let Some(out) = arg_val(args, "--out") {
        if let Err(e) = fs::write(PathBuf::from(out), cfg.to_json_pretty()) {
            return print_err(&format!("Failed writing config: {}", e));
        }
    }
    println!("{}", cfg.to_json_pretty());
}

fn cmd_ping(args: &[String]) {
    let file = match arg_val(args, "--uris-file") {
        Some(f) => f,
        None => return print_err("Missing --uris-file"),
    };
    let mode = arg_val(args, "--mode")
        .unwrap_or_else(|| "get".into())
        .to_ascii_lowercase();
    let proxy_mode = arg_val(args, "--proxy-mode")
        .unwrap_or_else(|| "default".into())
        .to_ascii_lowercase();
    let test_url = arg_val(args, "--test-url")
        .unwrap_or_else(|| "https://www.gstatic.com/generate_204".into());
    let timeout_ms: u64 = arg_val(args, "--timeout-ms")
        .and_then(|s| s.parse().ok())
        .unwrap_or(4000);
    let (settings, _tunnel) = load_settings_and_tunnel(args);
    let settings = Arc::new(settings);

    let data = match load_json_file(Some(file)) {
        Some(j) => j,
        None => return print_err("Invalid --uris-file JSON"),
    };
    let items: Vec<(String, String)> = match data {
        Json::Arr(arr) => arr
            .into_iter()
            .filter_map(|item| {
                let id = item.get_str("id")?.to_string();
                let u = item.get_str("uri")?.to_string();
                Some((id, u))
            })
            .collect(),
        _ => return print_err("Expected JSON array of {id, uri}"),
    };

    let max_threads = if mode == "get" || mode == "head" { 6 } else { 12 };
    let queue = Arc::new(Mutex::new(items.into_iter().enumerate().collect::<Vec<_>>()));
    let stdout_lock = Arc::new(Mutex::new(()));

    let mut handles = Vec::new();
    for _ in 0..max_threads {
        let q = Arc::clone(&queue);
        let out_l = Arc::clone(&stdout_lock);
        let settings = Arc::clone(&settings);
        let mode = mode.clone();
        let proxy_mode = proxy_mode.clone();
        let test_url = test_url.clone();

        handles.push(thread::spawn(move || loop {
            let next = {
                let mut guard = q.lock().unwrap();
                if guard.is_empty() {
                    None
                } else {
                    Some(guard.remove(0))
                }
            };
            let Some((idx, (id, raw_uri))) = next else {
                break;
            };
            let res = match uri::parse_uri(&raw_uri) {
                Ok(node) => match mode.as_str() {
                    "tcp" => ping::tcp_ping(&node.address, node.port, timeout_ms),
                    "icmp" => ping::icmp_ping(&node.address, timeout_ms),
                    "head" => ping::proxy_ping(
                        &node,
                        &settings,
                        "head",
                        &proxy_mode,
                        &test_url,
                        timeout_ms,
                        idx,
                    ),
                    _ => ping::proxy_ping(
                        &node,
                        &settings,
                        "get",
                        &proxy_mode,
                        &test_url,
                        timeout_ms,
                        idx,
                    ),
                },
                Err(e) => Err(e),
            };

            let mut j = Json::obj();
            j.insert("id", Json::Str(id));
            match res {
                Ok(ms) => {
                    j.insert("ok", Json::Bool(true));
                    j.insert("ms", Json::Num(ms as f64));
                }
                Err(e) => {
                    j.insert("ok", Json::Bool(false));
                    j.insert("ms", Json::Num(-1.0));
                    j.insert("error", Json::Str(e));
                }
            }
            let _g = out_l.lock().unwrap();
            println!("{}", j.to_json_string());
            let _ = std::io::stdout().flush();
        }));
    }

    for h in handles {
        let _ = h.join();
    }
}
