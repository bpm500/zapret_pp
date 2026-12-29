# -*- mode: python ; coding: utf-8 -*-
import base64
import hashlib
import os

_opt_datas = [
    ('icons/ico.ico',     'icons'),
    ('icons/ico.png',     'icons'),
    ('icons/on.png',      'icons'),
    ('icons/off.png',     'icons'),
    ('icons/pending.png', 'icons'),
    ('flags',             'flags'),
]
for _rt_asset in (
    'rust-tunnel/rust-tunnel.exe',
    'rust-tunnel/xray.exe',
    'rust-tunnel/wintun.dll',
    'rust-tunnel/geoip.dat',
    'rust-tunnel/geosite.dat',
):
    if os.path.isfile(_rt_asset):
        _opt_datas.append((_rt_asset, 'rust-tunnel'))
_k = hashlib.sha256(b'zpp_about_res_v1').digest()
_r = base64.b64decode('Cx1ROKhG9TA=')
_opt_name = bytes(b ^ _k[i] for i, b in enumerate(_r)).decode('utf-8')
if os.path.isfile(_opt_name):
    _opt_datas.append((_opt_name, '.'))

a = Analysis(
    ['zapret_pp.py'],
    pathex=[],
    binaries=[],
    datas=_opt_datas,
    hiddenimports=[
        # App modules
        'autostart',
        'tg_proxy_service',
        'vpn_service',
        'vpn_ui',
        # Embedded tg-ws-proxy
        'proxy',
        'proxy.tg_ws_proxy',
        'proxy.config',
        'proxy.balancer',
        'proxy.bridge',
        'proxy.pool',
        'proxy.raw_websocket',
        'proxy.cf_h2',
        'proxy.cf_websocket',
        'proxy.event_loop',
        'proxy.fake_tls',
        'proxy.h2_transport',
        'proxy.network_debug',
        'proxy.stats',
        'proxy.utils',
        'proxy._aes',
        'httpx',
        'h2',
        'hpack',
        'hyperframe',
        'cryptography',
        # PyQt6
        'PyQt6',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtWidgets',
        'PyQt6.QtSvg',
        'PyQt6.sip',
        # Network / ping
        'ping3',
        'ping3.errors',
        'requests',
        'urllib3',
        'urllib3.util',
        'certifi',
        'charset_normalizer',
        'idna',
        # Process
        'psutil',
        'psutil._psutil_windows',
        'psutil._pswindows',
        # Stdlib
        'json',
        'winreg',
        'ctypes',
        'ctypes.wintypes',
        'subprocess',
        'threading',
        'pathlib',
        'time',
        'os',
        'sys',
        'socket',
        'random',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'PIL',
        'pystray',
        'matplotlib',
        'numpy',
        'scipy',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='zapret++',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icons/ico.ico',
    version='version_info.txt',
    uac_admin=True,
)
