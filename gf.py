# -*- coding: utf-8 -*-
"""
PG SAMIN PNL BR RANK GLORY — Telegram Bot + Original Guest Account Generator
Developer : @PG SAMIN PNL
Engine    : Original pg.py flow preserved + aiogram v3 Telegram interface
Runtime   : Render Web Service (HTTP health server + Telegram polling)
"""

import asyncio
import hmac
import hashlib
import re
import httpx
import requests
import string
import random
import json
import time
import os
import sys
import uuid
import threading
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Optional, List, Any, Tuple

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import urllib3

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    FSInputFile,
    LinkPreviewOptions,
    BufferedInputFile,
)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
try:
    import urllib3.util.connection as _u3_conn
    _u3_conn.allowed_gai_family = lambda: socket.AF_INET
except Exception:
    pass

# ==================== BOT & RENDER CONFIG ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "9245303346:AAFodA7rIUM11UHiWVKbi-G8GwCaqoCpgS0")
ADMIN_IDS: List[int] = [
    int(x) for x in os.getenv("ADMIN_IDS", "8865667140").split(",") if x.strip().isdigit()
]

_raw_channel = os.getenv("FORCE_CHANNEL_LINK", os.getenv("FORCE_CHANNEL_USERNAME", "https://t.me/pgsaminpnl")).strip()
if _raw_channel.startswith("http://") or _raw_channel.startswith("https://"):
    FORCE_CHANNEL_LINK = _raw_channel.replace(" ", "")
    FORCE_CHANNEL_HANDLE = FORCE_CHANNEL_LINK.rstrip("/").split("/")[-1].lstrip("@")
else:
    FORCE_CHANNEL_HANDLE = _raw_channel.lstrip("@").replace(" ", "") or "pgsaminpnl"
    FORCE_CHANNEL_LINK = f"https://t.me/{FORCE_CHANNEL_HANDLE}"

FORCE_CHANNEL_ID = os.getenv("FORCE_CHANNEL_ID", "-1004413276693").strip()
RENDER_PORT = int(os.getenv("PORT", "10000"))
ENABLE_RENDER_WEB_SERVER = os.getenv("ENABLE_RENDER_WEB_SERVER", "1").strip() not in ("0", "false", "False")

# Allowed generation counts: 4, 8, 12 only
ALLOWED_COUNTS: List[int] = [4, 8, 12]
DEFAULT_MIN_ACCOUNTS = 4
DEFAULT_MAX_ACCOUNTS = 12
DEFAULT_COOLDOWN_SECONDS = 15

NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

# ==================== RENDER HEALTH SERVER ====================
class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"status":"ok","service":"PG SAMIN PNL"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def _start_render_health_server() -> None:
    if not ENABLE_RENDER_WEB_SERVER:
        return
    try:
        server = ThreadingHTTPServer(("0.0.0.0", RENDER_PORT), _HealthHandler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        print(f"Render health server listening on 0.0.0.0:{RENDER_PORT}")
    except Exception as e:
        print(f"Render health server warning: {e}")


# ==================== TERMINAL COLORS ====================
class C:
    R = "\033[0m"
    B = "\033[1m"


def rgb(r, g, b):
    return f"\033[38;2;{r};{g};{b}m"


def rgb_text(text, r, g, b, bold=False):
    pre = C.B if bold else ""
    return f"{pre}{rgb(r,g,b)}{text}{C.R}"


def rainbow_text(text):
    colors = [
        (255, 0, 0), (255, 80, 0), (255, 160, 0), (255, 255, 0),
        (0, 255, 0), (0, 200, 255), (0, 120, 255), (120, 0, 255),
        (200, 0, 255), (255, 0, 180),
    ]
    out = []
    for i, ch in enumerate(text):
        if ch == " ":
            out.append(ch)
            continue
        r, g, b = colors[i % len(colors)]
        out.append(f"{rgb(r,g,b)}{ch}")
    return "".join(out) + C.R


_STOP_GLOBAL = threading.Event()
_FILE_LOCK = threading.Lock()

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.getenv("DATA_DIR", CURRENT_DIR)
os.makedirs(DATA_DIR, exist_ok=True)

ACCOUNTS_FILE = os.path.join(DATA_DIR, "account.json")
BOT_STATS_FILE = os.path.join(DATA_DIR, "bot_stats.json")

ALL_SERVERS = [
    ("BD", "Bangladesh"),
    ("IND", "India"),
    ("SG", "Singapore"),
    ("ID", "Indonesia"),
    ("TH", "Thailand"),
    ("VN", "Vietnam"),
    ("MY", "Malaysia"),
    ("PH", "Philippines"),
    ("PK", "Pakistan"),
    ("ME", "Middle East"),
    ("CIS", "CIS"),
    ("EU", "Europe"),
    ("US", "North America"),
    ("SAC", "South America"),
    ("BR", "Brazil"),
    ("TW", "Taiwan"),
]
SERVER_CODES = [c for c, _ in ALL_SERVERS]


def region_account_file(region: str) -> str:
    return os.path.join(DATA_DIR, f"account_{region.lower()}.json")


def region_full_file(region: str) -> str:
    return os.path.join(DATA_DIR, f"PG_{region.lower()}.json")


def region_txt_file(region: str) -> str:
    return os.path.join(DATA_DIR, f"account_{region.lower()}.txt")


def ascii_cut(title: str = "", width: int = 62):
    bar = "─" * width
    if title:
        t = f" {title} "
        pad = max(0, width - len(t))
        left = pad // 2
        right = pad - left
        line = "─" * left + t + "─" * right
        print(rainbow_text(f"  ╔{bar}╗"))
        print(rgb_text("  ║", 0, 220, 255) + rgb_text(line.center(width), 255, 100, 200, bold=True) + rgb_text("║", 0, 220, 255))
        print(rainbow_text(f"  ╚{bar}╝"))


class Config:
    ACCOUNTS_FILE = ACCOUNTS_FILE
    API_SECRET_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    AES_KEY = b"4>!?DMF*4U+:T$.4"
    AES_IV = b"tru1*eN!tIC.b}j~"
    CLIENT_SECRET = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    APP_ID = 100067
    RELEASE_VER = "OB56"
    GAME_VERSION = "1.135.3"
    UNITY_VERSION = "2018.4.12f1"
    URL_GUEST_REGISTER = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
    URL_TOKEN_GRANT = "https://100067.connect.garena.com/api/v2/oauth/guest/token:grant"
    REGION_LANG = {
        "BD": "bn", "IND": "hi", "PK": "ur", "SG": "en", "ID": "id",
        "ME": "ar", "CIS": "ru", "TH": "th", "EU": "en", "US": "en",
        "SAC": "es", "LK": "en", "VN": "vi", "BR": "pt", "NA": "en",
        "MY": "ms", "PH": "en", "TW": "zh",
    }
    PASSWORD_PREFIX = "PG _"


REGIONAL_IPS = {
    "BD": ["103.145.210.140", "103.191.178.178", "103.191.179.228", "103.205.180.12", "103.108.144.50"],
    "IND": ["103.212.144.10", "49.36.128.45", "106.51.72.18", "117.211.89.20"],
    "SG": ["103.252.112.5", "118.189.15.22", "165.225.112.44"],
    "ID": ["103.10.66.12", "180.252.88.19", "114.124.200.55"],
    "TH": ["1.0.213.50", "49.228.128.10", "171.97.80.22"],
    "VN": ["14.161.12.30", "113.161.70.15", "27.72.29.40"],
    "MY": ["210.187.60.12", "175.139.140.20", "113.210.50.8"],
    "PH": ["112.198.10.25", "49.144.80.14", "120.29.100.30"],
    "PK": ["110.37.224.15", "182.185.120.25"],
    "ME": ["178.130.120.15", "82.167.12.33", "212.100.220.14"],
    "CIS": ["95.56.120.10", "178.88.40.22", "85.29.150.18"],
    "EU": ["185.12.80.30", "91.200.12.15", "176.58.100.20"],
    "US": ["104.16.50.10", "23.45.80.22", "162.159.120.15"],
    "SAC": ["190.12.80.20", "200.45.100.15", "181.30.60.25"],
    "BR": ["177.54.144.10", "191.36.80.22", "200.221.50.18"],
    "TW": ["210.61.20.15", "61.220.80.30", "140.112.50.12"],
}

DEVICES = [
    ("samsung SM-E135F", "Android OS 14 / API-34 (UP1A.231005.007/E135FXXSEEZE2)", "Mali-G52",
     "OpenGL ES 3.2 v1.r38p1-01bet0-mbs2v41_0.6d20ec041e51b2f2d25dfc265586ebe8"),
]

USER_AGENTS = [
    "GarenaMSDK/4.0.44(samsung SM-E135F;Android 14;bn;BD;app 1.135.3 2019121489;)",
    "GarenaMSDK/4.0.42(SM-G998B ;Android 14;en;IN;app 2.131.0 2019118527;)",
]

FIELD_94 = "KqsHT5MBY79p5BkHU7gXnLO87Dnz2DCdyFER7oFJSwOmfsO3zITK/+eGJM47v9GpPcyWg/jWyaRFNaZEYntv66Fc2Z3HCaCUDjfSIjgpB1XCUrdC"
FIELD_108 = bytes.fromhex(
    "474752450101010071020000b71a36d81e6c85948ec6d11e28c3c95d2cc7b43d33face8e41"
    "6473efe9adb8801e96e4c9a4f6bb2ade2e535afca479cad8d5eb3847b4bbf6b43dde8389"
    "00f3e34874c12603ffbe82b5c8a542aad4900986c4a9c87c8d5beeedacc3ff8ec5a8ea69"
    "a255ef8b4b960acf83bb15750798d9ea59f601bf0a13e7f2724ce926ad3b5db819978e56"
    "e12b2fa8a0966828fe242c62417e287fbe4501148b064a25e47fcb34566f656a732d3290"
    "80a35ff3cf4428699b4d7deaccd2b65a1291fea201e7f14a97ec298c424e45c6655d39f7"
    "8de51bc0b8e62c771bb604ebcab4223536a87c08d368fe8c9a3fb3f3a6f41724a0935ca0"
    "c9a1205be59444197cc269a7a440aa11978a3b0b7cab25795350e721386938c0d9e63b83"
    "0db73a77be5df80a2c9cb4f2f6efac24d86f4c404df729cf985e09e1d4df7e24fcd5003e"
    "8e79367d8e16630b36a2485fae2d42df8b828b573df4b9ed3a1af671e8de6add92041fa6"
    "7a4f7f1ce2c7a1409f9c0e69183c49c4c722806c9822ffd022d4ac4a9b0dd5708c3250"
    "02a05726f96297e8f1e32cce4a3f8bf7b56cb17d02d1e62b2047ffac74adbb7f5cafb118"
    "108b7538a6561b8f87594f5480c9561e7a594cd8f4cb1b8abaa198ee175c7a28e7658d67"
    "fea0c782a1c281d4c7b5a61511d3f80007bda0e61319ced80a150e99dde76be294751198"
    "cb7e065d4a54ddfbc6783d339689a3fedeb3d7ecda364780ed44e9cba0acd48d85e5210c"
    "b7f4cf44ea585def989d43897481a2271fa4f13296bf2944afd810cce29e0bfba569a299"
    "4991e9d9dd0f3ddc34484a3bff4bcdc8ef58e971eb207836ace8d4ae137717792938206e"
    "a07d3f534583cb4b69dfe30d025ece5bf8afb4797628513800098aff10a4a382ae521c38"
    "84149ae45e1d0b977a7b2676ce31eb627033a8a64fd9469e1b6ccadbd9"
)
KEYSTREAM = bytes([
    0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37,
    0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30,
])

_VERSION_CONFIG_CACHE: Dict[str, Tuple[str, str, str, str, str]] = {}
_VERCFG_SIGN_CACHE: Dict[str, str] = {"IND": "1.4ef81b4991eb0446", "BD": "1.d730388340c30660", "SG": "1.f03abb0051baf3c6"}
_HTTP_REL_OVERRIDE: Dict[str, str] = {}
_REG_LOCK = threading.Lock()
_LAST_REG_AT = 0.0
_REG_MIN_GAP = 1.6
_REG_COOLDOWN_UNTIL = 0.0
_LAST_GEN_ERROR: Dict[int, str] = {}


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def encode_varint(n: int) -> bytes:
    if n < 0:
        return b""
    res = bytearray()
    while True:
        towrite = n & 0x7F
        n >>= 7
        if n:
            res.append(towrite | 0x80)
        else:
            res.append(towrite)
            break
    return bytes(res)


def decode_varint(data: bytes, offset: int) -> Tuple[Optional[int], int]:
    result = 0
    shift = 0
    while offset < len(data):
        b = data[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, offset
        shift += 7
        if shift > 64:
            return None, offset
    return None, offset


def decode_protobuf_dict(data: bytes) -> dict:
    result: Dict[str, Any] = {}
    offset = 0
    while offset < len(data):
        tag, offset = decode_varint(data, offset)
        if tag is None:
            break
        wire_type = tag & 0x07
        field_num = str(tag >> 3)
        if wire_type == 0:
            val, offset = decode_varint(data, offset)
            result[field_num] = {"type": "int", "data": val}
        elif wire_type == 2:
            length, offset = decode_varint(data, offset)
            if length is None or offset + length > len(data):
                break
            val_bytes = data[offset:offset + length]
            offset += length
            try:
                result[field_num] = {"type": "str", "data": val_bytes.decode("utf-8")}
            except Exception:
                result[field_num] = {"type": "bytes", "data": val_bytes}
        elif wire_type == 1:
            if offset + 8 > len(data):
                break
            offset += 8
        elif wire_type == 5:
            if offset + 4 > len(data):
                break
            offset += 4
        else:
            break
    return result


def create_proto(fields: Dict[Any, Any]) -> bytes:
    buf = bytearray()
    for fn in sorted(int(k) for k in fields.keys()):
        value = fields[fn] if fn in fields else fields.get(str(fn))
        if value is None:
            continue
        if isinstance(value, bool):
            buf.extend(encode_varint((fn << 3) | 0))
            buf.extend(encode_varint(int(value)))
        elif isinstance(value, int):
            buf.extend(encode_varint((fn << 3) | 0))
            buf.extend(encode_varint(value))
        elif isinstance(value, str):
            enc = value.encode("utf-8")
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(enc)))
            buf.extend(enc)
        elif isinstance(value, (bytes, bytearray)):
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(value)))
            buf.extend(value)
        elif isinstance(value, dict):
            sub = create_proto(value)
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(sub)))
            buf.extend(sub)
    return bytes(buf)


