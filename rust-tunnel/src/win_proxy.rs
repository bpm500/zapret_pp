use crate::json::{parse_json, Json};
use std::fs;
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::Command;

const CREATE_NO_WINDOW: u32 = 0x0800_0000;
const REG_KEY: &str = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings";

#[cfg(windows)]
#[link(name = "wininet")]
extern "system" {
    fn InternetSetOptionW(
        h_internet: *mut core::ffi::c_void,
        dw_option: u32,
        lp_buffer: *mut core::ffi::c_void,
        dw_buffer_length: u32,
    ) -> i32;
}

const INTERNET_OPTION_SETTINGS_CHANGED: u32 = 39;
const INTERNET_OPTION_REFRESH: u32 = 37;

pub fn refresh_wininet() {
    #[cfg(windows)]
    unsafe {
        InternetSetOptionW(
            core::ptr::null_mut(),
            INTERNET_OPTION_SETTINGS_CHANGED,
            core::ptr::null_mut(),
            0,
        );
        InternetSetOptionW(
            core::ptr::null_mut(),
            INTERNET_OPTION_REFRESH,
            core::ptr::null_mut(),
            0,
        );
    }
}

fn backup_file() -> PathBuf {
    crate::process::runtime_dir().join("proxy_backup.json")
}

/// Snapshot current Windows Internet Settings once before modifying them.
pub fn backup_system_proxy() {
    let bf = backup_file();
    if bf.exists() {
        // Keep the ORIGINAL pre-VPN snapshot until restore_system_proxy() clears it
        return;
    }
    let mut j = Json::obj();
    match reg_query_value("ProxyEnable") {
        Some(v) => {
            let enabled = v.contains("0x1") || v.trim() == "1";
            j.insert("proxy_enable", Json::Bool(enabled));
        }
        None => j.insert("proxy_enable", Json::Bool(false)),
    }
    match reg_query_value("ProxyServer") {
        Some(v) => j.insert("proxy_server", Json::Str(v)),
        None => j.insert("proxy_server", Json::Null),
    }
    match reg_query_value("ProxyOverride") {
        Some(v) => j.insert("proxy_override", Json::Str(v)),
        None => j.insert("proxy_override", Json::Null),
    }
    match reg_query_value("AutoConfigURL") {
        Some(v) => j.insert("auto_config_url", Json::Str(v)),
        None => j.insert("auto_config_url", Json::Null),
    }
    let _ = fs::write(&bf, j.to_json_pretty());
}

pub fn enable_system_proxy(host: &str, http_port: u16) -> Result<(), String> {
    backup_system_proxy();
    let server = format!("{}:{}", host, http_port);
    let bypass = "localhost;127.*;10.*;172.16.*;172.17.*;172.18.*;172.19.*;172.20.*;172.21.*;172.22.*;172.23.*;172.24.*;172.25.*;172.26.*;172.27.*;172.28.*;172.29.*;172.30.*;172.31.*;192.168.*;<local>";

    reg_add("ProxyEnable", "REG_DWORD", "1")?;
    reg_add("ProxyServer", "REG_SZ", &server)?;
    reg_add("ProxyOverride", "REG_SZ", bypass)?;
    refresh_wininet();
    Ok(())
}

/// Restore the exact Windows proxy configuration captured before VPN started.
pub fn restore_system_proxy() -> Result<(), String> {
    let bf = backup_file();
    if let Ok(txt) = fs::read_to_string(&bf) {
        if let Ok(j) = parse_json(&txt) {
            let en = j.get_bool("proxy_enable").unwrap_or(false);
            let _ = reg_add("ProxyEnable", "REG_DWORD", if en { "1" } else { "0" });

            match j.get("proxy_server") {
                Some(Json::Str(s)) => {
                    let _ = reg_add("ProxyServer", "REG_SZ", s);
                }
                _ => reg_delete("ProxyServer"),
            }
            match j.get("proxy_override") {
                Some(Json::Str(s)) => {
                    let _ = reg_add("ProxyOverride", "REG_SZ", s);
                }
                _ => reg_delete("ProxyOverride"),
            }
            match j.get("auto_config_url") {
                Some(Json::Str(s)) => {
                    let _ = reg_add("AutoConfigURL", "REG_SZ", s);
                }
                _ => reg_delete("AutoConfigURL"),
            }
            let _ = fs::remove_file(&bf);
            refresh_wininet();
            return Ok(());
        }
    }
    // No backup -> simply turn proxy off
    reg_add("ProxyEnable", "REG_DWORD", "0")?;
    refresh_wininet();
    Ok(())
}

pub fn disable_system_proxy() -> Result<(), String> {
    restore_system_proxy()
}

pub fn is_system_proxy_enabled() -> bool {
    if let Some(v) = reg_query_value("ProxyEnable") {
        return v.contains("0x1") || v.trim() == "1";
    }
    false
}

fn reg_query_value(name: &str) -> Option<String> {
    let out = Command::new("reg")
        .args(["query", REG_KEY, "/v", name])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .ok()?;
    if !out.status.success() {
        return None;
    }
    let s = String::from_utf8_lossy(&out.stdout);
    for line in s.lines() {
        let trimmed = line.trim();
        if trimmed.to_ascii_lowercase().starts_with(&name.to_ascii_lowercase()) {
            // Format: Name    REG_SZ    value
            let mut parts = trimmed.split_whitespace();
            let _name = parts.next();
            let _type = parts.next();
            if let Some(rest_idx) = trimmed.find("REG_") {
                let after = &trimmed[rest_idx..];
                if let Some(sp) = after.find(char::is_whitespace) {
                    return Some(after[sp..].trim().to_string());
                }
            }
        }
    }
    None
}

fn reg_add(name: &str, typ: &str, data: &str) -> Result<(), String> {
    let status = Command::new("reg")
        .args(["add", REG_KEY, "/v", name, "/t", typ, "/d", data, "/f"])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| format!("reg.exe failed: {}", e))?;
    if !status.status.success() {
        return Err(String::from_utf8_lossy(&status.stderr).trim().to_string());
    }
    Ok(())
}

fn reg_delete(name: &str) {
    let _ = Command::new("reg")
        .args(["delete", REG_KEY, "/v", name, "/f"])
        .creation_flags(CREATE_NO_WINDOW)
        .output();
}
