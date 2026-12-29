use std::ffi::OsStr;
use std::fs;
use std::os::windows::ffi::OsStrExt;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const CREATE_NO_WINDOW: u32 = 0x0800_0000;
const CREATE_NEW_PROCESS_GROUP: u32 = 0x0000_0200;
const DETACHED_PROCESS: u32 = 0x0000_0008;

static RUNTIME_DIR_OVERRIDE: OnceLock<PathBuf> = OnceLock::new();

#[cfg(windows)]
#[repr(C)]
struct StartupInfoW {
    cb: u32,
    lp_reserved: *mut u16,
    lp_desktop: *mut u16,
    lp_title: *mut u16,
    dw_x: u32,
    dw_y: u32,
    dw_x_size: u32,
    dw_y_size: u32,
    dw_x_count_chars: u32,
    dw_y_count_chars: u32,
    dw_fill_attribute: u32,
    dw_flags: u32,
    w_show_window: u16,
    cb_reserved2: u16,
    lp_reserved2: *mut u8,
    h_std_input: *mut core::ffi::c_void,
    h_std_output: *mut core::ffi::c_void,
    h_std_error: *mut core::ffi::c_void,
}

#[cfg(windows)]
#[repr(C)]
struct ProcessInformation {
    h_process: *mut core::ffi::c_void,
    h_thread: *mut core::ffi::c_void,
    dw_process_id: u32,
    dw_thread_id: u32,
}

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn CreateProcessW(
        lp_application_name: *const u16,
        lp_command_line: *mut u16,
        lp_process_attributes: *mut core::ffi::c_void,
        lp_thread_attributes: *mut core::ffi::c_void,
        b_inherit_handles: i32,
        dw_creation_flags: u32,
        lp_environment: *mut core::ffi::c_void,
        lp_current_directory: *const u16,
        lp_startup_info: *const StartupInfoW,
        lp_process_information: *mut ProcessInformation,
    ) -> i32;
    fn CloseHandle(h_object: *mut core::ffi::c_void) -> i32;
    fn GetLastError() -> u32;
    fn OpenProcess(dw_desired_access: u32, b_inherit_handle: i32, dw_process_id: u32) -> *mut core::ffi::c_void;
    fn GetExitCodeProcess(h_process: *mut core::ffi::c_void, lp_exit_code: *mut u32) -> i32;
    fn TerminateProcess(h_process: *mut core::ffi::c_void, u_exit_code: u32) -> i32;
}

const PROCESS_QUERY_LIMITED_INFORMATION: u32 = 0x1000;
const PROCESS_TERMINATE: u32 = 0x0001;
const STILL_ACTIVE: u32 = 259;

fn to_wide(s: &OsStr) -> Vec<u16> {
    s.encode_wide().chain(std::iter::once(0)).collect()
}

pub fn set_runtime_dir(path: PathBuf) {
    let _ = fs::create_dir_all(&path);
    let _ = RUNTIME_DIR_OVERRIDE.set(path);
}

pub fn base_dir() -> PathBuf {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
        .unwrap_or_else(|| PathBuf::from("."))
}

pub fn find_xray_exe() -> Option<PathBuf> {
    let dir = base_dir();
    let candidates = [
        dir.join("xray.exe"),
        dir.join("core").join("xray.exe"),
        dir.join("bin").join("xray.exe"),
        PathBuf::from("rust-tunnel").join("xray.exe"),
    ];
    for c in candidates {
        if c.is_file() {
            return Some(c);
        }
    }
    None
}

pub fn has_wintun_dll() -> bool {
    if let Some(xray) = find_xray_exe() {
        if let Some(parent) = xray.parent() {
            if parent.join("wintun.dll").is_file() {
                return true;
            }
        }
    }
    let dir = base_dir();
    dir.join("wintun.dll").is_file() || dir.join("core").join("wintun.dll").is_file()
}

pub fn runtime_dir() -> PathBuf {
    if let Some(ovr) = RUNTIME_DIR_OVERRIDE.get() {
        let _ = fs::create_dir_all(ovr);
        return ovr.clone();
    }
    let d = base_dir().join("runtime");
    let _ = fs::create_dir_all(&d);
    d
}

pub fn log_file_path() -> PathBuf {
    runtime_dir().join("xray.log")
}

pub fn pid_file() -> PathBuf {
    runtime_dir().join("xray.pid")
}

pub fn state_file() -> PathBuf {
    runtime_dir().join("state.json")
}

pub fn read_pid() -> Option<u32> {
    fs::read_to_string(pid_file())
        .ok()
        .and_then(|s| s.trim().parse::<u32>().ok())
}

/// Fast Win32 liveness check (0 subprocess spawns!).
pub fn is_pid_alive(pid: u32) -> bool {
    #[cfg(windows)]
    unsafe {
        let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if h.is_null() {
            return false;
        }
        let mut code: u32 = 0;
        let ok = GetExitCodeProcess(h, &mut code);
        CloseHandle(h);
        ok != 0 && code == STILL_ACTIVE
    }
    #[cfg(not(windows))]
    {
        let _ = pid;
        false
    }
}

pub fn is_xray_running() -> (bool, Option<u32>) {
    if let Some(pid) = read_pid() {
        if is_pid_alive(pid) {
            return (true, Some(pid));
        }
    }
    // Fallback: detect orphan xray.exe if PID file was missing or stale
    let out = Command::new("tasklist")
        .args(["/FI", "IMAGENAME eq xray.exe", "/NH", "/FO", "CSV"])
        .creation_flags(CREATE_NO_WINDOW)
        .output();
    if let Ok(o) = out {
        let s = String::from_utf8_lossy(&o.stdout);
        for line in s.lines() {
            let trimmed = line.trim();
            if trimmed.to_ascii_lowercase().starts_with("\"xray.exe\"") {
                let parts: Vec<&str> = trimmed.split(',').collect();
                if parts.len() >= 2 {
                    let pid_str = parts[1].trim().trim_matches('"');
                    if let Ok(pid) = pid_str.parse::<u32>() {
                        return (true, Some(pid));
                    }
                }
                return (true, None);
            }
        }
    }
    (false, None)
}