_SUP_MAP = {
    "0": "\u2070", "1": "\u00B9", "2": "\u00B2", "3": "\u00B3",
    "4": "\u2074", "5": "\u2075", "6": "\u2076", "7": "\u2077",
    "8": "\u2078", "9": "\u2079",
}
RARE_FRAMES = [
    ("么", "ツ"), ("乂", "乂"), ("乡", "乡"), ("★", "★"),
    ("✦", "✦"), ("⸙", "⸙"), ("☯", "³⁴⁰"),
]


def generate_random_name(prefix: str = "PG _") -> str:
    clean = re.sub(r'[^A-Za-z0-9_]', '', (prefix or "PG _").strip().rstrip("_"))
    stem = clean[:6].upper() if clean else "PG"
    digits = "".join(random.choice(string.digits) for _ in range(4))
    sup = "".join(_SUP_MAP[c] for c in digits)
    if random.random() < 0.35:
        lg, rg = random.choice(RARE_FRAMES)
        return f"{lg}{stem}{sup[:3]}{rg}"[:14]
    return f"{stem}{sup}"[:14]


def generate_password(prefix: str = "PG _") -> str:
    pfx = (prefix or "").strip()
    hexpart = hashlib.sha256((str(uuid.uuid4()) + str(time.time())).encode()).hexdigest().upper()
    return (pfx + hexpart[:max(0, 64 - len(pfx))]) if pfx else hexpart[:64]


def fetch_version_config(region: str = "BD", session: Optional[requests.Session] = None) -> Tuple[str, str, str, str, str]:
    reg = region.upper()
    if reg in _VERSION_CONFIG_CACHE:
        return _VERSION_CONFIG_CACHE[reg]
    app_version = "1.135.1"
    s = session or requests.Session()
    _ps_pkg = "com.garena.game.ffi" if reg == "IND" else "com.dts.freefireth"
    try:
        ps = s.get(
            f"https://play.google.com/store/apps/details?id={_ps_pkg}&hl=en&gl=US",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=3,
            verify=False,
        )
        if ps.status_code == 200:
            matches = re.findall(r'\[\[\["(\d+\.\d+\.\d+)"\]\]', ps.text)
            if matches:
                best = max(matches, key=lambda v: tuple(int(x) for x in v.split(".")))
                if tuple(int(x) for x in best.split(".")) >= (1, 135, 1):
                    app_version = best
    except Exception:
        pass
    lang = Config.REGION_LANG.get(reg, "en")
    url = (
        f"https://version.ggwhitehawk.com/live/ver.php?version={app_version}"
        f"&lang={lang}&device=android&channel=android&appstore=googleplay"
        f"&region={reg}&whitelist_version=1.3.0&whitelist_sp_version=1.0.0"
    )
    res = (
        "OB56", "1.135.3", "https://loginbp.ppmainecoonghj.com/",
        "https://ffmconnect.ppmainecoonghj.com", app_version,
    )
    try:
        r = s.get(url, timeout=5, verify=False)
        if r.status_code == 200:
            j = r.json()
            server_url = j.get("server_url") or "https://loginbp.ppmainecoonghj.com/"
            remote_version = j.get("remote_version") or "1.135.3"
            latest_release = j.get("latest_release_version") or "OB56"
            gops = [u.strip() for u in j.get("gop_url", "").split(";") if u.strip()]
            gop_1 = gops[0] if gops else "https://ffmconnect.ppmainecoonghj.com"
            if j.get("vercfg_sign") and reg not in _VERCFG_SIGN_CACHE:
                _VERCFG_SIGN_CACHE[reg] = str(j["vercfg_sign"])
            res = (latest_release, remote_version, server_url, gop_1, app_version)
    except Exception:
        pass
    _VERSION_CONFIG_CACHE[reg] = res
    return res


