"""
VPN service bridge between Python UI (zapret++) and the autonomous Rust
engine (rust-tunnel/rust-tunnel.exe) controlling Xray-core.

ALL VPN settings, tunnel rules, subscriptions, and imported configs are
stored in a single unified file: settings/vpn.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QThread, pyqtSignal

CREATE_NO_WINDOW = 0x08000000


def _bundle_root() -> Path | None:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return None


def default_vpn_settings() -> dict[str, Any]:
    return {
        # Fragmentation (pre-enabled by default)
        "fragment_enabled": True,
        "fragment_type": "Xray",
        "fragment_packets": "tlshello",
        "fragment_length": "50-100",
        "fragment_interval": "10-20",
        "fragment_max_split": "100-200",
        "noise_enabled": False,
        "mux_enabled": False,
        "preferred_ip": "IPv4",
        # Inbounds / network
        "socks_port": 10808,
        "http_port": 10809,
        "listen_addr": "127.0.0.1",
        "dns_server": "1.1.1.1",
        "system_proxy": True,
        # Ping
        "ping_type": "get",           # "get" | "head" | "tcp" | "icmp"
        "ping_proxy_mode": "default", # "default" | "double" | "keepalive"
        "ping_test_url": "https://www.gstatic.com/generate_204",
        "ping_display": "time",       # "time" | "time_color" | "dot"
        "ping_timeout_ms": 4000,
    }


def default_tunnel_settings() -> dict[str, Any]:
    return {
        "mode": "default",  # "default" | "selected" | "bypass"
        "apps": [],         # list of {"name": str, "path": str}
    }


def _safe_load_json(path: Path, fallback: Any) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return fallback


def _safe_save_json(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


class RustTunnelManager:
    """Manages unified settings/vpn.json and calls rust-tunnel.exe."""

    def __init__(self, app_dir: Path, settings_dir: Path):
        self.app_dir = app_dir
        self.settings_dir = settings_dir
        self.vpn_file = settings_dir / "vpn.json"

        self.settings: dict[str, Any] = default_vpn_settings()
        self.tunnel: dict[str, Any] = default_tunnel_settings()
        self.subscriptions: list[dict[str, Any]] = []
        self.selected_sub_id: str | None = None
        self.selected_node_id: str | None = None

        self.load_all()

    # ── Paths (works both in dev and single-exe PyInstaller mode) ──

    def tunnel_dir(self) -> Path:
        br = _bundle_root()
        if br is not None:
            p = br / "rust-tunnel"
            if p.exists():
                return p
        return self.app_dir / "rust-tunnel"

    def runtime_dir(self) -> Path:
        local = os.environ.get("LOCALAPPDATA")
        if local:
            d = Path(local) / "zapret++" / "vpn_runtime"
        else:
            d = self.settings_dir / "vpn_runtime"
        try:
            d.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        return d

    def exe_path(self) -> Path | None:
        candidates: list[Path] = []
        br = _bundle_root()
        if br is not None:
            candidates.append(br / "rust-tunnel" / "rust-tunnel.exe")
        candidates.extend([
            self.app_dir / "rust-tunnel" / "rust-tunnel.exe",
            self.app_dir / "rust-tunnel" / "target" / "release" / "rust-tunnel.exe",
        ])
        for c in candidates:
            if c.is_file():
                return c
        return None

    def flags_dir(self) -> Path:
        br = _bundle_root()
        if br is not None:
            p = br / "flags"
            if p.exists():
                return p
        return self.app_dir / "flags"

    # ── Persistence (single unified settings/vpn.json) ─────────────

    def load_all(self) -> None:
        s = default_vpn_settings()
        t = default_tunnel_settings()
        subs: list[dict[str, Any]] = []
        sel_sub: str | None = None
        sel_node: str | None = None

        if self.vpn_file.exists():
            data = _safe_load_json(self.vpn_file, {})
            if isinstance(data, dict):
                if isinstance(data.get("settings"), dict):
                    s.update(data["settings"])
                if isinstance(data.get("tunnel"), dict):
                    if data["tunnel"].get("mode") in ("default", "selected", "bypass"):
                        t["mode"] = data["tunnel"]["mode"]
                    if isinstance(data["tunnel"].get("apps"), list):
                        t["apps"] = data["tunnel"]["apps"]
                if isinstance(data.get("subscriptions"), list):
                    subs = data["subscriptions"]
                sel_sub = data.get("selected_sub_id")
                sel_node = data.get("selected_node_id")
        else:
            # One-time migration from legacy split files if present
            old_s = self.settings_dir / "vpn_settings.json"
            old_t = self.settings_dir / "vpn_tunnel.json"
            old_subs = self.settings_dir / "vpn_subscriptions.json"
            migrated = False
            if old_s.exists():
                ls = _safe_load_json(old_s, {})
                if isinstance(ls, dict):
                    s.update(ls)
                    migrated = True
            if old_t.exists():
                lt = _safe_load_json(old_t, {})
                if isinstance(lt, dict):
                    if lt.get("mode") in ("default", "selected", "bypass"):
                        t["mode"] = lt["mode"]
                    if isinstance(lt.get("apps"), list):
                        t["apps"] = lt["apps"]
                    migrated = True
            if old_subs.exists():
                lsub = _safe_load_json(old_subs, {})
                if isinstance(lsub, dict):
                    subs = lsub.get("subscriptions", [])
                    sel_sub = lsub.get("selected_sub_id")
                    sel_node = lsub.get("selected_node_id")
                    migrated = True
            self.settings = s
            self.tunnel = t
            self.subscriptions = subs
            self.selected_sub_id = sel_sub
            self.selected_node_id = sel_node
            self.save_all()
            if migrated:
                for p in (old_s, old_t, old_subs):
                    try:
                        p.unlink(missing_ok=True)
                    except Exception:
                        pass
            return

        self.settings = s
        self.tunnel = t
        self.subscriptions = subs
        self.selected_sub_id = sel_sub
        self.selected_node_id = sel_node

    def save_all(self) -> None:
        _safe_save_json(
            self.vpn_file,
            {
                "settings": self.settings,
                "tunnel": self.tunnel,
                "subscriptions": self.subscriptions,
                "selected_sub_id": self.selected_sub_id,
                "selected_node_id": self.selected_node_id,
            },
        )

    # Aliases kept for clear intent
    def save_settings(self) -> None:
        self.save_all()

    def save_tunnel(self) -> None:
        self.save_all()

    def save_subscriptions(self) -> None:
        self.save_all()

    # ── Selection helpers ──────────────────────────────────────────

    def get_selected_node(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        for sub in self.subscriptions:
            if self.selected_sub_id and sub.get("id") != self.selected_sub_id:
                continue
            for node in sub.get("nodes", []):
                if node.get("id") == self.selected_node_id:
                    return sub, node
        for sub in self.subscriptions:
            nodes = sub.get("nodes", [])
            if nodes:
                return sub, nodes[0]
        return None, None

    def select_node(self, sub_id: str, node_id: str) -> None:
        self.selected_sub_id = sub_id
        self.selected_node_id = node_id
        self.save_all()

    def get_all_nodes(self) -> list[dict[str, Any]]:
        out = []
        for sub in self.subscriptions:
            out.extend(sub.get("nodes", []))
        return out

    def ensure_manual_sub(self) -> dict[str, Any]:
        for sub in self.subscriptions:
            if sub.get("is_manual"):
                return sub
        sub = {
            "id": "manual-" + uuid.uuid4().hex[:8],
            "title": "Manual Servers",
            "url": "",
            "is_manual": True,
            "collapsed": False,
            "last_updated": datetime.now().strftime("%d.%m.%Y %H:%M"),
            "update_interval_hours": 0,
            "upload": 0,
            "download": 0,
            "total": 0,
            "expire": 0,
            "announce": "",
            "support_url": "",
            "nodes": [],
        }
        self.subscriptions.insert(0, sub)
        self.save_all()
        return sub

    # ── CLI runner ─────────────────────────────────────────────────

    def _run_cli(self, args: list[str], timeout: float = 25.0) -> dict[str, Any]:
        exe = self.exe_path()
        if not exe:
            return {"ok": False, "error": "rust-tunnel.exe not found"}
        full_args = [str(exe)] + args + ["--runtime-dir", str(self.runtime_dir())]
        try:
            proc = subprocess.run(
                full_args,
                cwd=str(exe.parent),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
            raw = (proc.stdout or "").strip()
            if not raw:
                err = (proc.stderr or "").strip()
                return {"ok": False, "error": err or f"Empty response (exit {proc.returncode})"}
            last_line = raw.splitlines()[-1].strip()
            return json.loads(last_line)
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "rust-tunnel command timed out"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def status(self) -> dict[str, Any]:
        return self._run_cli(["status"], timeout=6.0)

    def parse_uri(self, uri: str) -> dict[str, Any]:
        return self._run_cli(["parse-uri", "--uri", uri.strip()], timeout=6.0)

    def fetch_subscription(self, url: str) -> dict[str, Any]:
        return self._run_cli(["fetch-sub", "--url", url.strip()], timeout=25.0)

    def import_any(self, text: str) -> dict[str, Any]:
        """Parse/import ANY format (URL, vless://, trojan://, Xray JSON, Base64) via Rust engine."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as tf:
            tf.write(text)
            inp = Path(tf.name)
        try:
            return self._run_cli(["import", "--input-file", str(inp)], timeout=25.0)
        finally:
            try:
                inp.unlink(missing_ok=True)
            except Exception:
                pass

    def connect(self, node: dict[str, Any]) -> dict[str, Any]:
        self.save_all()
        raw_uri = (node.get("raw_uri") or "").strip()
        if not raw_uri:
            return {"ok": False, "error": "Selected server has no URI"}
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".uri", delete=False, encoding="utf-8"
        ) as tf:
            tf.write(raw_uri)
            uri_file = Path(tf.name)
        try:
            return self._run_cli(
                [
                    "connect",
                    "--uri-file",
                    str(uri_file),
                    "--vpn-json",
                    str(self.vpn_file),
                    "--server-id",
                    str(node.get("id", "")),
                ],
                timeout=15.0,
            )
        finally:
            try:
                uri_file.unlink(missing_ok=True)
            except Exception:
                pass

    def disconnect(self) -> dict[str, Any]:
        return self._run_cli(["disconnect"], timeout=8.0)

    def add_manual_nodes(self, raw_nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        sub = self.ensure_manual_sub()
        added: list[dict[str, Any]] = []
        for raw_n in raw_nodes:
            node = {
                "id": "n-" + uuid.uuid4().hex[:8],
                "name": raw_n.get("name", "Server"),
                "subtitle": raw_n.get("subtitle", ""),
                "protocol": raw_n.get("protocol", ""),
                "network": raw_n.get("network", ""),
                "security": raw_n.get("security", ""),
                "address": raw_n.get("address", ""),
                "port": raw_n.get("port", 443),
                "country": raw_n.get("country", ""),
                "raw_uri": raw_n.get("raw_uri", ""),
                "ping_ms": None,
                "ping_ok": None,
            }
            sub["nodes"].append(node)
            added.append(node)
        if added:
            sub["last_updated"] = datetime.now().strftime("%d.%m.%Y %H:%M")
            sub["collapsed"] = False
            self.selected_sub_id = sub["id"]
            self.selected_node_id = added[0]["id"]
            self.save_all()
        return added

    def add_manual_uri(self, uri: str) -> tuple[bool, str, dict[str, Any] | None]:
        res = self.import_any(uri)
        if not res.get("ok"):
            return False, res.get("error", "Invalid config"), None
        nodes = res.get("nodes", [])
        if not nodes:
            return False, "No servers found", None
        added = self.add_manual_nodes(nodes)
        return True, "", added[0]

    def apply_fetched_sub(
        self,
        res: dict[str, Any],
        url: str,
        existing_sub_id: str | None = None,
    ) -> dict[str, Any]:
        now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
        old_pings: dict[str, tuple[Any, Any]] = {}
        target_sub = None
        if existing_sub_id:
            for s in self.subscriptions:
                if s.get("id") == existing_sub_id:
                    target_sub = s
                    break
        if target_sub:
            for n in target_sub.get("nodes", []):
                old_pings[n.get("raw_uri", "")] = (n.get("ping_ms"), n.get("ping_ok"))

        new_nodes = []
        for raw_n in res.get("nodes", []):
            raw_uri = raw_n.get("raw_uri", "")
            pm, po = old_pings.get(raw_uri, (None, None))
            new_nodes.append(
                {
                    "id": "n-" + uuid.uuid4().hex[:8],
                    "name": raw_n.get("name", "Server"),
                    "subtitle": raw_n.get("subtitle", ""),
                    "protocol": raw_n.get("protocol", ""),
                    "network": raw_n.get("network", ""),
                    "security": raw_n.get("security", ""),
                    "address": raw_n.get("address", ""),
                    "port": raw_n.get("port", 443),
                    "country": raw_n.get("country", ""),
                    "raw_uri": raw_uri,
                    "ping_ms": pm,
                    "ping_ok": po,
                }
            )

        if target_sub is None:
            target_sub = {
                "id": "sub-" + uuid.uuid4().hex[:8],
                "url": url,
                "is_manual": False,
                "collapsed": False,
            }
            self.subscriptions.append(target_sub)

        target_sub["title"] = res.get("title") or target_sub.get("title") or "Subscription"
        target_sub["url"] = url
        target_sub["last_updated"] = now_str
        target_sub["update_interval_hours"] = int(res.get("update_interval_hours") or 0)
        target_sub["upload"] = int(res.get("upload") or 0)
        target_sub["download"] = int(res.get("download") or 0)
        target_sub["total"] = int(res.get("total") or 0)
        target_sub["expire"] = int(res.get("expire") or 0)
        target_sub["announce"] = res.get("announce") or ""
        target_sub["support_url"] = res.get("support_url") or ""
        target_sub["nodes"] = new_nodes

        if not self.selected_node_id and new_nodes:
            self.selected_sub_id = target_sub["id"]
            self.selected_node_id = new_nodes[0]["id"]

        self.save_all()
        return target_sub

    def update_node_ping(self, node_id: str, ok: bool, ms: int) -> None:
        for sub in self.subscriptions:
            for n in sub.get("nodes", []):
                if n.get("id") == node_id:
                    n["ping_ok"] = ok
                    n["ping_ms"] = ms if ok else -1
                    return


# ── Background Workers ─────────────────────────────────────────────


class VpnConnectWorker(QThread):
    finished_sig = pyqtSignal(dict)

    def __init__(self, manager: RustTunnelManager, node: dict[str, Any], clean_restart: bool = False):
        super().__init__()
        self.manager = manager
        self.node = node
        self.clean_restart = clean_restart

    def run(self):
        if self.clean_restart:
            # Explicit clean teardown (same as manual Off -> switch -> On) so Wintun fully resets
            self.manager.disconnect()
            import time
            time.sleep(0.45)
        res = self.manager.connect(self.node)
        self.finished_sig.emit(res)


class VpnFetchSubWorker(QThread):
    finished_sig = pyqtSignal(dict, str, str)  # res, url, existing_sub_id

    def __init__(self, manager: RustTunnelManager, url: str, existing_sub_id: str = ""):
        super().__init__()
        self.manager = manager
        self.url = url
        self.existing_sub_id = existing_sub_id

    def run(self):
        res = self.manager.fetch_subscription(self.url)
        self.finished_sig.emit(res, self.url, self.existing_sub_id)


class VpnImportWorker(QThread):
    finished_sig = pyqtSignal(dict, str)  # res, raw_text

    def __init__(self, manager: RustTunnelManager, raw_text: str):
        super().__init__()
        self.manager = manager
        self.raw_text = raw_text

    def run(self):
        res = self.manager.import_any(self.raw_text)
        self.finished_sig.emit(res, self.raw_text)


class VpnPingWorker(QThread):
    result_sig = pyqtSignal(str, bool, int, str)  # node_id, ok, ms, error
    done_sig = pyqtSignal(int, int)               # ok_count, total

    def __init__(self, manager: RustTunnelManager, nodes: list[dict[str, Any]]):
        super().__init__()
        self.manager = manager
        self.nodes = nodes
        self._stop = False
        self._proc: subprocess.Popen | None = None

    def stop(self):
        self._stop = True
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def run(self):
        exe = self.manager.exe_path()
        if not exe or not self.nodes:
            self.done_sig.emit(0, len(self.nodes))
            return

        payload = [
            {"id": n.get("id", ""), "uri": n.get("raw_uri", "")}
            for n in self.nodes
            if n.get("raw_uri")
        ]
        if not payload:
            self.done_sig.emit(0, 0)
            return

        self.manager.save_all()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as tf:
            json.dump(payload, tf, ensure_ascii=False)
            uris_file = Path(tf.name)

        ok_count = 0
        s = self.manager.settings
        try:
            self._proc = subprocess.Popen(
                [
                    str(exe),
                    "ping",
                    "--uris-file",
                    str(uris_file),
                    "--mode",
                    str(s.get("ping_type", "get")),
                    "--proxy-mode",
                    str(s.get("ping_proxy_mode", "default")),
                    "--test-url",
                    str(s.get("ping_test_url", "https://www.gstatic.com/generate_204")),
                    "--timeout-ms",
                    str(int(s.get("ping_timeout_ms", 4000))),
                    "--vpn-json",
                    str(self.manager.vpn_file),
                    "--runtime-dir",
                    str(self.manager.runtime_dir()),
                ],
                cwd=str(exe.parent),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
            if self._proc.stdout:
                for line in self._proc.stdout:
                    if self._stop:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        nid = str(obj.get("id", ""))
                        ok = bool(obj.get("ok", False))
                        ms = int(obj.get("ms", -1))
                        err = str(obj.get("error", ""))
                        if ok:
                            ok_count += 1
                        self.manager.update_node_ping(nid, ok, ms)
                        self.result_sig.emit(nid, ok, ms, err)
                    except Exception:
                        pass
            if self._proc:
                try:
                    self._proc.wait(timeout=3)
                except Exception:
                    self._proc.kill()
        except Exception:
            pass
        finally:
            try:
                uris_file.unlink(missing_ok=True)
            except Exception:
                pass
            self.manager.save_all()
            self.done_sig.emit(ok_count, len(payload))
