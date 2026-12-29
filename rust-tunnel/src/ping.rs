use crate::process::{find_xray_exe, runtime_dir};
use crate::uri::NodeConfig;
use crate::xray_config::{build_ping_config, VpnSettings};
use std::fs;
use std::net::{TcpListener, TcpStream, ToSocketAddrs};
use std::os::windows::process::CommandExt;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

pub fn tcp_ping(host: &str, port: u16, timeout_ms: u64) -> Result<u64, String> {
    let addr = format!("{}:{}", host, port)
        .to_socket_addrs()
        .map_err(|e| format!("DNS error: {}", e))?
        .next()
        .ok_or_else(|| "No resolved address".to_string())?;
    let start = Instant::now();
    TcpStream::connect_timeout(&addr, Duration::from_millis(timeout_ms))
        .map_err(|e| format!("TCP error: {}", e))?;
    Ok(start.elapsed().as_millis() as u64)
}

pub fn icmp_ping(host: &str, timeout_ms: u64) -> Result<u64, String> {
    let out = Command::new("ping")
        .args(["-n", "1", "-w", &timeout_ms.to_string(), host])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| format!("ping failed: {}", e))?;
    let txt = String::from_utf8_lossy(&out.stdout);
    // Match both English ("time=42ms", "time<1ms") and Russian ("время=42мс", "время<1мс")
    let lower = txt.to_lowercase();
    for marker in ["time=", "время="] {
        if let Some(pos) = lower.find(marker) {
            let after = &lower[pos + marker.len()..];
            let digits: String = after.chars().take_while(|c| c.is_ascii_digit()).collect();
            if let Ok(ms) = digits.parse::<u64>() {
                return Ok(ms);
            }
        }
    }
    if lower.contains("time<1") || lower.contains("время<1") {
        return Ok(1);
    }
    if out.status.success() {
        return Ok(1);
    }
    Err("ICMP timeout".into())
}

fn free_loopback_port() -> Result<u16, String> {
    let l = TcpListener::bind("127.0.0.1:0").map_err(|e| e.to_string())?;
    Ok(l.local_addr().map_err(|e| e.to_string())?.port())
}

fn curl_via_socks(
    socks_port: u16,
    method: &str,
    url: &str,
    timeout_s: u64,
    double_mode: &str,
) -> Result<u64, String> {
    let timeout_str = format!("{}", timeout_s.max(2));
    let socks_arg = format!("127.0.0.1:{}", socks_port);

    let run_once = |keepalive: bool, twice: bool| -> Result<u64, String> {
        let mut cmd = Command::new("curl.exe");
        cmd.args([
            "-s",
            "-o",
            "NUL",
            "-w",
            "%{http_code} %{time_total}\n",
            "--socks5-hostname",
            &socks_arg,
            "--max-time",
            &timeout_str,
            "--connect-timeout",
            &timeout_str,
        ]);
        if method.eq_ignore_ascii_case("head") {
            cmd.arg("-I");
        }
        if !keepalive {
            cmd.arg("--no-keepalive");
        }
        cmd.arg(url);
        if twice {
            cmd.arg(url);
        }
        cmd.creation_flags(CREATE_NO_WINDOW);
        let out = cmd.output().map_err(|e| format!("curl error: {}", e))?;
        let s = String::from_utf8_lossy(&out.stdout);
        let mut best: Option<u64> = None;
        for line in s.lines() {
            let parts: Vec<&str> = line.split_whitespace().collect();
            if parts.len() >= 2 {
                let code = parts[0].parse::<u16>().unwrap_or(0);
                if (100..600).contains(&code) {
                    if let Ok(sec) = parts[1].replace(',', ".").parse::<f64>() {
                        let ms = (sec * 1000.0).round() as u64;
                        best = Some(best.map_or(ms, |b| b.min(ms)));
                    }
                }
            }
        }
        best.ok_or_else(|| "No valid HTTP response".to_string())
    };

    match double_mode {
        "double" => run_once(false, true),
        "keepalive" => run_once(true, true),
        _ => run_once(false, false),
    }
}

pub fn proxy_ping(
    node: &NodeConfig,
    settings: &VpnSettings,
    method: &str,      // "get" | "head"
    proxy_mode: &str,  // "default" | "double" | "keepalive"
    test_url: &str,
    timeout_ms: u64,
    idx: usize,
) -> Result<u64, String> {
    let xray = find_xray_exe().ok_or_else(|| "xray.exe not found in rust-tunnel/".to_string())?;
    let port = free_loopback_port()?;
    let cfg = build_ping_config(node, settings, port);
    let cfg_path = runtime_dir().join(format!("ping_{}_{}.json", std::process::id(), idx));
    fs::write(&cfg_path, cfg.to_json_string()).map_err(|e| e.to_string())?;

    let mut child = Command::new(&xray)
        .args(["run", "-c"])
        .arg(&cfg_path)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
        .map_err(|e| format!("Failed to start xray for ping: {}", e))?;

    // Wait briefly for loopback port to listen
    let deadline = Instant::now() + Duration::from_millis(1800);
    let mut ready = false;
    while Instant::now() < deadline {
        if TcpStream::connect_timeout(
            &format!("127.0.0.1:{}", port).parse().unwrap(),
            Duration::from_millis(80),
        )
        .is_ok()
        {
            ready = true;
            break;
        }
        std::thread::sleep(Duration::from_millis(40));
    }

    let res = if ready {
        curl_via_socks(port, method, test_url, (timeout_ms + 999) / 1000, proxy_mode)
    } else {
        Err("Xray ping core timed out starting".into())
    };

    let _ = child.kill();
    let _ = child.wait();
    let _ = fs::remove_file(&cfg_path);
    res
}