def build_login_and_data_payloads(
    access_token, open_id, platform, game_version,
    lang_code="en", region="BD", client_ip=None,
    device_id=None, device_profile=None, client_version_code=None,
):
    reg_upper = (region or "BD").upper()
    plat_str = str(platform)
    plat_int = int(platform) if plat_str.isdigit() else 4
    device_id = device_id or "Google|5ac7e8a5-a5d9-4fd7-92d9-4e7a63e49874"
    if not client_ip or client_ip == "direct":
        client_ip = random.choice(REGIONAL_IPS.get(reg_upper, REGIONAL_IPS["BD"]))

    major_login = {
        3: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        4: "free fire",
        5: 1,
        7: "1.135.3",
        8: "Android OS 13 / API-33 (TP1A.220624.014/00WW_3_39R)",
        9: "Handheld",
        10: "45412",
        11: "WIFI",
        12: 1280,
        13: 720,
        14: "360",
        15: "ARM64 FP ASIMD AES | 2352 | 8",
        16: 5460,
        17: "Mali-G610",
        18: "OpenGL ES 3.2 v1.g18p0-01eac0.b33b817028390e264da1d545106aea44",
        19: device_id,
        20: str(client_ip),
        21: lang_code or Config.REGION_LANG.get(reg_upper, "en"),
        22: str(open_id),
        23: plat_str,
        24: "Handheld",
        25: "Nokia Nokia G10",
        26: reg_upper,
        29: str(access_token),
        30: 1,
        41: "45412",
        42: "WIFI",
        57: "7428b253defc164018c604a1ebbfebdf",
        60: 28294,
        61: 25314,
        62: 2268,
        64: 25442,
        65: 28294,
        66: 25442,
        67: 28294,
        70: plat_int,
        73: 1,
        74: "/data/app/~~-mErar03--5K0DUxMgnYfg==/com.garena.game.ffi-sfX3lzLuop7lL8lN15uj4Q==/lib/arm64",
        76: 3,
        77: "c36f629f511d029e451d306176defc22|/data/app/~~-mErar03--5K0DUxMgnYfg==/com.garena.game.ffi-sfX3lzLuop7lL8lN15uj4Q==/base.apk",
        78: 3,
        79: 2,
        81: "64",
        83: "2019121492",
        85: 3,
        86: "OpenGLES2",
        87: 8191,
        88: 4,
        92: 3394,
        93: "android",
        94: FIELD_94.encode("utf-8"),
        95: 2000000,
        96: '{"cur_rate":[30,45,60],"support_etc2":false}',
        97: 1,
        98: 1,
        99: plat_str,
        100: plat_str,
        102: b"",
        104: 33603,
        105: 1,
        106: (
            "https://dl.cdn.freefiremobile.com/live/ABHotUpdates/"
            "|https://dl-core.cdn.freefiremobile.com/live/ABHotUpdates/"
            "|6a424c8e961f5b2ca2bb70259b5a2685"
        ),
        107: "1.4ef81b4991eb0446",
        108: FIELD_108,
    }
    get_login_data = dict(major_login)
    get_login_data[99] = "0"
    get_login_data[103] = 1

    enc_ml = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(
        pad(create_proto(major_login), AES.block_size)
    )
    enc_ld = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(
        pad(create_proto(get_login_data), AES.block_size)
    )
    return enc_ml, enc_ld