/// Spawn xray.exe completely detached with bInheritHandles = FALSE so it NEVER
/// inherits Python's stdout/stderr pipes (eliminating the Connecting... hang!).
/// Xray writes logs directly to `runtime/xray.log` via its JSON `log.error` field.
pub fn start_xray(xray_exe: &Path, config_path: &Path) -> Result<u32, String> {
    let _ = fs::remove_file(log_file_path());
    let work_dir = xray_exe.parent().unwrap_or_else(|| Path::new("."));
    let cmd_str = format!(
        "\"{}\" run -c \"{}\"",
        xray_exe.to_string_lossy(),
        config_path.to_string_lossy()
    );

    #[cfg(windows)]
    unsafe {
        let mut cmd_w = to_wide(OsStr::new(&cmd_str));
        let app_w = to_wide(xray_exe.as_os_str());
        let cwd_w = to_wide(work_dir.as_os_str());

        let si = StartupInfoW {
            cb: core::mem::size_of::<StartupInfoW>() as u32,
            lp_reserved: core::ptr::null_mut(),
            lp_desktop: core::ptr::null_mut(),
            lp_title: core::ptr::null_mut(),
            dw_x: 0,
            dw_y: 0,
            dw_x_size: 0,
            dw_y_size: 0,
            dw_x_count_chars: 0,
            dw_y_count_chars: 0,
            dw_fill_attribute: 0,
            dw_flags: 0,
            w_show_window: 0,
            cb_reserved2: 0,
            lp_reserved2: core::ptr::null_mut(),
            h_std_input: core::ptr::null_mut(),
            h_std_output: core::ptr::null_mut(),
            h_std_error: core::ptr::null_mut(),
        };
        let mut pi = ProcessInformation {
            h_process: core::ptr::null_mut(),
            h_thread: core::ptr::null_mut(),
            dw_process_id: 0,
            dw_thread_id: 0,
        };

        let flags = CREATE_NO_WINDOW | DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP;
        let ok = CreateProcessW(
            app_w.as_ptr(),
            cmd_w.as_mut_ptr(),
            core::ptr::null_mut(),
            core::ptr::null_mut(),
            0, // bInheritHandles = FALSE — CRITICAL!
            flags,
            core::ptr::null_mut(),
            cwd_w.as_ptr(),
            &si,
            &mut pi,
        );
        if ok == 0 {
            let err = GetLastError();
            return Err(format!("CreateProcessW failed for xray.exe (code {})", err));
        }
        let pid = pi.dw_process_id;
        CloseHandle(pi.h_thread);
        CloseHandle(pi.h_process);
        let _ = fs::write(pid_file(), pid.to_string());
        Ok(pid)
    }
    #[cfg(not(windows))]
    {
        let _ = (xray_exe, config_path, work_dir, cmd_str);
        Err("Unsupported platform".into())
    }
}

/// Gracefully stop xray.exe first (so Xray removes xray_tun & routes cleanly),
/// then force-terminate any stubborn/orphan process, and flush DNS cache.
pub fn stop_xray(kill_all_orphans: bool) {
    let was_tun = fs::read_to_string(state_file())
        .map(|s| s.contains("\"tun_active\": true") || s.contains("\"tun_active\":true"))
        .unwrap_or(false);

    if let Some(pid) = read_pid() {
        if is_pid_alive(pid) {
            // 1. Try polite close first so Wintun tears down routes cleanly
            let _ = Command::new("taskkill")
                .args(["/PID", &pid.to_string()])
                .creation_flags(CREATE_NO_WINDOW)
                .output();
            let deadline = Instant::now() + Duration::from_millis(650);
            while Instant::now() < deadline {
                if !is_pid_alive(pid) {
                    break;
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            // 2. Force kill if still alive
            if is_pid_alive(pid) {
                force_kill_pid(pid);
            }
        }
    }

    if kill_all_orphans {
        let _ = Command::new("taskkill")
            .args(["/F", "/T", "/IM", "xray.exe"])
            .creation_flags(CREATE_NO_WINDOW)
            .output();
        // Wait until xray.exe is genuinely gone so ports & Wintun adapter are released
        let deadline = Instant::now() + Duration::from_millis(1200);
        while Instant::now() < deadline {
            if let Some(pid) = read_pid() {
                if !is_pid_alive(pid) {
                    break;
                }
            } else {
                break;
            }
            std::thread::sleep(Duration::from_millis(60));
        }
    }

    if was_tun {
        // Flush DNS & give Windows Wintun driver time to fully release xray_tun
        let _ = Command::new("ipconfig")
            .args(["/flushdns"])
            .creation_flags(CREATE_NO_WINDOW)
            .output();
        std::thread::sleep(Duration::from_millis(450));
    }

    let _ = fs::remove_file(pid_file());
    let _ = fs::remove_file(state_file());
}

fn force_kill_pid(pid: u32) {
    #[cfg(windows)]
    unsafe {
        let h = OpenProcess(PROCESS_TERMINATE, 0, pid);
        if !h.is_null() {
            let _ = TerminateProcess(h, 1);
            CloseHandle(h);
        }
    }
    let _ = Command::new("taskkill")
        .args(["/F", "/T", "/PID", &pid.to_string()])
        .creation_flags(CREATE_NO_WINDOW)
        .output();
}