class GarenaClient:
    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session or requests.Session()
        self.last_error = ""

    @staticmethod
    def _unity_headers(host_hdr: str, rver: str, auth_token: str = "") -> Dict[str, str]:
        hdrs = {
            "Host": host_hdr,
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Content-Type": "application/x-www-form-urlencoded",
            "ReleaseVersion": rver,
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "X-Unity-Version": Config.UNITY_VERSION,
        }
        if auth_token:
            hdrs["Authorization"] = f"Bearer {auth_token}"
        return hdrs

    def register_account(self, password: str, gop_url: str, app_version: str, retries: int = 3, status_cb=None) -> Optional[int]:
        global _LAST_REG_AT, _REG_COOLDOWN_UNTIL
        body = {"app_id": Config.APP_ID, "client_type": 2, "password": password, "source": 2}
        data_str = json.dumps(body, separators=(",", ":"))
        sig = hmac.new(Config.API_SECRET_KEY.encode(), data_str.encode(), hashlib.sha256).hexdigest()

        for att in range(retries):
            with _REG_LOCK:
                now = time.time()
                wait_until = max(_LAST_REG_AT + _REG_MIN_GAP + random.uniform(0.1, 0.5), _REG_COOLDOWN_UNTIL)
                if wait_until > now:
                    gap = wait_until - now
                    if gap > 2.0 and status_cb:
                        status_cb(f"Rate-limit wait {gap:.1f}s before next guest registration...")
                    time.sleep(gap)
                _LAST_REG_AT = time.time()

            headers = {
                "Host": "100067.connect.garena.com", "Accept": "application/json",
                "Accept-Encoding": "gzip", "Connection": "Keep-Alive",
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": random.choice(USER_AGENTS),
                "Authorization": f"Signature {sig}",
            }
            try:
                resp = self.session.post(Config.URL_GUEST_REGISTER, headers=headers, data=data_str, verify=False, timeout=10)
                if resp.status_code == 200:
                    rj = resp.json()
                    uid = rj.get("data", {}).get("uid") or rj.get("uid")
                    if uid:
                        self.last_error = ""
                        return int(uid)
                    self.last_error = f"guest:register missing uid: {rj}"
                elif resp.status_code == 429 or "too_many_requests" in resp.text:
                    ra = resp.headers.get("Retry-After")
                    try:
                        wait_s = max(6.0, min(60.0, float(ra))) if ra else min(22.0, 6.0 * (att + 1))
                    except Exception:
                        wait_s = 8.0 * (att + 1)
                    with _REG_LOCK:
                        _REG_COOLDOWN_UNTIL = max(_REG_COOLDOWN_UNTIL, time.time() + wait_s)
                    self.last_error = f"429 error_too_many_requests (cooldown {wait_s:.0f}s)"
                    if status_cb:
                        status_cb(f"429 rate-limit — backing off {wait_s:.0f}s...")
                    time.sleep(wait_s)
                else:
                    self.last_error = f"guest:register HTTP {resp.status_code}: {resp.text[:120]}"
            except Exception as e:
                self.last_error = f"guest:register err: {e}"
            time.sleep(0.5 * (att + 1))
        return None

    def grant_token(self, uid: int, password: str, gop_url: str, app_version: str, retries: int = 3) -> Optional[Dict[str, Any]]:
        body = {
            "uid": uid, "password": password, "client_id": Config.APP_ID,
            "client_secret": Config.CLIENT_SECRET, "client_type": 2, "response_type": "token",
        }
        for att in range(retries):
            headers = {
                "Host": "100067.connect.garena.com", "Accept": "application/json",
                "Accept-Encoding": "gzip", "Connection": "Keep-Alive",
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": random.choice(USER_AGENTS),
            }
            try:
                resp = self.session.post(Config.URL_TOKEN_GRANT, headers=headers, json=body, verify=False, timeout=10)
                if resp.status_code == 200:
                    data = resp.json().get("data", {})
                    if "open_id" in data and "access_token" in data:
                        return data
                    self.last_error = "token:grant bad body"
                elif resp.status_code == 429:
                    time.sleep(3.0 * (att + 1))
                else:
                    self.last_error = f"token:grant HTTP {resp.status_code}"
            except Exception as e:
                self.last_error = f"token:grant err: {e}"
            time.sleep(0.3 * (att + 1))
        return None

    def major_register(
        self, release_v: str, access_token: str, open_id: str, name: str,
        game_version: str, login_url: str, lang: str = "en", prefix: str = "PG FF _",
    ) -> Optional[str]:
        base = login_url.rstrip("/")
        url = f"{base}/MajorRegister"
        host_hdr = base.replace("https://", "").replace("http://", "").split("/")[0] or "loginbp.ppmainecoonghj.com"
        field14 = bytes(ord(c) ^ KEYSTREAM[i % 32] for i, c in enumerate(open_id))
        tag = re.sub(r'[^A-Za-z0-9_]', '', (prefix or "PG FF _").strip().rstrip("_"))
        rand5 = lambda: "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        fallback = f"{tag}_{rand5()}" if tag else f"FF_{rand5()}"
        candidates = list(dict.fromkeys([name, fallback, f"FF_{rand5()}"]))
        for cand in candidates:
            fields = {
                1: cand, 2: access_token, 3: open_id, 5: 102000007, 6: 4, 7: 1, 13: 1,
                14: field14, 15: lang, 16: 2, 20: game_version, 21: 1, 22: FIELD_108,
            }
            payload = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(pad(create_proto(fields), AES.block_size))
            hdrs = self._unity_headers(host_hdr, release_v or "OB56")
            for _ in range(2):
                try:
                    with httpx.Client(verify=False, follow_redirects=True) as hx:
                        resp = hx.post(url, headers=hdrs, content=payload, timeout=10.0)
                    if resp.status_code == 200:
                        _HTTP_REL_OVERRIDE[host_hdr] = release_v or "OB56"
                        return cand
                    self.last_error = f"MajorRegister HTTP {resp.status_code}"
                    if resp.status_code in (401, 500):
                        break
                except Exception as e:
                    self.last_error = f"MajorRegister err: {e}"
                time.sleep(0.2)
        return None

    def major_login(self, payload: bytes, login_url: str, release_version: str, retries: int = 3) -> Optional[Dict[str, Any]]:
        base = login_url.rstrip("/")
        url = f"{base}/MajorLogin"
        host_hdr = base.replace("https://", "").replace("http://", "").split("/")[0] or "loginbp.ppmainecoonghj.com"
        for _ in range(retries):
            hdrs = self._unity_headers(host_hdr, release_version or "OB56")
            hdrs["Authorization"] = "Bearer"
            try:
                with httpx.Client(verify=False, follow_redirects=True) as hx:
                    resp = hx.post(url, headers=hdrs, content=payload, timeout=8.0)
                if resp.status_code != 200 or len(resp.content) < 40:
                    continue
                if b"Protection Bypass" in resp.content or b"account banned" in resp.content.lower():
                    return None
                best, best_score, best_off = None, -1, 0
                for offset in [0, 64, 48, 32, 80, 16, 128, 8, 96, 60, 56, 40, 24, 20, 12, 4]:
                    if offset >= len(resp.content):
                        continue
                    cand = decode_protobuf_dict(resp.content[offset:])
                    if not cand:
                        continue
                    has_jwt = ("8" in cand) or (8 in cand)
                    has_url = ("10" in cand) or (10 in cand)
                    score = len(cand) + (100 if has_jwt else 0) + (50 if has_url else 0)
                    if score > best_score:
                        best, best_score, best_off = cand, score, offset
                    if has_jwt and has_url:
                        break
                if best and (("8" in best) or (8 in best)):
                    _HTTP_REL_OVERRIDE[host_hdr] = release_version or "OB56"
                    best["__RAW_HEX__"] = resp.content.hex()
                    best["__OFFSET__"] = best_off
                    return best
            except Exception:
                time.sleep(0.05)
        return None

    def choose_region(self, region: str, jwt_token: str, login_url: str, release_version: str) -> bool:
        base = login_url.rstrip("/")
        host_hdr = base.replace("https://", "").replace("http://", "").split("/")[0]
        payload = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(pad(create_proto({1: region.upper()}), AES.block_size))
        try:
            with httpx.Client(verify=False, follow_redirects=True) as hx:
                r = hx.post(f"{base}/ChooseRegion", headers=self._unity_headers(host_hdr, release_version or "OB56", jwt_token), content=payload, timeout=6.0)
            return r.status_code == 200
        except Exception:
            return False

    def choose_newbie_choice(self, access_token: str, jwt_token: str, login_url: str, release_version: str) -> bool:
        base = login_url.rstrip("/")
        host_hdr = base.replace("https://", "").replace("http://", "").split("/")[0]
        payload = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(pad(create_proto({1: 1, 2: 1, 3: 1}), AES.block_size))
        try:
            with httpx.Client(verify=False, follow_redirects=True) as hx:
                r = hx.post(f"{base}/ChooseNewbieChoice", headers=self._unity_headers(host_hdr, release_version or "OB56", jwt_token or access_token), content=payload, timeout=6.0)
            return r.status_code == 200
        except Exception:
            return False

    def get_login_data(self, payload: bytes, jwt_token: str, server_url: str, release_version: str) -> Optional[Dict[str, Any]]:
        base = server_url.rstrip("/")
        host_hdr = base.replace("https://", "").replace("http://", "").split("/")[0]
        try:
            with httpx.Client(verify=False, follow_redirects=True) as hx:
                resp = hx.post(f"{base}/GetLoginData", headers=self._unity_headers(host_hdr, release_version or "OB56", jwt_token), content=payload, timeout=10.0)
            if resp.status_code != 200 or len(resp.content) < 20:
                return None
            for off in [0, 64, 48, 32, 16, 8, 4]:
                if off >= len(resp.content):
                    continue
                cand = decode_protobuf_dict(resp.content[off:])
                if cand and any((k in cand or int(k) in cand) for k in ("6", "7", "14", "4", "1")):
                    return cand
        except Exception:
            return None
        return None


def _save_account_record(data: Dict[str, Any], output_filename: Optional[str] = None) -> None:
    region = str(data.get("region", "BD")).upper()
    credentials_file = region_account_file(region)
    full_data_file = output_filename or region_full_file(region)
    txt_file = region_txt_file(region)
    uid = str(data.get("uid", ""))
    password = str(data.get("password", ""))

    with _FILE_LOCK:
        def _load_list(filename):
            if not os.path.exists(filename):
                return []
            try:
                with open(filename, "r", encoding="utf-8") as f:
                    content = json.load(f)
                return content if isinstance(content, list) else []
            except Exception:
                return []

        def _write_list(filename, items):
            tmp = filename + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2, ensure_ascii=False)
            os.replace(tmp, filename)

        credentials = _load_list(credentials_file)
        if not any(str(item.get("uid", "")) == uid for item in credentials if isinstance(item, dict)):
            credentials.append({"uid": uid, "password": password})
            _write_list(credentials_file, credentials)

        full_records = _load_list(full_data_file)
        if not any(str(item.get("uid", "")) == uid for item in full_records if isinstance(item, dict)):
            full_records.append(data)
            _write_list(full_data_file, full_records)

        existing_uids = set()
        if os.path.exists(txt_file):
            with open(txt_file, "r", encoding="utf-8") as f:
                for line in f:
                    existing_uids.add(line.rstrip("\n").split(":", 1)[0])
        if uid not in existing_uids:
            with open(txt_file, "a", encoding="utf-8") as f:
                f.write(f"{uid}:{password}\n")


class AccountGenerator:
    @classmethod
    def create_one(
        cls, region: str = "BD", prefix: str = "PG _", session=None,
        custom_password: Optional[str] = None, output_filename: Optional[str] = None,
        active_mode: bool = True, callback=None,
    ) -> Optional[Dict[str, Any]]:
        api = GarenaClient(session)

        def _gd(rj, k):
            if not rj:
                return None
            v = rj.get(str(k))
            if isinstance(v, dict) and "data" in v:
                return v["data"]
            if k in rj and not isinstance(rj[k], dict):
                return rj[k]
            return None

        release_v, game_version, login_url, gop_url, app_version = fetch_version_config(region, api.session)
        lang = Config.REGION_LANG.get(region.upper(), "en")

        for _ in range(2):
            try:
                password = custom_password or generate_password(Config.PASSWORD_PREFIX)
                uid = api.register_account(password, gop_url, app_version, status_cb=callback)
                if not uid:
                    if callback and api.last_error:
                        callback(api.last_error)
                    if "429" in api.last_error:
                        break
                    continue
                tok = api.grant_token(uid, password, gop_url, app_version)
                if not tok:
                    continue
                open_id, access_token = tok["open_id"], tok["access_token"]
                platform = tok.get("platform", 4)
                client_ip = random.choice(REGIONAL_IPS.get(region.upper(), REGIONAL_IPS["BD"]))
                dev_tuple = random.choice(DEVICES)
                dev_prof = {"model": dev_tuple[0], "system_software": dev_tuple[1], "gpu_renderer": dev_tuple[2], "gpu_version": dev_tuple[3]}

                nick = api.major_register(release_v, access_token, open_id, generate_random_name(prefix), Config.GAME_VERSION, login_url, lang, prefix=prefix)
                if not nick:
                    continue

                eff_rel = release_v or "OB56"
                res_json, lp = None, None
                for _ in range(3):
                    mp, lp_new = build_login_and_data_payloads(access_token, open_id, platform, Config.GAME_VERSION, lang, region, client_ip, device_profile=dev_prof)
                    lp = lp_new
                    res_json = api.major_login(mp, login_url, eff_rel)
                    if res_json and (("8" in res_json) or (8 in res_json)):
                        break
                if not res_json:
                    continue

                jwt_token = _gd(res_json, 8)
                server_url_raw = _gd(res_json, 10)
                account_id = _gd(res_json, 1)
                if not jwt_token:
                    continue
                if not server_url_raw:
                    api.choose_region(region, jwt_token, login_url, eff_rel)
                    for _ in range(3):
                        mp2, lp2 = build_login_and_data_payloads(access_token, open_id, platform, Config.GAME_VERSION, lang, region, client_ip, device_profile=dev_prof)
                        res_json2 = api.major_login(mp2, login_url, eff_rel)
                        if res_json2 and (("10" in res_json2) or (10 in res_json2)):
                            res_json, lp = res_json2, lp2
                            break
                    jwt_token = _gd(res_json, 8) or jwt_token
                    server_url_raw = _gd(res_json, 10)
                    account_id = _gd(res_json, 1) or account_id
                if not server_url_raw:
                    continue
                if region.upper() == "IND" and ("client.ind.freefiremobile.com" in str(server_url_raw) or "ppmainecoonghj.com" in str(server_url_raw)):
                    server_url_raw = "https://clientbp.freefireind.in"

                level, exp = 1, 0
                if active_mode:
                    ld_data = api.get_login_data(lp, jwt_token, server_url_raw, eff_rel)
                    if ld_data:
                        level = int(ld_data.get("6", {}).get("data") or 2)
                        exp = int(ld_data.get("7", {}).get("data") or 48)
                        nick = ld_data.get("4", {}).get("data") or nick
                        account_id = ld_data.get("1", {}).get("data") or account_id
                    else:
                        level, exp = 2, 48
                    api.choose_newbie_choice(access_token, jwt_token, login_url, eff_rel)

                record = {
                    "uid": str(uid), "password": password,
                    "account_id": str(account_id or ""),
                    "name": nick, "region": region.upper(),
                    "date_created": now_str(), "jwt_token": jwt_token,
                    "server_url": server_url_raw,
                    "open_id": open_id, "platform": str(platform),
                    "access_token": access_token,
                    "release_version": eff_rel,
                    "status": "ACTIVE" if active_mode else "NON-ACTIVE",
                    "level": level, "exp": exp,
                }
                _save_account_record(record, output_filename)
                return record
            except Exception as e:
                api.last_error = str(e)
                time.sleep(0.1)
        return None

    @classmethod
    def generate_batch(
        cls, count: int = 4, region: str = "BD", prefix: str = "PG FF ",
        active_mode: bool = True, callback=None, silent_console: bool = False,
    ) -> List[Dict[str, Any]]:
        if count not in ALLOWED_COUNTS:
            count = 4
        results: List[Dict[str, Any]] = []
        results_lock = threading.Lock()

        def _emit(msg):
            if callable(callback):
                try:
                    callback(msg)
                except Exception:
                    pass

        mode_label = "ACTIVE" if active_mode else "NON-ACTIVE"
        if not silent_console:
            ascii_cut(f"GENERATING · {region.upper()} · {mode_label}")
        _emit(f"Starting {mode_label} generation | count={count} | region={region}")

        def _worker(idx):
            _emit(f"[Account {idx}/{count}] generating guest credentials...")
            acc = cls.create_one(region=region, prefix=prefix, active_mode=active_mode, callback=_emit)
            if isinstance(acc, dict):
                with results_lock:
                    results.append(acc)
            return acc

        with ThreadPoolExecutor(max_workers=min(max(1, count), 6)) as pool:
            futures = [pool.submit(_worker, i) for i in range(1, count + 1)]
            for fut in as_completed(futures):
                try:
                    fut.result()
                except Exception:
                    pass
        return results


# ==================== BOT SETTINGS, STATS & USER LOGS ====================
SUPPORTED_LANGUAGES = ["EN", "HI", "BN"]


def _load_stats() -> Dict[str, Any]:
    default = {
        "total_generated": 0,
        "users": [],
        "user_profiles": {},
        "generation_logs": [],
        "banned_users": [],
        "force_join": True,
        "maintenance_mode": False,
        "min_accounts": DEFAULT_MIN_ACCOUNTS,
        "max_accounts": DEFAULT_MAX_ACCOUNTS,
        "cooldown_seconds": DEFAULT_COOLDOWN_SECONDS,
    }
    with _FILE_LOCK:
        if not os.path.exists(BOT_STATS_FILE):
            return default
        try:
            with open(BOT_STATS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                default.update(data)
        except Exception:
            pass
    default["min_accounts"] = DEFAULT_MIN_ACCOUNTS
    default["max_accounts"] = DEFAULT_MAX_ACCOUNTS
    if not isinstance(default.get("user_profiles"), dict):
        default["user_profiles"] = {}
    if not isinstance(default.get("generation_logs"), list):
        default["generation_logs"] = []
    return default


def _save_stats(stats: Dict[str, Any]) -> None:
    stats["min_accounts"] = DEFAULT_MIN_ACCOUNTS
    stats["max_accounts"] = DEFAULT_MAX_ACCOUNTS
    with _FILE_LOCK:
        tmp = BOT_STATS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)
        os.replace(tmp, BOT_STATS_FILE)


def _record_user_profile(user_id: int, username: str = "", full_name: str = "") -> None:
    stats = _load_stats()
    if user_id not in stats["users"]:
        stats["users"].append(user_id)
    key = str(user_id)
    prof = stats["user_profiles"].get(key, {})
    prof.update({
        "user_id": user_id,
        "username": username or prof.get("username", ""),
        "full_name": full_name or prof.get("full_name", ""),
        "total_created": int(prof.get("total_created", 0)),
        "last_seen": now_str(),
    })
    stats["user_profiles"][key] = prof
    _save_stats(stats)


def _record_generation_log(
    user_id: int,
    username: str,
    full_name: str,
    region: str,
    prefix: str,
    mode_label: str,
    results: List[Dict[str, Any]],
) -> None:
    stats = _load_stats()
    if user_id not in stats["users"]:
        stats["users"].append(user_id)

    created_names = [str(r.get("name", "")) for r in results if r.get("name")]
    created_uids = [str(r.get("uid", "")) for r in results if r.get("uid")]
    added_count = len(results)

    stats["total_generated"] = int(stats.get("total_generated", 0)) + added_count

    key = str(user_id)
    prof = stats["user_profiles"].get(key, {})
    prof.update({
        "user_id": user_id,
        "username": username or prof.get("username", ""),
        "full_name": full_name or prof.get("full_name", ""),
        "total_created": int(prof.get("total_created", 0)) + added_count,
        "last_created_at": now_str(),
        "last_region": region,
        "last_names": created_names[:12],
    })
    stats["user_profiles"][key] = prof

    stats["generation_logs"].append({
        "timestamp": now_str(),
        "user_id": user_id,
        "username": username,
        "full_name": full_name,
        "region": region,
        "prefix": prefix,
        "mode": mode_label,
        "count": added_count,
        "names": created_names,
        "uids": created_uids,
    })
    stats["generation_logs"] = stats["generation_logs"][-200:]
    _save_stats(stats)


_USER_COOLDOWNS: Dict[int, float] = {}


class GenStates(StatesGroup):
    waiting_custom_prefix = State()
    admin_set_cooldown = State()
    admin_ban_user = State()
    admin_unban_user = State()
    admin_broadcast = State()


router = Router()


def _styled_kb(rows: List[List[Dict[str, str]]]) -> InlineKeyboardMarkup:
    inline_rows = []
    for row in rows:
        kb_row = []
        for btn in row:
            item = {k: v for k, v in btn.items() if k != "style"}
            kb_row.append(InlineKeyboardButton(**item))
        inline_rows.append(kb_row)
    return InlineKeyboardMarkup(inline_keyboard=inline_rows)


async def _send_styled_message(bot: Bot, chat_id: int, text: str, rows: List[List[Dict[str, str]]], disable_preview: bool = True) -> None:
    await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=_styled_kb(rows),
        parse_mode="HTML",
        link_preview_options=LinkPreviewOptions(is_disabled=disable_preview),
    )


async def _edit_styled_message(bot: Bot, chat_id: int, message_id: int, text: str, rows: List[List[Dict[str, str]]], disable_preview: bool = True) -> None:
    await bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        reply_markup=_styled_kb(rows),
        parse_mode="HTML",
        link_preview_options=LinkPreviewOptions(is_disabled=disable_preview),
    )


async def _send_maintenance_notice(bot: Bot, user_id: int) -> None:
    """
    Maintenance mode notice:
    - Channel link only (as button/link)
    - User's profile photo (if available)
    - Maintenance message in all languages added in the bot (EN, HI, BN)
    """
    caption = (
        "EN: Bot is under maintenance.\n"
        "HI: Bot maintenance mein hai.\n"
        "BN: বট মেইনটেনেন্সে আছে।"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Official Channel", url=FORCE_CHANNEL_LINK)]
        ]
    )
    try:
        photos = await bot.get_user_profile_photos(user_id=user_id, limit=1)
        if photos.total_count > 0 and photos.photos:
            file_id = photos.photos[0][-1].file_id
            await bot.send_photo(
                chat_id=user_id,
                photo=file_id,
                caption=caption,
                reply_markup=kb,
            )
            return
    except Exception:
        pass

    await bot.send_message(
        chat_id=user_id,
        text=caption,
        reply_markup=kb,
        link_preview_options=NO_PREVIEW,
    )


WELCOME_TEXT = (
    "💎 <b>PG SAMIN PNL · PREMIUM GUEST GENERATOR</b>\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "⚡ <b>Engine:</b> OB56 Guest Generator\n"
    "🌍 <b>Regions:</b> 16 Servers Supported\n"
    "🔢 <b>Limits:</b> 4, 8, 12 IDs only\n"
    "🌐 <b>Languages:</b> {langs}\n"
    "🛡️ <b>Channel:</b> <a href=\"{link}\">@{handle}</a>"
).format(langs=", ".join(SUPPORTED_LANGUAGES), link=FORCE_CHANNEL_LINK, handle=FORCE_CHANNEL_HANDLE)


def _main_menu_rows(is_admin: bool = False) -> List[List[Dict[str, str]]]:
    rows = [
        [{"text": "⚡ Generate Guest ID (4 / 8 / 12)", "callback_data": "gen_start", "style": "success"}],
        [
            {"text": "🌍 Servers (16)", "callback_data": "info_servers", "style": "primary"},
            {"text": "📁 Export Files", "callback_data": "my_files", "style": "primary"},
        ],
        [{"text": "📢 Official Channel", "url": FORCE_CHANNEL_LINK}],
    ]
    if is_admin:
        rows.append([
            {"text": "🛠 Admin Control Panel", "callback_data": "admin_panel", "style": "danger"},
            {"text": "📊 User Logs", "callback_data": "admin_user_logs", "style": "primary"},
        ])
    return rows


def _force_join_rows() -> List[List[Dict[str, str]]]:
    return [
        [{"text": "📢 Join Channel", "url": FORCE_CHANNEL_LINK}],
        [{"text": "✅ Verify Membership", "callback_data": "verify_join", "style": "success"}],
    ]


def _region_rows() -> List[List[Dict[str, str]]]:
    styles = ["success", "primary", "danger"]
    buttons, row = [], []
    for i, (code, _) in enumerate(ALL_SERVERS):
        row.append({"text": code, "callback_data": f"reg_{code}", "style": styles[i % len(styles)]})
        if len(row) == 4:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([{"text": "⬅️ Back", "callback_data": "back_menu", "style": "danger"}])
    return buttons


def _count_rows() -> List[List[Dict[str, str]]]:
    return [
        [
            {"text": "4 IDs", "callback_data": "cnt_4", "style": "success"},
            {"text": "8 IDs", "callback_data": "cnt_8", "style": "primary"},
            {"text": "12 IDs", "callback_data": "cnt_12", "style": "danger"},
        ],
        [{"text": "⬅️ Back", "callback_data": "gen_start", "style": "danger"}],
    ]


def _prefix_rows() -> List[List[Dict[str, str]]]:
    return [
        [
            {"text": "PG FF ", "callback_data": "pfx_PG FF ", "style": "success"},
            {"text": "PG _", "callback_data": "pfx_PG _", "style": "primary"},
        ],
        [
            {"text": "🎲 Random", "callback_data": "pfx_RANDOM", "style": "primary"},
            {"text": "✏️ Custom", "callback_data": "pfx_custom", "style": "primary"},
        ],
        [{"text": "⬅️ Back", "callback_data": "gen_start", "style": "danger"}],
    ]


def _mode_rows() -> List[List[Dict[str, str]]]:
    return [
        [
            {"text": "♻️ ACTIVE Mode", "callback_data": "mode_1", "style": "success"},
            {"text": "💤 NON-ACTIVE", "callback_data": "mode_0", "style": "primary"},
        ],
        [{"text": "⬅️ Back", "callback_data": "gen_start", "style": "danger"}],
    ]


def _admin_rows(stats: Dict[str, Any]) -> List[List[Dict[str, str]]]:
    fj = "ON" if stats.get("force_join", True) else "OFF"
    mm = "ON" if stats.get("maintenance_mode", False) else "OFF"
    return [
        [
            {"text": f"Force Join: {fj}", "callback_data": "admin_toggle_fj", "style": "primary"},
            {"text": f"Maintenance: {mm}", "callback_data": "admin_toggle_mm", "style": "danger"},
        ],
        [
            {"text": "User Logs", "callback_data": "admin_user_logs", "style": "success"},
            {"text": "Set Cooldown", "callback_data": "admin_set_cd", "style": "primary"},
        ],
        [
            {"text": "Broadcast", "callback_data": "admin_broadcast", "style": "success"},
            {"text": "Ban User", "callback_data": "admin_ban", "style": "danger"},
        ],
        [
            {"text": "Unban User", "callback_data": "admin_unban", "style": "success"},
            {"text": "⬅️ Main Menu", "callback_data": "back_menu", "style": "danger"},
        ],
    ]


async def _check_access(bot: Bot, user_id: int) -> Tuple[bool, str]:
    stats = _load_stats()
    if user_id in stats.get("banned_users", []) and user_id not in ADMIN_IDS:
        return False, "BANNED"
    if stats.get("maintenance_mode", False) and user_id not in ADMIN_IDS:
        return False, "MAINTENANCE"
    if stats.get("force_join", True) and user_id not in ADMIN_IDS:
        target = FORCE_CHANNEL_ID if FORCE_CHANNEL_ID else f"@{FORCE_CHANNEL_HANDLE}"
        try:
            member = await bot.get_chat_member(chat_id=target, user_id=user_id)
            if member.status not in ("creator", "administrator", "member", "restricted"):
                return False, "FORCE_JOIN"
        except Exception:
            pass
    return True, "OK"


def _format_account_card(idx: int, acc: Dict[str, Any]) -> str:
    return (
        f"✅ <b>ACCOUNT #{idx}</b> [{acc.get('status', 'UNKNOWN')}]\n"
        f"├ <b>Garena UID:</b> <code>{acc.get('uid', '')}</code>\n"
        f"├ <b>Password:</b> <code>{acc.get('password', '')}</code>\n"
        f"├ <b>Name:</b> <code>{acc.get('name', '')}</code>\n"
        f"├ <b>Game UID:</b> <code>{acc.get('account_id', '')}</code>\n"
        f"├ <b>Region:</b> <code>{acc.get('region', '')}</code>\n"
        f"└ <b>Level / EXP:</b> {acc.get('level', 1)} / {acc.get('exp', 0)}"
    )


@router.message(CommandStart())
async def cmd_start(message: Message, bot: Bot, state: FSMContext):
    await state.clear()
    user = message.from_user
    uid = user.id
    _record_user_profile(uid, user.username or "", user.full_name or "")

    ok, reason = await _check_access(bot, uid)
    if not ok and reason == "MAINTENANCE":
        await _send_maintenance_notice(bot, uid)
        return
    if not ok and reason == "BANNED":
        await message.answer("⛔ You are banned from using this bot.")
        return
    if not ok and reason == "FORCE_JOIN":
        await _send_styled_message(bot, uid, f"🔒 <b>Join our channel to continue:</b>\n{WELCOME_TEXT}", _force_join_rows())
        return

    await _send_styled_message(bot, uid, WELCOME_TEXT, _main_menu_rows(uid in ADMIN_IDS))


@router.callback_query(F.data == "verify_join")
async def cb_verify_join(callback: CallbackQuery, bot: Bot):
    uid = callback.from_user.id
    ok, reason = await _check_access(bot, uid)
    if not ok and reason == "MAINTENANCE":
        await _send_maintenance_notice(bot, uid)
        await callback.answer()
        return
    if ok:
        await _edit_styled_message(bot, callback.message.chat.id, callback.message.message_id, f"✅ <b>Verified!</b>\n\n{WELCOME_TEXT}", _main_menu_rows(uid in ADMIN_IDS))
    else:
        await callback.answer("Please join the channel first!", show_alert=True)


@router.callback_query(F.data == "back_menu")
async def cb_back_menu(callback: CallbackQuery, bot: Bot, state: FSMContext):
    await state.clear()
    uid = callback.from_user.id
    await _edit_styled_message(bot, callback.message.chat.id, callback.message.message_id, WELCOME_TEXT, _main_menu_rows(uid in ADMIN_IDS))


@router.callback_query(F.data == "info_servers")
async def cb_info_servers(callback: CallbackQuery, bot: Bot):
    lines = [f"• <b>{c}</b> — {n}" for c, n in ALL_SERVERS]
    await _edit_styled_message(
        bot,
        callback.message.chat.id,
        callback.message.message_id,
        "🌍 <b>Supported Servers (16):</b>\n\n" + "\n".join(lines),
        [[{"text": "⬅️ Back", "callback_data": "back_menu", "style": "danger"}]],
    )


@router.callback_query(F.data == "my_files")
async def cb_my_files(callback: CallbackQuery, bot: Bot):
    uid = callback.from_user.id
    ok, reason = await _check_access(bot, uid)
    if not ok and reason == "MAINTENANCE":
        await _send_maintenance_notice(bot, uid)
        await callback.answer()
        return
    sent = 0
    for code, _ in ALL_SERVERS:
        txt_path = region_txt_file(code)
        if os.path.exists(txt_path) and os.path.getsize(txt_path) > 0:
            await bot.send_document(uid, FSInputFile(txt_path))
            sent += 1
            if sent >= 5:
                break
    if sent == 0:
        await callback.answer("No saved account files yet.", show_alert=True)
    else:
        await callback.answer(f"Exported {sent} file(s).")


@router.callback_query(F.data == "gen_start")
async def cb_gen_start(callback: CallbackQuery, bot: Bot, state: FSMContext):
    await state.clear()
    uid = callback.from_user.id
    ok, reason = await _check_access(bot, uid)
    if not ok and reason == "MAINTENANCE":
        await _send_maintenance_notice(bot, uid)
        await callback.answer()
        return
    if not ok:
        await callback.answer("Join channel first!" if reason == "FORCE_JOIN" else "Access denied.", show_alert=True)
        return
    await _edit_styled_message(bot, callback.message.chat.id, callback.message.message_id, "🌍 <b>Step 1/4: Select Server / Region</b>", _region_rows())


@router.callback_query(F.data.startswith("reg_"))
async def cb_select_region(callback: CallbackQuery, bot: Bot, state: FSMContext):
    region = callback.data.split("_", 1)[1]
    if region not in SERVER_CODES:
        await callback.answer("Invalid region", show_alert=True)
        return
    await state.update_data(region=region)
    await _edit_styled_message(
        bot,
        callback.message.chat.id,
        callback.message.message_id,
        f"🔢 <b>Step 2/4: Select Account Count (4, 8, 12)</b> | Server: <b>{region}</b>",
        _count_rows(),
    )


@router.callback_query(F.data.startswith("cnt_"))
async def cb_select_count(callback: CallbackQuery, bot: Bot, state: FSMContext):
    val = callback.data.split("_", 1)[1]
    if not val.isdigit() or int(val) not in ALLOWED_COUNTS:
        await callback.answer("Only 4, 8, or 12 IDs allowed!", show_alert=True)
        return
    count = int(val)
    await state.update_data(count=count)
    await _edit_styled_message(bot, callback.message.chat.id, callback.message.message_id, f"✏️ <b>Step 3/4: Select Name Prefix</b> | Count: <b>{count}</b>", _prefix_rows())


@router.callback_query(F.data.startswith("pfx_"))
async def cb_select_prefix(callback: CallbackQuery, bot: Bot, state: FSMContext):
    val = callback.data.split("_", 1)[1]
    if val == "custom":
        await state.set_state(GenStates.waiting_custom_prefix)
        await callback.message.edit_text("✏️ <b>Enter custom Name Prefix:</b>", parse_mode="HTML")
        return
    prefix = "" if val == "RANDOM" else val
    await state.update_data(prefix=prefix)
    await _edit_styled_message(bot, callback.message.chat.id, callback.message.message_id, f"♻️ <b>Step 4/4: Select Mode</b> | Prefix: <code>{prefix or '(random)'}</code>", _mode_rows())


@router.message(GenStates.waiting_custom_prefix)
async def msg_custom_prefix(message: Message, bot: Bot, state: FSMContext):
    prefix = (message.text or "").strip()[:12]
    await state.update_data(prefix=prefix)
    await state.set_state(None)
    await _send_styled_message(bot, message.chat.id, f"♻️ <b>Step 4/4: Select Mode</b> | Prefix: <code>{prefix or '(random)'}</code>", _mode_rows())


@router.callback_query(F.data.startswith("mode_"))
async def cb_run_generation(callback: CallbackQuery, bot: Bot, state: FSMContext):
    user = callback.from_user
    uid = user.id
    ok, reason = await _check_access(bot, uid)
    if not ok and reason == "MAINTENANCE":
        await _send_maintenance_notice(bot, uid)
        await callback.answer()
        return

    stats = _load_stats()
    cd = int(stats.get("cooldown_seconds", DEFAULT_COOLDOWN_SECONDS))
    now = time.time()
    if uid not in ADMIN_IDS and now - _USER_COOLDOWNS.get(uid, 0.0) < cd:
        await callback.answer(f"⏳ Wait {int(cd - (now - _USER_COOLDOWNS[uid]))}s.", show_alert=True)
        return
    _USER_COOLDOWNS[uid] = now

    active_mode = callback.data == "mode_1"
    mode_label = "ACTIVE" if active_mode else "NON-ACTIVE"
    data = await state.get_data()
    region = data.get("region", "BD")
    raw_count = int(data.get("count", 4))
    count = raw_count if raw_count in ALLOWED_COUNTS else 4
    prefix = data.get("prefix", "PG FF ")
    await state.clear()

    status_msg = await callback.message.edit_text(
        f"🚀 <b>Generating {count} Guest Account(s)...</b>\nRegion: <b>{region}</b> | Mode: <b>{mode_label}</b>",
        parse_mode="HTML",
    )

    progress_queue: asyncio.Queue[str] = asyncio.Queue()
    loop = asyncio.get_running_loop()
    stop_updater = threading.Event()

    def _progress_cb(text: str):
        _LAST_GEN_ERROR[uid] = str(text)[:180]
        if not stop_updater.is_set():
            try:
                loop.call_soon_threadsafe(progress_queue.put_nowait, str(text)[:180])
            except Exception:
                pass

    async def _updater_task():
        last_text = ""
        while not stop_updater.is_set():
            try:
                msg = await asyncio.wait_for(progress_queue.get(), timeout=2.5)
                while not progress_queue.empty():
                    msg = progress_queue.get_nowait()
                if msg != last_text:
                    last_text = msg
                    try:
                        await bot.edit_message_text(
                            chat_id=status_msg.chat.id,
                            message_id=status_msg.message_id,
                            text=f"⏳ <b>Progress:</b>\n<code>{msg}</code>",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
            except asyncio.TimeoutError:
                continue
            except Exception:
                break

    updater = asyncio.create_task(_updater_task())
    try:
        results = await asyncio.to_thread(
            AccountGenerator.generate_batch,
            count=count,
            region=region,
            prefix=prefix,
            active_mode=active_mode,
            callback=_progress_cb,
            silent_console=True,
        )
    finally:
        stop_updater.set()
        updater.cancel()
        try:
            await updater
        except asyncio.CancelledError:
            pass

    _record_generation_log(
        user_id=uid,
        username=user.username or "",
        full_name=user.full_name or "",
        region=region,
        prefix=prefix,
        mode_label=mode_label,
        results=results,
    )

    if not results:
        err_note = _LAST_GEN_ERROR.get(uid, "Rate-limit or server issue.")
        await _edit_styled_message(
            bot,
            status_msg.chat.id,
            status_msg.message_id,
            f"⚠️ <b>No accounts generated</b>\n<code>{err_note}</code>",
            _main_menu_rows(uid in ADMIN_IDS),
        )
        return

    for idx, acc in enumerate(results[:12], 1):
        try:
            await bot.send_message(uid, _format_account_card(idx, acc), parse_mode="HTML")
        except Exception:
            pass

    txt_file = region_txt_file(region)
    json_file = region_account_file(region)
    if os.path.exists(txt_file):
        await bot.send_document(uid, FSInputFile(txt_file), caption=f"📄 {region} Credentials (.txt)")
    if os.path.exists(json_file):
        await bot.send_document(uid, FSInputFile(json_file), caption=f"📦 {region} Credentials (.json)")

    await _edit_styled_message(
        bot,
        status_msg.chat.id,
        status_msg.message_id,
        f"🎉 <b>Done!</b> {len(results)}/{count} accounts generated for <b>{region}</b>.",
        _main_menu_rows(uid in ADMIN_IDS),
    )


# ==================== ADMIN CONTROLS & USER LOGS ====================
@router.callback_query(F.data == "admin_user_logs")
async def admin_user_logs(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("⛔ Admin only!", show_alert=True)
        return

    stats = _load_stats()
    profiles = list(stats.get("user_profiles", {}).values())
    logs = list(reversed(stats.get("generation_logs", [])[-15:]))

    lines = ["📊 <b>USER GENERATION SUMMARY</b>"]
    if not profiles:
        lines.append("• No users recorded yet.")
    else:
        for p in sorted(profiles, key=lambda x: int(x.get("total_created", 0)), reverse=True)[:15]:
            uname = f"@{p['username']}" if p.get("username") else p.get("full_name", "User")
            lines.append(
                f"• <code>{p.get('user_id')}</code> ({uname}) — <b>{p.get('total_created', 0)} IDs</b> "
                f"| Last: <code>{p.get('last_created_at', '-')}</code>"
            )

    lines.append("\n🕒 <b>RECENT GENERATION LOGS</b>")
    if not logs:
        lines.append("• No generation logs yet.")
    else:
        for entry in logs:
            names = ", ".join(entry.get("names", [])[:5]) or "-"
            lines.append(
                f"• [<code>{entry.get('timestamp')}</code>] <code>{entry.get('user_id')}</code> "
                f"created <b>{entry.get('count')}</b> ({entry.get('region')}) | Names: <code>{names}</code>"
            )

    report_text = "\n".join(lines)
    if len(report_text) <= 3800:
        await _edit_styled_message(
            bot,
            callback.message.chat.id,
            callback.message.message_id,
            report_text,
            [[{"text": "⬅️ Back to Admin", "callback_data": "admin_panel", "style": "danger"}]],
        )
    else:
        doc = BufferedInputFile(report_text.encode("utf-8"), filename="user_generation_logs.txt")
        await bot.send_document(callback.from_user.id, doc, caption="📊 User Generation Logs")
        await callback.answer("Sent logs file.")


@router.callback_query(F.data == "admin_panel")
@router.message(Command("admin"))
async def admin_panel(event: Message | CallbackQuery, bot: Bot):
    uid = event.from_user.id
    if uid not in ADMIN_IDS:
        if isinstance(event, CallbackQuery):
            await event.answer("⛔ Admin only!", show_alert=True)
        else:
            await event.answer("⛔ Admin only!")
        return
    stats = _load_stats()
    text = (
        "🛠 <b>ADMIN CONTROL PANEL</b>\n"
        f"• Users: <b>{len(stats.get('users', []))}</b> | Banned: <b>{len(stats.get('banned_users', []))}</b>\n"
        f"• Total Generated: <b>{stats.get('total_generated', 0)}</b>\n"
        f"• Allowed IDs: <b>4, 8, 12</b>\n"
        f"• Languages: <b>{', '.join(SUPPORTED_LANGUAGES)}</b>\n"
        f"• Cooldown: <b>{stats.get('cooldown_seconds')}s</b>\n"
        f"• Force Join: <b>{'ON' if stats.get('force_join', True) else 'OFF'}</b>\n"
        f"• Maintenance: <b>{'ON' if stats.get('maintenance_mode', False) else 'OFF'}</b>"
    )
    if isinstance(event, CallbackQuery):
        await _edit_styled_message(bot, event.message.chat.id, event.message.message_id, text, _admin_rows(stats))
    else:
        await _send_styled_message(bot, event.chat.id, text, _admin_rows(stats))


@router.callback_query(F.data == "admin_toggle_fj")
async def admin_toggle_fj(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id not in ADMIN_IDS:
        return
    stats = _load_stats()
    stats["force_join"] = not stats.get("force_join", True)
    _save_stats(stats)
    await admin_panel(callback, bot)


@router.callback_query(F.data == "admin_toggle_mm")
async def admin_toggle_mm(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id not in ADMIN_IDS:
        return
    stats = _load_stats()
    stats["maintenance_mode"] = not stats.get("maintenance_mode", False)
    _save_stats(stats)
    await admin_panel(callback, bot)


@router.callback_query(F.data.in_({"admin_set_cd", "admin_ban", "admin_unban", "admin_broadcast"}))
async def admin_prompt_value(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        return
    mapping = {
        "admin_set_cd": (GenStates.admin_set_cooldown, "Enter cooldown in seconds (0-3600):"),
        "admin_ban": (GenStates.admin_ban_user, "Enter User ID to BAN:"),
        "admin_unban": (GenStates.admin_unban_user, "Enter User ID to UNBAN:"),
        "admin_broadcast": (GenStates.admin_broadcast, "Enter broadcast message:"),
    }
    st, prompt = mapping[callback.data]
    await state.set_state(st)
    await callback.message.answer(f"🛠 <b>{prompt}</b>", parse_mode="HTML")
    await callback.answer()


@router.message(GenStates.admin_set_cooldown)
async def admin_save_cd(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    txt = (message.text or "").strip()
    if not txt.isdigit() or not (0 <= int(txt) <= 3600):
        await message.answer("⚠️ Enter 0-3600.")
        return
    stats = _load_stats()
    stats["cooldown_seconds"] = int(txt)
    _save_stats(stats)
    await state.clear()
    await message.answer(f"✅ Cooldown updated to <b>{stats['cooldown_seconds']}s</b>", parse_mode="HTML")


@router.message(GenStates.admin_ban_user)
async def admin_save_ban(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("⚠️ Valid numeric User ID required.")
        return
    uid = int(txt)
    stats = _load_stats()
    if uid not in stats["banned_users"]:
        stats["banned_users"].append(uid)
    _save_stats(stats)
    await state.clear()
    await message.answer(f"⛔ User <code>{uid}</code> banned.", parse_mode="HTML")


@router.message(GenStates.admin_unban_user)
async def admin_save_unban(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("⚠️ Valid numeric User ID required.")
        return
    uid = int(txt)
    stats = _load_stats()
    stats["banned_users"] = [x for x in stats["banned_users"] if x != uid]
    _save_stats(stats)
    await state.clear()
    await message.answer(f"✅ User <code>{uid}</code> unbanned.", parse_mode="HTML")


@router.message(GenStates.admin_broadcast)
async def admin_do_broadcast(message: Message, bot: Bot, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    text = message.text or ""
    await state.clear()
    stats = _load_stats()
    sent, failed = 0, 0
    for uid in stats.get("users", []):
        try:
            await bot.send_message(uid, f"📢 <b>Announcement:</b>\n{text}", parse_mode="HTML", link_preview_options=NO_PREVIEW)
            sent += 1
        except Exception:
            failed += 1
    await message.answer(f"📢 Broadcast complete: ✅ {sent} | ❌ {failed}")


async def run_telegram_bot():
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("❌ BOT_TOKEN is not set.")
        return
    _start_render_health_server()
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    print("🤖 Telegram Bot is running...")
    await dp.start_polling(bot)


def main_cli():
    ascii_cut("PG SAMIN CLI")
    count = int(input("How many accounts [4/8/12] [4]: ").strip() or "4")
    if count not in ALLOWED_COUNTS:
        count = 4
    region = (input("Region code [BD]: ").strip() or "BD").upper()
    prefix = input("Prefix [PG FF ]: ").strip() or "PG FF "
    active_mode = (input("Active mode? (Y/n) [Y]: ").strip() or "Y").lower() != "n"
    AccountGenerator.generate_batch(count=count, region=region, prefix=prefix, active_mode=active_mode)


if __name__ == "__main__":
    try:
        if "--cli" in sys.argv:
            main_cli()
        else:
            asyncio.run(run_telegram_bot())
    except KeyboardInterrupt:
        _STOP_GLOBAL.set()
        print("\n⛔ Cancelled by user.")
        sys.exit(0)
