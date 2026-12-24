"""
Ağ Maskotu — ekranda gezen, sürüklenip fırlatılabilen, dosya taşıyan küçük bir yaratık.

- Bir dosyayı maskotun üstüne sürükle: ağzını açıp yutar.
- Maskotu sağ/sol kenardan fırlat: ayarlarda o tarafa kim seçiliyse onun ekranına gider.
- Karşı tarafta onun maskotuyla buluşur, dosyayı ağzından ona atar; o da dosyayı bir klasöre
  koyar ve dosya İndirilenler'e kaydedilir. Misafir maskot sonra evine döner.
- Sağ tık: ayarlar (kişiler, sağa/sola kime, programı kapatma).

Kullanım:
    py maskot.py
    py maskot.py --config config_b.json        # aynı PC'de ikinci kopya (ayrı ayarlarla)

Protokol (TCP, her gönderim yeni bağlantı):
    {"type": "ping"}\\n
    {"type": "mascot", "owner": id, "port": gönderenin portu, "y": 0-1, "vx", "vy",
     "files": [{"name", "size"}, ...]}\\n   ardından dosyaların baytları sırayla
    alıcı her şeyi aldıysa "ok\\n" döner; dönmezse gönderen maskotu geri sektirir.
"""

import atexit
import collections
import copy
import ctypes
import datetime
import hashlib
import importlib.util
import itertools
import json
import math
import os
import queue
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import types
import urllib.error
import urllib.parse
import uuid
import zipfile
import zlib
from tkinter import filedialog, messagebox, ttk


def has_module(name):
    """Modül kurulu mu? Yüklemeden bakar: ağır modüller ilk gerektiğinde, kendi iş parçacığında
    yüklenir; maskot ekrana daha çabuk gelir."""
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


websocket = has_module("websocket")       # websocket-client: internetten eşleşme için

try:
    from tkinterdnd2 import DND_FILES, DND_TEXT, TkinterDnD
except ImportError:                       # sürükle-bırak olmadan da çalışsın
    TkinterDnD = None

# ---------------------------------------------------------------- sürüm
# UYUMLULUK KURALLARI (eski ve yeni sürümler birlikte çalışsın diye):
#  1. Mesajlara yalnızca YENİ ve İSTEĞE BAĞLI alan eklenir; var olan alanın adı/anlamı değişmez,
#     hiçbir alan kaldırılmaz (eski sürümler onu bekliyor olabilir).
#  2. Alan okurken hep .get(alan, varsayılan): eski sürüm o alanı göndermemiş olabilir.
#  3. Bilinmeyen alanlar ve bilinmeyen mesaj türleri sessizce yok sayılır, program çökmez.
#  4. Ping'e "pong" + sürüm döneriz; cevap gelmezse karşı taraf 0.2 ya da öncesidir.
#  5. Ayar dosyasına da yalnızca yeni alan eklenir; eksik alan varsayılanla doldurulur.
APP_VERSION = "0.8.10"
PROTOCOL_VERSION = 3          # 1: ilk deneme, 2: dosya + ok yanıtı, 3: renk + sürüm + pong (0.4, 0.5: aynı protokol)

# Otomatik güncelleme: GitHub'daki son sürüm (Releases) denetlenir; "Maskot.exe" eki indirilir.
UPDATE_REPO = "DeenizAcar/Maskot"
UPDATE_ASSET = "maskot.exe"
UPDATE_EVERY_MS = 6 * 3600 * 1000
CLOUD_URL = "https://maskot-bulut.debateastranger.workers.dev"   # server/ klasöründeki sunucu
CLOUD_SEND_TIMEOUT = 300      # internetten giden maskot bu kadar sn içinde teslim alınmazsa geri döner
SLOW_NET = 100_000            # ... artı dosyaların yavaş (bayt/sn) bir internetle inme süresi
MAX_LINE = 4 * 1024 * 1024    # ağdan gelen tek satırlık mesaj en çok bu kadar bayt
COMMIT_WAITS = (2, 5, 15, 30, 60)
RESUME_WAITS = (2, 5, 15, 30, 60, 60, 60, 60)       # kaldığı yerden süren aktarım: ilerleme oldukça baştan sayılır
RETRY_WAITS = (2, 5)          # kopan indirme ve onay bu aralarla (sn) yeniden denenir
AWAY_OFFLINE = 120            # maskotum arkadaştayken onun programı bu kadar sn kapalı kalırsa eve döner
AWAY_MAX = 45 * 60            # ne olursa olsun bu kadar sn sonra eve döner
PING_EVERY = 4                # aynı ağdaki kişi açık mı diye bu kadar sn'de bir bakılır
MAX_CALLS, MAX_CALLS_IP = 64, 8   # aynı anda açık gelen bağlantı (toplam, bir IP'den)

# ---------------------------------------------------------------- ayarlar
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
DEFAULT_PORT = 5050

SCALE = 4.5               # bir sprite pikseli kaç ekran pikseli (boyut ayarıyla değişir: set_size)
SIZES = {"kucuk": ("Küçük", 3.5), "normal": ("Normal", 4.5), "buyuk": ("Büyük", 6.5)}
DEFAULT_SIZE = "normal"
GRAVITY = 0.9
BOUNCE = 0.45
FLOOR_FRICTION = 0.85
AIR_DRAG = 0.995
WALK_SPEED = 1.5
FPS = 60                  # fizik adımı/sn: gerçek zamana göre atılır, hız her bilgisayarda ve telefonda aynıdır
REST_MS = 100             # bütün maskotlar dinlenirken döngü aralığı
HIDDEN_MS = 250           # hiçbiri görünmüyorken (gezmede, tam ekran, oturum kilitli)
SLACK = 120               # maskot penceresinin yanlardaki payı: yürürken pencere değil, içindeki resim kayar
IMAGES_MAX = 64           # saklanan maskot resmi (poz) sayısı
TRANSPARENT = "#010203"   # bu renk pencerede görünmez olur
PORTAL_TOP = 48           # şerit köşeden bu kadar aşağıda başlar: büyütülmüş pencerenin X düğmesi oradadır
PORTAL_W = 4              # kenar şeridinin kalınlığı

# Maskot renkleri: ad → (ayarlarda görünen ad, gövde, göz, ağız içi)
PALETTES = {
    "orijinal": ("Orijinal", "#d97757", "#1a1a1a", "#5a1e10"),
    "kirmizi":  ("Kırmızı",  "#d63a3a", "#1a1a1a", "#560c0c"),
    "mavi":     ("Mavi",     "#3d7fd9", "#1a1a1a", "#0d2650"),
    "siyah":    ("Siyah",    "#2e2e2e", "#f2f2f2", "#c0392b"),  # siyahta gözler beyaz
}
DEFAULT_COLOR = "orijinal"
CUSTOM_COLORS_MAX = 12     # ayarlarda saklanan özel renk sayısı
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")   # ayarlardan seçilen serbest renk


def valid_color(c):
    return isinstance(c, str) and (c in PALETTES or bool(HEX_COLOR_RE.match(c)))


def clean_colors(items):
    """Kayıtlı özel renkler: bozuklar ve tekrarlar atılır, küçük harfe çevrilir."""
    out = []
    for c in items if isinstance(items, list) else []:
        if isinstance(c, str) and HEX_COLOR_RE.match(c) and c.lower() not in out:
            out.append(c.lower())
    return out[:CUSTOM_COLORS_MAX]


def palette_of(color):
    """(ad, gövde, göz, ağız içi). Serbest renkte göz ve ağız gövdenin parlaklığına göre seçilir."""
    if color in PALETTES:
        return PALETTES[color]
    if not valid_color(color):
        return PALETTES[DEFAULT_COLOR]
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    dark = (0.299 * r + 0.587 * g + 0.114 * b) < 70
    mouth = "#c0392b" if dark else "#{:02x}{:02x}{:02x}".format(int(r * 0.35), int(g * 0.35), int(b * 0.35))
    return ("Özel", color, "#f2f2f2" if dark else "#1a1a1a", mouth)


# Aksesuarlar: ad → (ayarlarda görünen ad, başladığı satır (gövdeye göre; eksi = başın üstü),
# satırlar, renkler). Arkadaşının ekranına gidince de takılı görünür.
HATS = {
    "yok": ("Yok", 0, [], {}),
    "silindir": ("Silindir şapka", -4, [
        "....KKKK....",
        "....KKKK....",
        "....RRRR....",
        "..KKKKKKKK..",
    ], {"K": "#1f1f24", "R": "#c0392b"}),
    "kep": ("Kep", -2, [
        "...BBBBBB...",
        "..BBBBBBDDDD",
    ], {"B": "#3d7fd9", "D": "#22488a"}),
    "tac": ("Taç", -3, [
        "..Y..YY..Y..",
        "..YYYYYYYY..",
        "..YYRYYRYY..",
    ], {"Y": "#f2c230", "R": "#d63a3a"}),
    "parti": ("Parti şapkası", -5, [
        ".....WW.....",
        ".....PP.....",
        "....PYPP....",
        "....PPYP....",
        "...PPPPPP...",
    ], {"P": "#e0559b", "Y": "#ffd84a", "W": "#ffffff"}),
    "fiyonk": ("Fiyonk", -3, [
        "......R...R.",
        "......RRDRR.",
        "......R...R.",
    ], {"R": "#e23b5b", "D": "#8a1c33"}),
    "gozluk": ("Güneş gözlüğü", 2, [
        ".KKKKKKKKKK.",
        "..KKK..KKK..",
    ], {"K": "#141414"}),
    "yilbasi": ("Yılbaşı şapkası", -4, [
        "........WW..",
        "....RRRRWW..",
        "...RRRRRR...",
        "..WWWWWWWW..",
    ], {"R": "#d6313f", "W": "#ffffff"}),
    "pasta": ("Doğum günü pastası", -5, [
        "...F....F...",
        "...C....C...",
        "..WWWWWWWW..",
        "..PWPPWPPW..",
        "..PPPPPPPP..",
    ], {"F": "#ffb52e", "C": "#5fb3e6", "W": "#fff6ea", "P": "#e88bb0"}),
    "cicek": ("Çiçek tacı", -2, [
        "..PP.YY.PP..",
        "..PPGYYGPP..",
    ], {"P": "#f08fb4", "Y": "#ffd23e", "G": "#4f9d4f"}),
}
DEFAULT_HAT = "yok"

# Kullanıcının kendi aksesuarları: ayar dosyasının yanındaki "aksesuarlar" klasöründeki PNG'ler.
# Ölçü 12x16 ya da 16x16 (yanlardan ikişer sütun taşar), daha ince çizim için bunların tam katı.
# Üstteki 7 satır başın üstü, alttaki 9 satır gövde ve bacaklar. Tam #d97757 maskotun kendi rengi,
# tam #1a1a1a göz olur. Ayarlardan açılırsa ("own_hat_send") arkadaşın ekranında da görünür; kapalıyken
# (varsayılan) ve eski sürümlerde aksesuarsız çıkar.
OWN_PREFIX = "ozel:"
OWN_ROWS_ABOVE, OWN_ROWS = 7, 16
FINE = {}                 # kendi aksesuarı → (bir hücredeki piksel sayısı, başladığı sütun)
BODY_MARK, EYE_MARK = "body", "eye"
GUEST_PREFIX = "gelen:"
GUEST_HATS = {}           # ekrandaki misafirlerin kendi çizimleri: "gelen:<özet>" → HATS ile aynı biçim
# Ağdaki biçim ("own_hat"): {"k": 1-4, "c": renkler, "r": satırlar}. Satırdaki "." saydam, öbür harfler HAT_CHARS
# sırasıyla renk numarası; renk "#rrggbb", "body" (maskotun rengi) ya da "eye". En çok 64x64 harf: ~5 KB.
HAT_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"


def load_own_hats(folder):
    """Klasördeki PNG'leri HATS'e ekler; okunamayan ya da ölçüsü uymayan atlanır (Tk açık olmalı)."""
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        stem, ext = os.path.splitext(name)
        if ext.lower() != ".png":
            continue
        try:
            img = tk.PhotoImage(file=os.path.join(folder, name))
            w, h = img.width(), img.height()
            k = h // OWN_ROWS
            if not 1 <= k <= 4 or h != k * OWN_ROWS or w not in (12 * k, 16 * k):
                raise ValueError(f"ölçü {w}x{h}; 12x16 ya da 16x16 (veya 2-4 katı) olmalı")
            chars, rows = {}, []
            for y in range(h):
                row = ""
                for x in range(w):
                    if img.transparency_get(x, y):
                        row += "."
                        continue
                    color = "#{:02x}{:02x}{:02x}".format(*img.get(x, y))
                    row += chars.setdefault(color, chr(0xE000 + len(chars)))
                rows.append(row)
        except (tk.TclError, ValueError) as e:
            print(f"aksesuar okunamadı ({name}):", e, file=sys.stderr)
            continue
        marks = {PALETTES[DEFAULT_COLOR][1]: BODY_MARK, PALETTES[DEFAULT_COLOR][2]: EYE_MARK}
        key = OWN_PREFIX + stem
        HATS[key] = (stem[:16], -OWN_ROWS_ABOVE, rows, {ch: marks.get(c, c) for c, ch in chars.items()})
        FINE[key] = (k, (12 - w // k) // 2)


def hat_art(hat):
    """(ad, başladığı satır, satırlar, renkler): hazır, kendi ya da misafirin çizimi."""
    return HATS.get(hat) or GUEST_HATS.get(hat) or HATS[DEFAULT_HAT]


def pack_hat(hat):
    """Kendi çizimini ağda gidecek hâle getirir; çizim yoksa None. 62'den çok renk varsa yakın renkler birleşir."""
    if hat not in FINE or hat not in HATS:
        return None
    _, _, lines, colors = HATS[hat]
    for step in (1, 8, 16, 32, 64, 128):
        def near(c):
            return c if step == 1 or c in (BODY_MARK, EYE_MARK) else "#" + "".join(
                f"{min(255, int(c[i:i + 2], 16) // step * step + step // 2):02x}" for i in (1, 3, 5))
        small = {ch: near(c) for ch, c in colors.items()}
        used = list(dict.fromkeys(small.values()))
        if len(used) <= len(HAT_CHARS):
            break
    code = {ch: HAT_CHARS[used.index(c)] for ch, c in small.items()}
    return {"k": FINE[hat][0], "c": used, "r": ["".join(code.get(ch, ".") for ch in line) for line in lines]}


def unpack_hat(data):
    """Ağdan gelen çizimi sıkı denetler ve GUEST_HATS'e koyar; anahtarını döner, tek bir şey bile bozuksa None."""
    if not isinstance(data, dict):
        return None
    k, used, lines = data.get("k"), data.get("c"), data.get("r")
    if type(k) is not int or not 1 <= k <= 4 or not isinstance(used, list) or not isinstance(lines, list):
        return None
    if not 1 <= len(used) <= len(HAT_CHARS) or len(lines) != k * OWN_ROWS:
        return None
    if not all(isinstance(c, str) and (c in (BODY_MARK, EYE_MARK) or HEX_COLOR_RE.fullmatch(c)) for c in used):
        return None
    if not all(isinstance(line, str) for line in lines) or len(lines[0]) not in (12 * k, 16 * k):
        return None
    allowed = set(HAT_CHARS[:len(used)] + ".")
    if any(len(line) != len(lines[0]) or not allowed.issuperset(line) for line in lines):
        return None
    key = GUEST_PREFIX + hashlib.sha1(json.dumps([k, used, lines]).encode()).hexdigest()
    GUEST_HATS[key] = ("", -OWN_ROWS_ABOVE, list(lines), {HAT_CHARS[i]: c.lower() for i, c in enumerate(used)})
    FINE[key] = (k, (12 - len(lines[0]) // k) // 2)
    return key


def hat_pixels(hat, body, eye):
    """Aksesuarın dikdörtgenleri: (satır, sütun, genişlik, yükseklik, renk), hücre biriminde."""
    _, row, lines, colors = hat_art(hat)
    k, col0 = FINE.get(hat, (1, 0))
    for r, line in enumerate(lines):
        for col, n, ch in runs(line, colors):
            color = {BODY_MARK: body, EYE_MARK: eye}.get(colors[ch], colors[ch])
            yield row + r / k, col0 + col / k, n / k, 1 / k, color


NAME_MAX = 20             # maskotun adı (arkadaşının ekranında da görünür)
MSG_MAX = 500             # bir mesajın en çok uzunluğu
MSG_LOG_MAX = 60          # ayarlarda saklanan son mesaj sayısı

SPRITE_BODY = [
    "...XXXXXX...",
    "..XXXXXXXX..",
    ".XXEXXXXEXX.",
    ".XXEXXXXEXX.",
    "XXXXXXXXXXXX",
    "XXXXXXXXXXXX",
    ".XXXXXXXXXX.",
]
LEGS_A = [".X.X....X.X.", ".X.X....X.X."]
LEGS_B = ["X.X......X.X", "X.X......X.X"]
MOUTH_PIXELS = [(4, 4), (4, 5), (4, 6), (4, 7), (5, 5), (5, 6)]   # (satır, sütun)
CHEEK_ROWS = (3, 4, 5)    # yanaklar şişince gövdenin iki yanına eklenen satırlar
SPRITE_W = round(len(SPRITE_BODY[0]) * SCALE)      # pencere ölçüleri tam sayı olmalı
SPRITE_H = round((len(SPRITE_BODY) + 2) * SCALE)

CANOPY = [
    ".....WWCCWW.....",
    "...CCWWCCWWCC...",
    "..CCCWWCCWWCCC..",
    ".CCCWWWCCWWWCCC.",
    "CCCCWWWCCWWWCCCC",
]
CHUTE_ORANGE = "#d4643c"
CHUTE_CREAM = "#f2dcc0"
STRING = "#9a9a9a"
STRING_ROWS = 4
PAD = round(len(CANOPY[0]) * SCALE - SPRITE_W) // 2
CANOPY_H = round((len(CANOPY) + STRING_ROWS) * SCALE)
WIN_W = SPRITE_W + 2 * PAD
# Roket (sağa bakan hâli; sola giderken aynalanır). Maskot üstüne oturur: gövdenin 7. satırından
# başlar, bacakların yerini alır. W gövde, R burun/kanat, B pencere, F alev (titrer).
ROCKET = [
    ".FWWWWWWWWWWRR..",
    "FFWWBBWWWWWWWRRR",
    ".FWWWWWWWWWWRR..",
    "..RR.......RR...",
]
ROCKET_COLORS = {"W": "#e8e8ec", "R": "#d63a3a", "B": "#4aa3df"}
FLAME_COLORS = ("#ffb020", "#ff6a00")
ROCKET_ROW = 7                                       # gövdede başladığı satır
ROCKET_H = round((ROCKET_ROW + len(ROCKET) - len(SPRITE_BODY) - 2) * SCALE)  # gövdenin altına taşan kısım
ROCKET_PUSH = 0.55        # roketin ivmesi (kare başına)
AIR = round(SPRITE_W * 0.6)                          # havadayken çevresindeki görünmez yakalama payı
AIR_X = AIR - PAD                                    # payın pencereyi yanlardan taşan kısmı


def set_size(name):
    """Boyut ayarı: ölçeği ve ondan türeyen pencere ölçülerini yeniden hesaplar."""
    global SCALE, SPRITE_W, SPRITE_H, PAD, CANOPY_H, WIN_W, ROCKET_H, AIR, AIR_X
    SCALE = SIZES.get(name, SIZES[DEFAULT_SIZE])[1]
    SPRITE_W = round(len(SPRITE_BODY[0]) * SCALE)
    SPRITE_H = round((len(SPRITE_BODY) + 2) * SCALE)
    PAD = round(len(CANOPY[0]) * SCALE - SPRITE_W) // 2
    CANOPY_H = round((len(CANOPY) + STRING_ROWS) * SCALE)
    WIN_W = SPRITE_W + 2 * PAD
    ROCKET_H = round((ROCKET_ROW + len(ROCKET) - len(SPRITE_BODY) - 2) * SCALE)
    AIR = round(SPRITE_W * 0.6)
    AIR_X = AIR - PAD


IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff"}

IDLE_RETURN = 10          # misafir maskota bu kadar saniye kimse dokunmazsa roketle evine döner
RETRY_HOME_AFTER = 20     # eve ulaşamadıysa tekrar denemeden önce ek bekleme (sn)

CHUTE_MIN_HEIGHT = 120
CHUTE_FALL_SPEED = 2.2
CHUTE_SWAY = 1.3

# Dosya simgesi (W beyaz, G çizgi) ve klasör (Y koyu, L açık sarı)
DOC = ["WWWW.", "WWWWW", "WGGGW", "WWWWW", "WGGGW", "WWWWW"]
DOC_COLORS = {"W": "#f4f4f4", "G": "#9aa4b0"}
DOC_SCALE = 4
EXCL = [                   # dosya taşıyan maskotun başındaki ünlem
    "KKK",
    "KYK",
    "KYK",
    "KYK",
    "KKK",
    "...",
    "KKK",
    "KYK",
    "KKK",
]
EXCL_COLORS = {"K": "#2b2b2b", "Y": "#ffcc00"}
ENVELOPE = [               # mesaj götüren maskotun başındaki zarf
    "GGGGGGG",
    "GGWWWGG",
    "GWGRGWG",
    "GWWWWWG",
    "GGGGGGG",
]
ENVELOPE_COLORS = {"G": "#7d8591", "W": "#fdfdfd", "R": "#d63a3a"}
DUST_COLOR = "#b9b2a8"
FOLDER = [
    "YYYY......",
    "YYYYYYYYYY",
    "YLLLLLLLLY",
    "YLLLLLLLLY",
    "YLLLLLLLLY",
    "YLLLLLLLLY",
    "YYYYYYYYYY",
]
FOLDER_COLORS = {"Y": "#d99a1e", "L": "#f5c94a"}
FOLDER_SCALE = 5


# ---------------------------------------------------------------- yutulanlar
# Klasör yutulunca zip'lenir; karşıya "folder": true işaretiyle gider ve orada klasör olarak açılır
# (eski sürümler işareti bilmez, zip olarak kaydeder). Sürüklenen yazı .txt, bağlantı .url olur.
FOLDER_ZIPS = set()        # bizim oluşturduğumuz klasör zip'leri (gönderilince silinir)
MADE_FILES = set()         # bizim oluşturduğumuz geçici dosyalar (zip, .txt, .url)
RECEIVED_FOLDERS = set()   # gelen, klasör olarak açılacak zip'ler
SENT_BY = {}               # gelen dosyanın yolu → kimden geldiği ("Gelenler" listesi için)


def file_infos(paths):
    """Gönderilecek dosyaların ağdaki tanımı."""
    out = []
    for p in paths:
        info = {"name": os.path.basename(p), "size": os.path.getsize(p)}
        if p in FOLDER_ZIPS:
            info["folder"] = True
        out.append(info)
    return out


def clean(o):
    """Karşıdan gelen verideki yarım emojileri (tek vekil harf) atar: dosyaya yazılamazlar, ayar kaydını durdururlar."""
    if isinstance(o, str):
        return o if o.isascii() else o.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    if isinstance(o, dict):
        return {clean(k): clean(v) for k, v in o.items()}
    return [clean(v) for v in o] if isinstance(o, list) else o


# Windows'ta dosya adı olamayanlar; yazı yönünü çevirip uzantıyı gizleyen görünmez harfler
BAD_NAME_RE = re.compile(r'[<>:"|?*\x00-\x1f\u200e\u200f\u202a-\u202e\u2066-\u2069]')
DEVICE_RE = re.compile(r"(con|prn|aux|nul|com\d|lpt\d|conin\$|conout\$)\s*(\.|$)", re.I)


def safe_name(name, default="dosya"):
    """Karşıdan gelen addan Windows'ta güvenle yazılabilen dosya adı ("ekran 12:30.png" → "ekran 12_30.png")."""
    name = BAD_NAME_RE.sub("_", re.split(r"[\\/]", clean(str(name)))[-1]).strip().rstrip(". ")
    if DEVICE_RE.match(name):
        name = "_" + name
    raw = name.encode("utf-16-le")            # Windows'un harf sayısı: emoji iki sayılır
    if len(raw) > 300:                        # Windows yolu 260 harfle sınırlı; uzantı korunur
        ext = os.path.splitext(name)[1][:20]
        name = raw[:300 - len(ext.encode("utf-16-le"))].decode("utf-16-le", "ignore").rstrip(". ") + ext
    return name or default


# Çift tıklayınca program çalıştırabilen türler: "internetten geldi" diye işaretlenir, Windows açmadan önce sorar
RUNNABLE_EXT = set(""".exe .msi .msix .appx .bat .cmd .com .scr .pif .ps1 .vbs .vbe .js .jse .wsf .wsh .hta .jar .lnk
    .reg .cpl .msc .chm .iso .img .vhd .vhdx .docm .xlsm .pptm .xll .msp .mst .msixbundle .appxbundle .appinstaller
    .application .appref-ms .gadget .settingcontent-ms .diagcab .rdp .scf .inf .wsc .sct .psm1 .psd1 .py .pyw .pyz .xlam .dotm
    .ppam .potm .ppsm .xltm .zip .rar .7z .cab .tar .gz .tgz .bz2 .xz .zst""".split())     # arşiv: Windows işareti içindekilere taşır


def mark_from_web(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in RUNNABLE_EXT or ext == ".url" and not url_of(path):      # .url web dışında bir şeyi de (file://) açabilir
        try:
            with open(path + ":Zone.Identifier", "w") as f:
                f.write("[ZoneTransfer]\nZoneId=3\n")
        except OSError:
            pass                              # FAT/exFAT diskte bu işaret tutulamaz


def unzip_folder(src, folder):
    """Klasör olarak gelen zip'i açar. Açılamazsa (bozuk, yer yok) dosya kaybolmasın diye zip'in kendisi kaydedilir."""
    dest = unique_path(folder, os.path.splitext(os.path.basename(src))[0] or "klasor")
    try:
        with zipfile.ZipFile(src) as z:       # extractall '..' ve sürücü harflerini temizler
            if sum(i.file_size for i in z.infolist()) > shutil.disk_usage(folder).free - 200 * 1024 * 1024:
                raise OSError("diskte yeterli yer yok")
            z.extractall(dest)
    except Exception as e:                    # zlib.error, şifreli zip, bilinmeyen sıkıştırma...
        print("klasör açılamadı:", repr(e), file=sys.stderr)
        shutil.rmtree(dest, ignore_errors=True)
        dest = unique_path(folder, os.path.basename(src))
        shutil.move(src, dest)
        mark_from_web(dest)
        return dest
    for base, _, files in os.walk(dest):
        for f in files:
            mark_from_web(os.path.join(base, f))
    os.remove(src)
    return dest


def is_transfer(folder):
    """Aktarım için açtığımız geçici klasör mü? Yalnızca ada bakılmaz: kullanıcının "maskot_belgeler" klasörü olabilir."""
    folder = os.path.abspath(folder)
    return (re.fullmatch(r"maskot_[a-z0-9_]{8}", os.path.basename(folder)) is not None
            and os.path.normcase(os.path.dirname(folder)) == os.path.normcase(os.path.abspath(tempfile.gettempdir())))


def is_received(path):
    """Arkadaştan gelip geçici klasörde bekleyen dosya mı (kullanıcının kendi dosyası değil)?"""
    return is_transfer(os.path.dirname(path))


def unreadable(paths):
    """Gönderilecek dosyalardan biri silinmiş ya da açılamıyorsa nedeni, yoksa None."""
    for p in paths:
        try:
            with open(p, "rb"):
                pass
        except OSError:
            return f"{os.path.basename(p)} okunamadı"
    return None


# Gelen dosyalar sahne bitene dek geçici klasörde durur. Program o arada kapanırsa sonraki açılışta
# kurtarılsınlar diye, eksiksiz inen her klasörün yanına "<klasör>.json" notu bırakılır.
OWNER_ID = ""              # bu kurulum: aynı bilgisayardaki başka kopyanın dosyalarını alma


def keep_note(tmp, folders):
    if tmp:
        try:
            with open(tmp + ".json", "w", encoding="utf-8") as f:
                json.dump({"id": OWNER_ID, "folders": [os.path.basename(p) for p in folders]}, f)
        except OSError as e:                  # disk doldu: not yazılamasa da inen dosya teslim edilir
            print("aktarım notu yazılamadı:", e, file=sys.stderr)


def discard(paths):
    """Kabul edilmeyen gelen dosyaları siler (yalnızca aktarımın geçici klasöründekileri)."""
    for p in paths:
        RECEIVED_FOLDERS.discard(p)
        folder = os.path.dirname(p)
        if is_transfer(folder):
            shutil.rmtree(folder, ignore_errors=True)
            if os.path.exists(folder + ".json"):
                os.remove(folder + ".json")


def drop_empty(folder):
    """Boşalan geçici aktarım klasörünü ve notunu siler."""
    if is_transfer(folder) and not os.listdir(folder):
        os.rmdir(folder)
        if os.path.exists(folder + ".json"):
            os.remove(folder + ".json")


def left_behind():
    """Önceki oturumdan teslim edilmeden kalan dosyalar. Eski, boş ve bizim yaptığımız artıkları da temizler."""
    found, root, old = [], tempfile.gettempdir(), time.time() - 2 * 86400
    for name in os.listdir(root):
        if not name.startswith("maskot_"):                           # geçici klasörde binlerce dosya olabilir
            continue
        path = os.path.join(root, name)
        try:
            if re.fullmatch(r"maskot_[a-z0-9_]{8}\.json", name):
                with open(path, encoding="utf-8") as f:
                    note = json.load(f)
                if note["id"] != OWNER_ID:
                    continue
                files = [os.path.join(path[:-5], n) for n in os.listdir(path[:-5])]
                RECEIVED_FOLDERS.update(p for p in files if os.path.basename(p) in note["folders"])
                found += files
            elif os.path.getmtime(path) < old:
                if re.fullmatch(r"maskot_out_[a-z0-9_]{8}", name):
                    shutil.rmtree(path, ignore_errors=True)      # gönderilmiş zip/.txt kopyaları
                elif re.fullmatch(r"maskot_[a-z0-9_]{8}", name):
                    os.rmdir(path)                               # yalnızca boşsa silinir
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return found


PROGRESS = {}              # süren gönderimler: token → [giden bayt, toplam, başlangıç, kime, karşının indirdiği]
STOPPED = set()            # kullanıcının vazgeçtiği gönderimler (token)
STOP_WHY = "vazgeçtin"


class CountingFile:
    """Yüklenirken okunan baytları sayar (gönderim yüzdesi için). left: en çok bu kadar bayt okunur."""
    def __init__(self, fh, token, left):
        self.fh, self.token, self.left = fh, token, left

    def read(self, n=-1):
        data = self.fh.read(self.left if n is None or n < 0 else min(n, self.left))
        self.left -= len(data)
        add_progress(self.token, len(data))
        return data


def add_progress(token, n):
    if token in STOPPED:
        raise OSError(STOP_WHY)              # yüklemeyi yarıda keser
    p = PROGRESS.get(token)
    if p:
        p[0] += n


def forget_made(paths):
    """Gönderim bitti: bizim oluşturduğumuz geçici dosyaları sil (kullanıcının dosyalarına dokunma)."""
    for p in paths:
        if p in MADE_FILES:
            MADE_FILES.discard(p)
            FOLDER_ZIPS.discard(p)
            try:
                os.remove(p)
                os.rmdir(os.path.dirname(p))      # boşalan geçici klasörü
            except OSError:
                pass


def zip_folder(folder):
    """Klasörü geçici bir zip'e koyar (içinde klasörün kendisi değil, içeriği)."""
    name = os.path.basename(os.path.normpath(folder)) or "klasor"
    tmp = tempfile.mkdtemp(prefix="maskot_out_")
    dest = os.path.join(tmp, name + ".zip")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for base, dirs, files in os.walk(folder):
            rel = os.path.relpath(base, folder)
            if rel != "." and not files and not dirs:
                z.writestr(rel.replace(os.sep, "/") + "/", "")        # boş alt klasör de gitsin
            for f in files:
                full = os.path.join(base, f)
                try:
                    z.write(full, os.path.relpath(full, folder))
                except OSError:
                    pass                                              # okunamayan dosya atlanır
    FOLDER_ZIPS.add(dest)
    MADE_FILES.add(dest)
    return dest


# ---------------------------------------------------------------- ekranda "Claude" arama
CLAUDE_SCAN_MS = 4000      # ekrana bu sıklıkla bakar
CLAUDE_RECHECK_MS = 1000   # yeni bir şey değiştiyse, durulup durulmadığına bu kadar sonra bakar
CLAUDE_IDLE_MS = 12000     # bilgisayara bir dakikadır dokunulmuyorsa seyrek bakar
CLAUDE_STAY = 30           # yazının üstünde en çok bu kadar sn durur
CLAUDE_COOLDOWN = 20       # iki zıplama arasında en az bu kadar sn
CLAUDE_FORGET = 60         # üstünden indiği yazıya bu kadar sn tekrar zıplamaz
CLAUDE_OCR = has_module("PIL") and has_module("winrt.windows.media.ocr")


class ScreenReader:
    """Ekranlarda "Claude" kelimesini arar. Ekran görüntüsü sadece bellekte işlenir, hiçbir yere
    kaydedilmez ya da gönderilmez.

    Yazı tanıma pahalıdır (bütün ekran ~400 ms işlemci). Bu yüzden ilk bakıştan sonra yalnızca
    değişen ve durulmuş kareler okunur: önceki görüntüyle karşılaştırılır, oynayıp duran yerler
    (video, imleç) atlanır. Kendi iş parçacığında kullanılır.

    Ekran görüntüsü (4480x1445'te 13 MB) yalnızca bakarken durur. Önceki görüntü, karşılaştırma için
    kare kare sıkıştırılıp saklanır (genelde birkaç MB; videodaki kareler ham durur)."""
    TILE_W, TILE_H = 256, 32
    MARGIN_X, MARGIN_Y = 128, 24          # kelime kare sınırında bölünmesin
    NOISY = 3                             # üst üste bu kadar kez değişen kare "oynuyor" sayılır

    def __init__(self):
        from winrt.windows.media.ocr import OcrEngine
        self.engine = OcrEngine.try_create_from_user_profile_languages()
        if not self.engine:
            raise OSError("Windows'ta yazı tanıma dili kurulu değil")
        self.max_side = OcrEngine.max_image_dimension
        self.screen = None                # (x, y, genişlik, yükseklik): sanal masaüstü
        self.page = None                  # bakarken: o anki görüntü (dc, bitmap, adres)
        self.reset()

    def reset(self):
        self.boxes, self.streak, self.pending, self.masks, self.first = [], {}, set(), [], True
        self.sums, self.tiles = {}, {}    # önceki görüntü: satır → özet, kare → (özet, pikseller, sıkıştırılmış mı)

    def close(self):
        self.screen = None
        self.reset()

    def _open(self):
        screen = tuple(U32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        if screen == self.screen:
            return
        self.close()                      # ilk kez ya da monitör düzeni değişti
        self.screen = screen
        self.stride = (screen[2] * 2 + 3) // 4 * 4

    def _grab(self):
        x, y, w, h = self.screen
        sdc = U32.GetDC(None)
        ok = G32.BitBlt(self.page[0], 0, 0, w, h, sdc, x, y, SRCCOPY)
        U32.ReleaseDC(None, sdc)
        if not ok:
            raise OSError("ekran görüntüsü alınamadı")

    def _changed(self, masks):
        """Önceki görüntüden farklı kareler: {(satır, sütun), ...}; yeni görüntüyü saklar.
        masks: kendi pencerelerimiz; onların altı ve az önce durdukları yer değişmemiş sayılır."""
        from PIL import Image, ImageChops
        x, y, w, h = self.screen
        st, tw, out = self.stride, self.TILE_W * 2, set()             # piksel başına 2 bayt
        for l, t, r, b in masks:
            G32.PatBlt(self.page[0], l - x, t - y, r - l, b - t, BLACKNESS)
        G32.GdiFlush()
        own = [((l - x) * 2, t - y, (r - x) * 2, b - y) for l, t, r, b in self.masks + masks]
        for row, top in enumerate(range(0, h, self.TILE_H)):
            lines = min(self.TILE_H, h - top)
            strip = (ctypes.c_char * (lines * st)).from_address(self.page[2] + top * st)
            crc = zlib.crc32(strip)
            if self.sums.get(row) == crc:
                continue                  # şerit baştan sona aynı
            self.sums[row] = crc
            strip = Image.frombuffer("L", (st, lines), strip, "raw", "L", 0, 1)
            for col, left in enumerate(range(0, w * 2, tw)):
                size = min(tw, st - left), lines
                new = strip.crop((left, 0, left + size[0], lines)).tobytes()
                crc, old = zlib.crc32(new), self.tiles.get((row, col))
                if old and old[0] == crc:
                    continue
                # oynayan ve zaten iyi sıkışmayan kare (video) durulana dek ham kalır: boşuna uğraşma
                raw = old and self.streak.get((row, col), 0) >= 2 and len(old[1]) > len(new) // 2
                self.tiles[row, col] = crc, new if raw else zlib.compress(new, 1), not raw
                if not old:
                    continue              # ilk bakış
                over = [(l - left, t - top, r - left, b - top) for l, t, r, b in own
                        if l < left + size[0] and r > left and t < top + lines and b > top]
                if over:                  # kendi penceremiz buradaydı ya da burada: onun dışında fark var mı
                    pair = [Image.frombytes("L", size, p) for p in (zlib.decompress(old[1]) if old[2] else old[1], new)]
                    for box in over:
                        for img in pair:
                            img.paste(0, box)
                    if not ImageChops.difference(*pair).getbbox():
                        continue
                out.add((row, col))
        self.masks = masks
        return out

    def _regions(self, tiles):
        """Yan yana kareleri tek dikdörtgende toplar (pay eklenmiş hâliyle): [(l, t, r, b), ...]."""
        _, _, w, h = self.screen
        left, out = set(tiles), []
        while left:
            group, todo = [], [left.pop()]
            while todo:
                r, c = todo.pop()
                group.append((r, c))
                for n in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                    if n in left:
                        left.remove(n)
                        todo.append(n)
            rows, cols = [g[0] for g in group], [g[1] for g in group]
            out.append((max(0, min(cols) * self.TILE_W - self.MARGIN_X), max(0, min(rows) * self.TILE_H - self.MARGIN_Y),
                        min(w, (max(cols) + 1) * self.TILE_W + self.MARGIN_X),
                        min(h, (max(rows) + 1) * self.TILE_H + self.MARGIN_Y)))
        if sum((r - l) * (b - t) for l, t, r, b in out) > w * h * 0.6:
            return [(0, 0, w, h)]         # çoğu değişmiş: tek seferde oku
        return out

    def _read(self, region):
        """Bölgedeki "Claude" geçen kelimelerin ekran koordinatları."""
        from PIL import Image
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter
        l, t, r, b = region
        mem = (ctypes.c_char * ((b - t) * self.stride)).from_address(self.page[2] + t * self.stride + l * 2)
        img = Image.frombytes("RGB", (r - l, b - t), mem, "raw", "BGR;15", self.stride, 1).convert("L")
        scale = min(1, self.max_side / max(img.size))
        if scale < 1:
            img = img.resize((int(img.width * scale), int(img.height * scale)))
        w = DataWriter()
        w.write_bytes(img.tobytes())
        bmp = SoftwareBitmap.create_copy_from_buffer(w.detach_buffer(), BitmapPixelFormat.GRAY8, img.width, img.height)
        ox, oy = self.screen[0] + l, self.screen[1] + t
        out = []
        for line in self.engine.recognize_async(bmp).get().lines:
            for word in line.words:
                if "claude" in word.text.lower():
                    rc = word.bounding_rect
                    out.append((int(ox + rc.x / scale), int(oy + rc.y / scale),
                                int(rc.width / scale), int(rc.height / scale)))
        return out

    def scan(self, masks=()):
        """Bir kez bakar. (kutular, yeni bir şey değişti mi) döner."""
        self._open()
        self.page = new_bitmap(self.screen[2], self.screen[3] + 1, 16)     # +1 satır: _read son satırdan taşmasın
        try:
            self._grab()
            return self._look(list(masks))
        finally:
            free_bitmap(self.page)
            self.page = None

    def _look(self, masks):
        changed = self._changed(masks)
        if self.first:
            self.first = False
            self.boxes = self._read((0, 0, self.screen[2], self.screen[3]))
            return self.boxes, False
        ready, self.pending = self.pending - changed, changed        # durulanlar okunur
        for t in ready:
            crc, data, packed = self.tiles[t]
            if not packed:                # oynuyordu, durdu
                self.tiles[t] = crc, zlib.compress(data, 1), True
        self.streak = {t: self.streak.get(t, 0) + 1 for t in changed}
        x, y = self.screen[:2]

        def tile(b):
            return (b[1] + b[3] // 2 - y) // self.TILE_H, (b[0] + b[2] // 2 - x) // self.TILE_W
        self.boxes = [b for b in self.boxes if self.streak.get(tile(b), 0) < self.NOISY]
        for l, t, r, b in self._regions(ready):
            self.boxes = [q for q in self.boxes if not (q[0] - x >= l and q[1] - y >= t
                                                        and q[0] + q[2] - x <= r and q[1] + q[3] - y <= b)]
            self.boxes += [q for q in self._read((l, t, r, b)) if q not in self.boxes]
        return self.boxes, any(n == 1 for n in self.streak.values())


# Tarayıcı adres çubuğu "https://" kısmını gizler: "youtube.com/watch?v=..." da bağlantı sayılır.
# "not.txt" gibi dosya adları karışmasın diye: ya adresin devamı (/ ? #) olmalı ya da bilinen bir uzantı.
BARE_URL_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.([a-z]{2,24})(:\d{1,5})?([/?#]\S*)?$", re.I)
COMMON_TLDS = {"com", "net", "org", "tr", "io", "dev", "app", "co", "me", "tv", "gg", "edu", "gov",
               "info", "xyz", "ly", "be", "ai", "uk", "de", "eu", "us", "biz", "site", "online", "store"}


def as_url(text):
    """Yazı tek başına bir web adresiyse https'li hâli, değilse None."""
    t = text.strip()
    if re.match(r"^https?://\S+$", t, re.I):
        return t
    if re.match(r"www\.\S+$", t, re.I):
        return "https://" + t
    m = BARE_URL_RE.match(t)
    if m and (m.group(4) or m.group(2).lower() in COMMON_TLDS):
        return "https://" + t
    return None


def split_links(text):
    """Yazıyı parçalara böler: [(parça, adres ya da None)]. Mesajlardaki bağlantılar tıklanabilir olsun diye;
    sondaki noktalama ve çevreleyen parantez/tırnak bağlantıya dahil edilmez."""
    out, pos = [], 0
    for m in re.finditer(r"\S+", text):
        tok = m.group()
        lead = len(tok) - len(tok.lstrip("([{\"'«"))
        core = tok[lead:].rstrip(".,;:!?)]}\"'»")
        url = as_url(core) if core else None
        if url:
            start = m.start() + lead
            out += [(text[pos:start], None), (core, url)]
            pos = start + len(core)
    out.append((text[pos:], None))
    return [(t, u) for t, u in out if t]


def host_of(url):
    """Adresteki sunucu adı; ayrıştırılamayan adreste ("https://[abc") boş."""
    try:
        return urllib.parse.urlparse(url).netloc.replace("www.", "")
    except ValueError:
        return ""


def text_to_file(text):
    """Sürüklenen yazıdan dosya: tek satırlık bağlantıysa .url (çift tıkla tarayıcıda açılır), değilse .txt."""
    text = text.strip()
    tmp = tempfile.mkdtemp(prefix="maskot_out_")
    urls = re.findall(r"https?://[^\s\"'<>]+", text, re.I)
    if as_url(text):
        url = as_url(text)
    elif len(urls) == 1 and all(len(l) < 200 for l in text.replace(urls[0], "").splitlines()):
        url = urls[0]                                 # "başlık + adres" gibi: yine bağlantı
    else:
        url = None
    if url:
        host = host_of(url) or "baglanti"
        path = os.path.join(tmp, re.sub(r"[^\w.-]", "_", host)[:60] + ".url")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"[InternetShortcut]\nURL={url}\n")
    else:
        words = re.sub(r"[^\w\s-]", "", text.split("\n")[0], flags=re.U).split()[:5]
        name = ("-".join(words)[:40] or "not") + ".txt"
        path = os.path.join(tmp, name)
        with open(path, "w", encoding="utf-8-sig") as f:              # BOM: Not Defteri Türkçeyi doğru göstersin
            f.write(text)
    MADE_FILES.add(path)
    return path


def url_of(path):
    """.url kısayolundaki http(s) adresi; değilse None. Sadece web adresleri açılır (dosya:// vb. asla)."""
    if not path.lower().endswith(".url") or not os.path.isfile(path) or os.path.getsize(path) > 64 * 1024:
        return None
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                if line.strip().lower().startswith("url="):
                    url = line.strip()[4:].strip()
                    return url if re.match(r"^https?://[^\s\"']+$", url, re.I) else None
    except OSError:
        pass
    return None


# ---------------------------------------------------------------- sesler
# Küçük 8-bit sesler program içinde üretilir (ses dosyası gerekmez); kısık sesle çalar.
SOUNDS = {                 # ad → [(başlangıç Hz, bitiş Hz, ms), ...]
    "yut": [(520, 170, 150)],
    "firlat": [(260, 950, 200)],
    "geldi": [(660, 660, 80), (990, 990, 150)],
    "mesaj": [(880, 880, 100), (1320, 1320, 200)],
    "zipla": [(240, 720, 130)],
}
SOUND_VOLUME = 0.22
SOUND_DIR = os.path.join(tempfile.gettempdir(), "maskot_sesler_1")
try:
    import winsound
except ImportError:
    winsound = None


def sound_path(name):
    """Sesi gerekirse .wav olarak üretir, yolunu döner."""
    import struct
    import wave
    path = os.path.join(SOUND_DIR, name + ".wav")
    if os.path.exists(path):
        return path
    os.makedirs(SOUND_DIR, exist_ok=True)
    rate, data, phase = 22050, bytearray(), 0.0
    for f0, f1, ms in SOUNDS[name]:
        n = int(rate * ms / 1000)
        for i in range(n):
            t = i / n
            phase += 2 * math.pi * (f0 + (f1 - f0) * t) / rate
            env = min(1.0, i / (rate * 0.004)) * (1 - t) ** 1.4      # yumuşak başla, sön
            s = (math.sin(phase) + 0.35 * math.copysign(1, math.sin(phase))) / 1.35
            data += struct.pack("<h", int(SOUND_VOLUME * env * s * 32767))
    tmp = path + f".{os.getpid()}.tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(data))
    os.replace(tmp, path)
    return path


def play_sound(name):
    if not winsound or name not in SOUNDS:
        return
    try:
        winsound.PlaySound(sound_path(name), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except (OSError, RuntimeError):
        pass


# ---------------------------------------------------------------- yardımcılar
def load_config(path):
    cfg = {}
    if os.path.exists(path):
        try:
            for wait in (0.2, 0.5, 1, 0):         # açılışta virüs tarayıcısı ya da yedekleme dosyayı bir an tutabilir
                try:
                    with open(path, encoding="utf-8-sig") as f:   # -sig: Not Defteri'nin BOM'u sorun olmasın
                        cfg = json.load(f)
                    break
                except OSError:
                    if not wait:                  # boş ayarla açılıp kişilerin üstüne yazma
                        raise
                    time.sleep(wait)
            if not isinstance(cfg, dict):
                raise ValueError("ayar dosyası bir nesne değil")
        except ValueError as e:               # bozuk dosya: program açılsın, eskisi kenarda dursun
            print("ayar dosyası bozuk:", e, file=sys.stderr)
            shutil.copy2(path, f"{path}.bozuk-{int(time.time())}")
            cfg = {}
    if type(cfg.get("port")) is not int or not 0 < cfg["port"] < 65536:
        cfg["port"] = DEFAULT_PORT
    items = cfg.get("contacts")           # [{"name": "Ali", "addr": "192.168.1.20:5050"}]
    cfg["contacts"] = [c for c in (items if isinstance(items, list) else [])
                       if isinstance(c, dict) and isinstance(c.get("name"), str) and c["name"]
                       and (isinstance(c.get("addr"), str) or isinstance(c.get("cloud"), str))]
    cfg.setdefault("right", None)         # sağa atınca giden kişinin adı
    cfg.setdefault("left", None)
    for key, value in (("bubble", False),        # "yeni proje" baloncuğu kendiliğinden çıksın mı (varsayılan: hayır)
                       ("claude_jump", True),    # ekranda "Claude" yazısı çıkınca üstüne zıplasın mı
                       ("open_links", True),     # gelen bağlantılar tarayıcıda kendiliğinden açılsın mı
                       ("sounds", True),         # küçük sesler (kısık)
                       ("autostart", True)):     # Windows açılınca kendiliğinden başlasın
        if type(cfg.get(key)) is not bool:       # eksik ya da bozuk: yoksa Ayarlar penceresi açılmaz
            cfg[key] = value
    cfg["own_hat_send"] = cfg.get("own_hat_send") is True      # kendi çizdiğim aksesuar arkadaşlarımın ekranında da görünsün
    if not valid_color(cfg.get("color")):  # hazır renk adı ya da "#rrggbb"
        cfg["color"] = DEFAULT_COLOR
    cfg["colors"] = clean_colors(cfg.get("colors"))   # kaydedilmiş özel renkler
    if cfg["color"] not in PALETTES:       # tek özel renk tutan eski sürümden: listeye al
        cfg["color"] = cfg["color"].lower()
        if cfg["color"] not in cfg["colors"]:
            cfg["colors"] = [cfg["color"]] + cfg["colors"][:CUSTOM_COLORS_MAX - 1]
    if not isinstance(cfg.get("size"), str) or cfg["size"] not in SIZES:
        cfg["size"] = DEFAULT_SIZE        # maskotların bu ekrandaki boyutu
    if not isinstance(cfg.get("hat"), str) or cfg["hat"] not in HATS:
        cfg["hat"] = DEFAULT_HAT
    if not isinstance(cfg.get("name"), str):
        cfg["name"] = ""                  # maskotun adı
    log = cfg.get("msg_log")              # son mesajlar: {"dir": "in"/"out", "who", "text", "t", "ok"}
    cfg["msg_log"] = [e for e in log if isinstance(e, dict)] if isinstance(log, list) else []
    clean_extras(cfg)
    changed = False
    if not isinstance(cfg.get("id"), str) or not cfg["id"]:        # bu kurulumun maskotunu tanımak için
        cfg["id"] = uuid.uuid4().hex
        changed = True
    if not isinstance(cfg.get("cloud_id"), str) or not cfg["cloud_id"]:
        # sunucudaki kimliğim. Eskiden "id" ile aynıydı: "id" her maskotla (owner) gider, hiç internete çıkmamış birininki
        # sunucuda başkası tarafından sahiplenilebilirdi. Eski kurulumun kimliği (ve eşleşmeleri) değişmez.
        cfg["cloud_id"] = uuid.uuid4().hex if changed else cfg["id"]
        changed = True
    if not isinstance(cfg.get("token"), str) or not cfg["token"]:  # sunucuda bu kurulumun gizli anahtarı (paylaşılmaz)
        cfg["token"] = uuid.uuid4().hex + uuid.uuid4().hex
        changed = True
    if not isinstance(cfg.get("unpair_todo"), list):
        cfg["unpair_todo"] = []           # silinmiş ama sunucuya henüz bildirilememiş eşleşmeler
    if changed:
        save_config(path, cfg)
    return cfg


LOOKUP_LIMIT = 6           # sn: tanınmayan IP için makine adları en çok bu kadar aranır
UNSAVED = {}               # yazılamayan ayarlar: yol → ayar (döngü yeniden dener)


def save_config(path, cfg, waits=(0.05, 0.2, 0)):
    # önce geçici dosyaya yaz, sonra tek hamlede değiştir: kaydederken elektrik
    # gitse bile eski ayarlar (IP'ler) bozulmaz
    # Kaydedilemezse (disk dolu, dosya kilitli) False döner; o anki iş (gelen maskot, mesaj) yarıda kalmaz.
    tmp = path + ".tmp"
    for wait in waits:
        try:
            with open(tmp, "w", encoding="utf-8", errors="replace") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
            UNSAVED.pop(path, None)
            return True
        except OSError as e:                  # virüs tarayıcısı dosyayı bir an tutmuş olabilir
            error = e
            time.sleep(wait)
    print("ayarlar kaydedilemedi:", error, file=sys.stderr)
    UNSAVED[path] = cfg
    return False


def retry_save():
    """Yazılamamış ayar varsa bir kez daha dener."""
    for path, cfg in list(UNSAVED.items()):
        save_config(path, cfg, (0,))


def own_hats_dir(cfg_path):
    return os.path.join(os.path.dirname(os.path.abspath(cfg_path)), "aksesuarlar")


def default_config_path():
    """Ayarlar exe'nin yanında değil, %APPDATA%\\AgMaskotu içinde durur: yeni sürüm exe'yi
    nereye koyarsan koy aynı ayarları (kişiler, IP'ler, renk) bulur. 0.2'de ayarlar exe'nin
    yanındaydı; burada henüz ayar yoksa oradan bir kez kopyalanır."""
    folder = os.path.join(os.environ.get("APPDATA") or APP_DIR, "AgMaskotu")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "config.json")
    if not os.path.exists(path):
        old = find_old_config()
        if old:
            shutil.copy2(old, path)   # kopya: eski sürüm exe de çalışmaya devam etsin
    return path


def find_old_config():
    """0.2'nin exe yanına bıraktığı ayarı arar: exe klasörü, üst klasörü, İndirilenler,
    Masaüstü, Belgeler ve bunların içindeki adı 'maskot' geçen klasörler. En yenisini seçer."""
    home = os.path.expanduser("~")
    roots = [APP_DIR, os.path.dirname(APP_DIR), downloads_dir(),
             os.path.join(home, "Desktop"), os.path.join(home, "Documents")]
    folders = []
    for r in roots:
        folders.append(r)
        try:
            folders += [e.path for e in os.scandir(r) if e.is_dir() and "maskot" in e.name.lower()]
        except OSError:
            pass
    found = []
    for f in dict.fromkeys(folders):              # tekrarları at, sırayı koru
        p = os.path.join(f, "config.json")
        try:
            with open(p, encoding="utf-8-sig") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and "contacts" in data and "id" in data:
                found.append((os.path.getmtime(p), p))
        except (OSError, ValueError):
            pass
    return max(found)[1] if found else None


def parse_addr(text, default_port=DEFAULT_PORT):
    text = text.strip()
    if ":" in text:
        host, port = text.rsplit(":", 1)
        return host.strip(), int(port)
    return text, default_port


def valid_addr(text):
    """Kişi formundaki adres: IPv4 ya da makine adı, isteğe bağlı port."""
    try:
        host, port = parse_addr(text)
    except ValueError:
        return False
    if re.fullmatch(r"[\d.]+", host):
        parts = host.split(".")
        ok = len(parts) == 4 and all(p and int(p) < 256 for p in parts)
    else:
        ok = len(host) < 254 and re.fullmatch(r"[\w-]{1,63}(\.[\w-]{1,63})*", host)
    return bool(ok) and 0 < port < 65536


def peer_addr(contact):
    """Kişinin aynı ağdaki adresi (ip, port); yoksa ya da bozuksa (elle düzenlenmiş ayar) None."""
    try:
        return parse_addr(contact["addr"]) if contact.get("addr") else None
    except (ValueError, AttributeError):
        return None


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # paket gönderilmez, sadece arayüz seçilir
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                ("r", ctypes.c_long), ("b", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]


# Kendi DLL nesnelerimiz: ctypes.windll'inkiler bütün kütüphanelerle ortaktır, imza ayarları karışabilir
U32, G32, K32, WINMM = (ctypes.WinDLL(n) for n in ("user32", "gdi32", "kernel32", "winmm"))
_P, _I, _U = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint
SRCCOPY, BLACKNESS = 0x00CC0020, 0x00000042


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPels", ctypes.c_int32), ("biYPels", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint32)]


ENUM_PROC = ctypes.WINFUNCTYPE(ctypes.c_int, _P, _P)
for _dll, _name, _res, _args in (
        (U32, "GetDC", _P, [_P]), (U32, "ReleaseDC", _I, [_P, _P]),
        (U32, "GetWindowLongPtrW", ctypes.c_ssize_t, [_P, _I]),
        (U32, "SetWindowLongPtrW", ctypes.c_ssize_t, [_P, _I, ctypes.c_ssize_t]),
        (U32, "UpdateLayeredWindow", _I, [_P, _P, _P, _P, _P, _P, ctypes.c_uint32, _P, ctypes.c_uint32]),
        (U32, "EnumWindows", _I, [ENUM_PROC, _P]), (U32, "IsWindowVisible", _I, [_P]),
        (U32, "GetWindowThreadProcessId", ctypes.c_uint32, [_P, _P]), (U32, "GetWindowRect", _I, [_P, _P]),
        (U32, "OpenInputDesktop", _P, [ctypes.c_uint32, _I, ctypes.c_uint32]), (U32, "CloseDesktop", _I, [_P]),
        (G32, "CreateCompatibleDC", _P, [_P]), (G32, "DeleteDC", _I, [_P]), (G32, "DeleteObject", _I, [_P]),
        (G32, "SelectObject", _P, [_P, _P]), (G32, "CreateDIBSection", _P, [_P, _P, _U, _P, _P, ctypes.c_uint32]),
        (G32, "BitBlt", _I, [_P, _I, _I, _I, _I, _P, _I, _I, ctypes.c_uint32]),
        (G32, "PatBlt", _I, [_P, _I, _I, _I, _I, ctypes.c_uint32]),
        (K32, "GetTickCount", ctypes.c_uint32, [])):
    _fn = getattr(_dll, _name)
    _fn.restype, _fn.argtypes = _res, _args


def new_bitmap(w, h, bits):
    """Belleğine doğrudan yazılabilen/okunabilen resim: (dc, bitmap, piksellerin adresi)."""
    dc = G32.CreateCompatibleDC(None)
    head = BITMAPINFOHEADER(40, w, -h, 1, bits, 0, 0, 0, 0, 0, 0)       # eksi yükseklik: üst satır başta
    addr = ctypes.c_void_p()
    bmp = G32.CreateDIBSection(None, ctypes.byref(head), 0, ctypes.byref(addr), None, 0)
    if not dc or not bmp:
        G32.DeleteDC(dc)
        raise OSError("resim belleği açılamadı")
    G32.SelectObject(dc, bmp)
    return dc, bmp, addr.value


def free_bitmap(bitmap):
    G32.DeleteDC(bitmap[0])
    G32.DeleteObject(bitmap[1])


def own_window_rects(skip=()):
    """Bu programın ekranda görünen pencereleri: [(l, t, r, b), ...] (her iş parçacığından çağrılabilir)."""
    out, pid, me = [], ctypes.c_uint32(), os.getpid()

    def cb(hwnd, _):
        U32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == me and hwnd not in skip and U32.IsWindowVisible(hwnd):
            r = RECT()
            U32.GetWindowRect(hwnd, ctypes.byref(r))
            if r.r > r.l and r.b > r.t:
                out.append((r.l, r.t, r.r, r.b))
        return 1
    U32.EnumWindows(ENUM_PROC(cb), None)
    return out


def input_idle():
    """Klavye ya da fareye en son kaç saniye önce dokunuldu."""
    i = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not U32.GetLastInputInfo(ctypes.byref(i)):
        return 0
    return ((K32.GetTickCount() - i.dwTime) & 0xFFFFFFFF) / 1000


def screen_locked():
    """Oturum kilitli mi (ya da yönetici onayı ekranı mı açık)? O sırada ekranı kimse görmez."""
    d = U32.OpenInputDesktop(0, 0, 0x0100)
    if d:
        U32.CloseDesktop(d)
    return not d


_BGRA = {}


def bgra(color):
    """"#rrggbb" → pencere resmindeki 4 bayt (tam opak)."""
    px = _BGRA.get(color)
    if px is None:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        px = _BGRA[color] = bytes((b, g, r, 255))
    return px


def paint(buf, w, h, rects):
    """rects: (x0, y0, x1, y1, 4 bayt renk). Taşan kısım kırpılır; komşu dikdörtgenler arasında boşluk kalmaz."""
    stride = w * 4
    for x0, y0, x1, y1, px in rects:
        x0, y0 = max(0, int(x0 + 0.5)), max(0, int(y0 + 0.5))
        x1, y1 = min(w, int(x1 + 0.5)), min(h, int(y1 + 0.5))
        if x1 > x0:
            row = px * (x1 - x0)
            n = len(row)
            for o in range(y0 * stride + x0 * 4, y1 * stride, stride):
                buf[o:o + n] = row
    return buf


class Layer:
    """Bir Tk penceresini piksel piksel saydam yapar. Resim ve konum Windows'a tek çağrıda verilir
    (UpdateLayeredWindow): Tk'nın pencere taşımasından kat kat ucuzdur. Tamamen saydam yer tıklamayı
    alttaki uygulamaya geçirir; fare olayları ve sürükle-bırak Tk'da çalışmaya devam eder.

    slack: pencerenin resimden iki yana fazlalığı. Yana doğru küçük adımlarda pencere yerinde durur,
    resim içinde kayar; pencere taşımak resim göstermekten pahalıdır."""

    def __init__(self, win, w, h, slack=0):
        self.win, self.hwnd, self.slack, self.small, self.wide = win, None, slack, None, None
        self.pos, self.src = POINT(), POINT(0, 0)
        self.blend = (ctypes.c_ubyte * 4)(0, 0, 255, 1)        # AC_SRC_OVER, tam opaklık, piksel saydamlığı
        self.resize(w, h)

    def resize(self, w, h):
        self.free()
        self.w, self.h, self.size = w, h, POINT(w + 2 * self.slack, h)
        self.small = new_bitmap(w, h, 32)                       # resmin kendisi
        self.wide = new_bitmap(w + 4 * self.slack, h, 32) if self.slack else self.small   # ortasında resim
        self.at = None
        self.win.geometry(f"{self.size.x}x{h}")
        self.win.update_idletasks()
        self.hwnd = None

    def free(self):
        for bitmap in {self.small, self.wide} - {None}:
            free_bitmap(bitmap)
        self.small = self.wide = None

    def show(self, x, y, image=None):
        """Resmin sol üstünü (x, y)'ye koyar; image verilirse (w*h*4 bayt) resmi de değiştirir."""
        if image is not None:
            ctypes.memmove(self.small[2], (ctypes.c_char * len(image)).from_buffer(image), len(image))
            if self.slack:
                G32.BitBlt(self.wide[0], 2 * self.slack, 0, self.w, self.h, self.small[0], 0, 0, SRCCOPY)
        room, by = 2 * self.slack, ctypes.byref
        off = x - self.pos.x                                    # resmin pencere içindeki yeri
        if self.at is None or y != self.pos.y or not 0 <= off <= room:
            right = self.at is None or x >= self.at             # gittiği yöne doğru yer aç
            off = 0 if right else room
            self.pos.x, self.pos.y = x - off, y
        self.at, self.src.x = x, room - off
        for _ in range(2):
            if self.hwnd is None:
                self.hwnd = int(self.win.frame(), 16)
                style = U32.GetWindowLongPtrW(self.hwnd, -20)
                U32.SetWindowLongPtrW(self.hwnd, -20, style | 0x80000)               # WS_EX_LAYERED
            if U32.UpdateLayeredWindow(self.hwnd, None, by(self.pos), by(self.size), self.wide[0], by(self.src),
                                       0, self.blend, 2):
                return
            self.hwnd = None              # Tk pencereyi yeniden oluşturmuş olabilir: bir kez daha dene


def work_area():
    r = RECT()
    ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0)
    return r.l, r.t, r.r, r.b


def monitors():
    """Her monitörün çalışma alanı (görev çubuğu hariç), soldan sağa: [(l, t, r, b), ...]."""
    out = []
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                ctypes.POINTER(RECT), ctypes.c_void_p)

    def cb(hmon, hdc, rc, data):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if ctypes.windll.user32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(mi)):
            w = mi.rcWork
            out.append((w.l, w.t, w.r, w.b))
        return 1
    try:
        ctypes.windll.user32.EnumDisplayMonitors(None, None, proc_t(cb), None)
    except Exception:
        pass
    return sorted(out) or [work_area()]


def fullscreen_active():
    """Önde tam ekran bir pencere var mı (oyun, tam ekran video, F11, sunum)?
    1) Windows'un kendi bildirimi: tam ekran uygulama / Direct3D tam ekran / sunum modu.
    2) Öndeki pencere bulunduğu ekranın tamamını kaplıyor ve "büyütülmüş" değil
       (büyütülmüş pencere görev çubuğunu kapatmaz, o tam ekran sayılmaz)."""
    try:
        u = ctypes.windll.user32
        state = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 \
                and state.value in (2, 3, 4):   # QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE
            return True
        hwnd = u.GetForegroundWindow()
        if not hwnd or u.IsZoomed(hwnd) or u.IsIconic(hwnd):
            return False
        pid = ctypes.c_ulong()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False                        # kendi pencerelerimiz
        cls = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(hwnd, cls, 64)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False                        # masaüstü ve görev çubuğu
        wr = RECT()
        u.GetWindowRect(hwnd, ctypes.byref(wr))
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        u.MonitorFromWindow.restype = ctypes.c_void_p
        mon = u.MonitorFromWindow(hwnd, 2)      # MONITOR_DEFAULTTONEAREST
        if not u.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        return wr.l <= m.l and wr.t <= m.t and wr.r >= m.r and wr.b >= m.b
    except Exception:
        return False


def downloads_dir():
    """Windows'un gerçek İndirilenler klasörü (taşınmış olsa bile)."""
    try:
        class GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16),
                        ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]
        g = GUID(0x374DE290, 0x123F, 0x4565,
                 (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        p = ctypes.c_wchar_p()
        ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p))
        path = p.value
        ctypes.windll.ole32.CoTaskMemFree(p)
        if path:
            return path
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


def unique_path(folder, name):
    """Var olan dosyanın üzerine yazmamak için 'ad (1).uzantı' gibi yeni ad bulur."""
    base, ext = os.path.splitext(name)
    path, i = os.path.join(folder, name), 1
    while os.path.exists(path):
        path = os.path.join(folder, f"{base} ({i}){ext}")
        i += 1
    return path


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def ask(parent, title, text, yes, no):
    """Onay penceresi; düğme yazıları özel ("Sil" / "Vazgeç" gibi). Evet → True."""
    d = tk.Toplevel(parent)
    d.withdraw()                                  # yeri belli olunca görünsün; yoksa Windows bazen köşede bırakıyor
    d.title(title)
    d.attributes("-topmost", True)
    d.resizable(False, False)
    result = {"v": False}
    before = focus_of(parent) if parent.winfo_viewable() else None
    tk.Label(d, text=text, justify="left", padx=18, pady=14, wraplength=360).pack()
    row = tk.Frame(d, padx=12, pady=10)
    row.pack(fill="x")

    def done(v):
        result["v"] = v
        d.destroy()
    stay = enter_presses(tk.Button(row, text=no, width=14, command=lambda: done(False)))
    stay.pack(side="right", padx=4)
    enter_presses(tk.Button(row, text=yes, width=14, command=lambda: done(True))).pack(side="right", padx=4)
    named(stay, hint=text)                       # odak burada açılır: ekran okuyucu soruyu da okusun
    d.bind("<Escape>", lambda e: done(False))
    d.protocol("WM_DELETE_WINDOW", lambda: done(False))
    d.update_idletasks()
    d.geometry(f"+{(d.winfo_screenwidth() - d.winfo_reqwidth()) // 2}"
               f"+{(d.winfo_screenheight() - d.winfo_reqheight()) // 2}")
    d.deiconify()
    d.grab_set()
    access().watch(d)
    d.focus_force()
    stay.focus_set()                             # Enter yanlışlıkla silmesin: odak güvenli düğmede
    parent.wait_window(d)
    if before and before.winfo_exists():         # klavyeyle gezen kaldığı yerden sürdürsün
        before.focus_set()
    return result["v"]


AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "AgMaskotu"


def set_autostart(on):
    """Windows açılınca başlatma: kullanıcının Run anahtarına exe'nin yolunu yazar ya da siler.
    Sadece exe'de (python ile çalışırken kayda dokunmaz). Yönetici izni gerekmez."""
    if not getattr(sys, "frozen", False):
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
            if on:
                winreg.SetValueEx(k, AUTOSTART_NAME, 0, winreg.REG_SZ, f'"{sys.executable}"')
            else:
                try:
                    winreg.DeleteValue(k, AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
    except OSError as e:
        print("otomatik başlatma ayarlanamadı:", e, file=sys.stderr)


def version_tuple(text):
    """"v0.10" → (0, 10): sürümleri sayı olarak karşılaştırmak için ("0.8.8.0" ve "0.8.8-1", 0.8.8 sayılır)."""
    m = re.match(r"\s*v?(\d+(?:\.\d+)*)", str(text), re.I)
    parts = [int(p) for p in m.group(1).split(".")] if m else [0]
    while len(parts) > 1 and not parts[-1]:
        parts.pop()
    return tuple(parts)


def fetch_latest_release():
    """GitHub'daki son sürümün bilgisi: {"version", "notes", "url", "size"} (exe eki yoksa url None)."""
    import urllib.request
    req = urllib.request.Request(
        f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest",
        headers={"User-Agent": "AgMaskotu-Updater", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:                 # repo gizliyken sürümler dışarıdan görünmez
            raise OSError("Sürüm sayfası şu an gizli; güncellemeler otomatik gelmez.") from None
        raise
    asset = next((a for a in data.get("assets", [])
                  if str(a.get("name", "")).lower() == UPDATE_ASSET), None)
    return {"version": str(data.get("tag_name", "")).lstrip("vV"),
            "notes": (data.get("body") or "").strip(),
            "url": asset.get("browser_download_url") if asset else None,
            "size": int(asset.get("size", 0)) if asset else 0}


def download(url, dest, expected_size):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "AgMaskotu-Updater"})
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as out:
        shutil.copyfileobj(r, out, 65536)
    if expected_size and os.path.getsize(dest) != expected_size:
        raise OSError("indirilen dosya eksik")
    with open(dest, "rb") as f:
        if f.read(2) != b"MZ":
            raise OSError("indirilen dosya bir program değil")


def sprite_window(root, rows, colors, scale):
    """Şeffaf, kenarlıksız, hep üstte küçük bir piksel resim penceresi."""
    w = tk.Toplevel(root)
    w.overrideredirect(True)
    w.attributes("-topmost", True)
    w.attributes("-transparentcolor", TRANSPARENT)
    width, height = len(rows[0]) * scale, len(rows) * scale
    c = tk.Canvas(w, width=width, height=height, bg=TRANSPARENT, highlightthickness=0)
    c.pack()
    for r, line in enumerate(rows):
        for col, ch in enumerate(line):
            if ch in colors:
                c.create_rectangle(col * scale, r * scale, (col + 1) * scale, (r + 1) * scale,
                                   fill=colors[ch], width=0)
    return w, c, width, height


# ---------------------------------------------------------------- ağ
def read_line(conn, limit, seconds):
    """(satır, artan baytlar). Süre toplamdır: damla damla gönderen bekletemez. Satır bitmediyse satır boştur."""
    end, buf = time.time() + seconds, bytearray()
    while len(buf) < limit:
        left = end - time.time()
        if left <= 0:
            break
        conn.settimeout(left)
        chunk = conn.recv(65536)
        if not chunk:
            break
        at = chunk.find(b"\n")
        if at >= 0:
            return bytes(buf + chunk[:at + 1]), chunk[at + 1:]
        buf += chunk
    return b"", b""


def without_private(msg):
    """"_" ile başlayan alanları program kendisi ekler (_home, _paths...); ağdan geleni sayılmaz."""
    return {k: v for k, v in msg.items() if not k.startswith("_")}


class Network:
    """Hem sunucu (gelen maskotları dinler) hem istemci (maskot gönderir)."""

    def __init__(self, port, inbox, accept_from):
        self.port = port
        self.inbox = inbox                # ana iş parçacığına giden mesajlar
        self.accept_from = accept_from    # (ip, port) → kişi adı ya da None
        self.peers = {"left": None, "right": None}
        self.online = {"left": False, "right": False}
        self.peer_version = {}            # (host, port) → "0.3" gibi; eskiyse "≤0.2"
        self.names = {}                   # makine adı → son görülen IP ("ali-pc" gibi eklenen kişiler)
        self.calls, self.lock = {}, threading.Lock()      # açık gelen bağlantılar: ip → sayı
        threading.Thread(target=self._serve, daemon=True).start()
        threading.Thread(target=self._ping_loop, daemon=True).start()

    # --- alma
    def _serve(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        for attempt in range(15):   # güncellemeden sonra eski kopya portu bırakana dek bekle
            try:
                srv.bind(("0.0.0.0", self.port))
                break
            except OSError as e:
                if attempt == 14:
                    self.inbox.put({"type": "_error", "text": f"Port {self.port} açılamadı: {e}"})
                    return
                time.sleep(1)
        srv.listen()
        while True:
            try:
                conn, addr = srv.accept()
            except OSError:                  # bağlantı kurulurken koptu: dinlemeye devam
                time.sleep(0.2)
                continue
            with self.lock:                  # bağlanıp susan biri program kaynaklarını bitirmesin
                full = self.calls.get(addr[0], 0) >= MAX_CALLS_IP or sum(self.calls.values()) >= MAX_CALLS
                if not full:
                    self.calls[addr[0]] = self.calls.get(addr[0], 0) + 1
            if full:
                conn.close()
                continue
            threading.Thread(target=self._answer, args=(conn, addr[0]), daemon=True).start()

    def _answer(self, conn, ip):
        try:
            self._handle(conn, ip)
        finally:
            with self.lock:
                self.calls[ip] -= 1
                if not self.calls[ip]:
                    del self.calls[ip]

    def _handle(self, conn, ip):
        tmp, folders = None, []
        with conn:
            try:
                line, rest = read_line(conn, MAX_LINE, 10)
                if not line:                      # çok uzun ya da yarım
                    return
                msg = clean(json.loads(line.decode("utf-8")))
                if not isinstance(msg, dict):
                    return
                msg = without_private(msg)
                if msg.get("type") == "ping":     # sürümümüzü bildir (eski sürümler okumaz, sorun değil)
                    conn.sendall((json.dumps({"type": "pong", "v": PROTOCOL_VERSION,
                                              "app": APP_VERSION}) + "\n").encode("utf-8"))
                    return
                if msg.get("type") == "show":     # bu bilgisayarda ikinci kez açılmaya çalışıldı
                    if ip == "127.0.0.1":
                        self.inbox.put({"type": "_show"})
                    return
                if msg.get("type") != "mascot":   # bilmediğimiz tür: yok say
                    return
                sender = self.accept_from(ip, msg.get("port"))
                if sender is None:            # tanımadığımız biri: kabul etme
                    return
                conn.settimeout(30)
                paths = []
                if msg.get("files"):
                    tmp = tempfile.mkdtemp(prefix="maskot_")
                    if sum(int(i.get("size", 0)) for i in msg["files"]) > shutil.disk_usage(tmp).free:
                        raise OSError("diskte yer yok")
                    for info in msg["files"]:
                        path = unique_path(tmp, safe_name(info.get("name", "")))
                        left = int(info.get("size", 0))
                        with open(path, "wb") as out:
                            while left > 0:
                                chunk, rest = (rest[:left], rest[left:]) if rest else (conn.recv(min(262144, left)), b"")
                                if not chunk:
                                    raise OSError("bağlantı yarıda kesildi")
                                out.write(chunk)
                                left -= len(chunk)
                        paths.append(path)
                        if info.get("folder") is True:
                            folders.append(path)
                conn.sendall(b"ok\n")
                RECEIVED_FOLDERS.update(folders)
                keep_note(tmp, folders)
                msg.update(_from=ip, _sender=sender, _paths=paths)
                self.inbox.put(msg)
            except Exception:                 # ağdan her şey gelebilir (iç içe JSON, sonsuz boyut...)
                if tmp:                       # yarıda kalan aktarımın dosyaları diskte kalmasın
                    shutil.rmtree(tmp, ignore_errors=True)

    # --- gönderme
    @staticmethod
    def send_direct(addr, msg, paths, connect_timeout=3, token=None):
        """Aynı ağdaki maskota doğrudan TCP ile gönder (eski yol). Alındıysa True."""
        try:
            msg = dict(msg, files=file_infos(paths))
            with socket.create_connection(addr, timeout=connect_timeout) as s:
                s.settimeout(30)
                s.sendall((json.dumps(msg) + "\n").encode("utf-8"))
                for p in paths:
                    with open(p, "rb") as fh:
                        while chunk := fh.read(256 * 1024):
                            add_progress(token, len(chunk))      # vazgeçildiyse son parça gitmeden dursun
                            s.sendall(chunk)
                return read_line(s, 16, 30)[0].strip() == b"ok"
        except (OSError, ValueError):            # ValueError: port 65535'ten büyük, bozuk makine adı
            return False

    def send_mascot(self, addr, msg, paths, token):
        def run():
            try:
                ok = self.send_direct(addr, msg, paths, token=token)
            except Exception as e:               # ne olursa olsun maskot geri gelsin
                print("gönderilemedi:", repr(e), file=sys.stderr)
                ok = False
            why = None if ok else STOP_WHY if token in STOPPED else unreadable(paths)
            self.inbox.put({"type": "_sent", "token": token, "ok": ok, "why": why})
        threading.Thread(target=run, daemon=True).start()

    def _ping_loop(self):
        while True:
            for side in ("left", "right"):
                addr = self.peers[side]
                if not addr:
                    self.online[side] = False
                    continue
                try:
                    with socket.create_connection(addr, timeout=1) as s:
                        s.sendall(b'{"type": "ping"}\n')
                        self.online[side] = True
                        self.names[addr[0]] = s.getpeername()[0]
                        try:                      # yeni sürümler pong döner, eskiler kapatır
                            reply = json.loads(read_line(s, 4096, 1)[0] or b"{}")
                            self.peer_version[addr] = clean(str(reply.get("app") or "≤0.2"))[:20]
                        except (OSError, ValueError, AttributeError):
                            self.peer_version[addr] = "≤0.2"
                except Exception:                 # ulaşılamadı ya da adres geçersiz
                    self.online[side] = False
            for _ in range(PING_EVERY):           # yan değişirse beklemeden bak
                was = dict(self.peers)
                time.sleep(1)
                if self.peers != was:
                    break


def open_url(req, timeout):
    """Sunucumuza istek. Yönlendirme izlenmez: gizli anahtar başka bir adrese gitmesin."""
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    global _OPENER
    opener = _OPENER = _OPENER or urllib.request.build_opener(Stay)     # bir kez: her seferinde sertifikaları okumak ~150 ms
    try:
        return opener.open(req, timeout=timeout)
    except urllib.error.HTTPError:
        raise
    except OSError:
        _OPENER = None                           # ağ değişmiş olabilir: vekil sunucu ayarı yeniden okunsun
        raise


_OPENER = None


class Pace:
    """Kopan iniş yeniden denensin mi? Gönderenin beklediği süreyi aşacaksa hayır: vazgeçerdi, maskot ikiye çıkardı."""
    def __init__(self, msg, total):
        self.start, self.total = time.time(), total
        self.got = self.kept = 0      # got: inen bütün baytlar, kept: elimizde kalanlar (baştan inecekler sayılmaz)
        # 0.8.9'dan önceki gönderenler ("sid" yollamazlar) dosya boyuna bakmadan 300 sn bekler
        self.limit = CLOUD_SEND_TIMEOUT + (total / SLOW_NET if msg.get("sid") else 0) - 20

    def can_retry(self, wait):
        spent = time.time() - self.start
        return spent + wait + (self.total - self.kept) * spent / max(self.got, 1) < self.limit or spent < 30


class Cloud:
    """İnternet üzerinden eşleşme ve gönderim (IP gerekmez, farklı ağlar arasında çalışır).

    Sunucuya (server/ klasörü, Cloudflare) WebSocket ile bağlı kalır; olaylar oradan gelir.
    Arkadaş aynı ağdaysa (sunucu ikimizi aynı genel IP'den görürse) maskot yine eski yoldan,
    doğrudan gider; sunucu sadece aracı olur."""

    def __init__(self, cfg, port, inbox):
        server = cfg.get("server")
        self.url = (server if isinstance(server, str) and server else CLOUD_URL).rstrip("/")
        self.id, self.token = cfg.get("cloud_id") or cfg["id"], cfg["token"]
        self.port, self.inbox = port, inbox
        self.name = str(cfg.get("my_name") or os.environ.get("USERNAME") or socket.gethostname())[:40]
        self.connected = False
        self.version = 1              # sunucunun X-Server'ı; 3: kopan indirme kaldığı yerden sürer
        self.online = {}              # arkadaş kimliği → çevrimiçi mi
        self.lan = {}                 # aynı ağdaysak arkadaşın yerel adresi → (ip, port)
        self.waiting = {}             # msgId → [token, en geç ne zaman, toplam bayt]: karşı taraf teslim alınca "_sent" olur
        self.taken = {}               # gelen maskotlar: msgId → sonuç (None: iniyor)
        self.owed = {}                # sunucuya ulaştırılamayan onaylar: bağlanınca yeniden yollanır
        self.lock = threading.Lock()
        if websocket:
            threading.Thread(target=self._loop, daemon=True).start()

    # --- HTTP
    def headers(self):
        return {"X-Id": self.id, "X-Token": self.token, "User-Agent": f"AgMaskotu/{APP_VERSION}"}

    def request(self, method, path, body=None, data=None, length=None, timeout=20):
        """(durum kodu, JSON yanıt) döner; ağ hatasında durum 0."""
        import http.client
        import urllib.request
        h = self.headers()
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        if length is not None:
            h["Content-Type"] = "application/octet-stream"
            h["Content-Length"] = str(length)
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=h)
        try:
            with open_url(req, timeout) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, b""
            try:
                raw = e.read()
            except (OSError, http.client.HTTPException):
                pass
        except (OSError, ValueError, http.client.HTTPException) as e:      # yarım kalan yanıt OSError değildir
            return 0, {"error": f"sunucuya ulaşılamadı ({e})"}
        try:
            data = clean(json.loads(raw or b"{}"))
        except ValueError:                    # oteldeki giriş sayfası, sunucu hata sayfası...
            data = None
        if isinstance(data, dict):
            return status, data
        return (status if status >= 400 else 0), {"error": f"sunucudan beklenmeyen yanıt (HTTP {status})"}

    def post_async(self, path, body):
        threading.Thread(target=lambda: self.request("POST", path, body), daemon=True).start()

    # --- olay bağlantısı
    def _loop(self):
        import websocket
        delay = 2
        while True:
            started = time.time()
            ws = None
            try:
                lan = f"{local_ip()}:{self.port}"
                asked = time.time()
                ws = websocket.create_connection(
                    self.url.replace("http", "ws", 1) + "/ws", timeout=15,
                    header=[f"{k}: {v}" for k, v in self.headers().items()]
                    + [f"X-Name: {urllib.parse.quote(self.name)}", f"X-Lan: {lan}", "X-Proto: 2"],
                    redirect_limit=0)            # gizli anahtar başka adrese gitmesin
                self.version = int((ws.getheaders() or {}).get("x-server") or 1)
                if self.version < 2:      # 2'den beri liste ilk olay olarak gelir
                    status, r = self.request("GET", "/friends")
                    if status == 200:
                        self._event({"type": "friends", "friends": r.get("friends")}, asked)
                global _OPENER
                _OPENER = None                    # yeni ağ: vekil sunucu ayarı yeniden okunsun
                self.connected = True
                self.inbox.put({"type": "_cloud", "ev": {"type": "connected"}})
                self._settle()
                ws.settimeout(10)
                last_rx = last_ping = time.time()
                while True:
                    now = time.time()
                    if now - last_ping >= 30:       # sunucu "pong" der (nesneyi uyandırmadan)
                        if f"{local_ip()}:{self.port}" != lan:
                            raise OSError("ağ değişti")      # yeni adresimizle yeniden bağlan
                        ws.send("ping")
                        last_ping = now
                        self._settle()
                    if now - last_rx > 75:
                        raise OSError("sunucu yanıt vermiyor")
                    try:
                        text = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        continue
                    last_rx = time.time()
                    if text and text != "pong":
                        try:
                            self._event(clean(json.loads(text)), asked)
                        except Exception as e:       # bozuk tek bir olay bağlantıyı koparmasın
                            print("olay işlenemedi:", repr(e), file=sys.stderr)
            except websocket.WebSocketBadStatusException as e:
                if e.status_code == 403:             # bu kimlik sunucuda başkasının
                    self.inbox.put({"type": "_cloud", "ev": {"type": "denied"}})
            except Exception:
                pass
            finally:
                if ws:
                    try:
                        ws.close()
                    except Exception:
                        pass
                was = self.connected
                self.connected = False
                self.online.clear()
                self.lan.clear()
                if was:
                    self.inbox.put({"type": "_cloud", "ev": {"type": "disconnected"}})
            if time.time() - started > 60:
                delay = 2
            ip, until = local_ip(), time.time() + delay
            delay = min(delay * 2, 60)
            while (left := until - time.time()) > 0:
                time.sleep(min(5, left))
                if local_ip() != ip:                 # ağ geldi ya da değişti: beklemeden dene
                    delay = 2
                    break

    def _event(self, ev, asked=0):
        t = ev.get("type")
        if t == "presence":
            fid = ev.get("id")
            self.online[fid] = bool(ev.get("online"))
            try:
                self.lan[fid] = parse_addr(ev["lan"]) if ev.get("same_net") and ev.get("lan") else None
            except ValueError:
                self.lan[fid] = None
            self.inbox.put({"type": "_cloud", "ev": ev})
        elif t == "sent":
            self._finish(ev.get("msgId"), bool(ev.get("ok")))
        elif t == "progress":                    # karşı taraf indiriyor: yüzdesi görünsün, bekleme süresi uzasın
            w, done, total = self.waiting.get(ev.get("msgId")), int(ev["done"]), int(ev["total"])
            if w:
                w[1] = max(w[1], time.time() + CLOUD_SEND_TIMEOUT + max(0, total - done) / SLOW_NET)
                if w[0] in PROGRESS and total > 0:
                    PROGRESS[w[0]][4] = done / total
        elif t == "mascot":
            mid = ev.get("msgId")
            if mid in self.taken:                    # onayımız kaybolmuş, sunucu yeniden yolladı: ikizi olmasın
                if self.taken[mid] is not None:
                    self.ack(mid, self.taken[mid])
                return
            self.taken[mid] = None
            while len(self.taken) > 200:
                del self.taken[next(iter(self.taken))]
            threading.Thread(target=self._download, args=(ev,), daemon=True).start()
        elif t == "friends":                     # asked: liste en erken bu anın hâli (sonra eklenen silinmesin)
            self.inbox.put({"type": "_cloud", "ev": dict(ev, at=asked)})
        elif t in ("paired", "unpaired"):
            self.inbox.put({"type": "_cloud", "ev": ev})

    # --- alma
    def _download(self, ev):
        tmp, paths, folders = None, [], []
        try:
            ev["msg"] = without_private(ev["msg"])
            files = ev["msg"].get("files") or []
            if files:
                tmp = tempfile.mkdtemp(prefix="maskot_")
            if files and sum(int(i.get("size") or 0) for i in files) > shutil.disk_usage(tmp).free:
                raise OSError("diskte yer yok")
            pace = Pace(ev["msg"], sum(int(i.get("size") or 0) for i in files))
            for i, info in enumerate(files):
                path = unique_path(tmp, safe_name(info.get("name", "")))
                self._fetch(f"/file/{ev['msgId']}/{i}", path, info.get("size"), pace)
                paths.append(path)
                if info.get("folder") is True:
                    folders.append(path)
        except Exception as e:
            print("dosya indirilemedi:", repr(e), file=sys.stderr)
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
            self.ack(ev.get("msgId"), False)
            return
        RECEIVED_FOLDERS.update(folders)
        keep_note(tmp, folders)
        self.inbox.put({"type": "_cloud_mascot", "ev": ev, "paths": paths, "tmp": tmp})

    def _fetch(self, path, dest, size, pace):
        """Dosyayı indirir. Koparsa yeni sunucuda kaldığı yerden sürer, eskisinde iki kez daha baştan dener.
        Boyutu tutmayan dosya sağlam sayılmaz."""
        import http.client
        import urllib.request
        pos, base = 0, pace.kept                 # pos: dosyanın elimizdeki baytı
        waits = iter(RETRY_WAITS)
        while True:
            was = pos
            try:
                h = self.headers()
                if pos:
                    h["Range"] = f"bytes={pos}-"
                with open_url(urllib.request.Request(self.url + path, headers=h), 60) as r:
                    if r.status != 206:
                        pos = was = 0            # baştan geliyor
                    with open(dest, "ab" if pos else "wb", buffering=0) as out:
                        while data := r.read(256 * 1024):
                            out.write(data)
                            pos += len(data)
                            pace.got += len(data)
                            pace.kept = base + pos
                if size is not None and pos != size:
                    raise OSError("dosya eksik indi")
                return
            except (OSError, http.client.HTTPException) as e:
                pos = min(pos, os.path.getsize(dest)) if os.path.exists(dest) else 0
                if size is not None and pos == size and pos:      # son bayttan sonra koptu
                    return
                if self.version < 3 or size is None or pos > size:
                    pos, pace.kept = 0, base
                elif pos > was:
                    waits = iter(RESUME_WAITS)
                wait = next(waits, None)
                if wait is None or getattr(e, "code", 500) < 500 or not pace.can_retry(wait):      # 404: sunucuda artık yok
                    raise
                time.sleep(wait)

    def ack(self, msg_id, ok):
        """Teslim aldığımızı bildirir; ulaşmazsa gönderenin maskotu boşuna geri döner, o yüzden yeniden dener."""
        self.taken[msg_id] = ok
        def run():
            for wait in (*RETRY_WAITS, 15, 30, 0):
                status, _ = self.request("POST", "/ack", {"msgId": msg_id, "ok": ok})
                if status in (200, 401, 403, 413):   # ötekiler (429, 5xx, giriş sayfası) geçici olabilir
                    return
                time.sleep(wait)
            self.owed[msg_id] = ok
        threading.Thread(target=run, daemon=True).start()

    def _settle(self):
        """Ulaştırılamamış onayları yeniden yolla (bağlanınca ve her pingde)."""
        for mid in list(self.owed):
            self.ack(mid, self.owed.pop(mid))

    # --- gönderme
    def _finish(self, mid, ok, why=None):
        with self.lock:
            w = self.waiting.pop(mid, None)
        if w:
            self.inbox.put({"type": "_sent", "token": w[0], "ok": ok, "why": why})
        else:                                    # daha önce bırakılmış mesajın sonucu olabilir
            self.inbox.put({"type": "_cloud", "ev": {"type": "held_done", "msgId": mid, "ok": ok}})

    def _withdraw(self, mid, why):
        """Gönderimi sunucudan geri çeker ve sonucunu bildirir. Olduysa None; "ulaştı": karşı taraf almış;
        "indi": bütün dosyaları da inmiş, onayı bekleniyor; "olmadı": sunucuya ulaşılamadı ya da eski sunucu."""
        status, r = self.request("POST", "/send/cancel", {"msgId": mid})
        if status == 409 and "ok" in r:          # sonucu belliymiş, "sent" olayı bize ulaşmamış
            self._finish(mid, bool(r["ok"]))
        elif status == 200:
            self._finish(mid, False, why)
        elif status == 409:
            return "indi" if r.get("got") else "ulaştı"
        else:
            return "olmadı"

    def stop(self, token):
        """Kullanıcı vazgeçti: yükleniyorsa yarıda kesilir, yüklendiyse sunucudan silinir."""
        STOPPED.add(token)

        def run():
            mid = next((k for k, w in list(self.waiting.items()) if w[0] == token), None)
            r = mid and self._withdraw(mid, STOP_WHY)
            if r and mid in self.waiting:         # yoksa sonucu bu arada belli oldu
                self.inbox.put({"type": "_cloud", "ev": {"type": "not_stopped" if r == "olmadı" else "too_late", "token": token}})
        threading.Thread(target=run, daemon=True).start()

    def _watch(self, mid):
        """Karşı taraf hiç teslim almadıysa maskot geri gelsin (indirdikçe süre uzar)."""
        while (w := self.waiting.get(mid)) and (left := w[1] - time.time()) > 0:
            time.sleep(min(left, 30))
        r = w and self._withdraw(mid, "teslim alınmadı")
        if r:
            self._finish(mid, r == "indi", "teslim alınmadı")

    def take_back(self, mid, then):
        """Posta kutusunda bekleyen mesajı geri al; then(olduysa True, artık beklemiyorsa None, olmadıysa neden)."""
        def run():
            status, r = self.request("POST", "/send/cancel", {"msgId": mid})
            why = {200: True, 404: None, 409: "arkadaşın mesajı almış"}.get(status, r.get("error") or "olmadı")
            self.inbox.put({"type": "_call", "fn": lambda: then(why)})
        threading.Thread(target=run, daemon=True).start()

    def send(self, to, msg, paths, token, hold=False):
        """hold: karşı taraf çevrimdışıysa (dosyasız) mesaj 24 saat sunucuda beklesin; bırakılırsa "_held" olayı gelir."""
        def run():
            lan = self.lan.get(to)       # aynı ağdaysak önce doğrudan dene (hızlı, sunucusuz)
            if lan and Network.send_direct(lan, msg, paths, connect_timeout=1.5, token=token):
                self.inbox.put({"type": "_sent", "token": token, "ok": True})
                return
            if token in STOPPED:
                self.inbox.put({"type": "_sent", "token": token, "ok": False, "why": STOP_WHY})
                return
            if token in PROGRESS:            # doğrudan yol yarıda kaldıysa yüzde baştan saysın
                PROGRESS[token][0] = 0
            try:
                why = self._send_cloud(to, msg, paths, token, hold)
            except Exception as e:           # ne olursa olsun maskot geri gelsin
                why = f"gönderilemedi ({e})"
            if why:
                self.inbox.put({"type": "_sent", "token": token, "ok": False, "why": why})
        threading.Thread(target=run, daemon=True).start()

    def _upload(self, url, path, size, part, token):
        """Dosyayı yükler → (durum, yanıt). part: yeni sunucunun kabul ettiği bölüm boyu; koparsa kaldığı yerden sürer."""
        with open(path, "rb") as fh:
            if not part:
                return self.request("PUT", url, data=CountingFile(fh, token, size), length=size, timeout=300)
            stamp = os.fstat(fh.fileno()).st_mtime_ns
            pos, waits = 0, iter(RESUME_WAITS)
            while True:
                n = min(part, size - pos)
                fh.seek(pos)
                body = CountingFile(fh, token, n)
                status, r = self.request("PUT", f"{url}?at={pos}", data=body, length=n, timeout=300)
                sent, have = n - body.left, r.get("have")
                if status not in (200, 409) or not isinstance(have, int) or have <= pos < size:      # ilerlemedi
                    wait = next(waits, None)
                    if token in STOPPED or wait is None or 0 < status < 500 and status not in (200, 409, 429):
                        return (status if status != 200 else 0), r
                    time.sleep(wait)
                    s, q = self.request("GET", url)
                    have = q.get("have")
                    if s != 200 or not isinstance(have, int):
                        if 0 < s < 500 and s != 429:      # gönderim sunucuda artık yok
                            return s, q
                        have = pos
                    if os.stat(path).st_mtime_ns != stamp or os.path.getsize(path) != size:
                        return 0, {"error": "dosya gönderilirken değişti"}
                have = min(have, size)
                if token not in STOPPED:
                    add_progress(token, have - pos - sent)       # ulaşmayanlar sayılmasın
                if have > pos:
                    waits = iter(RESUME_WAITS)
                pos = have
                if pos >= size:
                    return 200, {}

    def _send_cloud(self, to, msg, paths, token, hold=False):
        """Sunucu üzerinden yollar. Olduysa None (sonuç "sent" olayıyla gelir), olmadıysa nedeni."""
        if not self.connected:
            return "internet bağlantısı yok"
        try:
            files = file_infos(paths)
        except OSError:
            return unreadable(paths) or "dosya okunamadı"
        for wait in (*(RETRY_WAITS if hold else ()), None):        # bırakıldıysa mesaj gidecek: yanıtı kaybolursa yinele (aynı "sid" bir kez bekler)
            status, r = self.request("POST", "/send/begin", {"to": to, "msg": dict(msg, files=files), "hold": hold, "parts": True})
            if 0 < status < 500 or wait is None:
                break
            time.sleep(wait)
        mid = r.get("msgId")
        if status != 200 or not mid:
            return r.get("error") or "ulaşılamadı"
        if r.get("held") is True:
            self.inbox.put({"type": "_held", "token": token, "mid": mid})
            return None
        part = r.get("part")
        for i, p in enumerate(paths):
            try:
                status, r = self._upload(f"/send/file/{mid}/{i}", p, files[i]["size"], part, token)
            except OSError:
                status, r = 0, {"error": "dosya okunamadı"}
            if status != 200 or token in STOPPED:
                self.post_async("/send/cancel", {"msgId": mid})       # yüklenenler sunucuda beklemesin
                return STOP_WHY if token in STOPPED else r.get("error") or "dosya gönderilemedi"
        total = sum(f["size"] for f in files)
        with self.lock:
            self.waiting[mid] = [token, time.time() + CLOUD_SEND_TIMEOUT + total / SLOW_NET, total]
        # yanıt yolda kaybolduysa maskot gitmiştir: ikiye çıkmasın diye uzunca yeniden sor (iki kez commit zararsız)
        for wait in (*COMMIT_WAITS, None):
            status, r = self.request("POST", "/send/commit", {"msgId": mid})
            if 0 < status < 500 or wait is None or mid not in self.waiting:
                break
            time.sleep(wait)
        if status == 200 and r.get("held") is True:     # tam arada çevrimdışı oldu, mesaj bırakıldı
            with self.lock:
                self.waiting.pop(mid, None)
            self.inbox.put({"type": "_held", "token": token, "mid": mid})
            return None
        if status != 200:
            with self.lock:
                if self.waiting.pop(mid, None) is None:
                    return None               # sonucu "sent" olayıyla zaten geldi
            return r.get("error") or "ulaşılamadı"
        with self.lock:
            if mid in self.waiting:               # commit geciktiyse karşı taraf daha yeni öğrendi
                self.waiting[mid][1] = time.time() + CLOUD_SEND_TIMEOUT + total / SLOW_NET
        threading.Thread(target=self._watch, args=(mid,), daemon=True).start()
        if token in STOPPED:              # tam gönderilirken vazgeçti
            self.stop(token)
        return None


# ---------------------------------------------------------------- maskot
def runs(line, wanted):
    """Satırdaki yan yana aynı pikseller: (sütun, uzunluk, harf). Tek dikdörtgenle çizilir."""
    col = 0
    for ch, group in itertools.groupby(line):
        n = len(list(group))
        if ch in wanted:
            yield col, n, ch
        col += n


class Mascot:
    def __init__(self, app, owner, is_own):
        self.app = app
        self.owner = owner            # hangi kurulumun maskotu
        self.is_own = is_own          # benim maskotum mu, misafir mi
        self.home = None              # misafirse: dönüş adresi
        self.came_from = "right"      # misafirse: hangi kenardan geldi
        self.color = app.cfg["color"] if is_own else DEFAULT_COLOR
        self.hat = app.cfg["hat"] if is_own else DEFAULT_HAT
        self.mname = app.cfg["name"] if is_own else ""       # maskotun adı
        self.say_to = None            # mesaj götürüyor: {"addr", "side", "name", "text", "mid"}
        self.send_to = None           # menüden seçilen kişiye dosya götürüyor: {"addr", "side", "name"}
        self.say_text = None          # misafir: söyleyeceği mesaj
        self.say_from = self.say_mname = ""
        self.say_id = ""              # misafir: mesajın gönderendeki kimliği (dönerken geri bildirilir)
        self.say_seen = False         # misafir: mesaja dokunuldu mu
        self.say_held = False         # misafir: mesajı posta kutusunda beklemişti (sahibi çevrimdışı olabilir)
        self.say_bubble = None
        self.react, self.react_until = None, 0        # misafire verilen (ya da maskotumun getirdiği) tepki
        self.drawn = None             # ekrandaki görünüm (poz); aynıysa yeniden çizilmez
        self.drawn_at = None          # pencerenin ekrandaki yeri
        self.sent = []                # yolda giden dosyalar (o sırada yutulan yenileri karışmasın)
        self.trip = None              # gezmedeyse: hangi arkadaşta (kişi adı)
        self.squash = 0.0             # + basık (yere çarpınca), − uzamış (zıplarken)
        self.dust = []                # yere inince kalkan toz: [x, y, vx, vy, ömür] (pencere içinde)
        self.glance_dir, self.glance_until = 0, 0                # boştayken etrafa bakınma

        # Pencere maskottan büyük: üstünde paraşüt/şapka, çevresinde havadayken görünmez yakalama payı
        # durur (tam saydam yer tıklamayı alttaki uygulamaya geçirir). Resmi Layer çizer; tuval
        # yalnızca fare ve sürükle-bırak olaylarını alır.
        self.win = tk.Toplevel(app.root)
        self.win.title("Maskot" if is_own else "Misafir maskot")       # görünmez; ekran okuyucu okur
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", lambda: app.root.after(0, app.quit))       # Alt+F4: sorarak çık
        self.canvas = tk.Canvas(self.win, highlightthickness=0, cursor="hand2")
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_menu)
        if is_own:                                    # orta tık: yeni proje baloncuğu
            self.canvas.bind("<Button-2>", lambda e: app.open_bubble(auto=False))
        self.canvas.bind("<Double-Button-1>", self.on_double)
        if TkinterDnD:
            self.canvas.drop_target_register(DND_FILES, DND_TEXT)   # dosya, klasör, yazı, bağlantı
            self.canvas.dnd_bind("<<DropEnter>>", self.on_drop_enter)
            self.canvas.dnd_bind("<<DropLeave>>", self.on_drop_leave)
            self.canvas.dnd_bind("<<Drop>>", self.on_drop)
        self.layer = Layer(self.win, *self.win_size(), slack=SLACK)

        pl, pt, pr, pb = app.primary
        self.x = (pl + pr) / 2 - SPRITE_W / 2 + random.randint(-200, 200)
        self.y = pb - SPRITE_H
        self.vx = self.vy = 0.0
        self.dragging = False
        self.drag_off = (0, 0)
        self.drag_hist = []
        self.press_pos = None
        self.away = False
        self.walk_dir = 0
        self.frame = 0
        self.blink_until = 0
        self.next_idle = time.time() + 2
        self.chute = False
        self.chute_t = 0

        self.files = []               # yuttuğu dosyalar (yanakları şişer)
        self.cargo = []               # teslim etmekte olduğu, arkadaştan gelen dosyalar
        self.held = []                # başının üstünde taşıdığı dosyalar
        self.mouth_open = False
        self.busy = False             # bir sahne oynuyor (buluşma, teslim): fare ve boşta gezme kapalı
        self.target_x = None
        self.walk_until = 0
        self.on_arrive = None
        self.exiting_side = None      # eve dönerken bu kenardan çıkmasına izin ver
        self.deliver_pending = False  # yere inince dosyayı teslim etmeye başla
        self.rocket = 0               # roket yönü: 0 yok, 1 sağa, -1 sola (eve dönüş)
        self.rocket_lit = False       # motor ateşlendi mi
        self.last_touch = time.time() # misafir: son ilgilenilme anı (10 sn boşta kalırsa eve uçar)
        self.scripted = False         # yeni proje sahnesi: fizik kapalı, maskot ekranda dolaştırılıyor
        self.typing = False
        self.perched = None           # ekrandaki "Claude" yazısının üstünde duruyor: (x, y, w, h)
        self.perched_at = 0
        self.air = False              # yakalama payı açık mı
        if is_own:                    # misafir, arrive() ile kendi rengiyle ve kenarda görünür
            self.draw()
            if not app.fs_hidden:
                self.win.deiconify()

    # ---------------------------------------------------- yaşam döngüsü
    @staticmethod
    def win_size():
        return WIN_W + 2 * AIR_X, CANOPY_H + SPRITE_H + AIR

    def resize(self):
        """Boyut ayarı değişti: pencere ve resimler yeni ölçekle yeniden çizilir."""
        self.layer.resize(*self.win_size())
        self.drawn = self.drawn_at = None

    def hide(self):
        self.away = True
        self.win.withdraw()

    def destroy(self):
        self.layer.free()
        self.win.destroy()
        if self in self.app.mascots:
            self.app.mascots.remove(self)

    def arrive(self, side, y_ratio, speed, vy):
        """Maskot side kenarından içeri giriyor."""
        l, t, r, b = self.app.edge_area(side)          # en dış monitörün kenarından
        self.away = False
        self.y = t + y_ratio * (b - t - SPRITE_H)
        speed = max(abs(speed), 8)
        if side == "right":
            self.x, self.vx = r, -speed
        else:
            self.x, self.vx = l - SPRITE_W, speed
        self.vy = vy
        self.walk_dir = 0
        self.chute = False
        self.busy = False
        self.target_x = self.on_arrive = self.exiting_side = None
        self.rocket, self.rocket_lit = 0, False
        self.last_touch = time.time()
        self.draw()                                    # önce yeni yerine, sonra görünür: eski yerinde parlamasın
        if not self.app.fs_hidden:                     # tam ekran varken görünmez kalır
            self.win.deiconify()
        self.app.wake()

    def mouth_pos(self):
        return self.x + SPRITE_W / 2, self.y + 4.5 * SCALE

    def head_pos(self):
        return self.x + SPRITE_W / 2, self.y - 4 * SCALE

    def area(self):
        """Maskotun şu an üstünde olduğu monitörün çalışma alanı."""
        return self.app.area_of(self.x + SPRITE_W / 2, self.y + SPRITE_H / 2)

    def floor(self):
        return self.area()[3] - SPRITE_H

    def on_ground(self):
        return self.y >= self.floor() - 0.5 and abs(self.vy) < 1 and not self.chute

    def walk_to(self, x, then=None):
        a = self.app
        if self.exiting_side is None:
            x = max(a.L, min(a.R - SPRITE_W, x))
        self.target_x, self.on_arrive = x, then
        self.walk_until = time.time() + 4 + abs(x - self.x) / 200      # yol kapalıysa (ekran basamağı) sonsuza dek uğraşma

    # ---------------------------------------------------- çizim
    def look_dir(self):
        """Gözlerin baktığı yön: yürüdüğü/uçtuğu taraf, boştaysa ara sıra etrafa bakınır."""
        if self.walk_dir:
            return self.walk_dir
        if abs(self.vx) > 3:
            return 1 if self.vx > 0 else -1
        return self.glance_dir if time.time() < self.glance_until else 0

    def resting(self):
        """Yerde (ya da bir yazının üstünde) kendi hâlinde duruyor mu? Yalnızca yavaş bir nefes ve göz
        kırpma vardır; döngü o zaman saniyede 60 yerine 10 kez döner."""
        if self.dragging or self.walk_dir or self.dust or self.typing or self.rocket or self.chute:
            return False
        if self.scripted:
            return bool(self.perched)
        return (self.on_ground() and not self.vx and abs(self.squash) < 0.01 and self.target_x is None
                and (not self.busy or bool(self.say_bubble)))

    def strolling(self):
        """Boşta, ağır ağır yürüyor: saniyede 30 kare yeter."""
        return (bool(self.walk_dir) and self.on_ground() and not (self.busy or self.dragging or self.scripted
                or self.rocket or self.dust or self.typing) and abs(self.squash) < 0.01)

    def pose(self):
        """Görünüşü belirleyen her şey (yeri ve tozu hariç). Aynı poz aynı resimdir: bir kez çizilip saklanır."""
        now, step = time.time(), (self.frame // 8) % 2
        grounded = self.on_ground() and not self.dragging and not self.scripted
        sq = self.squash
        if grounded and not self.walk_dir and not self.busy and not self.rocket:
            sq += 0.035 * math.sin(self.frame * 0.07)            # boştayken nefes alıp verir
        legs = 2 if self.rocket else 1 if self.walk_dir and step else 0
        carry = ("held" if self.held else "say+file" if self.say_to and self.files else
                 "say" if self.say_to else "file" if self.files or self.cargo else "")
        if self.chute:                                           # paraşüt varken başının üstünde yer yok
            carry = ""
        air = not (self.on_ground() or self.busy or self.rocket or self.scripted or self.dragging) \
            or (self.dragging and self.air)                      # sürüklerken bırakılana kadar kalır
        self.air = air
        return (SCALE, self.color, self.hat, legs, bool(self.walk_dir and grounded and step), now < self.blink_until,
                self.look_dir(), bool(self.files or self.cargo), self.mouth_open, self.rocket,
                self.rocket_lit and 1 + (self.frame // 3) % 2, min(self.chute_t, 6) if self.chute else None,
                carry, bool(carry) and (self.frame // 10) % 2, air, round(sq * 96), self.app.extras.look(self))

    def draw(self):
        if self.app.fs_hidden:                                   # tam ekran var: kimse görmüyor
            self.drawn = None
            return
        pose, at = self.pose(), (math.floor(self.x) - PAD - AIR_X, math.floor(self.y) - CANOPY_H)
        if pose == self.drawn and at == self.drawn_at and not self.dust:
            return
        img = None
        if pose != self.drawn or self.dust:
            images = self.app.images
            img = images.get(pose)
            if img is None:
                if len(images) >= IMAGES_MAX:
                    del images[next(iter(images))]               # en eskisi
                img = images[pose] = paint(bytearray(self.layer.w * self.layer.h * 4), self.layer.w, self.layer.h,
                                           self.pose_rects(pose))
            if self.dust:                                        # yere inişte kalkan toz
                px = bgra(DUST_COLOR)
                img = paint(bytearray(img), self.layer.w, self.layer.h,
                            [(AIR_X + d[0] - 1 - d[4] / 10, d[1] - 1 - d[4] / 10,
                              AIR_X + d[0] + 1 + d[4] / 10, d[1] + 1 + d[4] / 10, px) for d in self.dust])
        self.layer.show(*at, img)
        self.drawn, self.drawn_at = None if self.dust else pose, at

    @staticmethod
    def pose_rects(pose):
        """Pozun dikdörtgenleri: (x0, y0, x1, y1, renk), alttan üste."""
        (_, color, hat, legs, up, blinking, look, full, mouth_open, rocket, flame, chute, carry, tilt, air, sq,
         extra) = pose
        sq /= 96
        rows_total = len(SPRITE_BODY) + 2
        cw, chh = SCALE * (1 + sq * 0.6), SCALE * (1 - sq)        # basıkken yayvan, uzarken ince
        cx, bottom = AIR_X + PAD + SPRITE_W / 2, CANOPY_H + SPRITE_H
        bob = SCALE * 0.4 if up else 0                           # yürürken gövde iner kalkar
        out = []

        def px(row, col, color, n=1, h=1):                       # n: yan yana aynı renkli piksel sayısı
            x0 = cx + (col - 6) * cw
            y0 = bottom - (rows_total - row) * chh - (bob if row < len(SPRITE_BODY) else 0)
            out.append((x0, y0, x0 + n * cw, y0 + h * chh, bgra(color)))

        def art(lines, colors, x0, y0, s=DOC_SCALE):
            for r, line in enumerate(lines):
                for col, n, ch in runs(line, colors):
                    out.append((x0 + col * s, y0 + r * s, x0 + (col + n) * s, y0 + (r + 1) * s, bgra(colors[ch])))

        if air:                                                  # görünmez ama tutulabilir (saydamlık 1/255)
            out.append((0, CANOPY_H - AIR, WIN_W + 2 * AIR_X, bottom + AIR, b"\0\0\0\1"))
        _, body, eye, mouth = palette_of(color)
        lines = SPRITE_BODY + (LEGS_A, LEGS_B, [])[legs]         # rokete oturunca bacaklar roketin içinde
        for row, line in enumerate(lines):
            for col, n, _ in runs(line.replace("E", "X"), "X"):
                px(row, col, body, n)
        if up:                                                   # inip kalkan gövdeyle bacak arasında boşluk kalmasın
            for col, n, _ in runs(lines[len(SPRITE_BODY)], "X"):
                x0, y0 = cx + (col - 6) * cw, bottom - 2 * chh
                out.append((x0, y0 - bob, x0 + n * cw, y0, bgra(body)))
        if not blinking:
            for row, line in enumerate(SPRITE_BODY):
                if chute is None or row != 2:                    # paraşütte gözler kısık
                    for col, n, _ in runs(line, "E"):
                        px(row, col + look, eye, n)
        _, hat_row, hat_lines, _ = hat_art(hat)
        for row, col, n, h, c in hat_pixels(hat, body, body if blinking else eye):
            px(row, col, c, n, h)
        if rocket:
            colors = dict(ROCKET_COLORS, F=FLAME_COLORS[flame - 1]) if flame else ROCKET_COLORS   # alev titrer
            for r, line in enumerate(ROCKET):
                for col, n, ch in runs(line[::-1] if rocket < 0 else line, colors):               # sola giderken aynala
                    px(ROCKET_ROW + r, col - 2, colors[ch], n)
        if full:                                                 # dolu ağız: şiş yanaklar
            for col in (-1, len(SPRITE_BODY[0])):
                px(CHEEK_ROWS[0], col, body, 1, len(CHEEK_ROWS))
        if mouth_open:
            for row, col in MOUTH_PIXELS:
                px(row, col, mouth)
        mid = AIR_X + WIN_W / 2
        if chute is not None:
            cell = SCALE * min(1.0, 0.3 + chute / 8)             # açılırken genişler
            left, top_b = mid - len(CANOPY[0]) * cell / 2, len(CANOPY) * SCALE
            for sx, ex in ((left + cell / 2, AIR_X + PAD + SCALE), (mid, mid),
                           (left + (len(CANOPY[0]) - 0.5) * cell, AIR_X + PAD + SPRITE_W - SCALE)):
                steps = max(1, int(CANOPY_H - top_b))
                for i in range(steps):                           # ip: her satırda bir piksel
                    x = int(sx + (ex - sx) * i / steps)
                    out.append((x, top_b + i, x + 1, top_b + i + 1, bgra(STRING)))
            for r, line in enumerate(CANOPY):
                for col, n, ch in runs(line, "CW"):
                    out.append((left + col * cell, r * SCALE, left + (col + n) * cell, (r + 1) * SCALE,
                                bgra(CHUTE_ORANGE if ch == "C" else CHUTE_CREAM)))
        elif carry == "held":                                    # başının üstünde dosya
            art(DOC, DOC_COLORS, mid - len(DOC[0]) * DOC_SCALE / 2, CANOPY_H - len(DOC) * DOC_SCALE - 2 + 2 * tilt)
        elif carry:
            # ağzında dosya: ünlem; mesaj götürüyor: zarf. Şapka varsa ünlem yana, zarf yukarı kayar.
            hatted = bool(hat_lines) and hat_row < 0
            if "say" in carry:
                eh = len(ENVELOPE) * DOC_SCALE
                art(ENVELOPE, ENVELOPE_COLORS, mid - len(ENVELOPE[0]) * DOC_SCALE / 2,
                    (2 if hatted else CANOPY_H - eh - 4) - 2 * tilt)
            if "file" in carry:
                ew, eh = len(EXCL[0]) * DOC_SCALE, len(EXCL) * DOC_SCALE
                art(EXCL, EXCL_COLORS, AIR_X + WIN_W - ew - 1 if hatted or "say" in carry else mid - ew / 2,
                    CANOPY_H - eh - 3 - 2 * tilt)
        if extra:
            extra_art(extra, px, art, mid)
        return out

    # ---------------------------------------------------- fare
    def on_press(self, e):
        if self.is_own and self.app.project:          # yeni proje sahnesi sürüyor: durdurmak ister mi?
            self.app.ask_cancel_project()
            return
        if self.perched or (self.scripted and not self.app.project):
            self.perched = None                       # yazının üstünden ya da zıplarken yakalandı:
            self.scripted = False                     # normal sürükleme
        if self.busy:
            self.app.extras.open_react(self)
            return
        self.last_touch = time.time()
        self.app.extras.unclick()                     # tıklayıp hemen fırlatınca mesaj kutusu açılmasın
        self.dragging = True
        self.app.wake()
        self.walk_dir = 0
        self.chute = False
        self.drag_off = (e.x_root - self.x, e.y_root - self.y)
        self.press_pos = (e.x_root, e.y_root)
        self.drag_hist = [(time.time(), self.x, self.y)]

    def on_double(self, e):
        """Çift tık: ayarlar. İkinci basış sürükleme başlatmasın."""
        self.dragging = False
        self.app.extras.unclick()
        self.app.open_settings(self)

    def on_menu(self, e):
        """Sağ tık: ayarlar. Ağzında dosya varsa önce "kime?" menüsü (sağ/sol kenara bağlı olmayan kişiler de)."""
        if self.dragging:                             # sol tuş basılıyken menü bırakmayı yutardı
            return
        if self.is_own and self.files and self.app.cfg["contacts"] and not self.app.project:
            self.app.send_menu(e.x_root, e.y_root)
        else:
            self.app.open_settings(self)

    def on_drag(self, e):
        if not self.dragging:
            return
        self.x = e.x_root - self.drag_off[0]
        self.y = e.y_root - self.drag_off[1]
        now = time.time()
        self.drag_hist.append((now, self.x, self.y))
        self.drag_hist = [h for h in self.drag_hist if now - h[0] < 0.1]

    def on_release(self, e):
        if not self.dragging:
            return
        self.dragging = False
        moved = abs(e.x_root - self.press_pos[0]) + abs(e.y_root - self.press_pos[1])
        if moved < 4:
            self.vy = -12
            self.blink_until = time.time() + 0.3
            self.app.extras.clicked(self)
            return
        t0, x0, y0 = self.drag_hist[0]
        frames = max(time.time() - t0, 1e-3) * FPS
        self.vx = max(-60, min(60, (self.x - x0) / frames))
        self.vy = max(-60, min(60, (self.y - y0) / frames))

    # ---------------------------------------------------- dosya sürükle-bırak
    def on_drop_enter(self, e):
        self.last_touch = time.time()
        if not self.busy:
            self.walk_dir, self.vx, self.next_idle = 0, 0, time.time() + 5     # dosyadan kaçmasın
            self.mouth_open = True                    # dosya üstüne gelince ağzını açar
            self.app.wake()
        return e.action

    def on_drop_leave(self, e):
        self.mouth_open = False
        return e.action

    def on_drop(self, e):
        self.last_touch = time.time()
        if self.busy:
            self.mouth_open = False
            return e.action
        data = e.data or ""
        try:
            items = list(self.app.root.tk.splitlist(data))
        except tk.TclError:
            items = []
        if items and all(os.path.exists(p) for p in items):
            files = [p for p in items if os.path.isfile(p)]
            folders = [p for p in items if os.path.isdir(p)]
        elif data.strip():                            # dosya değil: sürüklenen yazı ya da bağlantı
            try:
                files, folders = [text_to_file(data)], []
            except OSError as ex:                     # geçici klasöre yazılamadı (disk dolu)
                self.mouth_open = False
                self.app.toast(self, f"Yutamadım: {ex.strerror or ex}", 4000)
                return e.action
        else:
            self.mouth_open = False
            return e.action
        self.swallow(items, files, folders, e)
        return e.action

    def swallow(self, items, files, folders, e=None):
        """items: bırakılanlar; files: yutulacak dosyalar; folders: önce zip'lenecek klasörler."""
        self.mouth_open = True
        mx, my = self.mouth_pos()
        start = (getattr(e, "x_root", mx), getattr(e, "y_root", my - 40))

        def swallowed(paths):
            if not self.is_own and self.away:         # dosya uçarken misafir ekrandan çıktı: onunla gitmesin
                self.mouth_open = False
                names = os.path.basename(os.path.normpath(items[0])) if len(items) == 1 else f"{len(items)} şey"
                only = [p for p in paths if p in MADE_FILES and p not in FOLDER_ZIPS]      # kesit, yazı: başka kopyası yok
                forget_made([p for p in paths if p in FOLDER_ZIPS])
                if only:
                    MADE_FILES.difference_update(only)
                    self.app.save_quietly(only, "Misafir gitti, yetişmedi: {} → İndirilenler")
                else:
                    self.app.toast(self.app.own, f"Misafir gitti, yetişmedi: {names}\nDosyan yerinde duruyor", 4000)
                return
            self.files.extend(paths)
            self.app.sound("yut")
            self.mouth_open = False
            self.blink_until = time.time() + 0.3
            self.vy = -6                              # yutunca küçük bir zıplama
            total = 0
            for p in paths:
                try:
                    total += os.path.getsize(p)
                except OSError:                       # yutulurken silindi; gönderirken "artık yok" denir
                    pass
            if len(items) == 1:
                names = os.path.basename(os.path.normpath(items[0])) if folders or files[0] not in MADE_FILES \
                    else os.path.basename(files[0])
            else:
                names = f"{len(items)} şey"
            hint = "\nBaşka birine göndermek için sağ tıkla" if self.is_own and self.app.other_contacts() else ""
            self.app.toast(self, f"Yuttum: {names} ({human_size(total)}){hint}", 4000 if hint else 2500)

        if not folders:
            self.app.fly_doc(start, (mx, my), frames=12, arc=0, then=lambda: swallowed(files))
            return

        # klasör: arka planda zip'lenir (büyükse sürebilir), o sırada ağzı açık bekler
        self.busy = True
        self.app.toast(self, "Klasörü paketliyorum…", 1500)
        result = {}

        def work():
            try:
                result["zips"] = [zip_folder(f) for f in folders]
            except Exception as ex:                   # ne olursa olsun done() çalışsın, maskot meşgul kalmasın
                result["error"] = str(ex) or repr(ex)
            self.app.inbox.put({"type": "_call", "fn": done})

        def done():
            self.busy = False
            if "error" in result:
                self.mouth_open = False
                self.app.toast(self, f"Klasör paketlenemedi: {result['error']}", 4000)
                return
            self.app.fly_doc(start, (mx, my), frames=12, arc=0,
                             then=lambda: swallowed(files + result["zips"]))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------- senaryolu hareket (yeni proje sahnesi)
    def hop_to(self, x, y, done=None):
        """Kavis çizerek (x, y)'ye zıplar ve orada asılı kalır (fizik kapalı)."""
        self.scripted = True
        self.chute = False
        self.vx = self.vy = 0
        x0, y0 = self.x, self.y
        dist = math.hypot(x - x0, y - y0)
        frames = int(max(18, min(60, dist / 22)))
        arc = min(160, 40 + dist * 0.25)
        self.walk_dir = 1 if x >= x0 else -1           # havada bacaklarını sallar

        def step(i):
            if not self.scripted:                     # yolda fareyle yakalandı
                self.walk_dir = 0
                return
            t = i / frames
            self.x = x0 + (x - x0) * t
            self.y = y0 + (y - y0) * t - arc * 4 * t * (1 - t)
            if i < frames:
                self.app.root.after(16, step, i + 1)
            else:
                self.walk_dir = 0
                self.blink_until = time.time() + 0.2
                if done:
                    done()
        step(1)

    def press_anim(self, done=None):
        """Bastığı düğmeye çöker gibi iner, ağzını açar, geri kalkar."""
        self.mouth_open = True
        self.y += SCALE

        def up():
            self.y -= SCALE
            self.mouth_open = False
            if done:
                self.app.root.after(150, done)
        self.app.root.after(160, up)

    def set_typing(self, on):
        self.typing = on
        self.walk_dir = 1 if on else 0                 # bacaklar tıkır tıkır
        if not on:
            self.mouth_open = False

    def release(self):
        """Sahne bitti: fizik geri gelir (yüksekteyse paraşütle iner)."""
        self.scripted = False
        self.set_typing(False)
        self.vx, self.vy = 0, -6

    # ---------------------------------------------------- fizik
    def update(self, steps=1):
        """steps: geçen süreye düşen fizik adımı (saniyede 60). Dinlenirken tek adım yeter."""
        if self.away:
            return
        rest = self.resting()
        for _ in range(min(steps, 1) if rest else steps):
            if not self.dragging and not self.scripted:
                self.physics()
            if self.away:                              # bu adımda kenardan çıktı
                return
            self.animate()
        if rest and steps > 1:
            self.frame += steps - 1
        self.draw()

    def animate(self):
        """Bir adımlık görünüş: yazarken ağız, zıplarken uzama, yere çarpınca basıklaşma, toz."""
        self.frame += 1
        if self.typing:                                # klavyede yazıyor: ağzı açılıp kapanır
            self.mouth_open = (self.frame // 5) % 2 == 0
        if self.on_ground() or self.scripted or self.rocket or self.chute or self.dragging:
            self.squash *= 0.78
        else:
            target = max(-0.18, min(0.0, self.vy / 50))
            self.squash += (target - self.squash) * 0.35
        if self.dust:
            for d in self.dust:
                d[0] += d[2]
                d[1] += d[3]
                d[3] += 0.04
                d[4] -= 1
            self.dust = [d for d in self.dust if d[4] > 0]

    def physics(self):
        a = self.app
        _, top, _, bottom = self.area()
        floor = bottom - SPRITE_H
        on_ground = self.y >= floor - 0.5 and abs(self.vy) < 1

        # roketle eve dönüş: yerçekimi yok, geldiği tarafa doğru çapraz yukarı hızlanır
        if self.rocket:
            if self.rocket_lit:
                self.vx = max(-24, min(24, self.vx + self.rocket * ROCKET_PUSH))
                self.vy = max(-14, self.vy - ROCKET_PUSH * 0.8)
                self.x += self.vx
                self.y += self.vy
                out = (self.x > a.R or self.x < a.L - SPRITE_W or self.y + SPRITE_H + ROCKET_H < a.T)
                if out:
                    a.message_out(self) if self.say_to else a.files_out(self) if self.send_to else a.return_home(self)
            return

        # sahne yürüyüşü: hedefe git, varınca haber ver
        late = self.target_x is not None and self.on_arrive and time.time() > self.walk_until
        if self.target_x is not None and (on_ground or late):
            d = self.target_x - self.x
            if abs(d) <= 3 or late:
                self.walk_dir, self.vx, self.target_x = 0, 0, None
                cb, self.on_arrive = self.on_arrive, None
                if cb:
                    cb()
            else:
                self.walk_dir = 1 if d > 0 else -1

        if on_ground and self.walk_dir:
            speed = 3.5 if self.exiting_side else (3.6 if self.busy else 1)   # teslimatta ve eve dönerken koşar
            self.vx = self.walk_dir * WALK_SPEED * speed

        if (not self.chute and self.vy > 0 and abs(self.vx) < 8
                and floor - self.y > CHUTE_MIN_HEIGHT):
            self.chute, self.chute_t = True, 0
            if not self.busy:
                self.walk_dir = 0

        if self.chute:
            self.chute_t += 1
            self.vy += (CHUTE_FALL_SPEED - self.vy) * 0.15
            sway = CHUTE_SWAY * math.sin(self.chute_t * 0.05)
            self.vx += (sway - self.vx) * 0.05
        else:
            self.vy += GRAVITY
            self.vx *= AIR_DRAG
        old_x = self.x
        self.x += self.vx
        self.y += self.vy

        # başka monitöre geçti: yeni ekranın zemini çok yüksekteyse duvar gibi davran,
        # biraz yüksekse üstüne basar, alçaksa düşer (gerekirse paraşütle)
        _, ntop, _, nbottom = self.area()
        if (nbottom, ntop) != (bottom, top) and self.y > nbottom - SPRITE_H + SPRITE_H / 2:
            self.x, self.vx = old_x, -self.vx * BOUNCE
            if self.walk_dir and not self.busy:
                self.walk_dir = -self.walk_dir
        else:
            top, floor = ntop, nbottom - SPRITE_H

        if self.y > floor:
            impact = self.vy
            if self.chute:
                self.chute = False
                self.vy = self.vx = 0
                self.blink_until = time.time() + 0.25
                self.next_idle = time.time() + 1
            if impact > 4:                                # yere çarptı: basıklaş, sert indiyse toz kalksın
                self.squash = min(0.32, impact / 26)
                if impact > 9:
                    self.kick_dust(int(min(10, impact / 2)))
            self.y = floor
            self.vy = -self.vy * BOUNCE if abs(self.vy) > 3 else 0
            if not self.walk_dir:
                self.vx = self.vx * FLOOR_FRICTION if abs(self.vx) > 0.05 else 0
        if self.y < top:
            self.y, self.vy = top, abs(self.vy) * BOUNCE

        # yan kenarlar
        for side in ("left", "right"):
            hit = (self.x < a.L) if side == "left" else (self.x > a.R - SPRITE_W)
            if not hit:
                continue
            fully_out = (self.x < a.L - SPRITE_W) if side == "left" else (self.x > a.R)
            if side == self.exiting_side:             # eve dönüş yürüyüşü
                if fully_out:
                    a.return_home(self)
                    return
                continue
            portal_open = a.side_online(side) and not self.walk_dir and not self.busy
            if portal_open:
                if fully_out:
                    a.send_away(self, side)
                    return
            else:
                if side == "left":
                    self.x, self.vx = a.L, abs(self.vx) * BOUNCE
                else:
                    self.x, self.vx = a.R - SPRITE_W, -abs(self.vx) * BOUNCE
                if self.walk_dir and not self.busy:
                    self.walk_dir = -self.walk_dir

        now = time.time()
        if on_ground and not self.busy and not self.chute and now > self.next_idle:
            self.next_idle = now + random.uniform(1.5, 4)
            self.walk_dir = random.choice([-1, 0, 0, 1])
            if random.random() < 0.5:
                self.blink_until = now + 0.15
            if not self.walk_dir and random.random() < 0.45:      # durunca etrafa bakınır
                self.glance_dir, self.glance_until = random.choice([-1, 1]), now + random.uniform(0.6, 1.6)
            elif not self.walk_dir and random.random() < 0.12:    # ara sıra keyfinden zıplar
                self.vy = -7

    def kick_dust(self, n):
        bottom = CANOPY_H + SPRITE_H - 2
        for _ in range(n):
            side = random.choice([-1, 1])
            self.dust.append([WIN_W / 2 + side * random.uniform(8, 28), bottom - random.uniform(0, 4),
                              side * random.uniform(0.4, 1.4), -random.uniform(0.2, 0.8), random.randint(10, 18)])


# ---------------------------------------------------------------- ayarlar penceresi
UI_BG = "#faf8f5"          # içerik
UI_SIDE = "#efe9e2"        # sol menü ve başlık
UI_CARD = "#ffffff"
UI_LINE = "#e3dcd3"
UI_TEXT = "#2b2b2b"
UI_MUTED = "#8a8178"
UI_ACCENT = "#d97757"
UI_ACCENT_DARK = "#b85c3e"
UI_DANGER = "#b00020"
UI_OK = "#2e7d32"
UI_FONT = ("Segoe UI", 10)
UI_BOLD = ("Segoe UI", 10, "bold")
UI_TITLE = ("Segoe UI", 15, "bold")
UI_H2 = ("Segoe UI", 11, "bold")
UI_SMALL = ("Segoe UI", 9)


def ui_scale(w):
    """Windows ölçeği (%150 → 1.5): yazılar kendiliğinden büyür, pikselle verilen ölçüler bununla çarpılır."""
    return float(w.tk.call("tk", "scaling")) * 72 / 96


def by_key(w, command, **look):
    """Tıklanabilir yazı ya da resim klavyeyle de çalışsın: Tab ile gelinir, Enter ya da boşlukla basılır."""
    w.config(takefocus=1, highlightthickness=1, highlightcolor=UI_TEXT, **look)
    for key in ("<Return>", "<space>"):
        w.bind(key, lambda e: (command(), "break")[1])


# --- ekran okuyucu. Tk bileşenleri Windows'a adsız birer kutu olarak görünür ve odağın yerini bildirmez. Ad, rol,
# değer ve durum, Windows'un erişilebilirlik notlarıyla (IAccPropServices) eklenir: Ekran Okuyucusu, NVDA okur.
ACC_ROLES = {"Label": 0x29, "Checkbutton": 0x2C, "Button": 0x2B, "Entry": 0x2A, "Text": 0x2A, "Listbox": 0x21,
             "TCombobox": 0x2E}
ACC_BUTTON, ACC_RADIO, ACC_TAB, ACC_ALERT = 0x2B, 0x2D, 0x25, 0x08
ACC_PROPS = {"name": "608d3df8-8128-4aa7-a428-f55e49267291", "value": "123fe443-211a-4615-9527-c45a7e93717a",
             "hint": "4d48dfe4-bd3f-491f-a648-492d6f20c588", "role": "cb905ff2-7bd1-4c05-b3c8-e6c241364d70",
             "state": "a8d4d5b0-0a21-42d0-a5c0-514e984f457b", "live": "c12bcd8e-2a8e-4950-8ae7-3625111d58eb"}


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, text):
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


class VARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_uint16), ("pad", ctypes.c_uint16 * 3), ("n", ctypes.c_int64), ("p", ctypes.c_void_p)]


def named(w, name=None, **info):
    """Bileşenin ekran okuyucudaki adı ve (varsa) role, hint (açıklama), on (seçili mi: işlev), live (değişince okunsun)."""
    w.acc = dict(getattr(w, "acc", {}), **info, **({"name": name} if name else {}))
    return w


def focus_of(win):
    try:
        return win.focus_get()
    except KeyError:                              # açılır listenin iç penceresi
        return None


class Access:
    CLIENT = 0xFFFFFFFC

    def __init__(self):
        """Hizmet açılamazsa (çok eski Windows) her şey eskisi gibi, sessizce çalışır."""
        self.svc = None
        try:
            ole = ctypes.WinDLL("ole32")
            ole.CoInitialize(None)
            svc = ctypes.c_void_p()
            if ole.CoCreateInstance(ctypes.byref(GUID.of("b5f8350b-0548-48b1-a6ee-88bd00b4a5e7")), None, 1,
                                    ctypes.byref(GUID.of("6e26e776-04f0-495d-80e4-3330352e3169")), ctypes.byref(svc)):
                return
            table = ctypes.cast(ctypes.cast(svc, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
            head = (ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, GUID)
            self.set_number = ctypes.WINFUNCTYPE(*head, VARIANT)(table[6])
            self.set_text = ctypes.WINFUNCTYPE(*head, ctypes.c_wchar_p)(table[7])
            self.props = {k: GUID.of(v) for k, v in ACC_PROPS.items()}
            self.notify = ctypes.WinDLL("user32").NotifyWinEvent
            self.notify.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_long, ctypes.c_long]
            self.svc = svc
        except (OSError, AttributeError) as e:
            print("ekran okuyucu desteği açılamadı:", e, file=sys.stderr)

    @staticmethod
    def describe(w, focused):
        kind, info = w.winfo_class(), getattr(w, "acc", {})
        role = info.get("role") or ACC_ROLES.get(kind)
        if not role:
            return None
        value, state = "", 0
        if kind in ("Label", "Checkbutton", "Button"):
            name = str(w.cget("text"))
        else:
            name = ""
        if kind == "Checkbutton":
            state = 0x10 if w.tk.getboolean(w.getvar(str(w.cget("variable")))) else 0      # Tk "0" yazısı döner
        elif kind in ("Entry", "TCombobox"):
            value = w.get()
        elif kind == "Text":
            value = w.get("1.0", "end-1c")[:4000]
        elif kind == "Listbox" and w.size():
            sel = w.curselection()
            value = w.get(sel[0]).strip() + (f" ({sel[0] + 1}/{w.size()})" if sel else "") if sel else w.get(0).strip()
        if "on" in info and info["on"]():
            state |= 0x10 if role == ACC_RADIO else 0x02
        if kind not in ("Canvas", "TCombobox") and str(w.cget("state")) == "disabled":
            state |= 0x40 if kind == "Text" else 0x01
        if kind not in ("Label", "Canvas") or role in (ACC_BUTTON, ACC_RADIO, ACC_TAB):
            state |= 0x100000 | (0x04 if focused else 0)
        return {"name": info.get("name") or name, "value": value, "hint": info.get("hint", ""), "role": role,
                "state": state, "live": 2 if info.get("live") else 0}

    def sync(self, win):
        """Pencerede görünen her şeyin bilgisini tazeler; yalnızca değişenler yazılır, odak ve değişiklik duyurulur."""
        if not self.svc or not win.winfo_exists():
            return
        focus = focus_of(win)
        todo = [win]
        while todo:
            w = todo.pop()
            todo.extend(w.children.values())      # winfo_children açılır listede hata verir
            if not w.winfo_ismapped() or isinstance(w, tk.Toplevel):
                continue
            new, old = self.describe(w, w is focus), getattr(w, "acc_old", {})
            if new and new != old:
                self.put(w, new, old)

    def put(self, w, new, old):
        hwnd = w.winfo_id()
        w.acc_old = new
        for k, v in new.items():
            if v == old.get(k, "" if isinstance(v, str) else 0):
                continue
            if isinstance(v, str):
                self.set_text(self.svc, hwnd, self.CLIENT, 0, self.props[k], v)
            else:
                self.set_number(self.svc, hwnd, self.CLIENT, 0, self.props[k], VARIANT(vt=3, n=v))
        events = []
        if new["state"] & 0x04 and not old.get("state", 0) & 0x04:
            events.append(0x8005)                                                    # odak buraya geldi
        elif old:
            events += [n for k, n in (("state", 0x800A), ("name", 0x800C), ("value", 0x800E)) if new[k] != old[k]]
        if new["live"] and new["name"] and new["name"] != old.get("name"):
            events.append(0x8019)                                                    # canlı bölge: kendiliğinden okunsun
        if new["role"] == ACC_ALERT:
            events.append(0x0002)
        for n in events:
            self.notify(n, hwnd, -4, 0)

    def watch(self, win):
        """Odak ya da içerik değiştikçe eşitlenir."""
        if not self.svc:
            return
        waiting = []

        def soon(e=None):
            if not waiting:
                waiting.append(1)
                win.after_idle(now)

        def now():
            waiting.clear()
            self.sync(win)
        for event in ("<FocusIn>", "<FocusOut>", "<KeyRelease>", "<ButtonRelease>", "<Map>"):
            win.bind(event, soon, add="+")
        soon()


_ACCESS = []


def access():
    if not _ACCESS:
        _ACCESS.append(Access())
    return _ACCESS[0]


def enter_presses(b):
    """tk.Button yalnızca boşlukla basılır; Enter da odaktaki düğmeye bassın (formun "Tamam"ına değil)."""
    b.bind("<Return>", lambda e: (b.invoke(), "break")[1])
    return b


def ui_button(parent, text, command, kind="normal", width=None):
    """Düz, modern düğme. kind: normal / accent (turuncu) / danger (kırmızı yazı) / link."""
    bg, fg, hover = {"normal": (UI_CARD, UI_TEXT, "#f1ece6"),
                     "accent": (UI_ACCENT, "#ffffff", UI_ACCENT_DARK),
                     "danger": (UI_BG, UI_DANGER, "#f6e3e3"),
                     "link": (parent["bg"], "#3d7fd9", parent["bg"])}[kind]
    b = tk.Label(parent, text=text, bg=bg, fg=fg, font=UI_BOLD if kind == "accent" else UI_FONT,
                 padx=12, pady=5, cursor="hand2")
    by_key(b, command, highlightbackground=UI_LINE if kind == "normal" else bg)
    named(b, role=ACC_BUTTON)
    if width:
        b.config(width=width)
    b.bind("<Enter>", lambda e: b.config(bg=hover))
    b.bind("<Leave>", lambda e: b.config(bg=bg))
    b.bind("<ButtonRelease-1>", lambda e: command() if b.winfo_containing(e.x_root, e.y_root) is b else None)
    return b


def paint_sprite(c, s, left, bottom, color, hat):
    """Maskotun hareketsiz bir resmi (ayarlardaki önizleme için)."""
    _, body, eye, _ = palette_of(color)
    rows = SPRITE_BODY + LEGS_A
    top = bottom - len(rows) * s

    def px(r, col, fill):
        c.create_rectangle(left + col * s, top + r * s, left + (col + 1) * s, top + (r + 1) * s, fill=fill, width=0)
    for r, line in enumerate(rows):
        for col, ch in enumerate(line):
            if ch != ".":
                px(r, col, eye if ch == "E" else body)
    for r, col, n, h, fill in hat_pixels(hat, body, eye):
        c.create_rectangle(left + col * s, top + r * s, left + (col + n) * s, top + (r + h) * s, fill=fill, width=0)


class Settings:
    NOBODY = "(kimse)"
    PICK = "(kişi seç)"
    TABS = ("Kişiler", "Mesaj", "Gelenler", "Görünüm", "Genel", "Ekstra")
    STATE_KEYS = ("right", "left", "color", "colors", "size", "hat", "name", "bubble", "claude_jump", "open_links", "sounds",
                  "autostart", "own_hat_send")

    def __init__(self, app, mascot, tab=None, to=None):
        self.app = app
        self.mascot = mascot
        cfg = app.cfg
        self.asking = False                       # sunucudan yanıt bekleniyor
        self.sending = None                       # yoldaki mesajın kimliği
        self.contacts = copy.deepcopy(cfg["contacts"])
        self.colors = list(cfg["colors"])         # kaydedilmiş özel renkler (çalışma kopyası)
        self.saved = self.snapshot_of(self.state_of(cfg, self.contacts))

        w = self.win = tk.Toplevel(app.root)
        w.withdraw()                              # yeri belli olunca görünsün; yoksa Windows bazen köşede bırakıyor
        w.title("Maskot Ayarları")
        w.attributes("-topmost", True)
        w.resizable(False, False)
        w.configure(bg=UI_BG)
        w.protocol("WM_DELETE_WINDOW", self.cancel)
        w.bind("<Escape>", lambda e: self.cancel())
        for key, step in (("<Control-Tab>", 1), ("<Control-Shift-Tab>", -1)):
            w.bind(key, lambda e, n=step: self.next_tab(n))

        head = tk.Frame(w, bg=UI_SIDE)
        head.pack(fill="x")
        self.head_canvas = tk.Canvas(head, width=40, height=40, bg=UI_SIDE, highlightthickness=0)
        self.head_canvas.pack(side="left", padx=(16, 8), pady=8)
        tk.Label(head, text="Ağ Maskotu", font=UI_TITLE, bg=UI_SIDE, fg=UI_TEXT).pack(side="left")
        tk.Label(head, text=f"sürüm {APP_VERSION}", font=UI_SMALL, bg=UI_SIDE, fg=UI_MUTED).pack(
            side="left", padx=10, pady=(7, 0))

        mid = tk.Frame(w, bg=UI_BG)
        mid.pack(fill="both", expand=True)
        nav = tk.Frame(mid, bg=UI_SIDE, width=max(128, round(100 * ui_scale(w))))
        nav.pack(side="left", fill="y")
        nav.pack_propagate(False)
        self.content = tk.Frame(mid, bg=UI_BG, width=500,
                                height=515 + 43 * max(0, (len(HATS) + 3) // 4 - 2))
        self.content.pack(side="left", fill="both")
        self.content.pack_propagate(False)
        self.bar = ttk.Scrollbar(self.content, orient="vertical")            # yalnız sekme ekrana sığmayınca görünür
        self.view = tk.Canvas(self.content, bg=UI_BG, highlightthickness=0, yscrollcommand=self.bar.set)
        self.view.pack(side="left", fill="both", expand=True)
        self.bar.config(command=self.view.yview)
        self.sheet = tk.Frame(self.view, bg=UI_BG)
        self.sheet.pack_propagate(False)
        self.view.create_window(0, 0, anchor="nw", window=self.sheet)
        w.bind("<MouseWheel>", self.on_wheel)
        w.bind("<FocusIn>", self.on_focus)
        self.pages, self.nav_items, self.current_tab = {}, {}, None
        tk.Frame(nav, bg=UI_SIDE, height=8).pack()
        for name in self.TABS:
            item = tk.Frame(nav, bg=UI_SIDE, cursor="hand2")
            item.pack(fill="x")
            bar = tk.Frame(item, bg=UI_SIDE, width=4)
            bar.pack(side="left", fill="y")
            lbl = tk.Label(item, text=name, bg=UI_SIDE, fg=UI_TEXT, font=UI_FONT, anchor="w", padx=13, pady=9,
                           highlightthickness=1, highlightbackground=UI_SIDE, highlightcolor=UI_TEXT)
            named(lbl, role=ACC_TAB, on=lambda n=name: self.current_tab == n)
            lbl.pack(side="left", fill="x", expand=True)
            for wd in (item, lbl):
                wd.bind("<Button-1>", lambda e, n=name: self.show(n))
            self.arrows(lbl, name, lambda: {n: v[2] for n, v in self.nav_items.items()},
                        lambda n: (self.show(n), self.nav_items[n][2].focus_set()))
            self.nav_items[name] = (item, bar, lbl)
            self.pages[name] = tk.Frame(self.sheet, bg=UI_BG, padx=22, pady=16)

        self.build_contacts(self.pages["Kişiler"])
        self.build_message(self.pages["Mesaj"], to)
        self.build_look(self.pages["Görünüm"])
        self.build_general(self.pages["Genel"])
        self.extra = ExtraPage(self, self.pages["Ekstra"])
        self.got = InboxPage(self, self.pages["Gelenler"])

        tk.Frame(w, bg=UI_LINE, height=1).pack(fill="x")
        foot = tk.Frame(w, bg=UI_BG, padx=16, pady=10)
        foot.pack(fill="x")
        ui_button(foot, "Maskotu kapat", self.app.quit, "danger").pack(side="left")
        ui_button(foot, "Kaydet", self.save, "accent", width=8).pack(side="right")
        ui_button(foot, "İptal", self.cancel, width=8).pack(side="right", padx=8)
        self.dirty_label = tk.Label(foot, text="", bg=UI_BG, fg=UI_ACCENT_DARK, font=UI_SMALL)
        self.dirty_label.pack(side="right", padx=4)

        self.show(tab if tab in self.TABS else "Kişiler")
        self.refresh()
        self.refresh_messages()
        self.on_look_change()
        self.fit()
        access().watch(w)
        self.watch_dirty()
        w.update_idletasks()
        left, top, right, bottom = self.app.primary                    # görev çubuğu hariç; başlık çubuğu da sığsın
        w.geometry(f"+{(left + right - w.winfo_reqwidth()) // 2}"
                   f"+{top + max(0, (bottom - top - round(32 * ui_scale(w)) - w.winfo_reqheight()) // 2)}")
        w.deiconify()
        w.focus_force()

    def fit(self):
        """İçerik alanı en büyük sekmeye göre: %125, %150 ölçekte de hiçbir şey kesilmesin."""
        self.win.update_idletasks()
        pages = self.pages.values()
        _, top, _, bottom = self.app.primary
        # ekrana da sığsın (%175, %200): Kaydet görev çubuğunun altında kalmasın; mesaj listesi kısalır, öbür sekmeler kaydırılır
        rest = self.win.winfo_reqheight() - self.content.winfo_reqheight() + round(40 * ui_scale(self.win))
        width, need = max(500, *(p.winfo_reqwidth() for p in pages)), max(515, *(p.winfo_reqheight() for p in pages))
        height = min(bottom - top - rest, need)
        self.content.config(width=width + (self.bar.winfo_reqwidth() if height < need else 0), height=height)
        self.sheet_size = width, height
        self.lay_out()

    def lay_out(self):
        """Açık sekme görünen yerden uzunsa kaydırma çubuğu çıkar."""
        width, height = self.sheet_size
        page = self.pages[self.current_tab]
        page.update_idletasks()
        long = self.current_tab != "Mesaj" and page.winfo_reqheight() > height
        full = page.winfo_reqheight() if long else height
        self.sheet.config(width=width, height=full)
        self.view.config(scrollregion=(0, 0, width, full))
        self.view.yview_moveto(0)
        if long:
            self.bar.pack(side="right", fill="y", before=self.view)
        else:
            self.bar.pack_forget()

    def on_wheel(self, e):
        if not isinstance(e.widget, (tk.Text, tk.Listbox, ttk.Combobox, str)):
            self.scroll(e)

    def scroll(self, e):
        if self.bar.winfo_ismapped():
            self.view.yview_scroll(-1 if e.delta > 0 else 1, "units")
        return "break"

    def on_focus(self, e):
        """Tab ile gelinen düğme görünmeyen yerdeyse oraya kaydır."""
        if not self.bar.winfo_ismapped() or not str(e.widget).startswith(str(self.sheet) + "."):
            return
        y, h = e.widget.winfo_rooty() - self.sheet.winfo_rooty(), self.view.winfo_height()
        top = self.view.canvasy(0)
        if y < top or y + e.widget.winfo_height() > top + h:
            self.view.yview_moveto(max(0, y - h // 3) / self.sheet.winfo_height())

    # ---------------------------------------------------- küçük parçalar
    def section(self, parent, title, sub=None, top=14):
        tk.Label(parent, text=title, font=UI_H2, bg=UI_BG, fg=UI_TEXT, anchor="w").pack(fill="x", pady=(top, 0))
        if sub:
            tk.Label(parent, text=sub, font=UI_SMALL, bg=UI_BG, fg=UI_MUTED, anchor="w", justify="left",
                     wraplength=450).pack(fill="x")

    def card(self, parent, pady=(8, 0)):
        f = tk.Frame(parent, bg=UI_CARD, highlightthickness=1, highlightbackground=UI_LINE, padx=12, pady=10)
        f.pack(fill="x", pady=pady)
        return f

    def check(self, parent, var, text, hint=None, state="normal"):
        named(tk.Checkbutton(parent, text=text, variable=var, bg=UI_BG, activebackground=UI_BG, fg=UI_TEXT,
                       font=UI_FONT, anchor="w", selectcolor=UI_CARD, state=state,
                       highlightthickness=1, highlightbackground=UI_BG, highlightcolor=UI_TEXT,
                       bd=0, pady=0), hint=hint or "").pack(fill="x", pady=(7, 0))
        if hint:
            tk.Label(parent, text=hint, font=UI_SMALL, bg=UI_BG, fg=UI_MUTED, anchor="w", justify="left",
                     wraplength=440).pack(fill="x", padx=(24, 0))

    def arrows(self, w, key, group, pick):
        """Seçenek kümesinde klavye: Tab seçili olana gelir, oklar gezip seçer, Enter/boşluk seçer."""
        def move(step):
            keys = list(group())
            k = keys[(keys.index(key) + step) % len(keys)]
            pick(k)
            group()[k].focus_set()
            return "break"
        for name, step in (("<Up>", -1), ("<Left>", -1), ("<Down>", 1), ("<Right>", 1)):
            w.bind(name, lambda e, n=step: move(n))
        for name in ("<Return>", "<space>"):
            w.bind(name, lambda e: move(0))

    @staticmethod
    def one_stop(group, chosen):
        """Kümede Tab durağı tek olsun: seçili olan (o yoksa ilki)."""
        stop = chosen if chosen in group else next(iter(group), None)
        for k, w in group.items():
            w.config(takefocus=int(k == stop))

    def next_tab(self, step):
        self.show(self.TABS[(self.TABS.index(self.current_tab) + step) % len(self.TABS)])
        return "break"

    def show(self, name):
        for n, page in self.pages.items():
            page.pack_forget()
            item, bar, lbl = self.nav_items[n]
            on = n == name
            for wd in (item, lbl):
                wd.config(bg=UI_BG if on else UI_SIDE)
            lbl.config(highlightbackground=UI_BG if on else UI_SIDE)
            bar.config(bg=UI_ACCENT if on else UI_SIDE)
            lbl.config(font=UI_BOLD if on else UI_FONT, highlightbackground=UI_BG if on else UI_SIDE)
        self.pages[name].pack(fill="both", expand=True)
        self.current_tab = name
        if hasattr(self, "sheet_size"):
            self.lay_out()
        self.one_stop({n: v[2] for n, v in self.nav_items.items()}, name)
        if name == "Mesaj":
            self.msg_text.focus_set()
        else:                                     # odak gizlenen sayfada kalmasın
            self.nav_items[name][2].focus_set()

    def watch_dirty(self):
        if not self.win.winfo_exists():
            return
        self.dirty_label.config(text="● kaydedilmemiş değişiklik" if self.snapshot() != self.saved else "")
        self.show_files()
        access().sync(self.win)
        self.win.after(400, self.watch_dirty)

    # ---------------------------------------------------- sekmeler
    def build_contacts(self, p):
        me = f"{local_ip()}:{self.app.port}"
        c = self.card(p, pady=(0, 0))
        tk.Label(c, text="ADRESİM", font=("Segoe UI", 8, "bold"), bg=UI_CARD, fg=UI_MUTED).pack(anchor="w")
        row = tk.Frame(c, bg=UI_CARD)
        row.pack(fill="x")
        tk.Label(row, text=me, font=("Consolas", 12, "bold"), bg=UI_CARD, fg=UI_TEXT).pack(side="left")
        named(ui_button(row, "Kopyala", lambda: self.copy(me)), "Adresimi kopyala").pack(side="right")
        tk.Label(c, text="Aynı ağdakiler seni bu adresle ekler. Farklı ağdaysanız kodla eşleşin.",
                 font=UI_SMALL, bg=UI_CARD, fg=UI_MUTED).pack(anchor="w", pady=(4, 0))

        c = self.card(p)
        row = tk.Frame(c, bg=UI_CARD)
        row.pack(fill="x")
        left = tk.Frame(row, bg=UI_CARD)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text="İnternetten eşleş", font=UI_BOLD, bg=UI_CARD, fg=UI_TEXT).pack(anchor="w")
        self.cloud_label = tk.Label(left, text="", font=UI_SMALL, bg=UI_CARD, fg=UI_MUTED)
        self.cloud_label.pack(anchor="w")
        enter = ui_button(row, "Kod gir", self.enter_code)
        enter.pack(side="right")
        ui_button(row, "Kod oluştur", self.create_code).pack(side="right", padx=6)
        enter.lift()                              # Tab sırası soldan sağa olsun

        self.section(p, "Kişiler")
        lf = tk.Frame(p, bg=UI_BG)
        lf.pack(fill="x", pady=(6, 0))
        self.listbox = tk.Listbox(lf, height=6, width=44, activestyle="none", relief="flat", bd=0,
                                  highlightthickness=1, highlightbackground=UI_LINE, highlightcolor=UI_ACCENT,
                                  selectbackground=UI_ACCENT, selectforeground="#ffffff", font=UI_FONT)
        self.listbox.pack(side="left")
        named(self.listbox, "Kişiler", hint="Oklarla seç, Enter düzenler, Delete siler")
        self.listbox.bind("<Double-Button-1>", lambda e: self.edit())
        self.listbox.bind("<Return>", lambda e: self.edit())
        self.listbox.bind("<Delete>", lambda e: self.delete())
        self.listbox.bind("<FocusIn>", lambda e: self.contacts and self.selected() is None
                          and self.listbox.selection_set(0))
        bf = tk.Frame(lf, bg=UI_BG)
        bf.pack(side="left", padx=(10, 0), anchor="n")
        for text, cmd in (("Ekle", self.add), ("Düzenle", self.edit), ("Sil", self.delete)):
            ui_button(bf, text, cmd, width=8).pack(pady=(0, 6))

        sf = tk.Frame(p, bg=UI_BG)
        sf.pack(fill="x", pady=(12, 0))
        self.side_vars = {}
        for i, (side, label) in enumerate((("left", "◀  Sola atınca"), ("right", "Sağa atınca  ▶"))):
            tk.Label(sf, text=label, bg=UI_BG, fg=UI_TEXT, font=UI_FONT).grid(row=i, column=0, sticky="w", pady=3)
            var = tk.StringVar(value=self.app.cfg[side] or self.NOBODY)
            cb = ttk.Combobox(sf, textvariable=var, state="readonly", width=30, font=UI_FONT)
            cb.grid(row=i, column=1, sticky="w", padx=10, pady=3)
            named(cb, "Sola atınca kime gitsin" if side == "left" else "Sağa atınca kime gitsin")
            self.side_vars[side] = (var, cb)

    def build_message(self, p, to):
        self.section(p, "Mesaj gönder", "Maskotun zarfı alır, roketle arkadaşına uçar, mesajı onun ekranında "
                                        "söyler ve geri gelir. İnternetten eşleştiğin arkadaşın çevrimdışıysa mesaj 24 saat bekler.", top=0)
        row = tk.Frame(p, bg=UI_BG)
        row.pack(fill="x", pady=(10, 6))
        tk.Label(row, text="Kime", bg=UI_BG, fg=UI_TEXT, font=UI_FONT).pack(side="left")
        self.to_var = tk.StringVar()
        self.to_combo = ttk.Combobox(row, textvariable=self.to_var, state="readonly", width=30, font=UI_FONT)
        named(self.to_combo, "Kime").pack(side="left", padx=10)
        self.initial_to = to
        self.msg_text = tk.Text(p, height=4, width=52, wrap="word", font=("Segoe UI", 11), relief="flat",
                                highlightthickness=1, highlightbackground=UI_LINE, highlightcolor=UI_ACCENT,
                                padx=8, pady=6, undo=True, bg=UI_CARD, fg=UI_TEXT, insertbackground=UI_TEXT)
        self.msg_text.pack(fill="x")
        self.msg_text.bind("<KeyRelease>", lambda e: self.update_count())
        named(self.msg_text, "Mesaj", hint=f"En çok {MSG_MAX} harf, Ctrl+Enter gönderir")
        self.msg_text.bind("<Control-Return>", lambda e: (self.send_msg(), "break")[1])
        self.app.extras.paste_feeds(self.msg_text, self.set_status)
        row = tk.Frame(p, bg=UI_BG)
        row.pack(fill="x", pady=(6, 0))
        self.count_label = tk.Label(row, text=f"0/{MSG_MAX}", bg=UI_BG, fg=UI_MUTED, font=UI_SMALL)
        self.count_label.pack(side="left")
        tk.Label(row, text="  ·  Ctrl+Enter ile gönder", bg=UI_BG, fg=UI_MUTED, font=UI_SMALL).pack(side="left")
        ui_button(row, "Gönder  ➤", self.send_msg, "accent").pack(side="right")
        self.msg_status = tk.Label(p, text="", bg=UI_BG, fg=UI_MUTED, font=UI_SMALL, anchor="w")
        named(self.msg_status, live=True).pack(fill="x", pady=(4, 0))

        row = tk.Frame(p, bg=UI_BG)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="Son mesajlar", font=UI_H2, bg=UI_BG, fg=UI_TEXT).pack(side="left")
        ui_button(row, "Geçmişi temizle", self.clear_log, "link").pack(side="right")
        self.log_text = tk.Text(p, height=9, width=52, wrap="word", state="disabled", relief="flat", bg=UI_CARD,
                                highlightthickness=1, highlightbackground=UI_LINE, font=UI_FONT, padx=10, pady=8,
                                cursor="arrow", takefocus=1, highlightcolor=UI_ACCENT)
        named(self.log_text, "Son mesajlar")
        for box in (self.msg_text, self.log_text):        # Tab yazı eklemesin, sıradakine geçsin
            box.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
            box.bind("<Shift-Tab>", lambda e: (e.widget.tk_focusPrev().focus_set(), "break")[1])
            box.bind("<Control-Tab>", lambda e: self.next_tab(1))      # yoksa yukarıdakiler Ctrl'lüyü de yakalar
            box.bind("<Control-Shift-Tab>", lambda e: self.next_tab(-1))
        self.log_text.pack(fill="both", expand=True, pady=(6, 0))
        lt = self.log_text
        lt.tag_configure("meta_out", justify="right", foreground=UI_MUTED, font=UI_SMALL)
        lt.tag_configure("body_out", justify="right", foreground=UI_ACCENT_DARK, spacing3=8)
        lt.tag_configure("meta_in", justify="left", foreground=UI_MUTED, font=UI_SMALL)
        lt.tag_configure("body_in", justify="left", foreground=UI_TEXT, spacing3=8)
        lt.tag_configure("empty", justify="center", foreground=UI_MUTED)

    def build_look(self, p):
        top = tk.Frame(p, bg=UI_BG)
        top.pack(fill="x")
        prev = tk.Frame(top, bg=UI_CARD, highlightthickness=1, highlightbackground=UI_LINE)
        prev.pack(side="left", anchor="n")
        self.preview = tk.Canvas(prev, width=150, height=150, bg=UI_CARD, highlightthickness=0)
        self.preview.pack(padx=8, pady=(8, 0))
        self.preview_name = tk.Label(prev, text="", font=UI_BOLD, bg=UI_CARD, fg=UI_TEXT)
        self.preview_name.pack(pady=(0, 8))

        right = tk.Frame(top, bg=UI_BG)
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))
        tk.Label(right, text="Renk", font=UI_H2, bg=UI_BG, fg=UI_TEXT, anchor="w").pack(fill="x")
        self.color_var = tk.StringVar(value=self.app.cfg["color"])
        sw = tk.Frame(right, bg=UI_BG)
        sw.pack(fill="x", pady=(6, 0))
        self.swatches = {}
        for key, (label, body, _, _) in PALETTES.items():
            self.swatches[key] = self.swatch(sw, body, label, lambda k=key: self.pick_color(k), key=key)
        self.swatch(sw, "#ffffff", "Yeni özel renk", self.custom_color, plus=True)
        self.custom_row = tk.Frame(right, bg=UI_BG)     # kaydedilmiş özel renkler
        self.custom_row.pack(fill="x")
        self.custom_swatches = {}
        self.color_name = tk.Label(right, text="", font=UI_SMALL, bg=UI_BG, fg=UI_MUTED, anchor="w")
        self.color_name.pack(fill="x", pady=(4, 0))
        self.render_colors()

        tk.Label(right, text="Adı", font=UI_H2, bg=UI_BG, fg=UI_TEXT, anchor="w").pack(fill="x", pady=(14, 0))
        self.name_var = tk.StringVar(value=self.app.cfg["name"])
        e = tk.Entry(right, textvariable=self.name_var, font=("Segoe UI", 11), relief="flat", width=22,
                     highlightthickness=1, highlightbackground=UI_LINE, highlightcolor=UI_ACCENT, bg=UI_CARD)
        named(e, "Maskotun adı").pack(anchor="w", pady=(6, 0), ipady=3)
        self.name_var.trace_add("write", lambda *a: self.on_name_change())
        tk.Label(right, text=f"Mesaj baloncuklarında arkadaşının ekranında görünür (en çok {NAME_MAX} harf).",
                 font=UI_SMALL, bg=UI_BG, fg=UI_MUTED, anchor="w", justify="left", wraplength=280).pack(fill="x")

        row = tk.Frame(p, bg=UI_BG)
        row.pack(fill="x", pady=(12, 0))
        tk.Label(row, text="Boyut", font=UI_H2, bg=UI_BG, fg=UI_TEXT).pack(side="left", padx=(0, 12))
        self.size_var = tk.StringVar(value=self.app.cfg["size"])
        self.size_items = {}
        for key, (label, _) in SIZES.items():
            b = tk.Label(row, text=label, font=UI_FONT, bg=UI_CARD, fg=UI_TEXT, width=9, pady=4, cursor="hand2",
                         highlightthickness=1, highlightbackground=UI_LINE, highlightcolor=UI_TEXT)
            b.pack(side="left", padx=(0, 6))
            named(b, f"Boyut: {label}", role=ACC_RADIO, on=lambda k=key: self.size_var.get() == k)
            b.bind("<Button-1>", lambda e, k=key: self.pick_size(k))
            self.arrows(b, key, lambda: self.size_items, self.pick_size)
            self.size_items[key] = b
        tk.Label(row, text="(bu ekrandaki maskotlar)", font=UI_SMALL, bg=UI_BG, fg=UI_MUTED).pack(side="left")

        self.hat_head = tk.Frame(p, bg=UI_BG)
        self.hat_head.pack(fill="x", pady=(10, 0))
        box = tk.Frame(self.hat_head, bg=UI_BG)
        box.pack(side="left")
        self.section(box, "Aksesuar", "Arkadaşının ekranında da görünür.", top=0)
        self.hat_var = tk.StringVar(value=self.app.cfg["hat"])
        grid = tk.Frame(p, bg=UI_BG)
        grid.pack(fill="x", pady=(8, 0))
        grid.columnconfigure((0, 1, 2, 3), weight=1, uniform="hat")
        self.hat_items = {}
        for i, (key, (label, *_)) in enumerate(HATS.items()):
            b = tk.Label(grid, text=label, font=UI_FONT, bg=UI_CARD, fg=UI_TEXT, padx=2, pady=6,
                         cursor="hand2", highlightthickness=1, highlightbackground=UI_LINE, highlightcolor=UI_TEXT)
            b.grid(row=i // 4, column=i % 4, padx=(0, 6), pady=(0, 8), sticky="ew")
            named(b, f"Aksesuar: {label}", role=ACC_RADIO, on=lambda k=key: self.hat_var.get() == k)
            b.bind("<Button-1>", lambda e, k=key: self.pick_hat(k))
            self.arrows(b, key, lambda: self.hat_items, self.pick_hat)
            self.hat_items[key] = b
        ui_button(self.hat_head, "Kendi aksesuarlarım…", self.open_own_hats, "link").pack(side="right")
        self.own_hat_var = tk.BooleanVar(value=self.app.cfg["own_hat_send"])
        if any(k.startswith(OWN_PREFIX) for k in HATS):
            self.check(p, self.own_hat_var, "Kendi çizdiğim aksesuar arkadaşımda da görünsün",
                       "Açarsan taktığın çizim maskotunla birlikte arkadaşına gider (0.8.9'dan yeni sürüm gerekir). "
                       "Kapalıyken onda aksesuarsız görünürsün.")

    def swatch(self, parent, fill, tip, command, plus=False, grid=None, key=None):
        c = tk.Canvas(parent, width=34, height=34, bg=UI_BG, highlightthickness=1, highlightbackground=UI_BG,
                      highlightcolor=UI_TEXT, takefocus=1, cursor="hand2")
        if grid:
            c.grid(row=grid[0], column=grid[1], padx=(0, 6), pady=(6, 0))
        else:
            c.pack(side="left", padx=(0, 6))
        c.create_oval(3, 3, 31, 31, fill=fill, outline=UI_LINE, width=1, tags="dot")
        c.create_oval(1, 1, 33, 33, outline="", width=3, tags="ring")
        if plus:
            c.create_text(17, 17, text="+", font=("Segoe UI", 13, "bold"), fill=UI_MUTED, tags="plus")
        c.bind("<Button-1>", lambda e: command())
        if plus:
            named(c, tip, role=ACC_BUTTON)
            for k in ("<Return>", "<space>"):
                c.bind(k, lambda e: command())
        else:
            named(c, f"Renk: {tip}", role=ACC_RADIO, on=lambda: self.color_var.get() == key)
            self.arrows(c, key, lambda: {**self.swatches, **self.custom_swatches}, self.pick_color)
        return c

    def build_general(self, p):
        self.section(p, "Davranış", top=0)
        cfg = self.app.cfg
        self.autostart_var = tk.BooleanVar(value=cfg["autostart"])
        self.check(p, self.autostart_var, "Windows açılınca başlat",
                   "Bilgisayar açılıp oturum açınca maskot kendiliğinden gelir."
                   if getattr(sys, "frozen", False) else "Sadece Maskot.exe ile çalışır.",
                   state="normal" if getattr(sys, "frozen", False) else "disabled")
        self.sounds_var = tk.BooleanVar(value=cfg["sounds"])
        self.check(p, self.sounds_var, "Sesler", "Yutunca, fırlatınca, misafir ve mesaj gelince kısa, kısık sesler.")
        self.links_var = tk.BooleanVar(value=cfg["open_links"])
        self.check(p, self.links_var, "Gelen bağlantıları tarayıcıda hemen aç",
                   "Kapalıysa bağlantı İndirilenler'e kısayol olarak kaydedilir.")
        self.claude_var = tk.BooleanVar(value=cfg["claude_jump"])
        self.check(p, self.claude_var, "Ekranda \"Claude\" yazısı çıkınca üstüne zıplasın",
                   "Ekran Windows'un yazı tanımasıyla sadece bu bilgisayarda okunur, hiçbir yere gönderilmez."
                   if CLAUDE_OCR else "Bu bilgisayarda yazı tanıma yok.", state="normal" if CLAUDE_OCR else "disabled")
        self.bubble_var = tk.BooleanVar(value=cfg["bubble"])
        self.check(p, self.bubble_var, "\"Yeni proje\" baloncuğu kendiliğinden çıksın",
                   "Kapalıyken de aşağıdaki \"Yeni proje…\" ya da maskota orta tıkla açılır.")

        self.section(p, "Diğer")
        row = tk.Frame(p, bg=UI_BG)
        row.pack(fill="x", pady=(8, 0))
        ui_button(row, "Yeni proje…", self.new_project).pack(side="left")
        ui_button(row, "Güncellemeleri denetle", lambda: self.app.check_updates(manual=True)).pack(side="left", padx=8)

        # sürükle-bırak ve sağ tık yapamayan da klavyeyle dosya verip gönderebilsin
        c = self.files_card = self.card(p, pady=(14, 0))
        self.files_label = tk.Label(c, text="", bg=UI_CARD, fg=UI_TEXT, font=UI_FONT, anchor="w", justify="left",
                                    wraplength=440)
        self.files_label.pack(fill="x")
        row = tk.Frame(c, bg=UI_CARD)
        row.pack(fill="x", pady=(8, 0))
        if self.mascot.is_own:
            ui_button(row, "Dosya ver…", self.give_files).pack(side="left", padx=(0, 6))
            self.send_button = ui_button(row, "Gönder…", self.send_files)
            self.send_button.pack(side="left", padx=(0, 6))
        ui_button(row, "Geri ver", self.give_back).pack(side="left")
        self.show_files()

    def show_files(self):
        files = [os.path.basename(f) for f in self.mascot.files]
        text = "Ağzındaki dosyalar: " + ", ".join(f if len(f) <= 28 else f[:27] + "…" for f in files[:3])
        text += f" ve {len(files) - 3} dosya daha" if len(files) > 3 else ""
        text = text if files else "Ağzında dosya yok."
        if text != self.files_label["text"]:
            self.files_label.config(text=text)
            if self.current_tab:                  # pencere açıkken uzadı: alttaki düğmeler sıkışmasın
                self.fit()

    def give_files(self):
        """Klavyeyle dosya verme: maskotun üstüne bırakmakla aynı."""
        paths = [p for p in filedialog.askopenfilenames(parent=self.win, title="Maskota dosya ver") if os.path.exists(p)]
        m = self.app.own
        if not paths:
            return
        if m.away or m.busy:
            messagebox.showinfo("Dosya ver", "Maskot şu an meşgul ya da başka yerde; birazdan tekrar dene.", parent=self.win)
            return
        m.on_drop(types.SimpleNamespace(data=tuple(paths), action="copy"))

    def send_files(self):
        b, own = self.send_button, self.app.own
        why = ("Maskotun şu an başka yerde; dönünce tekrar dene." if own.away else
               "Önce maskota bir dosya ver." if not own.files else
               "Önce Kişiler sekmesinden bir arkadaş ekle (ve kaydet)." if not self.app.cfg["contacts"] else None)
        if why:
            messagebox.showinfo("Gönder", why, parent=self.win)
            return
        self.app.send_menu(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height(), self.win)

    # ---------------------------------------------------- görünüm
    def open_own_hats(self):
        """Kendi PNG aksesuarlarının klasörünü açar (yeni dosyalar program yeniden açılınca gelir)."""
        folder = own_hats_dir(self.app.cfg_path)
        os.makedirs(folder, exist_ok=True)
        messagebox.showinfo("Kendi aksesuarlarım", "Açılacak klasöre şeffaf arka planlı PNG koy, sonra maskotu kapatıp aç.\n\n"
                            "Ölçü: 12x16 ya da 16x16 piksel (ya da tam 2, 3, 4 katı). Üst 7 satır başın üstü, alt 9 satır "
                            "gövde. Dosyanın adı aksesuarın adı olur.", parent=self.win)
        os.startfile(folder)

    def pick_size(self, key):
        self.size_var.set(key)
        self.on_look_change()

    def pick_hat(self, key):
        self.hat_var.set(key)
        self.on_look_change()

    def pick_color(self, key):
        self.color_var.set(key)
        self.on_look_change()

    def custom_color(self):
        """"+": yeni özel renk seçtirir ve listeye ekler (öncekiler durur)."""
        from tkinter import colorchooser
        if len(self.colors) >= CUSTOM_COLORS_MAX:
            messagebox.showinfo("Özel renk", f"En çok {CUSTOM_COLORS_MAX} özel renk saklanır.\n"
                                "Yer açmak için kullanmadığın bir renge sağ tıklayıp sil.", parent=self.win)
            return
        cur = palette_of(self.color_var.get())[1]
        rgb, hexcode = colorchooser.askcolor(color=cur, parent=self.win, title="Maskotun rengi")
        if hexcode:
            self.add_color(hexcode.lower())

    def add_color(self, color):
        if color not in self.colors:
            self.colors.append(color)
            self.render_colors()
            self.fit()
        self.pick_color(color)

    def delete_color(self, color):
        if not ask(self.win, "Rengi sil", f"Özel renk {color} silinsin mi?", "Sil", "Vazgeç"):
            return
        self.colors.remove(color)
        self.render_colors()
        self.pick_color(DEFAULT_COLOR if self.color_var.get() == color else self.color_var.get())
        {**self.swatches, **self.custom_swatches}[self.color_var.get()].focus_set()      # silinen düğmedeki odak kaybolmasın

    def render_colors(self):
        for c in self.custom_swatches.values():
            c.destroy()
        self.custom_swatches = {}
        for i, color in enumerate(self.colors):
            c = self.swatch(self.custom_row, color, color, lambda k=color: self.pick_color(k), grid=(i // 6, i % 6),
                            key=color)
            named(c, f"Özel renk: {color}", hint="Delete siler")
            for how in ("<Button-3>", "<Delete>"):
                c.bind(how, lambda e, k=color: self.delete_color(k))
            self.custom_swatches[color] = c

    def on_name_change(self):
        v = self.name_var.get()
        if len(v) > NAME_MAX:
            self.name_var.set(v[:NAME_MAX])
            return
        self.update_preview()

    def on_look_change(self):
        """Seçilen renk ve aksesuar maskotta hemen görünür; İptal edilirse eski hâline döner."""
        color, hat = self.color_var.get(), self.hat_var.get()
        self.app.own.color, self.app.own.hat = color, hat
        for key, c in [*self.swatches.items(), *self.custom_swatches.items()]:
            c.itemconfig("ring", outline=UI_ACCENT if key == color else "")
        custom = color not in PALETTES
        self.color_name.config(text=(f"Özel renk {color}" if custom else palette_of(color)[0])
                               + ("  ·  silmek için sağ tıkla ya da Delete" if self.colors else ""))
        size = self.size_var.get()
        self.app.apply_size(size)
        for b, on in [(b, k == hat) for k, b in self.hat_items.items()] + \
                     [(b, k == size) for k, b in self.size_items.items()]:
            b.config(bg="#fbe9e2" if on else UI_CARD, highlightbackground=UI_ACCENT if on else UI_LINE,
                     font=UI_BOLD if on else UI_FONT)
        self.one_stop({**self.swatches, **self.custom_swatches}, color)
        self.one_stop(self.size_items, size)
        self.one_stop(self.hat_items, hat)
        self.update_preview()

    def update_preview(self):
        color, hat = self.color_var.get(), self.hat_var.get()
        self.preview.delete("all")
        paint_sprite(self.preview, 9, 75 - 6 * 9, 140, color, hat)
        self.preview_name.config(text=self.name_var.get().strip() or "(adsız)")
        self.head_canvas.delete("all")
        paint_sprite(self.head_canvas, 3, 2, 38, color, hat)

    # ---------------------------------------------------- mesaj
    def update_count(self):
        n = len(self.msg_text.get("1.0", "end").strip())
        self.count_label.config(text=f"{n}/{MSG_MAX}", fg=UI_DANGER if n > MSG_MAX else UI_MUTED)

    def draft(self):
        return self.msg_text.get("1.0", "end").strip()

    def set_status(self, text, kind="muted"):
        self.msg_status.config(text=text, fg={"muted": UI_MUTED, "bad": UI_DANGER, "ok": UI_OK}[kind])

    def send_msg(self):
        text, name = self.draft(), self.to_var.get()
        if not self.app.cfg["contacts"]:
            self.set_status("Önce Kişiler sekmesinden bir arkadaş ekle (ve kaydet).", "bad")
            return
        if not self.app.contact_by_name(name):
            self.set_status("Kime gideceğini seç.", "bad")
            return
        if not text:
            self.set_status("Önce bir şey yaz.", "bad")
            return
        if len(text) > MSG_MAX:
            self.set_status(f"Mesaj çok uzun ({len(text)}/{MSG_MAX}).", "bad")
            return
        m = self.app.own
        if m.files and not m.away and not ask(
                self.win, "Mesaj", f"Maskotunun ağzında {len(m.files)} dosya var; mesajla birlikte onlar da "
                                   f"{name} kişisine gidecek. Gönderilsin mi?", "Birlikte gönder", "Vazgeç"):
            return
        err = self.app.send_message(name, text)
        if err:
            self.set_status(err, "bad")
            return
        self.msg_text.delete("1.0", "end")
        self.update_count()
        self.sending = self.app.own.say_to["mid"]
        self.set_status(f"Maskotun mesajı {name} kişisine götürüyor…")

    def message_bounced(self, name, text):
        if self.draft():
            self.set_status(f"{name} kişisine mesaj gitmedi; metni aşağıdaki geçmişte.", "bad")
            return
        self.msg_text.insert("1.0", text)        # mesaj kaybolmasın: kutuya geri koy
        self.update_count()
        self.to_var.set(name if name in self.to_combo["values"] else self.PICK)       # başkasına gitmesin
        self.set_status(f"Mesaj {name} kişisine gitmedi; yazdığın kutuda duruyor.", "bad")

    def refresh_messages(self):
        lt = self.log_text
        lt.config(state="normal")
        lt.delete("1.0", "end")
        lt.tag_delete(*[t for t in lt.tag_names() if t.startswith("link")], "link")
        log = self.app.cfg["msg_log"]
        if not log:
            lt.insert("end", "\nHenüz mesaj yok.", "empty")
        for e in log:
            try:
                when = time.strftime("%d.%m %H:%M", time.localtime(e.get("t", 0)))
            except (TypeError, ValueError, OSError, OverflowError):
                when = "?"
            if e.get("dir") == "out":
                held = e.get("held") and e.get("ok") is None and not e.get("lost") and time.time() - e.get("t", 0) < 26 * 3600
                got = REACTION_TEXT.get(e.get("react"), "") if isinstance(e.get("react"), str) else ""
                state = "✓✓ görüldü" if e.get("seen") else "geri alındı" if e.get("back") else \
                    {True: "✓ iletildi", False: "✗ gitmedi"}.get(e.get("ok"), "⏳ açılınca iletilecek" if held
                                                                 else "sonucu bilinmiyor" if e.get("held") else "gidiyor…")
                lt.insert("end", f"Sen → {e.get('who', '?')}  ·  {when}  ·  {state}{'  ' + got if got else ''}", "meta_out")
                if held:
                    tag = f"link_geri_{e.get('id')}"
                    lt.insert("end", "  ·  geri al", ("meta_out", tag))
                    lt.tag_configure(tag, underline=True, foreground=UI_ACCENT_DARK)
                    lt.tag_bind(tag, "<Button-1>", lambda ev, e=e: self.take_back(e))
                    lt.tag_bind(tag, "<Enter>", lambda ev: lt.config(cursor="hand2"))
                    lt.tag_bind(tag, "<Leave>", lambda ev: lt.config(cursor="arrow"))
                lt.insert("end", "\n", "meta_out")
                insert_linked(lt, f"{e.get('text', '')}\n", ("body_out",), self.app.open_link)
                if e.get("ok") is True and self.sending and e.get("id") == self.sending:
                    self.sending = None
                    self.set_status(f"Mesaj {e.get('who')} kişisine iletildi ✓", "ok")
            else:
                lt.insert("end", f"{e.get('who', '?')}  ·  {when}\n", "meta_in")
                insert_linked(lt, f"{e.get('text', '')}\n", ("body_in",), self.app.open_link)
        lt.config(state="disabled")
        lt.see("end")

    def take_back(self, e):
        """Arkadaşının posta kutusunda bekleyen mesajı geri al (onayla)."""
        text = e.get("text", "")
        if not ask(self.win, "Mesajı geri al", f"{e.get('who')} için bekleyen mesaj silinsin mi?\n\n"
                   f"“{text[:120]}{'…' if len(text) > 120 else ''}”", "Sil", "Vazgeç"):
            return
        app = self.app

        def then(r):
            if r is True:
                app.set_held(e.get("id"), ok=False, back=True)
            elif r is None:                      # sunucuda yok: alındı mı, süresi mi doldu, bilinmiyor
                app.set_held(e.get("id"), lost=True)
                r = "mesaj artık beklemiyor"
            if app.settings:
                app.settings.set_status("Mesaj geri alındı." if r is True else f"Geri alınamadı: {r}", "ok" if r is True else "bad")
        app.cloud.take_back(e["held"], then)

    def clear_log(self):
        old = list(self.app.cfg["msg_log"])
        if not old:
            return
        if ask(self.win, "Mesaj geçmişi", f"{len(old)} mesajlık geçmiş silinsin mi?\nBu geri alınamaz.", "Sil", "Vazgeç"):
            # soru açıkken gelen mesaj kalır: silinmesi sorulmadı
            self.app.cfg["msg_log"] = [e for e in self.app.cfg["msg_log"] if not any(e is o for o in old)]
            save_config(self.app.cfg_path, self.app.cfg)
            self.refresh_messages()

    # ---------------------------------------------------- durum
    @classmethod
    def state_of(cls, cfg, contacts):
        d = {k: cfg[k] for k in cls.STATE_KEYS}
        d["contacts"] = contacts
        return d

    @staticmethod
    def snapshot_of(state):
        return json.dumps(state, sort_keys=True)

    def current(self):
        def val(side):
            v = self.side_vars[side][0].get()
            return None if v == self.NOBODY else v
        return {"contacts": self.contacts, "right": val("right"), "left": val("left"),
                "color": self.color_var.get(), "colors": list(self.colors), "size": self.size_var.get(),
                "hat": self.hat_var.get(),
                "name": self.name_var.get().strip()[:NAME_MAX], "bubble": self.bubble_var.get(),
                "claude_jump": self.claude_var.get(), "open_links": self.links_var.get(),
                "sounds": self.sounds_var.get(), "autostart": self.autostart_var.get(),
                "own_hat_send": self.own_hat_var.get(), **self.extra.values()}

    def snapshot(self):
        return self.snapshot_of(self.current())

    def refresh(self):
        cloud = self.app.cloud
        if not websocket:
            state = "internet bağlantısı yok: websocket-client kurulu değil"
        else:
            state = "● sunucuya bağlı" if cloud.connected else "sunucuya bağlanılıyor…"
        self.cloud_label.config(text=state, fg=UI_OK if websocket and cloud.connected else UI_MUTED)
        sel = self.selected()
        self.listbox.delete(0, "end")
        if not self.contacts:
            self.listbox.insert("end", "  Henüz kimse yok — Ekle'ye bas ya da kodla eşleş.")
            self.listbox.itemconfig(0, fg=UI_MUTED, selectbackground=UI_CARD, selectforeground=UI_MUTED)
        for c in self.contacts:
            if c.get("cloud"):
                cid = c["cloud"]
                on = cloud.online.get(cid)
                where = ("çevrimiçi" + (", aynı ağda" if cloud.lan.get(cid) else "")) if on else "çevrimdışı"
                self.listbox.insert("end", f"  {'●' if on else '○'}  {c['name']}  —  internet ({where})")
                continue
            try:
                ver = self.app.net.peer_version.get(parse_addr(c["addr"]))
            except ValueError:
                ver = None
            extra = f"  (sürüm {ver})" if ver else ""
            self.listbox.insert("end", f"  ⌂  {c['name']}  —  {c['addr']}{extra}")
        if sel is not None and sel < len(self.contacts):
            self.listbox.selection_set(sel)
        if sel is not None and self.contacts:       # oklar kaldığı satırdan sürsün
            self.listbox.activate(min(sel, len(self.contacts) - 1))
            self.listbox.see("active")
        names = [self.NOBODY] + [c["name"] for c in self.contacts]
        for var, cb in self.side_vars.values():
            cb["values"] = names
            if var.get() not in names:
                var.set(self.NOBODY)
        saved = [c["name"] for c in self.app.cfg["contacts"]]   # mesaj sadece kayıtlı kişilere
        self.to_combo["values"] = saved
        if self.to_var.get() not in saved + [self.PICK]:
            cfg = self.app.cfg
            pick = next((n for n in (self.initial_to, cfg["right"], cfg["left"]) if n in saved),
                        saved[0] if saved else "")
            self.to_var.set(pick)
        if self.initial_to in saved:
            self.to_var.set(self.initial_to)
            self.initial_to = None

    def selected(self):
        sel = self.listbox.curselection()
        return sel[0] if sel and self.contacts else None

    def copy(self, text):
        self.win.clipboard_clear()
        self.win.clipboard_append(text)

    def contact_form(self, name="", addr=""):
        """Kişi ekle/düzenle formu. (ad, adres) ya da None döner. addr None ise internet
        kişisidir: sadece adı değişir."""
        cloud = addr is None
        d = tk.Toplevel(self.win)
        d.title("Kişi")
        d.attributes("-topmost", True)
        d.resizable(False, False)
        f = tk.Frame(d, padx=14, pady=12)
        f.pack()
        tk.Label(f, text="Ad:").grid(row=0, column=0, sticky="w")
        ne, ae = tk.Entry(f, width=26), tk.Entry(f, width=26)
        ne.insert(0, name)
        ne.grid(row=0, column=1, padx=6, pady=3)
        if cloud:
            tk.Label(f, text="Bağlantı:").grid(row=1, column=0, sticky="w")
            tk.Label(f, text="internet (kodla eşleşti)").grid(row=1, column=1, sticky="w", padx=6)
        else:
            tk.Label(f, text="Adres (IP veya IP:port):").grid(row=1, column=0, sticky="w")
            ae.insert(0, addr)
            ae.grid(row=1, column=1, padx=6, pady=3)
        named(ne, "Ad")
        named(ae, "Adres (IP veya IP:port)")
        err = named(tk.Label(f, text="", fg="#b00020"), live=True)
        err.grid(row=2, column=0, columnspan=2)
        result = {"v": None}

        def ok():
            n, ad = ne.get().strip(), (None if cloud else ae.get().strip())
            if not n or ad == "":
                err.config(text="Ad ve adres boş olamaz")
                return
            if not cloud and not valid_addr(ad):
                err.config(text="Adres geçersiz (ör. 192.168.1.20 veya 192.168.1.20:5050)")
                return
            if n == self.NOBODY:
                err.config(text="Bu ad kullanılamaz")
                return
            if n != name and any(c["name"] == n for c in self.contacts):
                err.config(text="Bu adla bir kişi zaten var")
                return
            result["v"] = (n, ad)
            d.destroy()

        def cancel():
            changed = ne.get().strip() != name or (not cloud and ae.get().strip() != addr)
            if changed and not ask(d, "Kişi", "Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç"):
                return
            d.destroy()
        b = tk.Frame(f)
        b.grid(row=3, column=0, columnspan=2, pady=(8, 0), sticky="e")
        no = enter_presses(tk.Button(b, text="İptal", width=9, command=cancel))
        no.pack(side="right", padx=4)
        tk.Button(b, text="Tamam", width=9, command=ok).pack(side="right")
        no.lift()                                 # Tab sırası: Tamam, İptal
        d.protocol("WM_DELETE_WINDOW", cancel)
        d.bind("<Escape>", lambda e: cancel())
        d.bind("<Return>", lambda e: ok())
        access().watch(d)
        ne.focus_set()
        d.grab_set()
        before = focus_of(self.win)
        self.win.wait_window(d)
        if before and before.winfo_exists():
            before.focus_set()
        return result["v"]

    def add(self):
        r = self.contact_form()
        if r:
            self.contacts.append({"name": r[0], "addr": r[1]})
            self.refresh()

    def edit(self):
        i = self.selected()
        if i is None:
            return
        c = self.contacts[i]
        r = self.contact_form(c["name"], None if c.get("cloud") else c["addr"])
        if r:
            old = c["name"]
            c["name"] = r[0]
            if not c.get("cloud"):
                c["addr"] = r[1]
            for var, _ in self.side_vars.values():      # ad değiştiyse sağ/sol seçimini taşı
                if var.get() == old:
                    var.set(r[0])
            self.refresh()

    def delete(self):
        i = self.selected()
        if i is None:
            return
        c = self.contacts[i]
        if c.get("cloud"):
            text = (f"\"{c['name']}\" (internet) kişilerden silinsin mi?\n"
                    "Kaydedince eşleşme iki taraftan da kalkar; yeniden eklemek için yeni kod gerekir.")
        else:
            text = (f"\"{c['name']}\" ({c['addr']}) kişilerden silinsin mi?\n"
                    "Bu kişiden artık maskot ve dosya kabul edilmez.")
        if ask(self.win, "Kişiyi sil", text, "Sil", "Vazgeç"):
            self.contacts = [x for x in self.contacts if x is not c]      # soru açıkken liste değişmiş olabilir
            self.refresh()

    # --- internetten eşleşme (sunucuda hemen olur; kişi hemen kaydedilir)
    def ask_server(self, path, body, then):
        """İstek arka planda: sunucu yavaşsa pencere ve maskotlar donmasın. then(durum, yanıt) pencere hâlâ açıksa çağrılır."""
        if self.asking:
            return
        self.asking = True
        self.cloud_label.config(text="sunucuya soruluyor…", fg=UI_MUTED)

        def done(result):
            self.asking = False
            if self.app.settings is self:
                self.refresh()
                self.app.root.after(0, lambda: then(*result))      # ileti kutusu döngüyü tutmasın
            elif path == "/pair/join" and result[0] == 200 and result[1].get("id"):
                self.app.add_cloud_contact(result[1]["id"], result[1].get("name"))
        self.app.in_background(lambda: self.app.cloud.request("POST", path, body), done)

    def create_code(self):
        self.ask_server("/pair/create", {"name": self.app.cloud.name}, self.code_created)

    def code_created(self, status, r):
        if status != 200 or not r.get("code"):
            messagebox.showerror("Eşleşme", f"Kod alınamadı: {r.get('error', '')}", parent=self.win)
            return
        self.copy(r["code"])
        messagebox.showinfo(
            "Eşleşme kodu",
            f"Arkadaşına bu kodu söyle:\n\n        {r['code']}\n\n"
            f"(panoya kopyalandı)\n{r.get('minutes', 10)} dakika geçerli, tek kullanımlık. Arkadaşın "
            "Ayarlar → Kod gir ile yazınca ikiniz de birbirinizin kişilerine eklenirsiniz; "
            "aynı ağda olmanıza gerek yok.", parent=self.win)

    def enter_code(self):
        code = self.code_form()
        if not code:
            return
        self.ask_server("/pair/join", {"code": code, "name": self.app.cloud.name}, self.code_joined)

    def code_joined(self, status, r):
        if status != 200 or not r.get("id"):
            messagebox.showerror("Eşleşme", r.get("error") or "Eşleşilemedi", parent=self.win)
            return
        name = self.app.add_cloud_contact(r["id"], r.get("name"))
        messagebox.showinfo("Eşleşme", f"\"{name}\" kişilerine eklendi.", parent=self.win)

    def code_form(self):
        d = tk.Toplevel(self.win)
        d.title("Kod gir")
        d.attributes("-topmost", True)
        d.resizable(False, False)
        f = tk.Frame(d, padx=14, pady=12)
        f.pack()
        tk.Label(f, text="Arkadaşının verdiği kod (ör. mavi-kedi-elma-42):").pack(anchor="w")
        e = named(tk.Entry(f, width=30), "Arkadaşının verdiği kod")
        e.pack(pady=6)
        result = {"v": None}

        def ok():
            if e.get().strip():
                result["v"] = e.get().strip()
                d.destroy()

        def cancel():
            if e.get().strip() and not ask(d, "Kod gir", "Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç"):
                return
            d.destroy()
        b = tk.Frame(f)
        b.pack(fill="x")
        no = enter_presses(tk.Button(b, text="İptal", width=9, command=cancel))
        no.pack(side="right", padx=4)
        tk.Button(b, text="Eşleş", width=9, command=ok).pack(side="right")
        no.lift()
        d.protocol("WM_DELETE_WINDOW", cancel)
        d.bind("<Escape>", lambda ev: cancel())
        d.bind("<Return>", lambda ev: ok())
        access().watch(d)
        e.focus_set()
        d.grab_set()
        before = focus_of(self.win)
        self.win.wait_window(d)
        if before and before.winfo_exists():
            before.focus_set()
        return result["v"]

    def external_add(self, c, side):
        """Pencere açıkken eşleşme oldu: kişiyi hem listeye hem 'kayıtlı' hâle ekle."""
        if any(x.get("cloud") == c["cloud"] for x in self.contacts):
            return
        c["name"] = self.app.unique_name(c["name"], self.contacts)
        self.contacts.append(c)
        saved = json.loads(self.saved)
        if not any(x.get("cloud") == c["cloud"] for x in saved["contacts"]):
            saved["contacts"].append(c)
        if side:
            var = self.side_vars[side][0]
            if var.get() == self.NOBODY:
                var.set(c["name"])
            saved[side] = c["name"]
        self.saved = self.snapshot_of(saved)
        self.refresh()

    def external_remove(self, cid):
        gone = [c["name"] for c in self.contacts if c.get("cloud") == cid]
        self.contacts = [c for c in self.contacts if c.get("cloud") != cid]
        saved = json.loads(self.saved)
        saved["contacts"] = [c for c in saved["contacts"] if c.get("cloud") != cid]
        for side in ("left", "right"):
            if saved[side] in gone:
                saved[side] = None
        self.saved = self.snapshot_of(saved)
        self.refresh()

    def new_project(self):
        """Ayarları (değişiklik varsa sorarak) kapatıp maskotun baloncuğunu açar."""
        if not self.may_close():
            return
        self.close()
        self.app.open_bubble(auto=False)

    def give_back(self):
        m = self.mascot
        mine = [f for f in m.files if not is_received(f)]          # arkadaştan gelenler teslim edilecek
        gone = "Maskot şu an yolda ya da meşgul; birazdan tekrar dene."
        if not mine or m.away or m.busy:
            messagebox.showinfo("Geri ver", gone if mine else "Maskotun ağzında geri verilecek dosya yok.", parent=self.win)
            return
        if not ask(self.win, "Geri ver", f"Maskotun ağzındaki {len(mine)} dosya çıkarılsın mı?\n"
                               "Asıl dosyaların yerinde kalır; sürüklediğin yazılar, panodan ve ekrandan "
                               "verdiğin resimler silinir.", "Çıkar", "Vazgeç"):
            return
        if m.away or m.busy:                       # soru açıkken yola çıktı
            messagebox.showinfo("Geri ver", gone, parent=self.win)
            return
        forget_made(mine)
        m.files = [f for f in m.files if f not in mine]
        if self.app.extras.tour:                   # turdaysa kalan kişilere de götürmesin
            self.app.extras.tour.drop(mine)
        self.show_files()

    def may_close(self, saving=False):
        """Kaydedilmemiş değişiklik ya da gönderilmemiş mesaj varsa sorar."""
        if not saving and self.snapshot() != self.saved and not ask(
                self.win, "Ayarlar", "Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç"):
            return False
        if self.draft() and not ask(self.win, "Mesaj", "Yazdığın mesaj gönderilmedi. Yine de kapatılsın mı?",
                                    "Kapat", "Vazgeç"):
            self.show("Mesaj")
            return False
        return True

    def save(self):
        if not self.may_close(saving=True):
            return
        cfg = self.app.cfg
        cur = self.current()
        kept = {c.get("cloud") for c in self.contacts}
        removed = [c["cloud"] for c in cfg["contacts"] if c.get("cloud") and c["cloud"] not in kept]
        bubble_was = cfg["bubble"]
        cfg["contacts"] = self.contacts
        self.app.extras.hat_saved(cur)
        for k in self.STATE_KEYS:
            cfg[k] = cur[k]
        own = self.app.own
        own.color, own.hat, own.mname = cfg["color"], cfg["hat"], cfg["name"]
        if not cfg["claude_jump"] and own.perched:
            self.app.unperch(own)
        if not save_config(self.app.cfg_path, cfg):
            messagebox.showerror("Ayarlar", "Ayar dosyasına yazılamadı (disk dolu ya da dosya kilitli olabilir).\n"
                                 "Değişiklikler geçerli; birkaç saniyede bir yeniden denenecek.", parent=self.win)
        set_autostart(cfg["autostart"])
        self.app.apply_peers()
        if removed:
            self.app.unpair(removed)
        self.close()
        if cfg["bubble"] != bubble_was:
            self.app.bubble_setting_changed()

    def cancel(self):
        if self.may_close():
            self.close()

    def close(self):
        own = self.app.own                         # kaydedilmediyse önizlemeyi geri al
        own.color, own.hat = self.app.cfg["color"], self.app.cfg["hat"]
        self.app.apply_size(self.app.cfg["size"])
        self.win.destroy()
        self.app.settings = None



# ---------------------------------------------------------------- uygulama
class App:
    def __init__(self, root, cfg_path, downloads=None, auto_open=True):
        self.root = root
        self.cfg_path = cfg_path
        load_own_hats(own_hats_dir(cfg_path))      # ayar okunmadan önce: seçili aksesuar tanınsın
        self.cfg = load_config(cfg_path)
        global OWNER_ID
        OWNER_ID = self.cfg["id"]
        self.rescued = left_behind()               # ağ açılmadan önce: yeni gelenlerle karışmasın
        set_size(self.cfg["size"])
        self.port = self.cfg["port"]
        self.downloads = downloads or downloads_dir()
        self.auto_open = auto_open    # gelen dosyayı teslimattan sonra aç (testlerde kapalı)
        self.primary = work_area()     # maskot ana ekranda doğar
        self.set_monitors(monitors())

        self.fs_hidden = False        # önde tam ekran bir pencere var: maskotlar ve şeritler gizli
        self.inbox = queue.Queue()
        self.net = Network(self.port, self.inbox, self.contact_for)
        self.cloud = Cloud(self.cfg, self.port, self.inbox)
        self.peer_cloud = {"left": None, "right": None}   # kenardaki kişi internetten eşleştiyse kimliği
        self.cloud_added_at = {}                           # bu oturumda eklenen internet kişileri → zaman
        self.mascots = []
        self.images = {}              # poz → resim (bütün maskotlar ortak kullanır)
        self.tick_id, self.fast = None, False
        self.last_tick, self.behind = time.perf_counter(), 0.0
        self.pending = {}             # gönderilmekte olan maskotlar: token → (maskot, kenar)
        self.held_early = {}      # bırakılmış mesajın erken gelen sonucu: msgId → ulaştı mı
        self.away_since = self.seen_on = None             # maskotum ne zamandır gezmede, arkadaş en son ne zaman açıktı
        self.received = collections.deque(maxlen=200)     # son gelen maskotların kimlikleri
        self.settings = None
        self.unsent = None            # geri seken mesaj (ayarlar kapalıyken): (kişi, metin)
        self.popups = []              # ekrandaki yazılar ve uçan dosyalar (tam ekranda gizlenir)
        self.folder = None
        self.folder_saved = []

        self.extras = Extras(self)

        self.portals = {}
        self.portal_colors = {}
        self.progress_win = None      # gönderim yüzdesi yazısı: (pencere, etiket)
        self.menu = None              # "kime?" menüsü
        for side in ("left", "right"):
            # en dış monitörün kenarı boyunca ince, yarı saydam şerit (pencere kaydırma
            # çubuklarını fazla kapatmasın diye ince)
            w = tk.Toplevel(root)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.attributes("-alpha", 0.75)
            c = tk.Canvas(w, width=PORTAL_W, height=10, highlightthickness=0, bg="#555")
            c.pack()
            c.bind("<Button-3>", lambda e: self.open_settings(self.own))
            c.bind("<Double-Button-1>", lambda e: self.open_settings(self.own))
            w.protocol("WM_DELETE_WINDOW", lambda: None)            # Alt+F4 şeridi yok etmesin
            self.portals[side] = (w, c)
        self.place_portals()
        self.monitor_check = 0

        self.own = Mascot(self, self.cfg["id"], is_own=True)
        self.mascots.append(self.own)
        self.apply_peers()
        if not self.cfg["contacts"]:
            root.after(500, lambda: self.open_settings(self.own))
        self.bubble = None              # açık konuşma baloncuğu
        self.project = None             # süren yeni proje sahnesi (ProjectRun)
        self.tools_ready = project_tools_ready()
        self.bubble_timer = None
        if self.tools_ready and self.cfg["bubble"]:
            self.schedule_bubble(BUBBLE_FIRST_MS)
        self.update_declined = set()    # bu oturumda "Sonra" denen sürümler (bir daha sorma)
        self.update_asking = False    # güncelleme sorusu açık: ikincisi açılmasın
        self.no_host = {}             # çözülemeyen makine adı → yeniden sorulacağı an
        self.update_running = False
        self.cleanup_old_exe()
        set_autostart(self.cfg["autostart"])   # exe taşındıysa kayıttaki yolu da günceller
        root.after(5000, self.auto_check_updates)
        self.start_claude_watch()
        self.check_fullscreen()
        self.tick()
        if self.rescued and not self.extras.hold_files("?", self.rescued):
            root.after(1500, lambda: self.save_quietly(self.rescued, "Geçen sefer yarım kalmıştı: {} → İndirilenler"))

    def apply_size(self, name):
        """Boyutu hemen uygular: bu ekrandaki bütün maskotlar ayakları yerinde kalarak büyür/küçülür."""
        old_w, old_h = SPRITE_W, SPRITE_H
        set_size(name)
        if (SPRITE_W, SPRITE_H) == (old_w, old_h):
            return
        for m in self.mascots:
            m.x += (old_w - SPRITE_W) / 2
            m.y += old_h - SPRITE_H
            m.resize()
        self.images.clear()
        self.wake()

    # ---------------------------------------------------- monitörler
    def set_monitors(self, mons):
        """Tüm monitörler tek masaüstü: maskot aralarında yürür; L/R en dış kenarlar."""
        self.monitors = mons
        self.L = min(m[0] for m in mons)
        self.T = min(m[1] for m in mons)
        self.R = max(m[2] for m in mons)
        self.B = max(m[3] for m in mons)

    def area_of(self, x, y):
        """(x, y) noktasının bulunduğu monitörün çalışma alanı. Monitörler arası boşluktaysa
        o sütundaki en yakın monitör, o da yoksa yatayda en yakın monitör."""
        for m in self.monitors:
            if m[0] <= x < m[2] and m[1] <= y < m[3]:
                return m
        col = [m for m in self.monitors if m[0] <= x < m[2]]
        if col:
            return min(col, key=lambda m: 0 if m[1] <= y < m[3] else min(abs(y - m[1]), abs(y - m[3])))
        return min(self.monitors, key=lambda m: min(abs(x - m[0]), abs(x - m[2])))

    def edge_area(self, side):
        """Gönderme şeridinin olduğu en dış monitör."""
        if side == "left":
            return min(self.monitors, key=lambda m: m[0])
        return max(self.monitors, key=lambda m: m[2])

    def place_portals(self):
        for side, (w, c) in self.portals.items():
            l, t, r, b = self.edge_area(side)
            t += PORTAL_TOP
            c.configure(height=b - t)
            x = r - PORTAL_W if side == "right" else l
            w.geometry(f"{PORTAL_W}x{b - t}+{x}+{t}")

    def watch_monitors(self):
        """Monitör takılıp çıkarılırsa ya da yeri değişirse alanları yenile."""
        mons = monitors()
        if mons != self.monitors:
            self.primary = work_area()
            self.set_monitors(mons)
            self.place_portals()
            for m in self.mascots:                   # artık olmayan bir ekranda kalmasın
                if not m.away and not m.scripted:
                    l, t, r, b = self.area_of(m.x + SPRITE_W / 2, m.y + SPRITE_H / 2)
                    m.x = max(l, min(r - SPRITE_W, m.x))
                    m.y = max(t, min(b - SPRITE_H, m.y))

    # ---------------------------------------------------- tam ekran
    def overlay_windows(self):
        """Programın ekrana koyduğu tüm katmanlar (ayarlar ve onay pencereleri hariç)."""
        wins = [w for w, _ in self.portals.values()]
        wins += [m.win for m in self.mascots if not m.away]
        if self.bubble:
            wins.append(self.bubble.win)
        if self.folder:
            wins.append(self.folder[0])
        self.popups = [w for w in self.popups if w.winfo_exists()]
        return wins + self.popups + self.extras.windows()

    def check_fullscreen(self):
        """Yarım saniyede bir: önde tam ekran bir şey (oyun, video, sunum) varsa her şeyi gizle."""
        self.root.after(500, self.check_fullscreen)   # önce sıradaki kurulur: tek bir hata bu bakışı bitirmesin
        self.monitor_check += 1
        if self.monitor_check % 6 == 0:               # 3 sn'de bir
            retry_save()
            self.watch_monitors()
        self.update_hidden()

    def update_hidden(self):
        fs = self.extras.hidden or bool(self.extras.snip) or fullscreen_active() or screen_locked()   # kilitliyken gelen mesaj da kilit açılınca söylenir
        if fs != self.fs_hidden:
            self.fs_hidden = fs
            for m in self.mascots:                    # pencere gizlenince bırakma olayı gelmez
                m.dragging = False
            for w in self.overlay_windows():
                try:
                    w.withdraw() if fs else w.deiconify()
                except tk.TclError:
                    pass
            self.wake()

    def when_visible(self, fn):
        """Kendiliğinden çıkan pencere (güncelleme, hata) oyunun, filmin üstüne açılmasın: tam ekran bitince."""
        if self.fs_hidden:
            self.root.after(2000, self.when_visible, fn)
        else:
            fn()

    # ---------------------------------------------------- otomatik güncelleme
    @staticmethod
    def can_self_update():
        return getattr(sys, "frozen", False)      # sadece exe kendini değiştirebilir

    def cleanup_old_exe(self, tries=10):
        """Güncellemeden kalan eski exe'yi sil (eski kopya henüz kapanmadıysa sonra tekrar dene)."""
        if not self.can_self_update():
            return
        old = sys.executable + ".old"
        if os.path.exists(old):
            try:
                os.remove(old)
            except OSError:
                if tries:
                    self.root.after(3000, lambda: self.cleanup_old_exe(tries - 1))

    def auto_check_updates(self):
        self.check_updates(manual=False)
        self.root.after(UPDATE_EVERY_MS, self.auto_check_updates)

    def check_updates(self, manual):
        if self.update_running:
            if manual:
                self.toast(self.own, "Güncelleme zaten sürüyor…")
            return

        def run():
            try:
                self.inbox.put({"type": "_update", "info": fetch_latest_release(), "manual": manual})
            except Exception as e:
                self.inbox.put({"type": "_update", "error": str(e), "manual": manual})
        threading.Thread(target=run, daemon=True).start()

    def on_update_info(self, msg):
        if self.update_asking or self.update_running:        # ekran kilitliyken biriken sonuçlar üst üste sormasın
            return
        manual = msg.get("manual")
        parent = self.settings.win if self.settings else self.root
        if "error" in msg:
            if manual:
                messagebox.showerror("Güncelleme", f"Denetlenemedi:\n{msg['error']}", parent=parent)
            return
        info = msg["info"]
        if version_tuple(info["version"]) <= version_tuple(APP_VERSION):
            if manual:
                messagebox.showinfo("Güncelleme", f"En güncel sürümü kullanıyorsun ({APP_VERSION}).",
                                    parent=parent)
            return
        if not manual and (info["version"] in self.update_declined or self.extras.quiet()):
            return
        if not self.can_self_update() or not info["url"]:
            if manual:
                messagebox.showinfo("Güncelleme", f"Yeni sürüm var: {info['version']}\n"
                                    f"https://github.com/{UPDATE_REPO}/releases/latest", parent=parent)
            return
        notes = info["notes"][:700] + ("…" if len(info["notes"]) > 700 else "")
        text = (f"Yeni sürüm var: {info['version']}  (şu an {APP_VERSION})\n\n"
                + (f"{notes}\n\n" if notes else "")
                + f"Güncellersen Maskot.exe yenisiyle değiştirilir ({human_size(info['size'])} indirilir) "
                  "ve maskot yeniden başlar. Kişilerin, IP'ler ve renk korunur.")
        self.update_asking = True
        try:
            yes = ask(parent, "Güncelleme", text, "Güncelle", "Sonra")
        finally:
            self.update_asking = False
        if yes:
            self.start_update(info)
        else:
            self.update_declined.add(info["version"])

    def update_ready(self):
        """Maskot evde, hiçbir sahne/gönderim ve kaydedilmemiş bir şey yokken yeniden başlatmak güvenli."""
        return (not self.own.away and not self.pending and not self.unsaved_text() and not UNSAVED and self.extras.idle()
                and not any(m.busy or m.deliver_pending or m.say_text for m in self.mascots))

    def unsaved_text(self):
        """Kaydedilmemiş ayar, gönderilmemiş mesaj, yarım form ya da yazılmış proje adı var mı?"""
        s = self.settings
        return bool(s and (s.snapshot() != s.saved or s.draft()) or self.root.tk.call("grab", "current")
                    or self.bubble and self.bubble.entry.get().strip())

    def start_update(self, info):
        self.update_running = True
        exe = sys.executable
        new = exe + ".new"
        self.toast(self.own, f"{info['version']} indiriliyor…", 4000)

        def run():
            try:
                download(info["url"], new, info["size"])
                self.inbox.put({"type": "_update_downloaded", "path": new})
            except Exception as e:
                try:
                    os.remove(new)
                except OSError:
                    pass
                self.inbox.put({"type": "_update_failed", "text": str(e)})
        threading.Thread(target=run, daemon=True).start()

    def install_update(self, new, told=False):
        if not self.update_ready():                 # maskot gezmede, teslimat sürüyor ya da yarım yazı var: bekle
            if not told and self.unsaved_text():
                self.toast(self.own, "Yazdıklarını kaydedince ya da kapatınca güncelleyeceğim", 5000)
                told = True
            self.root.after(2000, lambda: self.install_update(new, told))
            return
        exe = sys.executable
        old = exe + ".old"
        try:
            if os.path.exists(old):
                os.remove(old)
            os.rename(exe, old)                     # çalışan exe'nin adı değiştirilebilir
            try:
                os.rename(new, exe)
            except OSError:
                os.rename(old, exe)                 # geri al: eski sürüm yerinde kalsın
                raise
        except OSError as e:
            self.on_update_failed(f"Exe değiştirilemedi: {e}")
            return
        env = os.environ.copy()
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # yeni exe kendi geçici klasörünü açsın
        env.pop("_MEIPASS2", None)
        env["MASKOT_UPDATED"] = "1"                 # yeni kopya, bu kapanana kadar beklesin
        subprocess.Popen([exe] + sys.argv[1:], env=env, close_fds=True)
        self.root.destroy()

    def on_update_failed(self, text):
        self.update_running = False
        messagebox.showerror("Güncelleme", f"Güncellenemedi; eski sürümle devam ediliyor.\n{text}",
                             parent=self.root)

    # ---------------------------------------------------- kişiler
    def contact_by_name(self, name):
        return next((c for c in self.cfg["contacts"] if c["name"] == name), None)

    def apply_peers(self):
        for side in ("left", "right"):
            c = self.contact_by_name(self.cfg[side]) if self.cfg[side] else None
            self.peer_cloud[side] = c.get("cloud") if c else None
            self.net.peers[side] = peer_addr(c) if c else None
            if not self.net.peers[side]:
                self.net.online[side] = False

    def side_online(self, side):
        cid = self.peer_cloud[side]
        return bool(self.cloud.online.get(cid)) if cid else self.net.online[side]

    def contact_for(self, ip, port):
        """Gelen doğrudan bağlantı tanıdık birinden mi? Önce IP+port, sonra sadece IP; en son
        internetten eşleştiğimiz ve sunucunun aynı ağda dediği arkadaşın yerel adresi."""
        contacts = list(self.cfg["contacts"])
        lan = [(peer_addr(c), c["name"]) for c in contacts if c.get("addr")]
        for match in (lambda a: a == (ip, port), lambda a: a[0] == ip, lambda a: self.net.names.get(a[0]) == ip):
            for a, name in lan:
                if a and match(a):
                    return name
        for c in contacts:
            addr = self.cloud.lan.get(c.get("cloud"))
            if addr and addr[0] == ip:
                return c["name"]
        # makine adıyla eklenmiş ama hiçbir kenarda olmayan kişi: adını çöz. Kapalı bir PC'nin adı 7 sn sürebilir:
        # hepsi birden sorulur, gönderen vazgeçmeden (30 sn) yanıt verilir, bulunamayan ad bir süre sorulmaz.
        hosts = {a[0]: name for a, name in lan
                 if a and not re.fullmatch(r"[\d.]+", a[0]) and time.time() > self.no_host.get(a[0], 0)}
        found = queue.Queue()

        def look_up(host):
            try:
                ips = socket.gethostbyname_ex(host)[2]
            except (OSError, ValueError):
                ips = []
                self.no_host[host] = time.time() + 30
            found.put((host, ip in ips))
        for host in hosts:
            threading.Thread(target=look_up, args=(host,), daemon=True).start()
        end = time.time() + LOOKUP_LIMIT
        for _ in hosts:
            try:
                host, ok = found.get(timeout=max(0, end - time.time()))
            except queue.Empty:
                break
            if ok:
                self.net.names[host] = ip
                return hosts[host]
        return None

    def contact_by_cloud(self, cid):
        return next((c for c in self.cfg["contacts"] if cid and c.get("cloud") == cid), None)

    def unique_name(self, name, contacts=None):
        names = {c["name"] for c in (contacts if contacts is not None else self.cfg["contacts"])}
        base, n = str(name or "").strip()[:40] or "Arkadaş", 2
        name = base
        while name in names:
            name, n = f"{base} {n}", n + 1
        return name

    # ---------------------------------------------------- internetten eşleşme
    def add_cloud_contact(self, cid, name):
        """Eşleşme olunca kişi hemen kaydedilir (sunucuda zaten oldu, İptal geri almaz).
        Boş kenar varsa oraya konur. Eklenen kişinin adını döner."""
        c = self.contact_by_cloud(cid)
        if c:
            if self.settings:                    # pencerede silinip kaydedilmemişti: listeye geri gelsin
                self.settings.external_add(dict(c), None)
            return c["name"]
        if cid in self.cfg["unpair_todo"]:
            self.cfg["unpair_todo"].remove(cid)
        c = {"name": self.unique_name(name), "cloud": cid}
        self.cloud_added_at[cid] = time.time()
        self.cfg["contacts"].append(c)
        side = next((s for s in ("right", "left") if not self.cfg[s]), None)
        if side:
            self.cfg[side] = c["name"]
        save_config(self.cfg_path, self.cfg)
        self.apply_peers()
        if self.settings:
            self.settings.external_add(dict(c), side)
        return c["name"]

    def remove_cloud_contact(self, cid):
        c = self.contact_by_cloud(cid)
        if not c:
            return None
        self.cloud.online.pop(cid, None)
        self.cloud.lan.pop(cid, None)
        self.cfg["contacts"].remove(c)
        for side in ("left", "right"):
            if self.cfg[side] == c["name"]:
                self.cfg[side] = None
        save_config(self.cfg_path, self.cfg)
        self.apply_peers()
        if self.settings:
            self.settings.external_remove(cid)
        return c["name"]

    def unpair(self, ids):
        """Silinen internet kişilerini sunucuya bildir; ulaşılamazsa sonra tekrar dene."""
        todo = self.cfg["unpair_todo"]
        for cid in ids:
            if cid not in todo:
                todo.append(cid)
        save_config(self.cfg_path, self.cfg)

        def run(ids=list(todo)):
            for cid in ids:
                status, _ = self.cloud.request("POST", "/unpair", {"id": cid})
                if status == 200:
                    self.inbox.put({"type": "_call", "fn": lambda c=cid: self.unpair_done(c)})
        threading.Thread(target=run, daemon=True).start()

    def unpair_done(self, cid):
        if cid in self.cfg["unpair_todo"]:
            self.cfg["unpair_todo"].remove(cid)
            save_config(self.cfg_path, self.cfg)

    def on_cloud_event(self, ev):
        t = ev.get("type")
        if t == "paired":
            name = self.add_cloud_contact(ev["id"], ev.get("name"))
            self.toast(self.own, f"{name} ile eşleştik!", 4000)
        elif t == "unpaired":
            name = self.remove_cloud_contact(ev["id"])
            if name:
                self.toast(self.own, f"{name} eşleşmeyi kaldırdı", 4000)
        elif t == "held_done":                   # bırakılmış mesaj alındı ya da 24 saatte alınmadı
            e = next((e for e in self.cfg["msg_log"] if e.get("held") == ev["msgId"]), None)
            if not e:                            # sonuç, bırakıldığı bilgisinden önce geldiyse
                self.held_early = {ev["msgId"]: ev["ok"]}
            elif e.get("ok") is None:
                self.set_held(e.get("id"), ok=ev["ok"])
                self.toast(self.own, f"{e.get('who')} mesajını aldı ✓" if ev["ok"]
                           else f"Mesajın {e.get('who')} kişisine ulaşmadı", 4000)
        elif t == "not_stopped":                 # sunucuya ulaşılamadı ya da eski sunucu: gönderim sürüyor
            STOPPED.discard(ev["token"])
            self.toast(self.own, "Şu an durdurulamadı, gönderim sürüyor", 4000)
        elif t == "too_late":                    # vazgeçti ama karşı taraf çoktan almış
            STOPPED.discard(ev["token"])
            self.toast(self.own, "Geç kaldın, dosya karşıya ulaştı", 4000)
        elif t == "denied":                      # kimliğimi sunucuda başkası almış: hiç eşleşmem yoksa yenisiyle bağlan
            if self.cloud.id == self.cfg["id"] and not any(c.get("cloud") for c in self.cfg["contacts"]):
                self.cfg["cloud_id"] = self.cloud.id = uuid.uuid4().hex
                save_config(self.cfg_path, self.cfg)
        elif t == "friends":                     # bağlanınca: kapalıyken olanları eşitle
            server = ev.get("friends")
            if not isinstance(server, dict):     # bozuk yanıt: kimseyi silme
                return
            for c in list(self.cfg["contacts"]):
                cid = c.get("cloud")
                # liste istendikten sonra eklenen kişiyi eski listeye bakıp silme
                if cid and cid not in server and self.cloud_added_at.get(cid, 0) < ev.get("at", 0):
                    self.remove_cloud_contact(cid)
            for cid, name in server.items():
                if cid in self.cfg["unpair_todo"]:
                    continue                     # biz silmiştik, sunucuya bildirilecek
                if not self.contact_by_cloud(cid):
                    self.add_cloud_contact(cid, name)
            if self.cfg["unpair_todo"]:
                self.unpair([])
        if self.settings:
            self.settings.refresh()

    def on_cloud_mascot(self, ev, paths, tmp):
        held = (ev.get("msg") or {}).get("held") and ev["msg"].get("owner") != self.cfg["id"]
        if held and any(m.say_held and (m.say_text or m.say_bubble) for m in self.mascots):     # posta kutusunda bekleyenler sırayla gelsin
            self.root.after(1500, lambda: self.on_cloud_mascot(ev, paths, tmp))
            return
        c = self.contact_by_cloud(ev.get("from"))
        if not c:                                # kişilerimden silinmiş: kabul etme
            discard(paths)
            self.cloud.ack(ev.get("msgId"), False)
            return
        msg = dict(ev.get("msg") or {})
        msg.update(_sender=c["name"], _home=c["cloud"], _paths=paths)
        try:
            self.receive(msg)
        except Exception:
            self.cloud.ack(ev.get("msgId"), False)
            raise
        self.cloud.ack(ev.get("msgId"), True)

    def side_of(self, name):
        for side in ("right", "left"):
            if self.cfg[side] == name:
                return side
        return "right"

    def open_settings(self, mascot, tab=None, to=None):
        if self.settings:
            s = self.settings
            s.win.deiconify()
            s.win.lift()
            s.win.focus_force()
            if tab:
                s.show(tab)
            if to and to in s.to_combo["values"]:
                s.to_var.set(to)
            return
        self.settings = Settings(self, mascot, tab, to)
        if self.unsent:
            (name, text), self.unsent = self.unsent, None
            self.settings.message_bounced(name, text)

    def quit(self):
        parent = self.settings.win if self.settings else self.root
        if ask(parent, "Çıkış", "Programdan çıkmak istiyor musunuz?", "Çık", "Vazgeç"):
            if self.settings and not self.settings.may_close():        # kaydedilmemiş ayar, gönderilmemiş mesaj
                return
            if self.bubble:                      # yazılmış proje adı varsa sorar
                self.bubble.close()
                if self.bubble:
                    return
            if not self.extras.may_quit():
                return
            retry_save()
            self.root.destroy()

    # ---------------------------------------------------- döngü
    def tick(self):
        """Ana döngü. Fizik gerçek zamana göre adım atar; döngünün sıklığı işe göre değişir:
        bir maskot hareketliyken saniyede 60, hepsi dinlenirken 10, hiçbiri görünmezken 4."""
        start = time.perf_counter()
        self.behind = min(self.behind + (start - self.last_tick) * FPS, FPS / 4)
        self.last_tick = start
        steps = max(0, int(self.behind + 0.2))
        self.behind -= steps
        try:
            self.step(steps)
        except Exception as e:                   # tek bir hata maskotu sonsuza dek dondurmasın
            print("döngü hatası:", repr(e), file=sys.stderr)
        shown = [m for m in self.mascots if not m.away]
        moving = [m for m in shown if not m.resting()]
        visible, busy = bool(shown) and not self.fs_hidden, bool(moving)
        self.set_fast(busy and visible)
        if self.fast:
            n = 2 if all(m.strolling() for m in moving) else 1
            wait = (n - self.behind) / FPS - (time.perf_counter() - start)
        else:
            wait = (REST_MS if busy or visible else HIDDEN_MS) / 1000
        try:
            self.tick_id = self.root.after(max(1, round(wait * 1000)), self.tick)
        except tk.TclError:                      # program kapanıyor
            self.tick_id = None

    def set_fast(self, on):
        """Akıcı hareket için Windows'un zamanlayıcısını inceltir; pil yemesin diye yalnızca o sırada."""
        if on != self.fast:
            self.fast = on
            WINMM.timeBeginPeriod(1) if on else WINMM.timeEndPeriod(1)

    def wake(self):
        """Döngü yavaşken bir şey oldu (tutuldu, geldi): sıradaki kareyi bekleme."""
        if self.tick_id and not self.fast:
            self.root.after_cancel(self.tick_id)
            self.tick_id = self.root.after(1, self.tick)

    def step(self, steps):
        self.handle_messages()
        for side, (w, c) in self.portals.items():
            if not self.net.peers[side] and not self.peer_cloud[side]:
                color = "#333"
            else:
                color = "#3ddc84" if self.side_online(side) else "#666"
            if self.portal_colors.get(side) != color:
                self.portal_colors[side] = color
                c.configure(bg=color)
        for m in list(self.mascots):
            m.update(steps)
            if m.say_bubble:
                m.say_bubble.place()
            if m.deliver_pending and not m.busy and not m.away and m.on_ground() and not m.dragging:
                m.deliver_pending = False
                self.start_delivery(m)
            elif (m.say_text and not any(o.say_bubble for o in self.mascots) and not self.fs_hidden and not m.away and m.on_ground() and not m.dragging
                  and not m.busy and not m.deliver_pending and not (m.is_own and self.extras.quiet())):
                self.start_say(m)
            elif self.idle_guest(m):
                self.fly_home(m)                 # misafirle kimse ilgilenmedi: evine uçar
        if self.bubble:
            if self.own.away:
                self.bubble.close(force=True)    # maskot gezmeye gitti: baloncuk da gider
            else:
                self.bubble.place()
        self.watch_away()
        self.show_progress()
        self.extras.step()

    def watch_away(self):
        """Maskotum arkadaştayken onun programı kapanırsa (ya da çok uzarsa) eve döner. Sonradan yine de
        gelirse ikizi sayılır (receive)."""
        o, now = self.own, time.time()
        if not o.away or o.say_to or any(p[0] is o for p in self.pending.values()):
            self.away_since = self.seen_on = None
            return
        if self.away_since is None:
            self.away_since = self.seen_on = now
        c = self.contact_by_name(o.trip) if o.trip else None
        if not c or self.contact_online(c) is not False:      # açık ya da bilinmiyor
            self.seen_on = now
        if now - self.seen_on >= AWAY_OFFLINE or now - self.away_since >= AWAY_MAX:
            gone = now - self.seen_on >= AWAY_OFFLINE
            self.away_since = self.seen_on = None
            o.arrive(self.side_of(o.trip), 0.2, 8, 0)
            self.toast(o, f"{o.trip} kapandı, ben de eve döndüm" if gone else "Çok gezdim, eve döndüm", 4000)

    def show_progress(self):
        """1 saniyeden uzun süren gönderimin yüzdesi, maskotun çıktığı kenarda."""
        now = time.time()
        found = next(((t, v) for t, v in list(PROGRESS.items()) if t in self.pending and now - v[2] > 1), None)
        if not found or self.fs_hidden:
            if self.progress_win:
                self.progress_win[0].destroy()
                self.progress_win = None
            return
        if self.progress_win and not self.progress_win[0].winfo_exists():      # Alt+F4 ile kapatılmış
            self.progress_win = None
        token, (sent, total, _, who, got) = found
        side = self.pending[token][1]
        pct = min(100, int(sent * 100 / total))
        text = f"{who}: gönderiliyor %{pct}  ({human_size(total)})" if pct < 100 else \
            f"{who}: indiriyor %{int(got * 100)}  ({human_size(total)})" if got else f"{who}: teslim alınıyor…"
        if token in STOPPED:
            text = f"{who}: gönderim durduruluyor…"
        if not self.progress_win:
            w = tk.Toplevel(self.root)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            lbl = tk.Label(w, bg="#2b2b2b", fg="#f0f0f0", padx=8, pady=4, font=UI_SMALL)
            lbl.pack(side="left")
            stop = tk.Label(w, text="✕ Vazgeç", bg="#2b2b2b", fg="#ffb4a0", padx=8, pady=4, font=UI_SMALL, cursor="hand2")
            stop.pack(side="left")
            self.progress_win = (w, lbl, stop)
        w, lbl, stop = self.progress_win
        stop.bind("<Button-1>", lambda e: self.stop_send(token))
        if lbl.cget("text") != text:
            lbl.config(text=text)
            w.update_idletasks()
            l, _, r, b = self.edge_area(side)
            x = r - w.winfo_reqwidth() - 12 if side == "right" else l + 12
            w.geometry(f"+{x}+{b - w.winfo_reqheight() - 12}")

    def stop_send(self, token):
        """Süren gönderimden vazgeç (onayla). Dosyalar maskotla geri gelir."""
        if token in STOPPED or token not in self.pending:
            return
        files, who = self.pending[token][0].files, PROGRESS[token][3] if token in PROGRESS else "Arkadaşın"
        what = os.path.basename(files[0]) if len(files) == 1 else f"{len(files)} dosya"
        if ask(self.root, "Göndermeyi durdur", f"{who} kişisine giden {what} gönderilmesin mi?\nMaskotun dosyalarla geri gelir.",
               "Göndermeyi durdur", "Devam et") and token in self.pending:
            self.cloud.stop(token)

    # ---------------------------------------------------- yeni proje: baloncuk ve sahne
    # ---------------------------------------------------- "Claude" yazısına zıplama
    def start_claude_watch(self):
        """Birkaç saniyede bir ekranı okur (Windows'un kendi yazı tanıması, her şey bu bilgisayarda
        kalır). Yeni beliren "Claude" yazısının üstüne maskot zıplar, yazı kaybolunca iner."""
        if not CLAUDE_OCR:
            return
        self.claude_seen = None          # önceki taramadaki yazıların kabaca yerleri
        self.claude_last = 0

        def loop():
            reader, wait, recheck = None, CLAUDE_SCAN_MS, False
            while True:
                time.sleep(wait / 1000)
                wait = CLAUDE_SCAN_MS
                if not self.cfg.get("claude_jump") or self.fs_hidden:
                    if reader:
                        reader.close()           # kapalıyken bellek tutmasın
                    continue
                try:
                    reader = reader or ScreenReader()
                    # maskot pencerelerinin çoğu saydam: yalnızca maskotun kapladığı yer sayılmaz
                    ms = [m for m in list(self.mascots) if not m.away]
                    masks = own_window_rects({m.layer.hwnd for m in ms})
                    masks += [(int(m.x) - PAD, int(m.y) - CANOPY_H, int(m.x) + SPRITE_W + PAD, int(m.y) + SPRITE_H)
                              for m in ms]
                    boxes, fresh = reader.scan(masks)
                except Exception as e:
                    print("ekran okunamadı:", e, file=sys.stderr)
                    if reader:
                        reader.close()
                    wait = CLAUDE_IDLE_MS
                    continue
                self.inbox.put({"type": "_call", "fn": lambda b=list(boxes): self.on_claude_boxes(b)})
                recheck = fresh and not recheck  # yeni değişen yer duruldu mu: bir kez erken bak
                if recheck:
                    wait = CLAUDE_RECHECK_MS
                elif input_idle() > 60:
                    wait = CLAUDE_IDLE_MS
        threading.Thread(target=loop, daemon=True).start()

    def on_claude_boxes(self, boxes):
        o = self.own
        now = time.time()
        # maskotların gövdesinin kapladığı yerdeki yazılar sayılmaz (ayakların bastığı yazı sayılır)
        mine = [(m.x, m.y, SPRITE_W, SPRITE_H - 3 * SCALE) for m in self.mascots if not m.away]

        def overlaps(b, r):
            return b[0] < r[0] + r[2] and r[0] < b[0] + b[2] and b[1] < r[1] + r[3] and r[1] < b[1] + b[3]
        boxes = [b for b in boxes if not any(overlaps(b, r) for r in mine)]
        near = lambda b, others: any(abs(b[0] - o[0]) < 30 and abs(b[1] - o[1]) < 30 for o in others)
        first, old = self.claude_seen is None, self.claude_seen or []
        self.claude_seen = boxes
        self.claude_done = {k: t for k, t in getattr(self, "claude_done", {}).items() if now - t < CLAUDE_FORGET}

        if o.perched:                             # yazı hâlâ orada mı?
            px, py, pw, ph = o.perched
            still = any(abs(b[0] - px) < 30 and abs(b[1] - py) < 30 for b in boxes)
            if not still or now - o.perched_at > CLAUDE_STAY:
                self.claude_done[tuple(o.perched)] = now
                self.unperch(o)
            return
        if first:                                 # açılışta zaten ekranda olanlar "yeni" sayılmaz
            return
        new = [b for b in boxes if not near(b, old) and not near(b, self.claude_done)
               and b[1] - SPRITE_H >= self.area_of(b[0], b[1])[1]]      # tepedeki yazıda durursa ekrandan taşar
        if (not new or time.time() - self.claude_last < CLAUDE_COOLDOWN or self.project or self.settings or self.extras.occupied()
                or o.away or o.busy or o.dragging or o.scripted or o.chute or o.rocket):
            return
        b = min(new, key=lambda b: abs(b[0] - o.x) + abs(b[1] - o.y))       # en yakınına
        self.claude_last = time.time()
        o.walk_dir = 0
        o.target_x = None
        tx = b[0] + b[2] / 2 - SPRITE_W / 2
        ty = b[1] - SPRITE_H                                                  # ayakları yazının üstüne basar

        def landed():
            if o.scripted:
                o.perched, o.perched_at = b, time.time()
                o.vy = 0
                self.toast(o, "Claude! ♥", 1500)
        self.sound("zipla")
        o.hop_to(tx, ty, landed)

    def unperch(self, m):
        m.perched = None
        if m.scripted:
            m.release()                           # küçük bir zıplama, sonra düşer (yüksekse paraşüt)

    def schedule_bubble(self, ms):
        """Döngüde tek bir zamanlayıcı olsun: yenisi kurulunca eskisi iptal edilir."""
        if self.bubble_timer:
            self.root.after_cancel(self.bubble_timer)
        self.bubble_timer = self.root.after(ms, self.auto_bubble)

    def auto_bubble(self):
        """Kendiliğinden baloncuk (Chrome, GitHub Desktop, Claude kuruluysa). Uygun an değilse
        birazdan tekrar dener; baloncuk açıksa kapanınca döngü sürer (on_bubble_closed)."""
        self.bubble_timer = None
        if not self.tools_ready or self.bubble or not self.cfg["bubble"]:
            return
        o = self.own
        if (self.project or self.settings or self.fs_hidden or self.extras.occupied()
                or o.away or o.busy or o.dragging or o.files):
            self.schedule_bubble(BUBBLE_RETRY_MS)
            return
        self.open_bubble(auto=True)

    def on_bubble_closed(self):
        if self.tools_ready and self.cfg["bubble"]:
            self.schedule_bubble(BUBBLE_GAP_MS)

    def bubble_setting_changed(self):
        """Ayarlardan açıldıysa döngü başlar; kapatıldıysa durur ve kendiliğinden çıkmış,
        dokunulmamış baloncuk kaybolur (elle açılan ya da yazılmaya başlanan kalır)."""
        if self.cfg["bubble"]:
            if self.tools_ready and not self.bubble:
                self.schedule_bubble(BUBBLE_FIRST_MS)
            return
        if self.bubble_timer:
            self.root.after_cancel(self.bubble_timer)
            self.bubble_timer = None
        if self.bubble and not self.bubble.touched:
            self.bubble.close(force=True)

    def open_bubble(self, auto):
        if self.project:
            self.toast(self.own, "Şu an bir proje açıyorum, bitince yazabilirsin")
            return
        if self.own.away:
            return
        if self.bubble:
            self.bubble.focus()
            return
        self.bubble = Bubble(self, self.own, auto)

    def start_project(self, name):
        o = self.own
        if o.away or o.busy:
            self.toast(o, "Şu an meşgulüm, birazdan tekrar dene")
            return False
        o.busy = True                            # gelen misafir karşılanmaz, kendisi teslim eder
        o.walk_dir = 0
        self.project = ProjectRun(self, name)
        return True

    def ask_cancel_project(self):
        if self.project and ask(self.root, "Yeni proje",
                                "Yeni proje işlemi durdurulsun mı?\n"
                                "O ana kadar yapılanlar (ör. GitHub'da açılan repo) geri alınmaz.",
                                "Durdur", "Devam et"):
            if self.project:
                self.project.cancelled = True

    def project_finished(self):
        self.project = None
        self.own.release()
        self.own.busy = False

    @staticmethod
    def idle_guest(m):
        """Misafir maskot IDLE_RETURN saniyedir kendi hâlinde mi (dokunan, dosya bırakan yok)?"""
        return (not m.is_own and m.home and not m.away and not m.busy and not m.dragging
                and not m.deliver_pending and not m.rocket and m.exiting_side is None
                and not m.say_text and not m.say_bubble
                and m.target_x is None and m.on_ground()
                and time.time() - m.last_touch > IDLE_RETURN)

    def handle_messages(self):
        while True:
            try:
                msg = self.inbox.get_nowait()
            except queue.Empty:
                return
            t = msg.get("type")
            try:                                 # tek bir bozuk mesaj döngüyü durdurmasın
                if t == "mascot":
                    self.receive(msg)
                elif t == "_sent":
                    self.on_sent(msg["token"], msg["ok"], msg.get("why"))
                elif t == "_held":
                    self.on_held(msg["token"], msg["mid"])
                elif t == "_cloud":
                    self.on_cloud_event(msg["ev"])
                elif t == "_cloud_mascot":
                    self.on_cloud_mascot(msg["ev"], msg["paths"], msg["tmp"])
                elif t == "_show":                # "zaten açık": ayarları öne getir
                    self.extras.set_hidden(False)
                    if not self.own.away:
                        self.toast(self.own, "Buradayım! Zaten açığım :)", 3000)
                    self.open_settings(self.own)
                elif t == "_error":
                    self.root.after(0, self.when_visible, lambda s=msg["text"]: messagebox.showerror("Ağ hatası", s, parent=self.root))
                # güncelleme pencereleri döngünün dışında açılsın (açıkken maskotlar donmasın)
                elif t == "_call":                # yeni proje sahnesinin iş parçacığından gelen istek
                    msg["fn"]()
                elif t == "_update":
                    show = lambda m=msg: self.on_update_info(m)
                    self.root.after(0, show if msg.get("manual") else lambda s=show: self.when_visible(s))
                elif t == "_update_downloaded":
                    self.root.after(0, lambda p=msg["path"]: self.install_update(p))
                elif t == "_update_failed":
                    self.root.after(0, self.when_visible, lambda s=msg["text"]: self.on_update_failed(s))
            except Exception as e:
                print("mesaj işlenemedi:", e, file=sys.stderr)

    # ---------------------------------------------------- gönderme / alma
    def _launch(self, m, addr, side, y_ratio, vx, vy, returning, extra=None, name=None):
        m.hide()
        gifts = [p for p in m.files + m.held if is_received(p)]      # daha teslim edilmemiş hediyeler burada kalsın
        if gifts:
            m.files, m.held, m.deliver_pending = [p for p in m.files if p not in gifts], [], False
            self.save_quietly(gifts)
        m.sent = list(m.files)
        token = uuid.uuid4().hex
        self.pending[token] = (m, side, y_ratio, vx, vy, returning)
        # eski alanlar aynen kalır (0.2 bunları bekliyor); yeniler isteğe bağlı eklenir
        msg = {"type": "mascot", "owner": m.owner, "port": self.port,
               "y": y_ratio, "vx": vx, "vy": vy,
               "v": PROTOCOL_VERSION, "app": APP_VERSION, "color": m.color,
               # kendi çizimi olan aksesuarın adı gitmez: eski sürümde aksesuarsız çıkar
               "hat": m.hat if m.hat in HATS and m.hat not in FINE else DEFAULT_HAT, "mname": m.mname,      # 0.8: aksesuar ve ad (karşıda da görünür)
               "sid": token}                      # 0.8.9: bu gidişin kimliği (iki kez gelirse karşısı anlasın)
        own_hat = pack_hat(m.hat) if m.is_own and self.cfg.get("own_hat_send") is True else None
        if own_hat:                              # kendi çizimi: yalnızca ayardan açıldıysa
            msg["own_hat"] = own_hat
        if isinstance(addr, str):
            msg["cloud"] = self.cloud.id          # internet kişisine: aynı ağdan doğrudan giderse dönüş adresim
        msg.update(extra or {})
        c = self.contact_by_cloud(addr) if isinstance(addr, str) else None
        m.trip = m.say_to["name"] if m.say_to else name or (c["name"] if c else self.cfg.get(side))
        total = sum(os.path.getsize(p) for p in m.files if os.path.exists(p))
        if total:                                # tick, uzun sürerse yüzdesini gösterir
            PROGRESS[token] = [0, total, time.time(), m.trip or "Arkadaşın", 0]
        if isinstance(addr, str):                # internetten eşleşmiş kişi (kimliği)
            hold = not m.files and bool(m.say_to or (returning and m.say_held and m.say_id and m.say_seen))
            self.cloud.send(addr, msg, list(m.files), token, **({"hold": True} if hold else {}))
        else:
            self.net.send_mascot(addr, msg, list(m.files), token)

    def y_ratio(self, m):
        _, t, _, b = m.area()                    # karşıda aynı oranda yükseklikten girer
        r = (m.y - t) / max(1, b - t - SPRITE_H)
        return max(0.0, min(1.0, r))

    def send_away(self, m, side):
        """Maskot fırlatılıp kenardan çıktı."""
        self.sound("firlat")
        target = self.peer_cloud[side] or self.net.peers[side]
        self._launch(m, target, side, self.y_ratio(m), abs(m.vx), m.vy, False)

    def return_home(self, m):
        """Misafir teslimatı bitirip roketle ekrandan çıktı: evine gönder. Evde yukarıdan
        girer, paraşütle iner (y=0.15)."""
        extra = {"said": m.say_id, "seen": m.say_seen} if m.say_id else None   # 0.8.7: mesaj görüldü mü
        extra = self.extras.home_extra(m, extra)
        self._launch(m, m.home, m.exiting_side or m.came_from, 0.15, 10, 0, True, extra=extra)

    def on_held(self, token, mid):
        """Arkadaş çevrimdışı: mesaj sunucudaki posta kutusunda bekliyor, maskotum geri döner."""
        if token not in self.pending:
            return
        m, side, y, vx, vy, returning = self.pending.pop(token)
        if not m.is_own:                         # misafir "görüldü" bilgisini bıraktı, işi bitti
            m.destroy()
            return
        st, m.say_to = m.say_to, None
        self.set_held(st["mid"], held=mid, ok=self.held_early.pop(mid, None))
        m.arrive(side, 0.3, 10, -4)
        if self.extras.tour and self.extras.tour.left_note(st["name"]):
            return
        self.toast(m, f"{st['name']} çevrimdışı. Mesajını posta kutusuna bıraktım, 24 saat bekler", 5000)
        if self.settings:
            self.settings.set_status(f"{st['name']} çevrimdışı; mesaj açılınca iletilecek (24 saat bekler).")

    def set_held(self, log_id, **alan):
        """Bırakılmış mesajın geçmişteki kaydını değiştirir. log_id: kaydın kimliği."""
        e = next((e for e in self.cfg["msg_log"] if e.get("id") == log_id), None)
        if e:
            e.update(alan)
            save_config(self.cfg_path, self.cfg)
            if self.settings:
                self.settings.refresh_messages()

    def on_sent(self, token, ok, why=None):
        PROGRESS.pop(token, None)
        if token in STOPPED:
            STOPPED.discard(token)
            if ok:
                self.toast(self.own, "Geç kaldın, dosya karşıya ulaştı", 4000)
        if token not in self.pending:
            return
        m, side, y, vx, vy, returning = self.pending.pop(token)
        if ok:
            forget_made([p for p in m.sent if not self.extras.tour or p not in self.extras.tour.files])   # bizim yaptığımız zip/.txt/.url kopyaları
            m.files, m.sent = [f for f in m.files if f not in m.sent], []
            if m.say_to:                         # mesaj teslim edildi
                self.set_message_ok(m.say_to["mid"], True)
                m.say_to = None
            if m.is_own:
                return                      # benim maskotum gezmeye gitti, dönünce geri gelir
            m.destroy()                     # misafir gitti
            return
        why = why or unreadable(m.sent)
        if m.say_to:
            self.message_failed(m, why or "ulaşamadım")
            return
        if returning and m.say_held and not m.files:      # sahibi mesajı bırakıp kapatmıştı: ekranda beklemesin
            m.destroy()
            return
        if returning and self.extras.retry_home(m):
            return
        # ulaşılamadı ya da karşı taraf kabul etmedi: geri sek
        m.arrive(side, y, vx, vy)
        if returning:                        # bir sonraki deneme için biraz daha bekle
            m.last_touch = time.time() + RETRY_HOME_AFTER
        self.toast(m, "Evime dönemedim, burada bekliyorum" if returning
                   else "Göndermekten vazgeçtin, dosyalar bende" if why == STOP_WHY
                   else f"Gidemedim: {why}" if why
                   else "Karşı taraf beni almadı (kişilerinde ekli mi?)", 4000)

    def receive(self, msg):
        def num(key, default, low, high):        # eksik ya da bozuksa (NaN, sonsuz) varsayılan
            try:
                v = float(msg.get(key, default))
            except (TypeError, ValueError, OverflowError):
                return default
            return max(low, min(high, v)) if math.isfinite(v) else default
        # onayı yolda kaybolan maskot ikinci kez (öbür yoldan ya da yeniden bağlanınca) gelebilir: ikizi olmasın
        sid = msg.get("sid")
        if isinstance(sid, str) and sid:
            if sid in self.received:
                discard(msg.get("_paths", []))
                return
            self.received.append(sid)
        SENT_BY.update((p, msg.get("_sender") or "") for p in msg.get("_paths", []))
        side = self.side_of(msg.get("_sender"))
        owner = msg.get("owner") or uuid.uuid4().hex   # çok eski sürüm göndermeyebilir
        if owner == self.cfg["id"]:
            self.message_said(msg)
            self.extras.came_home(msg)
            e = msg.get("said") and next((e for e in self.cfg["msg_log"] if e.get("id") == msg["said"]), None)
            if msg.get("held") or e and e.get("held"):       # bıraktığım mesajı söyleyen kopya: maskotum onunla gitmemişti
                if msg.get("_paths") and not self.extras.hold_files(msg.get("_sender") or "?", msg["_paths"]):
                    self.save_quietly(msg["_paths"])
                return
            trip = next((t for t, p in self.pending.items() if p[0] is self.own), None)
            if self.own.away and trip and self.own.trip in (None, msg.get("_sender")):
                self.on_sent(trip, True)         # döndüğüne göre varmıştı; onayı yolda kaybolmuş
            elif not self.own.away or trip:
                # maskotum zaten evde (ya da başka yolda): dönen, ikizi olmasın; getirdiği doğrudan kaydedilir
                if msg.get("_paths") and not self.extras.hold_files(msg.get("_sender") or "?", msg["_paths"]):
                    self.save_quietly(msg["_paths"])
                self.sound("geldi")
                return
        if owner == self.cfg["id"]:
            m = self.own                         # benim maskotum eve döndü (kendi rengiyle)
        else:
            m = Mascot(self, owner, is_own=False)
            color = msg.get("color")             # 0.2 renk göndermez → orijinal
            m.color = color if valid_color(color) else DEFAULT_COLOR
            hat = msg.get("hat")
            m.hat = unpack_hat(msg.get("own_hat")) or (
                hat if isinstance(hat, str) and hat in HATS and hat not in FINE else DEFAULT_HAT)
            for key in [k for k in GUEST_HATS if k != m.hat and all(k != o.hat for o in self.mascots)]:
                del GUEST_HATS[key], FINE[key]               # gidenlerin çizimleri birikmesin
            m.mname = str(msg.get("mname") or "").strip()[:NAME_MAX]
            say = msg.get("say")
            if isinstance(say, str) and say.strip():
                m.say_text = say.strip()[:MSG_MAX]
                m.say_from = msg.get("_sender") or "?"
                m.say_id = str(msg.get("say_id") or "")[:40]
                m.say_held = bool(msg.get("held"))
                self.log_message("in", m.say_from, m.say_text, True, num("held", 0, 0, 4e12) / 1000)
            self.mascots.append(m)
        self.sound("geldi")
        if msg.get("_home"):                     # internetten geldi
            m.home = msg["_home"]
        elif self.contact_by_cloud(msg.get("cloud")):
            m.home = msg["cloud"]                # internet arkadaşı aynı ağdan doğrudan yolladı
        else:
            m.home = (msg["_from"], int(num("port", DEFAULT_PORT, 1, 65535)))
        m.came_from = side
        paths = msg.get("_paths", [])
        m.files = m.files + paths                # ağzında yoldayken yuttuğu dosya olabilir
        if self.extras.hold(m, msg.get("_sender") or "?", paths):
            return
        m.arrive(side, num("y", 0.5, 0, 1), num("vx", 8, -60, 60), num("vy", 0, -60, 60))
        if paths and paths[0] in m.files:        # sessizlikte saklandıysa ağzında değil
            m.deliver_pending = True

    # ---------------------------------------------------- teslimat sahnesi
    def start_delivery(self, carrier):
        """Dosya getiren maskot yere indi: ev sahibiyle buluş, dosyayı ver."""
        carrier.cargo = [p for p in carrier.files if is_received(p)]
        carrier.files = [p for p in carrier.files if p not in carrier.cargo]      # üstüne bırakılan dosyalar yerinde kalır
        if not carrier.cargo:
            return
        carrier.busy = True
        host = self.own
        if host is not carrier and host.perched:  # misafiri karşılamak için yazının üstünden iner
            self.unperch(host)
        if (host is carrier or host.away or host.dragging or host.busy or host.scripted):
            host = None
        if host is None:                         # karşılayan yok: kendisi klasöre koyar
            self.spit_to_self(carrier)
            return
        host.busy = True
        host.walk_dir = 0
        s = 1 if host.x >= carrier.x else -1     # ev sahibi hangi tarafta
        meet = (host.x + carrier.x) / 2
        meet = max(self.L + SPRITE_W + 10, min(self.R - 2 * SPRITE_W - 10, meet))
        gap = 12
        if s == 1:
            c_target, h_target = meet - SPRITE_W - gap / 2, meet + gap / 2
        else:
            c_target, h_target = meet + gap / 2, meet - SPRITE_W - gap / 2
        arrived = {"n": 0}

        def one_arrived():
            arrived["n"] += 1
            if arrived["n"] == 2:
                self.root.after(250, lambda: self.spit(carrier, host))
        carrier.walk_to(c_target, one_arrived)
        host.walk_to(h_target, one_arrived)

    def spit(self, carrier, host):
        carrier.mouth_open = True
        host.blink_until = time.time() + 0.3

        def thrown():
            host.held, carrier.cargo = carrier.cargo, []
            host.vy = -7                         # yakalarken zıplar
            self.root.after(150, lambda: setattr(carrier, "mouth_open", False))
            def done():
                host.busy = False
                self.after_delivery(carrier)
            self.root.after(500, lambda: self.to_folder(host, after=done))
        hx, hy = host.head_pos()
        self.root.after(350, lambda: self.fly_doc(carrier.mouth_pos(), (hx, hy),
                                                  frames=28, arc=70, then=thrown))

    def spit_to_self(self, carrier):
        """Ev sahibi yoksa: dosyayı ağzından çıkarıp başına alır, klasöre kendisi götürür."""
        carrier.mouth_open = True

        def up():
            carrier.held, carrier.cargo = carrier.cargo, []
            carrier.mouth_open = False
            self.to_folder(carrier, after=lambda: self.after_delivery(carrier))
        self.root.after(400, up)

    def after_delivery(self, carrier):
        if carrier.is_own or carrier.say_text:   # mesajı da varsa önce onu söyler (tick başlatır)
            carrier.busy = False
            return
        self.fly_home(carrier)

    # ---------------------------------------------------- mesajlar
    def sound(self, name):
        if self.cfg.get("sounds") and not self.fs_hidden and not self.extras.quiet():
            play_sound(name)

    def log_message(self, direction, who, text, ok=None, t=0):
        log = self.cfg["msg_log"]
        e = {"id": uuid.uuid4().hex[:12], "dir": direction, "who": who, "text": text,
             "t": int(t or time.time()), "ok": ok}
        log.append(e)
        del log[:-MSG_LOG_MAX]
        save_config(self.cfg_path, self.cfg)
        if self.settings:
            self.settings.refresh_messages()
        return e["id"]

    def set_message_ok(self, mid, ok):
        for e in self.cfg["msg_log"]:
            if e.get("id") == mid:
                e["ok"] = ok
        save_config(self.cfg_path, self.cfg)
        if self.settings:
            self.settings.refresh_messages()

    def message_said(self, msg):
        """Maskotum mesajdan döndü: arkadaşım baloncuğa dokunduysa mesaj "görüldü" olur."""
        e = next((e for e in self.cfg["msg_log"] if msg.get("said") and e.get("id") == msg["said"]
                  and e.get("dir") == "out"), None)
        if not e:
            return
        e["ok"] = True                           # söyleyip döndüyse gitmiştir ("teslim alınmadı" denmiş olsa da)
        if msg.get("seen") is True:
            e["seen"] = True
        save_config(self.cfg_path, self.cfg)
        if self.settings:
            self.settings.refresh_messages()
        if not e.get("seen"):
            return
        self.root.after(1500, lambda: self.toast(self.own, f"{e.get('who')} mesajını gördü ✓✓", 4000))

    def contact_online(self, c):
        """True/False; aynı ağdaki ama hiçbir tarafa atanmamış kişide bilinmez (None: dener)."""
        if c.get("cloud"):
            return bool(self.cloud.online.get(c["cloud"]))
        for side in ("left", "right"):
            if self.cfg[side] == c["name"]:
                return self.net.online[side]
        return None

    def send_message(self, name, text):
        """Mesaj sekmesinden: maskot zarfı alır, roketle arkadaşına uçar, orada söyler, döner.
        Olmazsa hata metni döner."""
        m = self.own
        to = self.ready_for(name)
        if isinstance(to, str):
            return to
        mid = self.log_message("out", name, text) if text else ""      # yalnız dosya götürüyor (birkaç kişiye)
        m.say_to = dict(to, text=text, mid=mid)
        m.walk_dir, m.target_x, m.on_arrive = 0, None, None
        self.rocket_off(m, to["side"])
        return None

    def ready_for(self, name):
        """Maskotum bu kişiye yola çıkabilir mi: {"addr", "side", "name"}, çıkamazsa nedeni (yazı)."""
        c = self.contact_by_name(name)
        m = self.own
        if not c:
            return "Bu kişi kayıtlı değil (önce Kaydet'e bas)"
        if m.away:
            return "Maskotun şu an başka yerde; dönünce tekrar dene"
        if m.perched:
            self.unperch(m)
        if (m.busy or m.scripted or m.rocket or m.dragging or self.project or m.say_to or m.send_to
                or m.deliver_pending or m.held):
            return "Maskot şu an meşgul, birazdan tekrar dene"
        if self.extras.feeding:
            return "Resim hazırlanıyor, birazdan tekrar dene"
        try:
            addr = c["cloud"] if c.get("cloud") else parse_addr(c["addr"])
        except (ValueError, KeyError):
            return "Kişinin adresi geçersiz"
        return {"addr": addr, "side": self.side_of(name), "name": name}

    # ---------------------------------------------------- kenara bağlı olmayan kişiye dosya
    def other_contacts(self):
        """Sağa ya da sola atanmamış kişi var mı?"""
        return any(c["name"] not in (self.cfg["left"], self.cfg["right"]) for c in self.cfg["contacts"])

    def send_menu(self, x, y, parent=None):
        """Ağzındaki dosyalar kime gitsin? Kişi seçilince maskot roketle ona uçar."""
        if self.menu:
            self.menu.destroy()
        menu = self.menu = tk.Menu(parent or self.own.win, tearoff=0, font=UI_FONT)
        n = len(self.own.files)
        menu.add_command(label=f"{n} dosyayı kime götüreyim?" if n > 1 else "Dosyayı kime götüreyim?", state="disabled")
        for c in self.cfg["contacts"]:
            off = "  (çevrimdışı)" if self.contact_online(c) is False else ""
            menu.add_command(label=c["name"] + off, command=lambda name=c["name"]: self.send_files(name))
        if not parent:
            menu.add_separator()
            menu.add_command(label="Ayarlar…", command=lambda: self.open_settings(self.own))
        try:
            menu.tk_popup(int(x), int(y))
        finally:
            menu.grab_release()

    def send_files(self, name):
        """Maskot ağzındaki dosyaları bu kişiye götürür. Olmazsa hata metni döner (maskot da söyler)."""
        m = self.own
        to = self.ready_for(name) if m.files else "Ağzımda dosya yok"
        if isinstance(to, str):
            if not m.away:
                self.toast(m, to, 4000)
            return to
        m.send_to = to
        m.walk_dir, m.target_x, m.on_arrive = 0, None, None
        self.rocket_off(m, to["side"])
        return None

    def files_out(self, m):
        """Dosya götüren maskot ekrandan çıktı."""
        to, m.send_to = m.send_to, None
        c = self.contact_by_name(to["name"])
        if not c or self.contact_online(c) is False:      # çevrimdışı: dosyalar ağzında, geri seker
            def back():
                m.arrive(to["side"], 0.3, 10, -4)
                why = "çevrimdışı" if c else "artık kişilerinde yok"
                self.toast(m, f"{to['name']} {why}, gidemedim. Dosyalar ağzımda duruyor", 4000)
            m.hide()
            self.root.after(900, back)
            return
        self._launch(m, to["addr"], to["side"], 0.3, 12, 0, False, name=to["name"])

    def rocket_off(self, m, side):
        """Zıplar, rokete biner, o tarafa doğru uçar (ekrandan çıkınca message_out)."""
        m.busy = True
        m.vy = -9

        def board():
            m.rocket = 1 if side == "right" else -1
            m.vx = m.vy = 0
            m.chute = False
            m.y -= ROCKET_H
            m.blink_until = time.time() + 0.3
            self.root.after(500, ignite)

        def ignite():
            m.rocket_lit = True
            m.vy = -2
            self.sound("firlat")
        self.root.after(700, board)

    def message_out(self, m):
        st = m.say_to
        c = self.contact_by_name(st["name"])
        hold = c and c.get("cloud") and self.cloud.connected and not m.files     # çevrimdışıysa sunucuda bekletilir
        if not c or self.contact_online(c) is False and not hold:      # çevrimdışı: gidemez, geri seker
            m.hide()
            self.root.after(900, lambda: self.message_failed(m, "çevrimdışı"))
            return
        self._launch(m, st["addr"], st["side"], 0.3, 12, 0, False,
                     extra={"say": st["text"], "say_id": st["mid"]} if st["text"] else None)

    def message_failed(self, m, why):
        st, m.say_to = m.say_to, None
        m.arrive(st["side"], 0.3, 10, -4)               # geri sekip döner
        self.set_message_ok(st["mid"], False)
        if self.extras.tour and self.extras.tour.failed(st["name"], why):
            return
        self.toast(m, f"{st['name']}: {why}, mesaj gitmedi", 4000)
        if self.settings:
            self.settings.message_bounced(st["name"], st["text"])
        else:
            self.unsent = (st["name"], st["text"])       # ayarlar açılınca kutuya konur

    def start_say(self, m):
        """Misafir yere indi: mesajı baloncukla söyler, sonra evine uçar."""
        m.busy = True
        m.vy = -6
        self.sound("mesaj")
        ms = int(min(30, 7 + len(m.say_text) / 14) * 1000)

        def done():
            m.say_text = None
            m.say_bubble = None
            m.busy = False
            m.last_touch = time.time()
            if not m.is_own and not m.away:
                self.fly_home(m)
        m.say_bubble = SayBubble(self, m, m.say_from, m.say_text, ms, done)

    def fly_home(self, carrier):
        """Misafir el sallar gibi zıplar, yere inince rokete biner, geldiği tarafa doğru uçar."""
        carrier.busy = True
        def board():
            carrier.exiting_side = carrier.came_from
            carrier.rocket = 1 if carrier.came_from == "right" else -1
            carrier.vx = carrier.vy = 0
            carrier.y -= ROCKET_H                # roket görev çubuğuna gömülmesin
            carrier.blink_until = time.time() + 0.3
            self.root.after(600, ignite)

        def ignite():
            carrier.rocket_lit = True
            carrier.vy = -2                      # kalkışta hafif sıçrama
        carrier.vy = -9
        self.root.after(800, board)

    def to_folder(self, m, after):
        """m başındaki dosyaları bir klasöre götürür; klasöre düşünce İndirilenler'e kaydeder."""
        fw, fh = len(FOLDER[0]) * FOLDER_SCALE, len(FOLDER) * FOLDER_SCALE
        ml, _, mr, mb = m.area()                 # klasör maskotun bulunduğu ekranda açılır
        toward_center = 1 if m.x < (ml + mr) / 2 else -1
        fx = m.x + SPRITE_W / 2 + toward_center * 130 - fw / 2
        fx = max(ml + 10, min(mr - fw - 10, fx))
        fy = mb - fh
        self.show_folder(fx, fy)
        stand = fx - SPRITE_W - 6 if toward_center == 1 else fx + fw + 6

        def drop():
            hx, hy = m.head_pos()
            files = m.held

            def landed():                            # büyük klasör açılırken maskotlar donmasın
                # sahnenin sonu önceden kurulur: sonucu gösterirken hata çıksa da maskotlar kilitli kalmaz
                self.in_background(lambda: self.save_files(files),
                                   lambda result: (self.root.after(300, after), saved_all(result)))

            def saved_all(result):
                saved, failed = result
                self.show_failed(failed)
                self.extras.log_saved(saved)
                self.folder_bump()
                self.folder_saved = saved
                quiet = self.fs_hidden               # tam ekranda (oyun, video) araya pencere girmesin
                links = [u for u in map(url_of, saved) if u] if self.cfg.get("open_links") and not quiet else []
                others = [p for p in saved if not url_of(p)] if links else saved
                if links:                            # gelen bağlantılar doğrudan tarayıcıda açılır
                    host = host_of(links[0])
                    self.toast_at(fx + fw / 2, fy - (30 if others else 0),
                                  f"Bağlantı açıldı: {host}" if len(links) == 1 else f"{len(links)} bağlantı açıldı",
                                  6000)
                    if self.auto_open:
                        for i, u in enumerate(links):
                            self.root.after(700 + i * 300, lambda u=u: self.open_link(u))
                if others:
                    name = os.path.basename(others[0]) if len(others) == 1 else f"{len(others)} dosya"
                    self.toast_at(fx + fw / 2, fy, f"{name} → İndirilenler  (aç: klasöre tıkla)", 6000,
                                  clickable=True)
                    if self.auto_open and not quiet:
                        self.root.after(900, lambda: self.open_received(others))
                m.blink_until = time.time() + 0.3
            m.held = []
            self.fly_doc((hx, hy), (fx + fw / 2, fy + fh / 2), frames=22, arc=50, then=landed)
        m.walk_to(stand, lambda: self.root.after(200, drop))

    def open_link(self, url):
        try:
            os.startfile(url)                          # varsayılan tarayıcı (Chrome vb.)
        except OSError as e:
            print("bağlantı açılamadı:", e, file=sys.stderr)

    def open_received(self, saved):
        """Teslimat bitince: tek resimse resim görüntüleyicide, değilse Dosya Gezgini'nde
        (dosya seçili olarak) açılır."""
        try:
            if len(saved) == 1 and os.path.splitext(saved[0])[1].lower() in IMAGE_EXT:
                os.startfile(saved[0])
            else:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(saved[0])])
        except OSError as e:
            print("açılamadı:", e, file=sys.stderr)

    def in_background(self, work, then):
        """Uzun sürebilen işi arka planda yapar, sonucunu ana döngüde then'e verir. Program o sırada
        kapatılırsa iş yarıda kesilmez (daemon değil)."""
        def run():
            result = work()
            self.inbox.put({"type": "_call", "fn": lambda: then(result)})
        threading.Thread(target=run).start()

    def save_quietly(self, paths, text="{} → İndirilenler"):
        """Sahne oynatmadan kaydeder ve yazıyla söyler."""
        def then(result):
            saved, failed = result
            self.extras.log_saved(saved)
            if saved:
                self.folder_saved = saved
                name = os.path.basename(saved[0]) if len(saved) == 1 else f"{len(saved)} dosya"
                self.toast(self.own, text.format(name), 6000)
            self.show_failed(failed)
        self.in_background(lambda: self.save_files(paths), then)

    def show_failed(self, failed):
        if failed:
            self.root.after(0, self.when_visible,
                            lambda: messagebox.showerror("Kaydedilemedi", "\n\n".join(failed), parent=self.root))

    def save_files(self, paths):
        """Gelenleri İndirilenler'e taşır: (kaydedilenler, hata yazıları). Kaydedilemeyen dosya silinmez."""
        saved, failed = [], []
        for p in paths:
            try:
                os.makedirs(self.downloads, exist_ok=True)
                if p in RECEIVED_FOLDERS:            # klasör olarak gönderilmişti: aç
                    RECEIVED_FOLDERS.discard(p)
                    dest = unzip_folder(p, self.downloads)
                else:
                    dest = unique_path(self.downloads, os.path.basename(p))
                    shutil.move(p, dest)
                    mark_from_web(dest)
                saved.append(dest)
                SENT_BY[dest] = SENT_BY.pop(p, "")
                drop_empty(os.path.dirname(p))
            except Exception as e:
                failed.append(f"{os.path.basename(p)}: {e}" + (f"\nDosya burada duruyor: {p}" if os.path.exists(p) else ""))
        return saved, failed

    # ---------------------------------------------------- küçük görseller
    def show_folder(self, x, y):
        if self.folder:
            self.folder[0].destroy()
        w, c, fw, fh = sprite_window(self.root, FOLDER, FOLDER_COLORS, FOLDER_SCALE)
        c.configure(cursor="hand2")
        c.bind("<Button-1>", lambda e: self.open_saved())
        w.geometry(f"{fw}x{fh}+{int(x)}+{int(y)}")
        if self.fs_hidden:
            w.withdraw()
        self.folder = (w, x, y)
        self.folder_saved = []
        token = object()
        self.folder_token = token
        self.root.after(15000, lambda: self.hide_folder(token))

    def hide_folder(self, token):
        if self.folder and self.folder_token is token:
            self.folder[0].destroy()
            self.folder = None

    def folder_bump(self):
        if not self.folder:
            return
        w, x, y = self.folder
        for i, dy in enumerate((-6, -10, -6, -2, 0)):
            self.root.after(i * 40, lambda dy=dy: w.winfo_exists() and w.geometry(f"+{int(x)}+{int(y + dy)}"))

    def open_saved(self):
        if self.folder_saved:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.folder_saved[0])])
        else:
            os.startfile(self.downloads)

    def fly_doc(self, start, end, frames, arc, then):
        """Bir dosya simgesini start'tan end'e kavis çizerek uçurur."""
        w = tk.Toplevel(self.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        dw, dh = len(DOC[0]) * DOC_SCALE, len(DOC) * DOC_SCALE
        layer = Layer(w, dw, dh)
        img = paint(bytearray(dw * dh * 4), dw, dh,
                    [(col * DOC_SCALE, r * DOC_SCALE, (col + n) * DOC_SCALE, (r + 1) * DOC_SCALE, bgra(DOC_COLORS[ch]))
                     for r, line in enumerate(DOC) for col, n, ch in runs(line, DOC_COLORS)])
        (x0, y0), (x1, y1) = start, end

        def step(i):
            t = i / frames
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t - arc * 4 * t * (1 - t)
            layer.show(int(x - dw / 2), int(y - dh / 2), img if i == 0 else None)
            if i == 0:
                self.popups.append(w)
            if i == 0 and not self.fs_hidden:
                w.deiconify()
            if i < frames:
                self.root.after(16, step, i + 1)
            else:
                layer.free()
                w.destroy()
                then()
        step(0)

    def toast(self, m, text, ms=2500):
        self.toast_at(m.x + SPRITE_W / 2, m.y - CANOPY_H + 20, text, ms)

    def toast_at(self, cx, bottom, text, ms, clickable=False):
        if self.fs_hidden:                       # tam ekran (oyun, video) varken yazı da çıkmaz
            return
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        lbl = tk.Label(w, text=text, bg="#2b2b2b", fg="#f0f0f0", padx=8, pady=4,
                       font=("Segoe UI", 9))
        named(lbl, role=ACC_ALERT).pack()
        if clickable:
            lbl.configure(cursor="hand2")
            lbl.bind("<Button-1>", lambda e: self.open_saved())
        w.update_idletasks()
        tw, th = w.winfo_width(), w.winfo_height()
        l, t, r, _ = self.area_of(cx, bottom)    # yazının çıktığı ekranın içinde kalsın
        x = max(l, min(r - tw, int(cx - tw / 2)))
        y = max(t, int(bottom - th - 6))
        w.geometry(f"+{x}+{y}")
        w.after_idle(lambda: access().sync(w))
        self.popups = [p for p in self.popups if p.winfo_exists()] + [w]
        self.root.after(ms, w.destroy)


# ---------------------------------------------------------------- mesaj baloncuğu
def insert_linked(tw, text, tags, open_url):
    """Text kutusuna yazıyı ekler; içindeki web adresleri mavi, altı çizili ve tıklanabilir olur."""
    tw.tag_configure("link", foreground="#3d7fd9", underline=True)
    for part, url in split_links(text):
        if not url:
            tw.insert("end", part, tags)
            continue
        tag = f"link{int(tw.index('end').split('.')[0])}_{len(tw.tag_names())}"
        tw.insert("end", part, tags + ("link", tag))
        tw.tag_bind(tag, "<Button-1>", lambda e, u=url: (open_url(u), "break")[1])
        tw.tag_bind(tag, "<Enter>", lambda e: tw.config(cursor="hand2"))
        tw.tag_bind(tag, "<Leave>", lambda e, c=tw.cget("cursor"): tw.config(cursor=c))


class SayBubble:
    """Misafir maskotun başının üstünde, getirdiği mesajı gösteren konuşma baloncuğu.
    Tıklayınca kapanır; "cevap yaz" ayarların Mesaj sekmesini o kişiye açar."""
    W, PADX, TAIL = 250, 12, 12

    def __init__(self, app, m, sender, text, ms, on_done):
        self.app, self.m, self.on_done, self.closed, self.at = app, m, on_done, False, None
        self.left, self.last = ms / 1000, time.time()     # görünür kalacağı süre (tam ekranda durur)
        w = self.win = tk.Toplevel(app.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-transparentcolor", TRANSPARENT)
        w.protocol("WM_DELETE_WINDOW", self.close)
        c = self.canvas = tk.Canvas(w, width=self.W, height=400, bg=TRANSPARENT, highlightthickness=0)
        c.pack()
        x, y = self.PADX, 10
        name = m.say_mname if m.is_own else m.mname       # sessizken gelen mesajı kendi maskotum söyler
        who = sender + (f"  ·  {name}" if name else "")
        mw = self.W - 2 * self.PADX
        t1 = c.create_text(x, y, text=who, anchor="nw", width=mw, font=("Segoe UI", 9, "bold"), fill="#a0522d")
        y = c.bbox(t1)[3] + 4
        # mesaj: içindeki bağlantılar tıklanabilir (tarayıcıda açılır)
        tw = tk.Text(c, width=1, height=1, wrap="word", font=("Segoe UI", 11), fg="#1f1f1f", bg="#fffdf8",
                     relief="flat", bd=0, highlightthickness=0, cursor="hand2", padx=0, pady=0)
        insert_linked(tw, text, (), lambda u: (setattr(m, "say_seen", True), app.open_link(u)))
        # bağlantıya tıklamak baloncuğu kapatmasın; yazının geri kalanına tıklamak kapatır
        tw.bind("<Button-1>", lambda e: None if "link" in tw.tag_names(f"@{e.x},{e.y}") else self.tapped())
        tw.config(state="disabled")
        # yükseklik: kutu henüz ekranda değilken satır sayısı ölçülemez; aynı yazı tipi ve genişlikle
        # görünmez bir yazı çizip ölçülür
        probe = c.create_text(0, 0, text=text, anchor="nw", width=mw - 4, font=("Segoe UI", 11))
        th = c.bbox(probe)[3] - c.bbox(probe)[1] + 4
        c.delete(probe)
        _, top, _, bottom = m.area()
        th = min(th, max(80, (bottom - top) // 2))         # çok satırlıysa kutunun içinde fare tekeriyle kayar
        c.create_window(x, y, window=tw, anchor="nw", width=mw, height=th)
        y += th + 6
        reply = c.create_text(x, y, text="↩ cevap yaz", anchor="nw", font=("Segoe UI", 9, "underline"),
                              fill="#3d7fd9", activefill="#1f4f99")
        shut = c.create_text(self.W - self.PADX, y, text="kapat ✕", anchor="ne", font=("Segoe UI", 9), fill="#888")
        body_b = c.bbox(reply)[3] + 8
        if not m.is_own:                                   # tepki (Y-15); tıklayınca baloncuk da kapanır
            first = max(104, c.bbox(reply)[2] + 11)        # yazılar ekran ölçeğiyle büyür, çizimler büyümez
            if first + 2 * 30 + 23 > c.bbox(shut)[0] - 4:  # araya sığmıyor: alt satıra
                first, y = x + 5, body_b
                body_b = y + 18 + 8
            for i, (key, rows) in enumerate(REACTIONS.items()):
                left = first + i * 30
                c.create_rectangle(left - 5, y - 2, left + 23, y + 18, fill="#fffdf8", width=0, tags=("react", key))
                draw_art(c, rows, REACTION_COLORS, left, y, 2, ("react", key))
                c.tag_bind(key, "<Button-1>", lambda e, k=key: app.extras.react(m, k))
        self.H = body_b + self.TAIL + 2
        c.config(height=self.H)
        r, x0, y0, x1, y1 = 14, 2, 2, self.W - 2, body_b
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
               self.W / 2 + 10, y1, self.W / 2, y1 + self.TAIL, self.W / 2 - 10, y1,
               x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        bg = c.create_polygon(pts, smooth=True, fill="#fffdf8", outline="#2b2b2b", width=2)
        c.tag_lower(bg)
        c.tag_bind(reply, "<Button-1>", lambda e: self.reply(sender))
        c.bind("<Button-1>", lambda e: None if c.find_withtag("current") == (reply,) else self.tapped())
        c.configure(cursor="hand2")
        named(c, f"{who}: {text}", role=ACC_ALERT)
        named(tw, "Mesaj")
        self.place()
        w.after_idle(lambda: access().sync(w))

    def tapped(self):
        """Kullanıcı kapattı ya da cevap yazdı: mesaj görülmüş demektir."""
        self.m.say_seen = True
        self.close()

    def place(self):
        if self.closed:
            return
        m = self.m
        now = time.time()
        dt, self.last = now - self.last, now
        if m.away or self.app.fs_hidden:
            if self.at:
                self.at = None
                self.win.withdraw()
            return
        if not m.is_own or input_idle() < 60:               # sen yokken biriken mesaj sen gelmeden kapanmasın
            self.left -= dt
        if self.left <= 0:
            self.close()
            return
        l, t, r, _ = self.app.area_of(m.x + SPRITE_W / 2, m.y)
        x = max(l, min(r - self.W, int(m.x + SPRITE_W / 2 - self.W / 2)))
        y = max(t, int(m.y - CANOPY_H + 10 - self.H))
        if (x, y) != self.at:                          # yalnızca yeri değişince (gizliyken None)
            self.at = x, y
            self.win.geometry(f"{self.W}x{self.H}+{x}+{y}")
            self.win.deiconify()

    def reply(self, sender):
        self.app.open_settings(self.app.own, tab="Mesaj", to=sender)
        self.tapped()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.win.destroy()
        self.on_done()


# ---------------------------------------------------------------- yeni proje
# Baloncuğa yazılan ad GitHub'da yeni (herkese açık) bir repo olur; maskot ekranda dolaşarak
# Chrome'da repoyu açar, GitHub Desktop ile indirir, Claude Code'da o klasörü açar.
# Düğmeler Windows UI Automation ile bulunur ve basılır (fare imleci oynamaz); maskot her
# düğmeye basmadan önce üstüne zıplar. Yazarken klavyeye gerçekten tuş gönderilir.
# Baloncuk döngüsü: açılır açılmaz çıkar, dokunulmazsa 5 dk sonra kapanır, 2 dk bekleyip yine çıkar.
BUBBLE_FIRST_MS = 1500               # açılışta (pencereler yerleşsin diye kısa bekleme)
BUBBLE_SHOW_MS = 5 * 60 * 1000       # dokunulmazsa bu kadar ekranda kalır
BUBBLE_GAP_MS = 2 * 60 * 1000        # kapandıktan sonra yeniden çıkmadan önce bekleme
BUBBLE_RETRY_MS = 5000               # maskot meşgul/uzakta/tam ekran: kısa aralıkla yeniden dene
BUBBLE_W, BUBBLE_H, BUBBLE_TAIL = 290, 86, 16
REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
TR_ASCII = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def chrome_path():
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            p = os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
            if os.path.exists(p):
                return p
    return None


def project_tools_ready():
    """Chrome, GitHub Desktop (x-github-client:) ve Claude (claude:) kurulu mu?"""
    try:
        import winreg
        for proto in ("x-github-client", "claude"):
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, proto))
    except OSError:
        return False
    return bool(chrome_path())


def clean_repo_name(text):
    """Türkçe harfleri sadeleştir, boşlukları tireye çevir; geçersizse None."""
    name = re.sub(r"\s+", "-", text.strip().translate(TR_ASCII))
    if not REPO_NAME_RE.match(name) or name in (".", ".."):
        return None
    return name


class Bubble:
    """Maskotun başının sağ üstündeki konuşma baloncuğu: repo adı yazılır, Enter ya da ➤ ile gider."""

    def __init__(self, app, mascot, auto):
        self.app, self.m, self.geo = app, mascot, None
        self.touched = not auto                  # elle açıldıysa ya da yazılmaya başlandıysa kaybolmaz
        w = self.win = tk.Toplevel(app.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-transparentcolor", TRANSPARENT)
        w.protocol("WM_DELETE_WINDOW", self.close)
        k = max(1, ui_scale(w))
        W, H = self.W, self.H = round(BUBBLE_W * k), round(BUBBLE_H * k)
        c = tk.Canvas(w, width=W, height=H, bg=TRANSPARENT, highlightthickness=0)
        c.pack()
        body_b = H - BUBBLE_TAIL
        c.create_rectangle(2, 2, W - 2, body_b, fill="#fdfdfd", outline="#2b2b2b", width=3)
        # kuyruk: sol alttan başa doğru
        c.create_polygon(22, body_b - 2, 42, body_b - 2, 8, H - 1,
                         fill="#fdfdfd", outline="#2b2b2b", width=3)
        c.create_line(24, body_b - 1, 41, body_b - 1, fill="#fdfdfd", width=3)
        c.create_text(12, 9, anchor="nw", text="Yeni proje mi? Repo adını yaz:",
                      font=("Segoe UI", 9, "bold"), fill="#2b2b2b")
        close = c.create_text(W - 12, 8, anchor="ne", text="✕", font=("Segoe UI", 9),
                              fill="#888")
        c.tag_bind(close, "<Button-1>", lambda e: self.close())
        self.entry = named(tk.Entry(w, font=("Segoe UI", 10), relief="solid", bd=1, width=24), "Yeni projenin repo adı")
        c.create_window(12, round(30 * k), anchor="nw", window=self.entry, width=W - round(64 * k), height=round(24 * k))
        send = tk.Label(w, text="➤", font=("Segoe UI", 13, "bold"), fg="#d97757", bg="#fdfdfd",
                        cursor="hand2", takefocus=1, highlightthickness=1, highlightbackground="#fdfdfd",
                        highlightcolor="#2b2b2b")
        named(send, "Projeyi başlat", role=ACC_BUTTON)
        for key in ("<Return>", "<space>"):
            send.bind(key, lambda e: self.send())
        c.create_window(W - 14, round(42 * k), anchor="e", window=send)
        send.bind("<Button-1>", lambda e: self.send())
        self.err = c.create_text(12, round(57 * k), anchor="nw", text="", font=("Segoe UI", 8), fill="#b00020")
        self.canvas = c
        w.bind("<Escape>", lambda e: self.close())
        access().watch(w)
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.bind("<Button-1>", lambda e: self.focus())
        self.entry.bind("<Key>", lambda e: setattr(self, "touched", True))
        self.place()
        if auto:
            mascot.blink_until = time.time() + 0.3
            app.root.after(BUBBLE_SHOW_MS, self.expire)
        else:
            self.focus()

    def focus(self):
        self.touched = True
        self.win.lift()
        self.win.focus_force()
        self.entry.focus_set()

    def place(self):
        m = self.m
        x = m.x + SPRITE_W - 14
        y = m.y - self.H + 8
        l, t, r, _ = m.area()
        x = max(l, min(r - self.W, x))
        y = max(t, y)
        geo = f"{self.W}x{self.H}+{int(x)}+{int(y)}"
        if geo != self.geo:
            self.geo = geo
            self.win.geometry(geo)

    def expire(self):
        if self.app.bubble is self and not self.touched:
            self.close(force=True)

    def close(self, force=False):
        if (not force and self.entry.get().strip()
                and not ask(self.win, "Yeni proje", "Yazdığın silinsin mi?", "Sil", "Vazgeç")):
            self.focus()
            return
        if self.app.bubble is self:
            self.app.bubble = None
            self.app.on_bubble_closed()          # 2 dk sonra yeniden
        self.win.destroy()

    def send(self):
        text = self.entry.get()
        if not text.strip():
            return
        name = clean_repo_name(text)
        if not name:
            self.canvas.itemconfig(self.err, text="Sadece harf, rakam, - _ . (en çok 100 karakter)")
            return
        self.canvas.itemconfig(self.err, text="")
        changed = "" if name == text.strip() else f"\n(GitHub'a uysun diye ad \"{name}\" olarak yazılacak.)"
        if not ask(self.win, "Yeni proje",
                   f"GitHub'da herkese açık \"{name}\" reposu oluşturulacak.{changed}\n\n"
                   "Sonra GitHub Desktop ile bilgisayara indirilecek ve Claude Code'da açılacak.\n"
                   "Bunu ekranda ben yapacağım; bu sırada klavyeye ve fareye dokunma.\n"
                   "Durdurmak istersen bana tıkla.", "Başla", "Vazgeç"):
            self.focus()
            return
        if self.app.start_project(name):
            self.close(force=True)


class Cancelled(Exception):
    pass


class StepFailed(Exception):
    pass


class ProjectRun:
    """Yeni proje sahnesi: ayrı iş parçacığında adım adım ilerler, maskotu ana iş parçacığında
    oynatır (app.inbox üzerinden). Bir adım olmazsa nerede kaldığını söyleyip durur."""

    def __init__(self, app, name):
        self.app, self.name = app, name
        self.cancelled = False
        threading.Thread(target=self.run, daemon=True).start()

    # ---- ana iş parçacığıyla konuşma
    def ui(self, fn, wait_done=False, timeout=30):
        ev, box = threading.Event(), {}

        def call():
            try:
                if wait_done:
                    fn(ev.set)
                else:
                    box["v"] = fn()
                    ev.set()
            except Exception as e:
                box["e"] = e
                ev.set()
        self.app.inbox.put({"type": "_call", "fn": call})
        ev.wait(timeout)
        if "e" in box:
            raise box["e"]
        self.check()
        return box.get("v")

    def check(self):
        if self.cancelled:
            raise Cancelled()

    def say(self, text, ms=3500):
        self.ui(lambda: self.app.toast(self.app.own, text, ms))

    def hop(self, rect, sink=0):
        """rect = (sol, üst, sağ, alt): maskot o öğenin üstüne zıplar."""
        l, t, r, b = rect
        x = (l + r) / 2 - SPRITE_W / 2
        y = t - SPRITE_H + 2 * SCALE + sink
        self.ui(lambda done: self.app.own.hop_to(x, y, done), wait_done=True)

    def press(self):
        self.ui(lambda done: self.app.own.press_anim(done), wait_done=True)

    def wait_for(self, fn, timeout, what):
        end = time.time() + timeout
        while time.time() < end:
            self.check()
            try:
                v = fn()
                if v:
                    return v
            except Exception:
                pass
            time.sleep(0.4)
        raise StepFailed(what)

    @staticmethod
    def rect(c):
        r = c.BoundingRectangle
        return r.left, r.top, r.right, r.bottom

    def hop_press(self, c, sink=0):
        self.hop(self.rect(c), sink)
        self.press()

    # ---- akış
    def run(self):
        try:
            import uiautomation as auto
        except ImportError:
            self.finish("Bunun için uiautomation gerekli:  py -m pip install uiautomation")
            return
        try:
            with auto.UIAutomationInitializerInThread():
                self.steps(auto)
        except Cancelled:
            self.finish("Tamam, bıraktım.")
        except StepFailed as e:
            self.finish(f"Yapamadım: {e}", 8000)
        except Exception as e:
            self.finish(f"Bir şeyler ters gitti: {e}", 8000)

    def finish(self, text, ms=4000):
        def done():
            self.app.project_finished()
            self.app.toast(self.app.own, text, ms)
        self.app.inbox.put({"type": "_call", "fn": done})   # iptal edilmiş olsa da çalışsın

    def taskbar_button(self, auto, appid_part):
        bar = auto.PaneControl(searchDepth=1, ClassName="Shell_TrayWnd")
        if not bar.Exists(0):
            return None
        for c, _ in auto.WalkControl(bar, maxDepth=12):
            if c.ControlTypeName == "ButtonControl" and appid_part.lower() in (c.AutomationId or "").lower():
                return c
        return None

    @staticmethod
    def find_window(auto, part, cls="Chrome_WidgetWin_1"):
        for w in auto.GetRootControl().GetChildren():
            if w.ClassName == cls and part in (w.Name or ""):
                return w
        return None

    @staticmethod
    def bring_front(w):
        try:
            if w.IsMinimize():
                w.Restore()
            w.SetActive()
            w.SetTopmost(False)
        except Exception:
            pass

    @staticmethod
    def find_by_name(win, kinds, test):
        import uiautomation as auto
        for c, _ in auto.WalkControl(win, maxDepth=40):
            if c.ControlTypeName in kinds and c.Name and test(c.Name):
                return c
        return None

    @staticmethod
    def repo_exists(owner, name):
        import urllib.request
        req = urllib.request.Request(f"https://api.github.com/repos/{owner}/{name}",
                                     headers={"User-Agent": "AgMaskotu"})
        try:
            with urllib.request.urlopen(req, timeout=10):
                return True
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return False
            raise

    def steps(self, auto):
        name = self.name

        # 1) Chrome: görev çubuğundaki simgesine zıpla, yeni pencerede "yeni repo" sayfası
        self.say("Önce Chrome'u açıyorum")
        btn = self.taskbar_button(auto, "Chrome")
        if btn:
            self.hop_press(btn, sink=10)
        subprocess.Popen([chrome_path(), "--new-window", "https://github.com/new"])
        win = self.wait_for(lambda: self.find_window(auto, "New repository"), 30,
                            "GitHub'ın yeni repo sayfası açılmadı (Chrome'da GitHub'a giriş yapılmış mı?)")
        self.bring_front(win)
        box = self.wait_for(
            lambda: (e := win.EditControl(AutomationId="repository-name-input")).Exists(0) and e,
            30, "Repo adı kutusu bulunamadı")
        owner_btn = win.ButtonControl(AutomationId="owner-dropdown-header-button")
        owner = owner_btn.Name.split(",")[0].strip() if owner_btn.Exists(3) else None
        if owner and self.repo_exists(owner, name):
            raise StepFailed(f"{owner}/{name} adında bir repo zaten var")

        # 2) adı harf harf yaz
        self.say("Adını yazıyorum")
        self.hop(self.rect(box))
        self.bring_front(win)
        box.SetFocus()
        self.ui(lambda: self.app.own.set_typing(True))
        for ch in name:
            self.check()
            auto.SendKeys(ch, interval=0, waitTime=0)
            time.sleep(0.12)
        self.ui(lambda: self.app.own.set_typing(False))
        time.sleep(0.3)
        if box.GetValuePattern().Value != name:
            raise StepFailed("adı yazamadım (yazarken başka bir pencereye geçildi mi?)")
        vis = win.ButtonControl(AutomationId="visibility-anchor-button")
        if vis.Exists(2) and "Public" not in vis.Name:
            raise StepFailed("sayfada görünürlük 'Public' değil")
        time.sleep(1.5)                          # GitHub adı denetlesin

        # 3) Create repository
        create = win.ButtonControl(Name="Create repository")
        if not create.Exists(5):
            raise StepFailed("'Create repository' düğmesi bulunamadı")
        try:
            create.GetScrollItemPattern().ScrollIntoView()
        except Exception:
            create.SetFocus()                    # odaklanınca da görünür alana kayar
        time.sleep(0.5)
        self.say("Oluşturuyorum!")
        self.hop_press(create)
        create.GetInvokePattern().Invoke()
        if owner:
            self.wait_for(lambda: self.repo_exists(owner, name), 30, "repo oluşmadı")
        else:
            self.wait_for(lambda: self.find_window(auto, f"/{name}"), 30, "repo oluşmadı")
            owner = self.find_window(auto, f"/{name}").Name.split("/")[0].strip()
        url = f"https://github.com/{owner}/{name}"

        # 4) Set up in Desktop (Chrome "GitHub Desktop açılsın mı?" diye sorarsa onu da onayla)
        try:
            win = self.wait_for(lambda: self.find_window(auto, f"{owner}/{name}"), 20, "")
        except StepFailed:
            pass                                 # başlık farklıysa aynı pencereyle devam
        self.bring_front(win)
        link = None
        try:
            link = self.wait_for(lambda: self.find_by_name(
                win, ("HyperlinkControl", "ButtonControl"),
                lambda n: n.startswith("Set up in") and "Desktop" in n), 15, "")   # "Set up in GitHub Desktop"
        except StepFailed:
            pass
        opened_via_page = False
        if link:
            self.say("GitHub Desktop'ta kuruyorum")
            self.hop_press(link)
            try:
                link.GetInvokePattern().Invoke()
                opened_via_page = True
            except Exception:
                pass
            if opened_via_page:
                try:
                    ok = self.wait_for(lambda: self.find_by_name(
                        win, ("ButtonControl",),
                        lambda n: "GitHub Desktop" in n and ("aç" in n.lower() or "open" in n.lower())
                        and "Set up" not in n), 6, "")
                    self.hop_press(ok)
                    ok.GetInvokePattern().Invoke()
                except StepFailed:
                    pass                         # Chrome sormadıysa (önceden izin verilmiş) sorun yok

        def desktop_dialog():
            d = auto.WindowControl(searchDepth=1, Name="GitHub Desktop")
            if d.Exists(0):
                p = d.EditControl(AutomationId="__TextBox_Local_path")
                if p.Exists(0):
                    return d, p
            return None
        found = None
        if opened_via_page:
            try:
                found = self.wait_for(desktop_dialog, 12, "")
            except StepFailed:
                pass
        if not found:                            # sayfa yolu olmadıysa Desktop'u doğrudan çağır
            os.startfile(f"x-github-client://openRepo/{url}")
            found = self.wait_for(desktop_dialog, 30, "GitHub Desktop'ın klonlama penceresi açılmadı")
        dwin, path_box = found

        # 5) Desktop: önerdiği klasöre Clone
        self.bring_front(dwin)
        path = path_box.GetValuePattern().Value.strip()
        clone = dwin.ButtonControl(Name="Clone")
        if not path or not clone.Exists(3):
            raise StepFailed("klonlama penceresi beklediğim gibi değil")
        self.hop_press(clone)
        clone.GetInvokePattern().Invoke()
        self.say("İndiriliyor…")
        self.wait_for(lambda: os.path.isdir(os.path.join(path, ".git")), 90,
                      f"repo {path} klasörüne inmedi")

        # 6) Claude: görev çubuğundan aç, Code sekmesi, yeni reponun klasörü
        self.say("Şimdi Claude'u açıyorum")
        btn = self.taskbar_button(auto, "Claude_")
        if btn:
            self.hop_press(btn, sink=10)
        def claude_window():
            return next((w for w in auto.GetRootControl().GetChildren()
                         if w.ClassName == "Chrome_WidgetWin_1" and w.Name == "Claude"), None)
        cwin = claude_window()
        if not cwin:
            os.startfile("claude://code/new")
            cwin = self.wait_for(claude_window, 30, "Claude açılmadı")
        self.bring_front(cwin)
        code = cwin.RadioButtonControl(Name="Code")
        if code.Exists(10):
            self.hop_press(code)
            try:
                code.GetSelectionItemPattern().Select()
            except Exception:
                try:
                    code.GetInvokePattern().Invoke()
                except Exception:
                    pass
            new = cwin.HyperlinkControl(Name="New session")
            if new.Exists(5):
                self.hop_press(new)
        os.startfile("claude://code/new?folder=" + urllib.parse.quote(path, safe=""))
        self.finish(f"Hazır! \"{name}\" Claude Code'da açılıyor ({path})", 7000)


# ---------------------------------------------------------------- yenilikler
# Sonradan eklenen özellikler (docs/raporlar/yenilik-onerileri.md). Hepsi bu bölümde durur; programın geri
# kalanı buraya yalnızca kısa çağrılarla bağlanır (App.extras). Ayarlar: ad → varsayılan.
EXTRA_DEFAULTS = {
    "quick_msg": True,        # maskota tıklayınca mesaj kutusu açılsın (Y-03)
    "season_hats": True,      # özel günlerde o günün aksesuarını kendiliğinden taksın (Y-19)
    "birthday": "",           # doğum günü "AA-GG"; boş: yok
    "sleep": True,            # uzun süre dokunulmayınca uyusun (Y-18)
}
EXTRA_KEYS = tuple(EXTRA_DEFAULTS)
QUIET_CHOICES = ((30, "30 dakika"), (60, "1 saat"), (180, "3 saat"))      # rahatsız etme süreleri (dk) (Y-05)
QUIET_MAX = 24 * 3600         # saat değişse bile sessizlik bundan uzun sürmez
INBOX_LOG_MAX = 30            # "Gelenler" listesinde tutulan dosya sayısı (Y-09)
HELD_CHARS, HELD_LINES = 300, 4           # sessizken gelenler gösterilirken bir baloncuğa sığanlar
SLEEP_AFTER, SLEEP_NIGHT = 600, 120       # dokunulmayınca bu kadar sn sonra uyur (gündüz, gece) (Y-18)
SLEEP_AGAIN = 60              # bir şey uyandırdıysa (misafir, baloncuk...) bu kadar sn sonra yeniden dalar
NIGHT = (23, 7)               # gece: uyku tulumuyla uyur
QUICK_IDLE = 30               # dokunulmayan, boş mesaj kutusu bu kadar sn sonra kapanır


MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def valid_birthday(text):
    try:
        time.strptime("2000-" + text, "%Y-%m-%d")          # 2000: 29 Şubat da olur
        return re.fullmatch(r"\d\d-\d\d", text) is not None
    except ValueError:
        return False


def season_hat(day, birthday=""):
    """O günün aksesuarı ("YYYY-AA-GG" → aksesuar adı), özel gün değilse None. 29 Şubat doğumlular öbür yıllarda 28'inde kutlar."""
    year, md = int(day[:4]), day[5:]
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    if birthday and md == ("02-28" if birthday == "02-29" and not leap else birthday):
        return "pasta"
    if md >= "12-24" or md == "01-01":
        return "yilbasi"
    return "cicek" if md == "03-21" else None


def season_skipped(day, skip, birthday=""):
    """skip gününde çıkarılan özel gün aksesuarı day günü de aynı dönemin mi (yılbaşı 9 gün sürer, yıl değişir)?"""
    try:
        days = (datetime.date.fromisoformat(day) - datetime.date.fromisoformat(skip)).days
    except ValueError:
        return False
    return 0 <= days <= 8 and season_hat(day, birthday) == season_hat(skip, birthday)


def clean_extras(cfg):
    """Yeni özelliklerin eksik ya da bozuk ayarlarını varsayılanla doldurur."""
    for key, value in EXTRA_DEFAULTS.items():
        if type(cfg.get(key)) is not type(value):
            cfg[key] = value
    until = cfg.get("quiet_until")
    ok = isinstance(until, (int, float)) and time.time() < until < time.time() + QUIET_MAX
    cfg["quiet_until"] = until if ok else 0         # bu ana kadar sessiz
    if cfg["birthday"] and not valid_birthday(cfg["birthday"]):
        cfg["birthday"] = ""
    if not isinstance(cfg.get("season_skip"), str):
        cfg["season_skip"] = ""                     # özel gün aksesuarı bu gün çıkarıldı: "YYYY-AA-GG"; o dönem boyunca geçerli
    held = cfg.get("quiet_held")                    # sessizken gelen, daha gösterilmemiş mesajlar
    cfg["quiet_held"] = [h for h in held if isinstance(h, dict) and isinstance(h.get("who"), str)
                         and isinstance(h.get("text"), str)] if isinstance(held, list) else []
    log = cfg.get("inbox_log")                      # son gelen dosyalar: {"who", "path", "size", "t"}
    cfg["inbox_log"] = [e for e in log if isinstance(e, dict) and isinstance(e.get("path"), str)
                        and isinstance(e.get("who"), str)][-INBOX_LOG_MAX:] if isinstance(log, list) else []


MOON = [
    "..MMM..",
    ".MMM...",
    "MMM....",
    "MMM....",
    "MMMM..M",
    ".MMMMM.",
    "..MMM..",
]
MOON_COLORS = {"M": "#f2c230"}


SLEEP_Z = [[                  # uyurken yükselen z'ler: iki kare
    ".........",
    ".........",
    ".........",
    ".........",
    ".........",
    "..ZZZ....",
    "...Z.....",
    "..ZZZ....",
], [
    "ZZZZ.....",
    "..Z......",
    ".Z.......",
    "ZZZZ.....",
    ".........",
    "..ZZZ....",
    "...Z.....",
    "..ZZZ....",
]]
SLEEP_COLORS = {"Z": "#6d93d6"}
SLEEP_BAG_ROW = 5             # tulum gövdenin bu satırından başlar, bacakları da örter; bir sütun soldan
SLEEP_BAG = [
    "LLLLLLLLLLLLLL",
    "BBBBBBBBBBBBBB",
    "BYBBBBYBBBBYBB",
    ".BBBBBBBBBBBB.",
]
SLEEP_BAG_COLORS = {"L": "#dfe8f7", "B": "#4a6fa5", "Y": "#f2c230"}


# Tepkiler (Y-15): dönüş iletisindeki ad → çizim. Bilinmeyen ad yok sayılır.
REACTIONS = {
    "heart": [
        ".RR...RR.",
        "RWRR.RRRR",
        "RWRRRRRRR",
        "RRRRRRRRR",
        ".RRRRRRR.",
        "..RRRRR..",
        "...RRR...",
        "....R....",
    ],
    "laugh": [
        "..YYYYY..",
        ".YYYYYYY.",
        "YKKYYYKKY",
        "YYYYYYYYY",
        "BYKKKKKYB",
        "BYKWWWKYB",
        ".YYKKKYY.",
        "..YYYYY..",
    ],
    "like": [
        "....SS...",
        "....SS...",
        "...SSS...",
        "BBSSSSSS.",
        "BBSSSSSSS",
        "BBSSSSSS.",
        "BBSSSSSSS",
        "BBSSSSSS.",
    ],
}
REACTION_COLORS = {"R": "#e23b5b", "W": "#ffffff", "Y": "#ffcc33", "K": "#4a2b10", "B": "#3d7fd9", "S": "#ffd49a"}
REACTION_TEXT = {"heart": "❤", "laugh": "😂", "like": "👍"}


def double_click_ms():
    return U32.GetDoubleClickTime() or 500


def extra_art(extra, px, art, mid):
    """Maskotun üstüne eklenen küçük çizimler. extra: Extras.look'un döndürdüğü özet (tek harfli parçalar).
    px: gövde ızgarasına, art: piksel ölçüsüyle serbest yere çizer. Rozetler başın sol üstünde durur."""
    if "bag" in extra:
        for r, line in enumerate(SLEEP_BAG):
            for col, n, ch in runs(line, SLEEP_BAG_COLORS):
                px(SLEEP_BAG_ROW + r, col - 1, SLEEP_BAG_COLORS[ch], n)
    react = next((REACTIONS[p[1]] for p in extra if p[0] == "react"), None)
    if react:
        art(react, REACTION_COLORS, AIR_X + 1, CANOPY_H - len(react) * 3 - 2, 3)
    elif "moon" in extra:
        art(MOON, MOON_COLORS, AIR_X + 1, CANOPY_H - len(MOON) * 3 - 2, 3)
    elif "z1" in extra or "z2" in extra:
        art(SLEEP_Z["z2" in extra], SLEEP_COLORS, AIR_X + 1, CANOPY_H - len(SLEEP_Z[0]) * 3 - 2, 3)


# ---- pano (Y-07)
CF_BITMAP, CF_UNICODETEXT, CF_HDROP = 2, 13, 15
SHELL32 = ctypes.WinDLL("shell32")
for _dll, _name, _res, _args in (
        (U32, "OpenClipboard", _I, [_P]), (U32, "CloseClipboard", _I, []), (U32, "GetClipboardData", _P, [_U]),
        (U32, "IsClipboardFormatAvailable", _I, [_U]),
        (G32, "GetDIBits", _I, [_P, _P, _U, _U, _P, _P, _U]),
        (K32, "GlobalLock", _P, [_P]), (K32, "GlobalUnlock", _I, [_P]), (K32, "GlobalSize", ctypes.c_size_t, [_P]),
        (SHELL32, "DragQueryFileW", _U, [_P, _U, _P, _U])):
    _fn = getattr(_dll, _name)
    _fn.restype, _fn.argtypes = _res, _args


def png_bytes(w, h, bgrx):
    """32 bitlik (mavi, yeşil, kırmızı, boş) piksellerden PNG. Resim kitaplığı gerekmesin diye elle yazılır."""
    rgb = bytearray(w * h * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgrx[2::4], bgrx[1::4], bgrx[0::4]
    rows = b"".join(b"\0" + rgb[i:i + w * 3] for i in range(0, len(rgb), w * 3))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def bitmap_pixels(bmp):
    """HBITMAP'in (genişlik, yükseklik, 32 bitlik pikselleri)."""
    head, dc = BITMAPINFOHEADER(40), U32.GetDC(None)
    try:
        if not G32.GetDIBits(dc, bmp, 0, 0, None, ctypes.byref(head), 0):
            raise OSError("resim okunamadı")
        w, h = head.biWidth, abs(head.biHeight)
        info = (ctypes.c_uint32 * 16)()                    # başlık + renk tablosu payı
        ctypes.memmove(info, ctypes.byref(BITMAPINFOHEADER(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)), 40)
        buf = ctypes.create_string_buffer(w * h * 4)
        if G32.GetDIBits(dc, bmp, 0, h, buf, info, 0) != h:
            raise OSError("resim okunamadı")
        return w, h, buf.raw
    finally:
        U32.ReleaseDC(None, dc)


def clipboard_has(*formats):
    return any(U32.IsClipboardFormatAvailable(f) for f in formats)


def read_clipboard():
    """("files", yollar) / ("text", yazı) / ("image", (w, h, pikseller)) / None. Word, Excel gibi programlar yazının
    yanına resmini de koyar: yazı varsa o alınır."""
    for _ in range(10):
        if U32.OpenClipboard(None):
            break
        time.sleep(0.02)                                   # başka program o an kullanıyor
    else:
        raise OSError("pano şu an meşgul")
    try:
        if clipboard_has(CF_HDROP):
            drop, out = U32.GetClipboardData(CF_HDROP), []
            for i in range(SHELL32.DragQueryFileW(drop, 0xFFFFFFFF, None, 0) if drop else 0):
                name = ctypes.create_unicode_buffer(SHELL32.DragQueryFileW(drop, i, None, 0) + 1)
                SHELL32.DragQueryFileW(drop, i, name, len(name))
                out.append(name.value)
            return ("files", out) if out else None
        if clipboard_has(CF_UNICODETEXT):
            mem = U32.GetClipboardData(CF_UNICODETEXT)
            at = K32.GlobalLock(mem) if mem else None
            if at:
                try:
                    raw = ctypes.string_at(at, K32.GlobalSize(mem) // 2 * 2)
                finally:
                    K32.GlobalUnlock(mem)
                text = raw.decode("utf-16-le", "replace").split("\0")[0]
                if text.strip():
                    return "text", text
        if clipboard_has(CF_BITMAP):
            bmp = U32.GetClipboardData(CF_BITMAP)
            return ("image", bitmap_pixels(bmp)) if bmp else None
        return None
    finally:
        U32.CloseClipboard()


def image_file(pixels, name):
    """Pikselleri geçici bir PNG'ye yazar (gönderilince ya da geri verilince silinir)."""
    path = os.path.join(tempfile.mkdtemp(prefix="maskot_out_"), name + time.strftime("-%Y%m%d-%H%M%S.png"))
    with open(path, "wb") as f:
        f.write(png_bytes(*pixels))
    MADE_FILES.add(path)
    return path


def capture_screen(x, y, w, h):
    """Ekranın bir parçasının (genişlik, yükseklik, pikselleri). Yalnızca kullanıcı alan seçince çağrılır (Y-06)."""
    dc, bmp, addr = new_bitmap(w, h, 32)
    screen = U32.GetDC(None)
    try:
        if not G32.BitBlt(dc, 0, 0, w, h, screen, x, y, SRCCOPY):
            raise OSError("ekran okunamadı")
        return w, h, ctypes.string_at(addr, w * h * 4)
    finally:
        U32.ReleaseDC(None, screen)
        G32.DeleteDC(dc)
        G32.DeleteObject(bmp)


def virtual_screen():
    """Bütün monitörleri içine alan alan: (sol, üst, genişlik, yükseklik)."""
    return tuple(U32.GetSystemMetrics(i) for i in (76, 77, 78, 79))


class Tour:
    """Aynı mesajı ve ağızdaki dosyaları birkaç kişiye götürme (Y-08): maskot sırayla uğrar, her seferinde eve döner.
    Çevrimdışı olan atlanır; sonunda kime gidip kime gitmediği söylenir."""

    def __init__(self, app, names, text):
        self.app, self.todo, self.text = app, list(names), text
        self.files = list(app.own.files)                   # turun sonuna kadar silinmez
        self.now, self.ok, self.bad = None, [], []
        self.waits = []                                    # çevrimdışıydı: mesaj posta kutusunda bekliyor
        self.rest = 0                                      # eve inince kısa bir soluk: tıklayıp durdurulabilsin

    def step(self):
        a, o = self.app, self.app.own
        if (a.fs_hidden or a.settings or o.away or o.busy or o.dragging or o.scripted or o.rocket or o.say_to or o.held
                or o.say_bubble or o.deliver_pending or a.project or not o.on_ground()):
            self.rest = time.time() + (2 if self.now or self.ok or self.bad or self.waits else 0)
            return
        if self.now:                                       # gidemese failed derdi: vardı ve döndü
            self.ok.append(self.now)
            self.now, self.rest = None, time.time() + 2
        if time.time() < self.rest:
            return
        if not self.todo:
            self.finish()
            return
        name = self.todo.pop(0)
        o.files = [p for p in self.files if os.path.exists(p)] + [p for p in o.files if p not in self.files]
        if not self.text and not o.files:
            self.bad.append((name, "dosya artık yok"))
            return
        err = a.send_message(name, self.text)
        if err:
            self.bad.append((name, err))
        else:
            self.now = name
            a.toast(o, f"{name} kişisine gidiyorum" + (f", sonra {len(self.todo)} kişi daha" if self.todo else ""), 2500)

    def failed(self, name, why):
        """Gidemedi; True: tur sürüyor, mesaj kutuya geri konmasın."""
        if name != self.now:
            return False
        self.now = None
        self.bad.append((name, why))
        return True

    def left_note(self, name):
        """Çevrimdışı olana mesaj bırakıldı; True: tur sürüyor."""
        if name != self.now:
            return False
        self.now = None
        self.waits.append(name)
        return True

    def drop(self, paths):
        """Kullanıcı bu dosyaları geri aldı."""
        self.files = [p for p in self.files if p not in paths]

    def stop(self):
        """Kullanıcı turu bitirdi: gidilmeyenlere gidilmez."""
        self.bad += [(n, "gidilmedi") for n in self.todo]
        self.todo = []

    def finish(self):
        a, o = self.app, self.app.own
        a.extras.tour = None
        if self.bad:                                       # dosyalar ağzında, yazı kutuda kalsın: yeniden denenebilsin
            o.files = [p for p in self.files if os.path.exists(p)] + [p for p in o.files if p not in self.files]
            if self.text and not a.unsent:
                a.unsent = (self.bad[0][0], self.text)
        else:
            o.files = [p for p in o.files if p not in self.files]
            forget_made(self.files)
        parts = [f"{', '.join(self.ok)}: gitti ✓"] if self.ok else []
        parts += [f"{', '.join(self.waits)}: açılınca iletilecek"] if self.waits else []
        parts += [f"{n}: {why} ✗" for n, why in self.bad]
        a.toast(o, "  ·  ".join(parts), 7000)


def pick_people(parent, app, chosen):
    """Kişi listesinden birkaç kişi seçtirir; Vazgeç → None."""
    d = tk.Toplevel(parent)
    d.title("Kimlere gitsin?")
    d.attributes("-topmost", True)
    d.resizable(False, False)
    d.configure(bg=UI_BG, padx=18, pady=14)
    result = {"v": None}
    tk.Label(d, text="Maskotun sırayla hepsine uğrar. Çevrimdışı olanı atlar.", bg=UI_BG, fg=UI_MUTED, font=UI_SMALL).pack(anchor="w")
    names = [c["name"] for c in app.cfg["contacts"]]
    box = tk.Listbox(d, selectmode="multiple", height=min(10, len(names)), width=34, activestyle="none", relief="flat", bd=0,
                     highlightthickness=1, highlightbackground=UI_LINE, highlightcolor=UI_ACCENT, exportselection=False,
                     selectbackground=UI_ACCENT, selectforeground="#ffffff", font=UI_FONT)
    for i, n in enumerate(names):
        box.insert("end", n)
        if n in chosen:
            box.selection_set(i)
    box.pack(fill="x", pady=10)

    def done(ok):
        if ok:
            result["v"] = [names[i] for i in box.curselection()]
        d.destroy()
    row = tk.Frame(d, bg=UI_BG)
    row.pack(fill="x")
    ui_button(row, "Tamam", lambda: done(True), "accent", width=8).pack(side="right")
    ui_button(row, "Vazgeç", lambda: done(False), width=8).pack(side="right", padx=8)
    d.box, d.done = box, done
    d.bind("<Escape>", lambda e: done(False))
    d.bind("<Return>", lambda e: done(True))
    d.protocol("WM_DELETE_WINDOW", lambda: done(False))
    d.update_idletasks()
    x = max(0, parent.winfo_rootx() + parent.winfo_width() // 2 - d.winfo_reqwidth() // 2)
    d.geometry(f"+{x}+{max(0, parent.winfo_rooty() - 60)}")
    d.grab_set()
    box.focus_force()
    parent.wait_window(d)
    return result["v"]


class Snip:
    """Ekrandan alan seçme (Y-06): karartılan ekranda fareyle çizilen kutu. Esc ya da sağ tık vazgeçer.
    done(kutu ya da None) pencere kapandıktan sonra çağrılır."""
    MIN = 8                                                # bundan küçüğü yanlışlıkla tıklamadır

    def __init__(self, app, done):
        self.app, self.done, self.start = app, done, None
        self.x, self.y, sw, sh = self.screen = virtual_screen()
        w = self.win = tk.Toplevel(app.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True, "-alpha", 0.35)
        w.geometry(f"{sw}x{sh}+{self.x}+{self.y}")
        w.protocol("WM_DELETE_WINDOW", self.cancel)
        c = self.canvas = tk.Canvas(w, bg="#101418", highlightthickness=0, cursor="crosshair")
        c.pack(fill="both", expand=True)
        l, t, r, _ = app.own.area()
        c.create_text((l + r) // 2 - self.x, t + 60 - self.y, fill="#ffffff", font=UI_TITLE,
                      text="Maskota verilecek alanı fareyle seç  ·  vazgeçmek için Esc")
        self.box = c.create_rectangle(0, 0, 0, 0, outline="#ffffff", width=2, fill="#7fb2ff", state="hidden")
        c.bind("<Button-1>", self.press)
        c.bind("<B1-Motion>", self.drag)
        c.bind("<ButtonRelease-1>", self.release)
        c.bind("<Button-3>", lambda e: self.cancel())
        w.bind("<Escape>", lambda e: self.cancel())
        w.deiconify()
        w.focus_force()

    def press(self, e):
        self.start = e.x, e.y

    def rect(self, e):
        (a, b), (_, _, c, d) = self.start, self.screen
        ex, ey = max(0, min(c, e.x)), max(0, min(d, e.y))
        return min(a, ex), min(b, ey), max(a, ex), max(b, ey)

    def drag(self, e):
        if self.start:
            self.canvas.coords(self.box, *self.rect(e))
            self.canvas.itemconfig(self.box, state="normal")

    def release(self, e):
        if not self.start:
            return
        l, t, r, b = self.rect(e)
        self.start = None
        if r - l < self.MIN or b - t < self.MIN:
            self.canvas.itemconfig(self.box, state="hidden")
            return
        self.close((self.x + l, self.y + t, r - l, b - t))

    def cancel(self):
        self.close(None)

    def close(self, area):
        self.win.destroy()
        self.app.root.after(120, lambda: self.done(area))      # karartma ekrandan silinsin


class QuickBox:
    """Maskota tek tıklayınca başının üstünde açılan küçük mesaj kutusu (Y-03)."""
    BG = "#fffdf8"

    def __init__(self, app):
        self.app, self.at, self.touched = app, None, time.time()
        w = self.win = tk.Toplevel(app.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self.close)
        f = tk.Frame(w, bg=self.BG, padx=10, pady=8, highlightthickness=2, highlightbackground="#2b2b2b",
                     highlightcolor="#2b2b2b")
        f.pack()
        row = tk.Frame(f, bg=self.BG)
        row.pack(fill="x")
        tk.Label(row, text="Kime", bg=self.BG, fg=UI_MUTED, font=UI_SMALL).pack(side="left")
        names = [c["name"] for c in app.cfg["contacts"]]
        cfg = app.cfg
        pick = next((n for n in (cfg.get("quick_to"), cfg["right"], cfg["left"]) if n in names), names[0])
        self.to_var = tk.StringVar(value=pick)
        self.many = []                             # birkaç kişi seçildiyse adları (Y-08)
        to = ttk.Combobox(row, textvariable=self.to_var, values=names, state="readonly", width=20, font=UI_SMALL)
        to.pack(side="left", padx=8)
        to.bind("<<ComboboxSelected>>", lambda e: self.many.clear())
        if len(names) > 1:
            ui_button(row, "Birkaç kişi…", self.pick_many).pack(side="left")
        close = tk.Label(row, text="✕", bg=self.BG, fg="#888", font=UI_FONT, cursor="hand2", padx=4)
        close.pack(side="right")
        close.bind("<Button-1>", lambda e: self.close())
        self.text = tk.Text(f, width=34, height=2, wrap="word", font=UI_FONT, relief="flat", bg="#ffffff", undo=True,
                            fg=UI_TEXT, highlightthickness=1, highlightbackground=UI_LINE, highlightcolor=UI_ACCENT,
                            padx=6, pady=4)
        self.text.pack(fill="x", pady=(6, 4))
        self.tools = tk.Frame(f, bg=self.BG)
        self.tools.pack(fill="x")
        self.status = tk.Label(self.tools, text="Enter: gönder", bg=self.BG, fg=UI_MUTED, font=UI_SMALL, anchor="w",
                               justify="left", wraplength=170)
        self.status.pack(side="left")
        ui_button(self.tools, "Gönder  ➤", self.send, "accent").pack(side="right")
        self.text.bind("<Return>", lambda e: None if e.state & 1 else (self.send(), "break")[1])    # Shift+Enter: alt satır
        self.text.bind("<Key>", lambda e: setattr(self, "touched", time.time()), add="+")
        app.extras.paste_feeds(self.text, self.say)
        feeds = tk.Frame(f, bg=self.BG)
        feeds.pack(fill="x", pady=(6, 0))
        ui_button(feeds, "Panodakini yedir", self.feed_clipboard).pack(side="left")
        ui_button(feeds, "Ekrandan yedir…", lambda: app.extras.feed_screen(self.say)).pack(side="left", padx=6)
        w.bind("<Escape>", lambda e: self.close())
        w.bind("<FocusOut>", lambda e: app.root.after(200, self.left))
        if app.unsent:                             # geri seken mesaj kaybolmasın: kutuya geri konur
            (name, text), app.unsent = app.unsent, None
            self.text.insert("1.0", text)
            self.to_var.set(name if name in names else "")
            self.say("Bu mesaj gitmemişti, yeniden gönderebilirsin" if name in names
                     else f"{name} artık kişilerinde yok; kime gideceğini seç", "bad")
        w.update_idletasks()
        self.w, self.h = w.winfo_reqwidth(), w.winfo_reqheight()
        self.place()
        if not app.fs_hidden:
            w.deiconify()
        self.focus()

    def draft(self):
        return self.text.get("1.0", "end").strip()

    def pick_many(self):
        got = pick_people(self.win, self.app, self.many or [self.to_var.get()])
        self.touched = time.time()
        if got:
            self.many = got if len(got) > 1 else []
            self.to_var.set(f"{len(got)} kişi" if self.many else got[0])
            if self.many:
                self.say(", ".join(got))
        self.focus()

    def feed_clipboard(self):
        self.touched = time.time()
        self.app.extras.feed_clipboard(self.say)

    def say(self, text, kind="muted"):
        self.status.config(text=text, fg={"muted": UI_MUTED, "bad": UI_DANGER}[kind])
        self.win.update_idletasks()
        self.w, self.h, self.at = self.win.winfo_reqwidth(), self.win.winfo_reqheight(), None

    def focus(self):
        self.win.lift()
        self.win.focus_force()
        self.text.focus_set()

    def left(self):
        """Başka yere tıklandı: içinde yazı yoksa kapanır."""
        if self.app.extras.quick is not self or self.draft() or self.app.extras.snip:      # ekrandan alan seçilince geri gelir
            return
        try:
            inside = str(self.app.root.tk.call("focus")).startswith(str(self.win))
        except tk.TclError:
            inside = False
        if not inside:
            self.close()

    def place(self):
        m = self.app.own
        if time.time() - self.touched > QUICK_IDLE and not self.draft():
            self.close()
            return
        if m.away:                                 # maskot gitti: yazı varsa kutu olduğu yerde kalır
            if not self.draft():
                self.close()
            return
        if m.on_ground() and not m.busy:           # yazarken altından yürüyüp gitmesin
            m.next_idle = max(m.next_idle, time.time() + 1)
            if m.target_x is None:
                m.walk_dir = 0
        l, t, r, _ = m.area()
        x = max(l, min(r - self.w, int(m.x + SPRITE_W / 2 - self.w / 2)))
        y = max(t, int(m.y - CANOPY_H + 10 - self.h))
        if self.at is None or abs(x - self.at[0]) > 2 or abs(y - self.at[1]) > 60:      # küçük zıplamada oynamaz
            self.at = x, y
            self.win.geometry(f"+{x}+{y}")

    def send(self):
        text, name, m = self.draft(), self.to_var.get(), self.app.own
        many = [n for n in self.many if self.app.contact_by_name(n)]
        if many and len(text) <= MSG_MAX:
            err = self.app.extras.start_tour(many, text)
            if err:
                self.say(err, "bad")
            else:
                self.close(force=True)
            return
        if not text:
            self.say("Önce bir şey yaz", "bad")
            return
        if not self.app.contact_by_name(name):
            self.say("Kime gideceğini seç", "bad")
            return
        if len(text) > MSG_MAX:
            self.say(f"Mesaj çok uzun ({len(text)}/{MSG_MAX})", "bad")
            return
        if m.files and not m.away and not ask(
                self.win, "Mesaj", f"Maskotunun ağzında {len(m.files)} dosya var; mesajla birlikte onlar da "
                                   f"{name} kişisine gidecek. Gönderilsin mi?", "Birlikte gönder", "Vazgeç"):
            self.focus()
            return
        err = self.app.send_message(name, text)
        if err:
            self.say(err, "bad")
            return
        self.app.cfg["quick_to"] = name            # bir dahaki sefere aynı kişi seçili gelsin
        save_config(self.app.cfg_path, self.app.cfg)
        self.close(force=True)

    def close(self, force=False):
        """Kapandıysa True. Yazılmış ama gönderilmemiş mesaj varsa önce sorar."""
        if not force and self.draft() and not ask(
                self.win, "Mesaj", "Yazdığın mesaj gönderilmedi. Yine de kapatılsın mı?", "Kapat", "Vazgeç"):
            self.focus()
            return False
        if self.app.extras.quick is self:
            self.app.extras.quick = None
            self.win.destroy()
        return True


def draw_art(c, rows, colors, x, y, s, tags=()):
    """Piksel resmi bir Tk tuvaline çizer."""
    for r, line in enumerate(rows):
        for col, n, ch in runs(line, colors):
            c.create_rectangle(x + col * s, y + r * s, x + (col + n) * s, y + (r + 1) * s, fill=colors[ch], width=0, tags=tags)


class ReactBar:
    """Misafire tıklayınca üstünde çıkan üç tepki düğmesi (Y-15). Birkaç saniye dokunulmazsa kapanır."""
    S = 3

    def __init__(self, app, m):
        self.app, self.m, self.until, self.at = app, m, time.time() + 6, None
        w = self.win = tk.Toplevel(app.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self.close)
        step = 9 * self.S + 14
        self.w, self.h = step * len(REACTIONS) + 8, 8 * self.S + 16
        c = self.canvas = tk.Canvas(w, width=self.w, height=self.h, bg=QuickBox.BG, highlightthickness=0, cursor="hand2")
        c.pack()
        c.create_rectangle(1, 1, self.w - 1, self.h - 1, outline="#2b2b2b", width=2)
        for i, (key, rows) in enumerate(REACTIONS.items()):
            x = 4 + i * step
            c.create_rectangle(x, 4, x + step, self.h - 4, fill=QuickBox.BG, width=0, tags=key)
            draw_art(c, rows, REACTION_COLORS, x + 7, 8, self.S, key)
            c.tag_bind(key, "<Button-1>", lambda e, k=key: self.pick(k))
        self.place()

    def pick(self, key):
        self.app.extras.react(self.m, key)
        self.close()

    def place(self):
        m = self.m
        if m.away or m.rocket or m.say_bubble or m not in self.app.mascots or time.time() > self.until:
            self.close()
            return
        l, t, r, _ = m.area()
        at = (max(l, min(r - self.w, int(m.x + SPRITE_W / 2 - self.w / 2))), max(t, int(m.y - CANOPY_H + 10 - self.h)))
        if at != self.at:
            self.win.geometry(f"{self.w}x{self.h}+{at[0]}+{at[1]}")
            if self.at is None and not self.app.fs_hidden:
                self.win.deiconify()
            self.at = at

    def close(self):
        if self.app.extras.bar is self:
            self.app.extras.bar = None
        self.win.destroy()


def claude_settings_path():
    return os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"),
                        "settings.json")


def git_bash():
    """Claude Code'un komutları çalıştırdığı Git Bash; yoksa None (o zaman PowerShell kullanır)."""
    git = shutil.which("git")
    near = [os.path.dirname(os.path.dirname(git))] if git else []
    folders = near + [os.path.join(os.environ[v], "Git") for v in ("PROGRAMFILES", "PROGRAMFILES(X86)") if v in os.environ]
    paths = [os.environ.get("CLAUDE_CODE_GIT_BASH_PATH", "")] + [os.path.join(f, "bin", "bash.exe") for f in folders]
    return next((p for p in paths if p and os.path.isfile(p)), None)


class ClaudeNews:
    """Claude Code işini bitirince (ya da izin bekleyince) maskot haber verir (Y-22). Claude Code'un "hook"u her
    haberi "claude-haber" klasörüne ayrı bir dosya olarak bırakır; maskot saniyede bir bakar, okur ve siler. Klasör
    yalnızca program açıkken vardır: kapalıyken hook sessizce geçer, geride bir şey kalmaz. Hook yalnızca kullanıcı
    onaylayınca kurulur, var olan hook'lara dokunulmaz."""
    EVENTS = ("Stop", "Notification")
    WAITING = ("permission_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input")

    def __init__(self, app):
        self.app, self.next, self.stuck = app, 0, set()
        self.path = os.path.join(os.path.dirname(os.path.abspath(app.cfg_path)), "claude-haber")
        self.pending, self.waiting, self.count = None, False, 0      # söylenecek haber ve kaç haber biriktiği
        self.drop()                                    # program çökmüşse kalan eski haberler
        atexit.register(self.drop)
        self.on = self.installed()
        if self.on:
            os.makedirs(self.path, exist_ok=True)

    def drop(self):
        shutil.rmtree(self.path, ignore_errors=True)

    # ---- hook'u kurma ve kaldırma
    def command(self):
        """Haberi önce .tmp'ye yazar, bitince adını değiştirir: yarım dosya okunmaz, aynı anda gelenler karışmaz."""
        path = self.path.replace(os.sep, "/")
        if git_bash():
            f = "'" + path.replace("'", "'\\''") + "'/$$"
            return f"{{ cat > {f}.tmp && mv {f}.tmp {f}.json; }} 2>/dev/null || true"
        f = "'" + path.replace("'", "''") + "/' + $PID"
        return (f"try {{ $f = {f}; $o = [IO.File]::Create($f + '.tmp'); [Console]::OpenStandardInput().CopyTo($o); "
                "$o.Close(); Move-Item -LiteralPath ($f + '.tmp') ($f + '.json') } catch {}; exit 0")

    def handler(self):
        h = {"type": "command", "command": self.command(), "async": True, "timeout": 10}
        return h if git_bash() else {**h, "shell": "powershell"}

    @staticmethod
    def read():
        """Claude Code ayarları. Okunamıyorsa ya da biçimi beklendiği gibi değilse ValueError."""
        path = claude_settings_path()
        if not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        hooks = data.get("hooks", {}) if isinstance(data, dict) else None
        if not isinstance(hooks, dict) or not all(isinstance(hooks.get(e, []), list) for e in ClaudeNews.EVENTS):
            raise ValueError("beklenmeyen biçim")
        return data

    @staticmethod
    def write(data):
        path = os.path.realpath(claude_settings_path())
        if os.path.exists(path) and not os.path.exists(path + ".maskot-yedek"):     # ilk, dokunulmamış hâli saklanır
            shutil.copy2(path, path + ".maskot-yedek")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".maskot-tmp"
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
                f.write("\n")
            os.replace(tmp, path)
        except (OSError, ValueError):
            if os.path.exists(tmp):
                os.remove(tmp)
            raise

    def ours(self, h):
        name = self.path.replace(os.sep, "/").replace("'", "")
        return isinstance(h, dict) and name in str(h.get("command", "")).replace("'\\''", "").replace("'", "")

    def without(self, data):
        """Bizim eklediklerimiz çıkarılmış hâli; başkasının hiçbir satırı değişmez."""
        if not self.has_ours(data):
            return data
        data = copy.deepcopy(data)
        hooks = data.get("hooks", {})
        for e in self.EVENTS:
            groups = []
            for g in hooks.get(e, []):
                if isinstance(g, dict) and isinstance(g.get("hooks"), list) and any(map(self.ours, g["hooks"])):
                    g["hooks"] = [h for h in g["hooks"] if not self.ours(h)]
                    if not g["hooks"]:
                        continue
                groups.append(g)
            if e in hooks and not groups and hooks[e]:
                del hooks[e]
            elif e in hooks:
                hooks[e] = groups
        if "hooks" in data and not hooks:
            del data["hooks"]
        return data

    def has_ours(self, data):
        return any(self.ours(h) for e in self.EVENTS for g in data.get("hooks", {}).get(e, [])
                   if isinstance(g, dict) and isinstance(g.get("hooks"), list) for h in g["hooks"])

    def installed(self):
        try:
            return self.has_ours(self.read())
        except (OSError, ValueError):
            return False

    def install(self, parent):
        try:
            self.read()
            new = {e: [{"hooks": [self.handler()]}] for e in self.EVENTS}
            shown = "\n".join(f'"{e}": {json.dumps(v[0], ensure_ascii=False)}' for e, v in new.items())
            path = claude_settings_path()
            if not ask(parent, "Claude habercisi", "Claude Code işini bitirince ya da senden izin bekleyince maskot "
                       f"zıplayıp haber verir. Bunun için şu dosyaya:\n{path}\n\n\"hooks\" bölümüne şunlar eklenecek:\n\n"
                       f"{shown}\n\nVar olan hook'ların ve ayarların değerleri değişmez (dosya 2 boşluk girintiyle yeniden yazılır); dosyanın önceki hâli "
                       "settings.json.maskot-yedek olarak saklanır. Haber okununca silinir. Buradan istediğin an kaldırabilirsin.", "Ekle", "Vazgeç"):
                return
            data = self.without(self.read())           # soru açıkken dosya değişmiş olabilir: yeniden oku
            hooks = data.setdefault("hooks", {})
            for e, groups in new.items():
                hooks.setdefault(e, []).extend(groups)
            self.write(data)
            self.on = True
            os.makedirs(self.path, exist_ok=True)
        except (OSError, ValueError) as e:
            self.failed(parent, e)

    def uninstall(self, parent):
        try:
            if ask(parent, "Claude habercisi", "Maskotun Claude Code ayarlarına eklediği iki hook silinsin mi?\n"
                   "Öbür hook'ların ve ayarların kalır.", "Sil", "Vazgeç"):
                self.write(self.without(self.read()))
                self.on = False
                self.drop()
        except (OSError, ValueError) as e:
            self.failed(parent, e)

    @staticmethod
    def failed(parent, e):
        messagebox.showerror("Claude habercisi", f"{claude_settings_path()}\n\nbu dosya okunamadı ya da yazılamadı, "
                             f"hiçbir şey değiştirilmedi:\n{e}", parent=parent)

    # ---- haberler
    def step(self):
        now = time.monotonic()                         # saat değişse de sürsün
        if self.on and now >= self.next:
            self.next = now + 1
            self.fetch()
        if self.pending:
            self.tell()

    def fetch(self):
        try:
            names = [f for f in os.listdir(self.path) if f.endswith(".json")]
        except OSError:                                # klasör silinmiş: yeniden aç
            os.makedirs(self.path, exist_ok=True)
            return
        self.stuck &= set(names)
        for name in names:
            path = os.path.join(self.path, name)
            if name in self.stuck:                     # okundu ama silinemedi: yeniden söyleme
                continue
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as f:
                    self.heard(json.load(f))
            except (OSError, ValueError, RecursionError) as e:
                print("haber okunamadı:", repr(e), file=sys.stderr)
            try:
                os.remove(path)
            except OSError:
                self.stuck.add(name)

    def heard(self, data):
        if not isinstance(data, dict):
            return
        waiting = data.get("notification_type") in self.WAITING
        if not waiting and data.get("hook_event_name") != "Stop":
            return
        folder = os.path.basename(str(data.get("cwd") or "").replace("\\", "/").rstrip("/"))
        self.count += 1
        if waiting or not self.waiting:                # cevap bekleyen haber, bitenlerin altında kaybolmasın
            self.waiting = waiting
            self.pending = ("Claude senden cevap bekliyor" if waiting else "Claude işini bitirdi") \
                + (f"  ·  {folder[:40]}" if folder else "")

    def tell(self):
        a, o = self.app, self.app.own
        if a.extras.quiet() or a.fs_hidden or (not o.away and (o.dragging or o.scripted or o.rocket or o.say_to)):
            return
        text = self.pending + (f"  ({self.count} haber)" if self.count > 1 else "")
        self.pending, self.waiting, self.count = None, False, 0
        a.sound("mesaj")
        if o.away:                                     # maskot gezmede: yazı ana ekranın sağ altında çıkar
            _, _, r, b = a.primary
            a.toast_at(r, b, text, 6000)
            return
        if not o.busy and o.on_ground():
            o.vy = -13
            a.root.after(900, lambda: o.on_ground() and not (o.busy or o.dragging or o.away) and setattr(o, "vy", -9))
            a.wake()
        a.toast(o, text, 6000)


# ---- görev çubuğu simgesi (Y-11)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, _P, _U, ctypes.c_size_t, ctypes.c_ssize_t)


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", _U), ("lpfnWndProc", WNDPROC), ("cbClsExtra", _I), ("cbWndExtra", _I), ("hInstance", _P),
                ("hIcon", _P), ("hCursor", _P), ("hbrBackground", _P), ("lpszMenuName", ctypes.c_wchar_p),
                ("lpszClassName", ctypes.c_wchar_p)]


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("hWnd", _P), ("uID", _U), ("uFlags", _U), ("uCallbackMessage", _U),
                ("hIcon", _P), ("szTip", ctypes.c_wchar * 128), ("dwState", ctypes.c_uint32),
                ("dwStateMask", ctypes.c_uint32), ("szInfo", ctypes.c_wchar * 256), ("uVersion", _U),
                ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", ctypes.c_uint32), ("guidItem", ctypes.c_byte * 16),
                ("hBalloonIcon", _P)]


for _dll, _name, _res, _args in (
        (U32, "RegisterClassW", ctypes.c_ushort, [_P]), (U32, "RegisterWindowMessageW", _U, [ctypes.c_wchar_p]),
        (U32, "CreateWindowExW", _P, [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32, _I, _I, _I, _I,
                                      _P, _P, _P, _P]),
        (U32, "DefWindowProcW", ctypes.c_ssize_t, [_P, _U, ctypes.c_size_t, ctypes.c_ssize_t]),
        (U32, "GetMessageW", _I, [_P, _P, _U, _U]), (U32, "DispatchMessageW", ctypes.c_ssize_t, [_P]),
        (U32, "PostMessageW", _I, [_P, _U, ctypes.c_size_t, ctypes.c_ssize_t]), (U32, "PostQuitMessage", None, [_I]),
        (U32, "DestroyWindow", _I, [_P]), (U32, "SetForegroundWindow", _I, [_P]), (U32, "GetCursorPos", _I, [_P]),
        (U32, "LoadImageW", _P, [_P, ctypes.c_wchar_p, _U, _I, _I, _U]), (U32, "LoadIconW", _P, [_P, _P]),
        (U32, "CreatePopupMenu", _P, []), (U32, "DestroyMenu", _I, [_P]),
        (U32, "AppendMenuW", _I, [_P, _U, ctypes.c_size_t, ctypes.c_wchar_p]),
        (U32, "TrackPopupMenu", _I, [_P, _U, _I, _I, _I, _P, _P]),
        (K32, "GetModuleHandleW", _P, [_P]), (SHELL32, "Shell_NotifyIconW", _I, [ctypes.c_uint32, _P])):
    _fn = getattr(_dll, _name)
    _fn.restype, _fn.argtypes = _res, _args


class Tray:
    """Görev çubuğundaki simge. Kendi iş parçacığında bekler (boştayken hiç iş yapmaz); seçilen işi ana döngüye yollar."""
    CALLBACK, CLICK, MENU, CLOSE, DESTROY = 0x8001, 0x0202, 0x0205, 0x0010, 0x0002      # WM_APP+1, WM_LBUTTONUP, WM_RBUTTONUP...

    def __init__(self, app, icon):
        self.app, self.icon, self.hwnd, self.ready = app, icon, None, threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        try:
            self.proc = WNDPROC(self.on_message)               # başvurusu tutulmazsa silinir, program çöker
            inst = K32.GetModuleHandleW(None)
            name = f"AgMaskotuSimge{id(self)}"
            U32.RegisterClassW(ctypes.byref(WNDCLASS(lpfnWndProc=self.proc, hInstance=inst, lpszClassName=name)))
            self.restarted = U32.RegisterWindowMessageW("TaskbarCreated")      # Gezgin yeniden başladı: simge yeniden eklenir
            self.hwnd = U32.CreateWindowExW(0, name, "Ağ Maskotu", 0, 0, 0, 0, 0, None, None, inst, None)
            size = U32.GetSystemMetrics(49)                    # SM_CXSMICON
            self.hicon = U32.LoadImageW(None, self.icon, 1, size, size, 0x10) or U32.LoadIconW(None, 32512)
            self.notify(0)
        finally:
            self.ready.set()
        msg = (ctypes.c_byte * 64)()
        while self.hwnd and U32.GetMessageW(msg, None, 0, 0) > 0:
            U32.DispatchMessageW(msg)

    def notify(self, action):
        """action: 0 ekle, 2 sil."""
        d = NOTIFYICONDATA(hWnd=self.hwnd, uID=1, uFlags=1 | 2 | 4, uCallbackMessage=self.CALLBACK, hIcon=self.hicon,
                           szTip="Ağ Maskotu")
        d.cbSize = ctypes.sizeof(d)
        return bool(SHELL32.Shell_NotifyIconW(action, ctypes.byref(d)))

    def on_message(self, hwnd, msg, wp, lp):
        try:
            if msg == self.CALLBACK and lp & 0xFFFF == self.CLICK:
                self.do(self.app.extras.tray_click)
            elif msg == self.CALLBACK and lp & 0xFFFF == self.MENU:
                self.menu(hwnd)
            elif msg == self.restarted:
                self.notify(0)
            elif msg == self.CLOSE:
                self.notify(2)
                U32.DestroyWindow(hwnd)
            elif msg == self.DESTROY:
                U32.PostQuitMessage(0)
            else:
                return U32.DefWindowProcW(hwnd, msg, wp, lp)
        except Exception as e:
            print("simge hatası:", repr(e), file=sys.stderr)
        return 0

    def do(self, fn):
        # pencere açan işler (ask, ayarlar) döngünün dışında çalışsın: açıkken maskotlar donmasın
        self.app.inbox.put({"type": "_call", "fn": lambda: self.app.root.after(0, fn)})

    def build(self, items, jobs):
        menu = U32.CreatePopupMenu()
        for item in items:
            if item is None:
                U32.AppendMenuW(menu, 0x800, 0, None)
            elif isinstance(item[1], list):
                U32.AppendMenuW(menu, 0x10, self.build(item[1], jobs), item[0])
            else:
                jobs.append(item[1])
                U32.AppendMenuW(menu, 0 if item[1] else 1, len(jobs), item[0])
        return menu

    def menu(self, hwnd):
        jobs, at = [], POINT()
        menu = self.build(self.app.extras.tray_menu(), jobs)
        U32.GetCursorPos(ctypes.byref(at))
        U32.SetForegroundWindow(hwnd)                          # yoksa dışarı tıklayınca kapanmaz
        n = U32.TrackPopupMenu(menu, 0x100 | 0x80 | 0x2, at.x, at.y, 0, hwnd, None)
        U32.DestroyMenu(menu)
        if n and jobs[n - 1]:
            self.do(jobs[n - 1])

    def stop(self):
        self.ready.wait(3)
        if self.hwnd:
            U32.PostMessageW(self.hwnd, self.CLOSE, 0, 0)
            self.thread.join(3)


class Extras:
    """App'in yeni özellikleri: tıklama, döngüdeki küçük işler, çıkış denetimi."""

    def __init__(self, app):
        self.app = app
        self.quick = None             # açık hızlı mesaj kutusu
        self.bar = None               # misafirin üstündeki tepki düğmeleri
        self.tour = None              # birkaç kişiye uğruyor (Y-08)
        self.snip = None              # ekrandan alan seçiliyor (Y-06)
        self.feeding = False          # resim hazırlanıyor: yutana dek yola çıkmasın
        self.hidden = False           # görev çubuğundaki simgeden gizlendi (yeniden açılışta görünür)
        self.click_timer = None
        self.asleep = self.night = False
        self.dress_at = 0
        self.awake_until = 0          # dokunma dışında bir şey uyandırdı: o ana kadar uyanık
        self.showing = 0              # baloncukta gösterilmekte olan saklı mesaj sayısı (held'in başından)
        self.held = [dict(h, paths=[]) for h in app.cfg["quiet_held"]]     # sessizken gelenler, geliş sırasıyla
        self.news = ClaudeNews(app)

    # ---- App'ten gelen çağrılar
    def windows(self):
        """Tam ekranda gizlenecek pencereler."""
        return [w.win for w in (self.quick, self.bar) if w]

    def step(self):
        if self.quick and not self.app.fs_hidden:
            self.quick.place()
        if self.bar:
            self.bar.place()
        if self.app.cfg["quiet_until"] and not self.quiet():
            self.quiet_end()
        if self.held:
            self.give_way()
            self.show_held()
        if self.tour:
            self.tour.step()
        self.nap()
        self.dress()
        self.news.step()

    def idle(self):
        """Program yeniden başlayabilir mi (yarım kalan bir şey yok)?"""
        return not (self.tour or self.feeding or self.app.unsent or self.quick and self.quick.draft()
                    or any(getattr(m, "sent_back", False) for m in self.app.mascots))

    def may_quit(self):
        a = self.app
        if self.tour and not ask(a.root, "Mesaj", f"Maskotun daha şu kişilere uğramadı: {self.tour_left()}.\n\nYine de çıkılsın mı?",
                                 "Çık", "Vazgeç"):
            return False
        if a.unsent and not ask(a.root, "Mesaj", f"{a.unsent[0]} kişisine gitmeyen bir mesajın var:\n\n{a.unsent[1][:200]}\n\n"
                                "Yine de çıkılsın mı?", "Çık", "Vazgeç"):
            self.open_quick()
            return False
        only = [p for p in a.own.files if p in MADE_FILES and p not in FOLDER_ZIPS]      # başka kopyası yok
        if only and not ask(a.root, "Çıkış", f"Maskotun ağzında göndermediğin {len(only)} şey var (yazı ya da resim):\n\n"
                            + ", ".join(os.path.basename(p) for p in only[:3]) + (" …" if len(only) > 3 else "")
                            + "\n\nÇıkarsan silinir. Yine de çıkılsın mı?", "Çık", "Vazgeç"):
            return False
        return not self.quick or self.quick.close()

    def look(self, m):
        """Maskotun ek görünümü (aynı değer aynı resim demektir); yoksa None."""
        parts = []
        if m.is_own and self.timed():
            parts.append("moon")
        if m.is_own and self.asleep:
            parts.append("z1" if int(time.time()) % 2 else "z2")
            if self.night:
                parts.append("bag")
        if m.react and (not m.is_own or time.time() < m.react_until):
            parts.append(("react", m.react))
        return tuple(parts) or None

    # ---- özel günler (Y-19)
    def todays_hat(self, skipped_too=False):
        """Bugün takılacak özel gün aksesuarı; kullanıcı çıkardıysa (skipped_too değilse) None."""
        cfg, day = self.app.cfg, time.strftime("%Y-%m-%d", time.localtime(time.time()))
        if not cfg["season_hats"] or not skipped_too and season_skipped(day, cfg["season_skip"], cfg["birthday"]):
            return None
        return season_hat(day, cfg["birthday"])

    def skip_season(self, on):
        """Özel gün aksesuarını o dönem için çıkarır ya da geri takar. Hemen uygulanır."""
        self.app.cfg["season_skip"] = time.strftime("%Y-%m-%d", time.localtime(time.time())) if on else ""
        save_config(self.app.cfg_path, self.app.cfg)
        self.dress_at = 0
        self.app.wake()

    def dress(self):
        """Özel günde maskot o günün aksesuarını takar; ayarlardaki seçim değişmez, dönem bitince ona döner."""
        if self.app.settings:                      # orada seçilen önizleniyor; kapanınca hemen bakılır
            self.dress_at = 0
            return
        now = time.monotonic()
        if now >= self.dress_at:
            self.dress_at = now + 1
            self.app.own.hat = self.todays_hat() or self.app.cfg["hat"]

    def hat_saved(self, new):
        """Ayarlar kaydedilmek üzere: özel günde başka aksesuar seçildiyse o dönem boyunca o takılı kalır."""
        cfg = self.app.cfg
        if new["season_hats"] and not cfg["season_hats"]:
            cfg["season_skip"] = ""
        elif new["hat"] != cfg["hat"] and self.todays_hat():
            cfg["season_skip"] = time.strftime("%Y-%m-%d", time.localtime(time.time()))

    # ---- uyku (Y-18)
    def nap(self):
        """Uzun süre dokunulmayan maskot olduğu yerde uyur. Dokunmak, misafir, haber ya da baloncuk uyandırır."""
        a, o, now = self.app, self.app.own, time.time()
        if not a.cfg["sleep"]:
            self.wake_up()
            return
        if (o.away or o.busy or o.dragging or o.scripted or o.chute or o.rocket or o.files or o.held or o.say_to or o.say_bubble
                or o.target_x is not None or a.settings or a.bubble or a.project or self.quick or len(a.mascots) > 1):
            self.awake_until = now + SLEEP_AGAIN
        self.night = not NIGHT[1] <= time.localtime(now).tm_hour < NIGHT[0]
        if not self.asleep and not o.on_ground():      # keyfinden zıpladı: inince
            return
        if now < self.awake_until or now - o.last_touch < (SLEEP_NIGHT if self.night else SLEEP_AFTER):
            self.wake_up()
            return
        self.asleep = True
        o.walk_dir, o.next_idle, o.blink_until = 0, now + 2, now + 1

    def wake_up(self):
        if self.asleep:
            self.asleep, self.app.own.blink_until = False, 0

    # ---- tıklama
    def clicked(self, m):
        """Tek tık. Çift tık ayarları açtığı için ikinci tık gelmeyecek kadar beklenir."""
        self.unclick()
        self.click_timer = self.app.root.after(double_click_ms() + 30, lambda: self.single_click(m))

    def unclick(self):
        if self.click_timer:
            self.app.root.after_cancel(self.click_timer)
            self.click_timer = None

    def single_click(self, m):
        self.click_timer = None
        if not m.is_own:
            self.open_react(m)
        elif self.tour:
            self.ask_tour()
        elif self.app.cfg["quick_msg"]:
            self.open_quick()

    # ---- birkaç kişiye (Y-08)
    def start_tour(self, names, text):
        """Sorun varsa metni döner. Tek kişiyse bildiğimiz gönderimdir."""
        if self.tour:
            return f"Maskotun turda, önce şunlara uğrayacak: {self.tour_left()}"
        why = self.cant_feed()
        if why:
            return why
        if not text and not self.app.own.files:
            return "Önce bir şey yaz ya da maskota dosya yedir"
        self.tour = Tour(self.app, names, text)
        self.app.wake()

    def tour_left(self):
        return ", ".join(([self.tour.now] if self.tour.now else []) + self.tour.todo) or "kimse"

    def ask_tour(self):
        left = ", ".join(self.tour.todo)
        if left and ask(self.app.root, "Birkaç kişiye", f"Maskotun sırayla uğruyor. Kalanlar: {left}.\n\nOnlara gitmesin mi?",
                        "Turu bitir", "Devam etsin") and self.tour:
            self.tour.stop()

    def open_quick(self):
        a = self.app
        if self.quick:
            self.quick.focus()
        elif not (self.tour or a.fs_hidden or a.settings or a.bubble or a.project or a.own.away or a.own.dragging or a.own.say_to
                  or not a.cfg["contacts"]):
            self.quick = QuickBox(a)

    # ---- tepkiler (Y-15)
    def open_react(self, m):
        """Misafire tıklandı: üstünde kalp, gülen yüz, beğeni çıkar. Mesaj baloncuğunda zaten vardır."""
        if m.is_own or m.away or m.rocket or m.say_bubble or m.say_text or not m.home:
            return
        if self.bar:
            self.bar.close()
        self.bar = ReactBar(self.app, m)

    def react(self, m, key):
        """Tepki misafirin üstünde görünür; evine dönünce sahibine gösterilir."""
        m.react, m.last_touch = key, time.time()
        self.app.wake()

    def reacted(self, msg):
        """Maskotum tepkiyle döndü."""
        key, o = msg.get("react"), self.app.own
        if not isinstance(key, str) or key not in REACTIONS:
            return
        e = next((e for e in self.app.cfg["msg_log"] if msg.get("said") and e.get("id") == msg["said"]
                  and e.get("dir") == "out"), None)
        if e:
            e["react"] = key
            save_config(self.app.cfg_path, self.app.cfg)
            if self.app.settings:
                self.app.settings.refresh_messages()

        def show():
            o.react, o.react_until = key, time.time() + 8
            self.app.toast(o, f"{msg.get('_sender') or 'Arkadaşın'}: {REACTION_TEXT[key]}", 5000)
            self.app.wake()
        self.app.root.after(2500, show)                    # "gördü" yazısından sonra, yere inince

    # ---- görev çubuğu simgesi (Y-11)
    def set_hidden(self, on):
        """Maskotu (ve misafirleri, şeritleri) gizler ya da geri getirir. Gizliyken gelenler sessizce bekler."""
        if on != self.hidden:
            self.hidden = on
            self.app.update_hidden()

    def tray_menu(self):
        """Simgenin menüsü: (yazı, iş); alt menüde iş yerine liste; çizgi None; iş None ise soluk."""
        a, on = self.app, not self.hidden
        quiet = ("Sessizliği bitir", self.quiet_end) if self.timed() else (
            "Rahatsız etme", [(label, lambda n=n: self.quiet_for(n)) for n, label in QUIET_CHOICES])
        tour = [("Turu bitir…", self.ask_tour)] if self.tour and self.tour.todo else []
        return tour + [("Maskotu gizle" if on else "Maskotu göster", lambda: self.set_hidden(on)), None,
                ("Mesaj yaz…", self.write), ("Panodakini yedir", self.feed_clipboard if on else None),
                ("Ekrandan bir parça yedir…", self.feed_screen if on else None), None,
                quiet, None,
                ("Ayarlar…", lambda: a.open_settings(a.own)), ("Çık", a.quit)]

    def tray_click(self):
        if self.hidden:
            self.set_hidden(False)
        else:
            self.app.open_settings(self.app.own)

    def write(self):
        self.set_hidden(False)
        self.open_quick()
        if not self.quick:                                 # maskot gezmede, kimse ekli değil...
            self.app.open_settings(self.app.own, tab="Mesaj")

    # ---- son gelenler (Y-09)
    def log_saved(self, saved):
        """Kaydedilen dosyalar listeye yazılır (dosyanın kendisi İndirilenler'dedir, burada yalnızca yolu durur)."""
        cfg = self.app.cfg
        for p in saved:
            try:
                size = None if os.path.isdir(p) else os.path.getsize(p)
            except OSError:
                size = None
            cfg["inbox_log"].append({"who": SENT_BY.pop(p, ""), "path": p, "size": size, "t": int(time.time())})
        if saved:
            del cfg["inbox_log"][:-INBOX_LOG_MAX]
            save_config(self.app.cfg_path, cfg)
            if self.app.settings:
                self.app.settings.got.refresh()

    def open_logged(self, path):
        """Listedeki dosyayı açar. Program çalıştırabilen türler açılmaz, klasöründe gösterilir. Yoksa False."""
        if not os.path.exists(path):
            return False
        url = url_of(path)
        if url:
            self.app.open_link(url)
        elif os.path.splitext(path)[1].lower() in RUNNABLE_EXT | {".url"}:
            self.show_logged(path)
        else:
            try:
                os.startfile(path)
            except OSError:                                # bu türü açacak program yok
                self.show_logged(path)
        return True

    def show_logged(self, path):
        if not os.path.exists(path):
            return False
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        return True

    # ---- panodan yedirme (Y-07)
    def cant_feed(self):
        """Maskot şu an bir şey yutamıyorsa nedeni, yoksa None."""
        o = self.app.own
        if o.away:
            return "Maskotun şu an başka yerde; dönünce tekrar dene"
        if o.busy or o.scripted or o.rocket or o.dragging or o.say_to or self.app.project:
            return "Maskot şu an meşgul, birazdan tekrar dene"
        if self.feeding:
            return "Resim hazırlanıyor, birazdan tekrar dene"

    def sure(self, say):
        """Sonucu söyleyecek kutu o arada kapandıysa maskot söylesin."""
        def tell(text, kind="muted"):
            try:
                say(text, kind)
            except tk.TclError:
                self.app.toast(self.app.own, text, 4000)
        return tell

    def feed_image(self, pixels, name, say):
        """Resmi arka planda PNG yapıp maskota yutturur."""
        say = self.sure(say)

        def work():
            try:
                return image_file(pixels, name), None
            except (OSError, MemoryError) as e:
                return None, e

        def then(result):
            path, error = result
            self.feeding = False
            if error:
                say(f"Resim hazırlanamadı: {error}", "bad")
                return
            why = self.cant_feed()
            if why:                                        # resim hazırlanırken maskot gitti
                forget_made([path])
                say(why, "bad")
                return
            self.app.own.swallow([path], [path], [])
            self.app.wake()
        self.feeding = True
        self.app.in_background(work, then)

    def feed_clipboard(self, say=None, text_too=True):
        """Panodaki dosyayı, resmi ya da yazıyı maskota verir. Pano bununla ilgili değilse False.
        text_too kapalıysa yazıya dokunmaz (kutuya yapıştırılacaktır)."""
        say = say or (lambda text, kind="muted": self.app.toast(self.app.own, text, 4000))
        try:
            got = read_clipboard()
        except OSError as e:
            say(f"Pano okunamadı: {e}", "bad")
            return True
        if got and got[0] == "text" and not text_too:
            return False
        if got and got[0] == "files":
            got = ("files", [p for p in got[1] if os.path.exists(p)])
        if not got or not got[1]:
            say("Panoda verilecek bir şey yok", "bad")
            return text_too
        why = self.cant_feed()
        if why:
            say(why, "bad")
            return True
        kind, data = got
        if kind == "image":
            self.feed_image(data, "resim", say)
        else:
            items = data if kind == "files" else [text_to_file(data)]
            self.app.own.swallow(items, [p for p in items if os.path.isfile(p)], [p for p in items if os.path.isdir(p)])
            self.app.wake()
        say("Maskota verdim: fırlat ya da mesajla gönder", "muted")
        return True

    # ---- ekran görüntüsü yedirme (Y-06): yalnız düğmeyle; resim geçici dosyadır, gönderilince ya da geri verilince silinir
    def feed_screen(self, say=None):
        say = self.sure(say or (lambda text, kind="muted": self.app.toast(self.app.own, text, 4000)))
        if self.snip:
            return
        why = self.cant_feed()
        if why:
            say(why, "bad")
            return

        def done(area):
            try:
                pixels = capture_screen(*area) if area else None
            except (OSError, MemoryError) as e:
                pixels = None
                say(f"Ekran okunamadı: {e}", "bad")
            self.snip = None
            self.app.update_hidden()                       # maskot ve kutular geri gelir
            if self.quick:
                self.quick.touched = time.time()
                self.quick.focus()
            if pixels:
                self.feed_image(pixels, "ekran", say)
        self.snip = Snip(self.app, done)
        self.app.update_hidden()                           # maskot resimde çıkmasın

    def paste_feeds(self, box, say):
        """Yazı kutusunda Ctrl+V: panoda dosya ya da resim varsa maskota yedirir, yazı her zamanki gibi yapışır."""
        def paste(e):
            if clipboard_has(CF_HDROP, CF_BITMAP) and self.feed_clipboard(say, text_too=False):
                return "break"
        box.bind("<<Paste>>", paste)

    # ---- rahatsız etme: gelen misafir kapıda durdurulur, getirdiği saklanır, kendisi hemen evine yollanır
    def quiet(self):
        """Gelenler bekletilsin mi: süreli sessizlik ya da maskot gizli."""
        return self.hidden or self.timed()

    def occupied(self):
        """Maskot kendiliğinden bir şey yapmasın: sessiz, ya da kullanıcı hızlı mesaj kutusuna yazıyor."""
        return self.quiet() or bool(self.quick)

    def timed(self):
        return time.time() < self.app.cfg["quiet_until"] < time.time() + QUIET_MAX      # saat geri alınırsa takılmasın

    def quiet_for(self, minutes):
        self.app.cfg["quiet_until"] = time.time() + minutes * 60
        save_config(self.app.cfg_path, self.app.cfg)
        until = time.strftime("%H:%M", time.localtime(self.app.cfg["quiet_until"]))
        self.quiet_changed()
        self.app.toast(self.app.own, f"Saat {until} olana kadar sessizim; gelenleri sonra gösteririm", 4000)
        self.app.wake()

    def quiet_changed(self):
        if self.app.settings:
            self.app.settings.extra.draw_quiet()

    def quiet_end(self):
        self.app.cfg["quiet_until"] = 0
        save_config(self.app.cfg_path, self.app.cfg)
        self.quiet_changed()
        if self.held:
            who = list(dict.fromkeys(h["who"] for h in self.held if h["who"] != "?"))
            self.app.toast(self.app.own, "Sessizken gelenler var" + (f": {', '.join(who)}" if who else ""), 4000)
        self.app.wake()

    def save_held(self):
        self.app.cfg["quiet_held"] = [{k: h[k] for k in ("who", "mname", "text", "t") if k in h}
                                      for h in self.held if h.get("text")]
        save_config(self.app.cfg_path, self.app.cfg)

    def hold_files(self, who, paths):
        """Sessizse dosyaları saklar. Program kapanırsa geçici klasördeki notlarıyla sonraki açılışta bulunurlar."""
        if not self.quiet():
            return False
        self.held.append({"who": who, "text": "", "t": int(time.time()), "paths": list(paths)})
        return True

    def hold(self, m, who, paths):
        """Yeni gelen maskot (daha görünmedi). Sessizse yükü saklanır; misafirse True döner ve hiç görünmez."""
        if not self.quiet():
            return False
        if paths:                                  # yoldayken yuttuğu kendi dosyası ağzında kalır
            self.hold_files(who, paths)
            m.files = [p for p in m.files if p not in paths]
        if m.is_own:                               # kendi maskotum evine sessizce girer
            return False
        if m.say_text:
            self.held.append({"who": who, "mname": m.mname, "text": m.say_text, "t": int(time.time()), "paths": []})
            m.say_text = None
            self.save_held()
        m.away = m.sent_back = True
        self.app.root.after(3000, lambda: self.app.return_home(m))     # gönderen önce "vardı" onayını alsın
        return True

    def home_extra(self, m, extra):
        """Eve dönen misafirin sahibine götürdüğü isteğe bağlı bilgiler (eski sürümler yok sayar)."""
        if getattr(m, "sent_back", False):
            extra = dict(extra or {}, quiet=True)
        if m.react:
            extra = dict(extra or {}, react=m.react)
        return extra

    def retry_home(self, m):
        """Kapıdan döndürülen misafir evine ulaşamadı: sessizlik sürerken görünmeden bekler."""
        if not getattr(m, "sent_back", False) or not self.quiet():
            m.sent_back = False                    # artık görünüyor: "rahatsız edilmek istemiyor" demesin
            return False
        self.app.root.after(RETRY_HOME_AFTER * 1000, lambda: self.app.return_home(m))
        return True

    def came_home(self, msg):
        """Maskotum eve döndü: karşıdan getirdiği isteğe bağlı haberler."""
        self.reacted(msg)
        if msg.get("quiet") is True:
            who = msg.get("_sender") or "Arkadaşın"
            self.app.root.after(1500, lambda: self.app.toast(
                self.app.own, f"{who} şu an rahatsız edilmek istemiyor; götürdüklerimi sonra görecek", 5000))

    def guest_talks(self):
        """Ekrandaki bir misafirin söyleyeceği var ya da söylüyor."""
        return any((m.say_text or m.say_bubble) and not m.away for m in self.app.mascots if not m.is_own)

    def give_way(self):
        """Kullanıcı yokken açık bekleyen saklı mesaj, gelen misafirin sözünü kesmesin: kapanır ama saklı kalır, sonra yine gösterilir."""
        o = self.app.own
        if self.showing and o.say_bubble and input_idle() >= 60 and self.guest_talks():
            self.showing = 0
            o.say_bubble.close()

    def show_held(self):
        """Sessizlik bitti: önce dosyalar (hepsi birden), sonra mesajlar (kişi kişi) kendi maskotumla gösterilir."""
        a, o = self.app, self.app.own
        if (self.occupied() or a.fs_hidden or a.project or o.away or o.busy or o.dragging or o.scripted or o.say_to
                or o.say_text or o.deliver_pending or not o.on_ground()):
            return
        if not self.showing and self.guest_talks():        # önce misafir söylesin
            return
        if self.showing:                           # baloncuk kapandı: gösterilenler artık saklanmaz
            self.held, self.showing = self.held[self.showing:], 0
            self.save_held()
            return
        paths = [p for h in self.held for p in h["paths"]]
        if paths:
            for h in self.held:
                h["paths"] = []
            self.held = [h for h in self.held if h["text"]]
            o.files = o.files + paths
            o.deliver_pending = True
            return
        first = self.held[0]
        same = [first["text"]]                     # aynı kişinin arka arkaya kısa mesajları tek baloncukta
        for h in self.held[1:]:
            if h["who"] != first["who"] or len("\n".join(same)) + len(h["text"]) > HELD_CHARS or len(same) == HELD_LINES:
                break
            same.append(h["text"])
        self.showing = len(same)
        o.say_from, o.say_mname = first["who"], str(first.get("mname") or "")
        o.say_text = "\n".join(same)


class InboxPage:
    """Ayarlardaki "Gelenler" sekmesi: kimden ne geldi, tıkla ve aç (Y-09)."""

    def __init__(self, settings, p):
        self.s, self.app = settings, settings.app
        settings.section(p, "Son gelenler", "Adına tıkla: açılır. Dosyalar İndirilenler klasöründedir.", top=0)
        row = tk.Frame(p, bg=UI_BG)                        # altta: liste uzasa da görünür kalsın
        row.pack(side="bottom", fill="x", pady=(8, 0))
        ui_button(row, "İndirilenler'i aç", self.open_folder).pack(side="left")
        ui_button(row, "Listeyi temizle", self.clear, "link").pack(side="right")
        self.status = tk.Label(p, text="", bg=UI_BG, fg=UI_DANGER, font=UI_SMALL, anchor="w")
        self.status.pack(side="bottom", fill="x")
        box = tk.Frame(p, bg=UI_BG)
        box.pack(fill="both", expand=True, pady=(8, 0))
        t = self.list = tk.Text(box, height=10, width=52, wrap="none", state="disabled", relief="flat", bg=UI_CARD,
                                highlightthickness=1, highlightbackground=UI_LINE, font=UI_FONT, padx=10, pady=8,
                                cursor="arrow")
        bar = ttk.Scrollbar(box, command=t.yview)
        bar.pack(side="right", fill="y")
        t.config(yscrollcommand=bar.set)
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("name", foreground=UI_TEXT, font=UI_BOLD)
        t.tag_configure("gone", foreground=UI_MUTED, overstrike=True)
        t.tag_configure("meta", foreground=UI_MUTED, font=UI_SMALL, spacing3=8)
        t.tag_configure("show", foreground="#3d7fd9", font=UI_SMALL)
        t.tag_configure("empty", foreground=UI_MUTED, justify="center")
        self.refresh()

    def refresh(self):
        t, log = self.list, self.app.cfg["inbox_log"]
        t.config(state="normal")
        t.tag_delete("open", *[n for n in t.tag_names() if n.startswith(("open", "folder"))])
        t.delete("1.0", "end")
        if not log:
            t.insert("end", "\nHenüz dosya gelmedi.", "empty")
        for i, e in enumerate(reversed(log)):
            path, there = e["path"], os.path.exists(e["path"])
            try:
                when = time.strftime("%d.%m %H:%M", time.localtime(e.get("t", 0)))
            except (TypeError, ValueError, OSError, OverflowError):
                when = "?"
            name = os.path.basename(path)
            name = name if len(name) <= 52 else name[:34] + "…" + name[-16:]
            t.insert("end", name + "\n", ("name", f"open{i}") if there else ("gone",))
            size = human_size(e["size"]) if isinstance(e.get("size"), int) else "klasör" if os.path.isdir(path) else ""
            t.insert("end", "  ·  ".join(x for x in (e["who"] or "?", when, size) if x), "meta")
            if there:
                t.insert("end", "    ", "meta")
                t.insert("end", "klasörde göster", ("show", f"folder{i}"))
            else:
                t.insert("end", "  ·  yerinde yok", "meta")
            t.insert("end", "\n", "meta")
            for tag, fn in ((f"open{i}", self.app.extras.open_logged), (f"folder{i}", self.app.extras.show_logged)):
                t.tag_bind(tag, "<Button-1>", lambda ev, fn=fn, p=path: self.run(fn, p))
                t.tag_bind(tag, "<Enter>", lambda ev: t.config(cursor="hand2"))
                t.tag_bind(tag, "<Leave>", lambda ev: t.config(cursor="arrow"))
        t.config(state="disabled")

    def run(self, fn, path):
        ok = fn(path)
        self.status.config(text="" if ok else f"{os.path.basename(path)} artık yerinde değil")
        if not ok:                                         # liste açıkken silinmiş ya da taşınmış
            self.app.root.after(0, self.refresh)

    def open_folder(self):
        os.makedirs(self.app.downloads, exist_ok=True)
        os.startfile(self.app.downloads)

    def clear(self):
        n = len(self.app.cfg["inbox_log"])
        if n and ask(self.s.win, "Son gelenler", f"{n} satırlık liste silinsin mi?\nDosyaların kendisi İndirilenler'de kalır.",
                     "Sil", "Vazgeç"):
            self.app.cfg["inbox_log"] = []
            save_config(self.app.cfg_path, self.app.cfg)
            self.refresh()


class ExtraPage:
    """Ayarlardaki "Ekstra" sekmesi."""
    NONE = "–"

    def __init__(self, settings, p):
        self.s, self.app = settings, settings.app
        self.page = p
        cfg, self.vars = self.app.cfg, {}
        settings.section(p, "Ekstralar", top=0)

        def check(key, text, hint=None, state="normal"):
            self.vars[key] = tk.BooleanVar(value=cfg[key])
            settings.check(p, self.vars[key], text, hint, state)
        check("quick_msg", "Maskota tıklayınca mesaj kutusu açılsın", "Yazıp Enter'a bas; çift tık yine ayarları açar.")

        check("sleep", "Uzun süre dokunmayınca uyusun", "Gece uyku tulumuna girer; dokununca ya da biri gelince uyanır.")

        check("season_hats", "Özel günlerde kendiliğinden aksesuar taksın",
              "Yılbaşında şapka, 21 Mart'ta çiçek tacı, doğum gününde pasta. Sonra kendi seçtiğine döner.")
        self.season_row = tk.Frame(p, bg=UI_BG)
        self.season_row.pack(fill="x")
        self.draw_season()
        row = tk.Frame(p, bg=UI_BG)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="Doğum günün", bg=UI_BG, fg=UI_TEXT, font=UI_FONT).pack(side="left", padx=(0, 10))
        month, day = cfg["birthday"].split("-") if cfg["birthday"] else (0, 0)
        self.day_var = tk.StringVar(value=str(int(day)) if day else self.NONE)
        self.month_var = tk.StringVar(value=MONTHS[int(month) - 1] if month else self.NONE)
        for var, values, width, name in ((self.day_var, [self.NONE, *map(str, range(1, 32))], 4, "Doğum günün: gün"),
                                         (self.month_var, [self.NONE, *MONTHS], 9, "Doğum günün: ay")):
            box = named(ttk.Combobox(row, textvariable=var, values=values, state="readonly", width=width, font=UI_FONT), name)
            box.pack(side="left", padx=(0, 6))
            box.bind("<MouseWheel>", settings.scroll)      # tekerlek sayfayı kaydırsın, seçimi değiştirmesin
        self.birth_hint = tk.Label(row, bg=UI_BG, fg=UI_ACCENT_DARK, font=UI_SMALL)
        self.birth_hint.pack(side="left")
        for var in (self.day_var, self.month_var):
            var.trace_add("write", lambda *a: self.check_birthday())

        settings.section(p, "Rahatsız etme", "Gelen dosya ve mesajlar sessizce bekler, süre bitince gösterilir. "
                                             "Hemen başlar, Kaydet gerekmez.")
        self.quiet_row = tk.Frame(p, bg=UI_BG)
        self.quiet_row.pack(fill="x", pady=(8, 0))
        self.draw_quiet()

        settings.section(p, "Claude habercisi", "Claude Code işini bitirince ya da senden izin bekleyince maskot zıplayıp "
                                                "haber verir. Kurmadan önce ne ekleneceğini gösterir.")
        self.news_row = tk.Frame(p, bg=UI_BG)
        self.news_row.pack(fill="x", pady=(8, 0))
        self.draw_news()

    def draw_season(self):
        """Bugün özel günse: takılanı çıkarma (kendi aksesuarına dönme) düğmesi."""
        for w in self.season_row.winfo_children():
            w.destroy()
        x = self.app.extras
        hat = x.todays_hat(skipped_too=True)
        if not hat:
            self.season_row.config(height=1)               # boş çerçeve eski boyunda kalmasın
            return
        on = x.todays_hat() is not None

        def do():
            x.skip_season(on)
            self.draw_season()
        tk.Label(self.season_row, text=f"Bugünkü: {HATS[hat][0]}" if on else "Bugünkü çıkarıldı; kendi seçtiğin takılı",
                 bg=UI_BG, fg=UI_ACCENT_DARK, font=UI_FONT).pack(side="left", padx=(0, 10), pady=(6, 0))
        ui_button(self.season_row, "Bugünkünü çıkar" if on else "Yeniden tak", do).pack(side="left", pady=(6, 0))

    def draw_news(self):
        for w in self.news_row.winfo_children():
            w.destroy()
        news = self.app.extras.news

        def do(fn):
            fn(self.s.win)
            self.draw_news()
        if news.installed():
            tk.Label(self.news_row, text="● Kurulu", bg=UI_BG, fg=UI_OK, font=UI_FONT).pack(side="left", padx=(0, 10))
            ui_button(self.news_row, "Kaldır…", lambda: do(news.uninstall)).pack(side="left")
        elif os.path.isdir(os.path.dirname(claude_settings_path())):
            ui_button(self.news_row, "Kur…", lambda: do(news.install)).pack(side="left")
        else:
            tk.Label(self.news_row, text="Bu bilgisayarda Claude Code bulunamadı.", bg=UI_BG, fg=UI_MUTED,
                     font=UI_FONT).pack(side="left")

    def draw_quiet(self):
        for w in self.quiet_row.winfo_children():
            w.destroy()
        x = self.app.extras

        if x.timed():
            until = time.strftime("%H:%M", time.localtime(self.app.cfg["quiet_until"]))
            tk.Label(self.quiet_row, text=f"Saat {until} olana kadar sessiz", bg=UI_BG, fg=UI_ACCENT_DARK,
                     font=UI_BOLD).pack(side="left", padx=(0, 10))
            ui_button(self.quiet_row, "Şimdi bitir", x.quiet_end).pack(side="left")
            return
        for minutes, label in QUIET_CHOICES:
            ui_button(self.quiet_row, label, lambda n=minutes: x.quiet_for(n)).pack(side="left", padx=(0, 8))

    def birthday(self):
        """Seçilen gün ve ay "AA-GG"; biri seçilmemiş ya da öyle bir gün yoksa boş."""
        day, month = self.day_var.get(), self.month_var.get()
        text = f"{MONTHS.index(month) + 1:02}-{int(day):02}" if day != self.NONE and month != self.NONE else ""
        return text if text and valid_birthday(text) else ""

    def check_birthday(self):
        day, month = self.day_var.get(), self.month_var.get()
        self.birth_hint.config(text="" if self.birthday() or day == month == self.NONE else
                               "Gün ve ayı birlikte seç" if self.NONE in (day, month) else "Böyle bir gün yok")

    def values(self):
        return {k: self.vars[k].get() if k in self.vars else self.app.cfg[k] for k in EXTRA_KEYS} | {
            "birthday": self.birthday()}


Settings.STATE_KEYS += EXTRA_KEYS


# ---------------------------------------------------------------- başlat
_INSTANCE_LOCK = []


def single_instance(cfg_path):
    """Aynı ayar dosyasıyla tek kopya çalışsın (--config ile ayrı kopyalar serbest).
    Güncellemeden sonra açılan yeni kopya, eskisi kapanana kadar biraz bekler."""
    key = "Local\\AgMaskotu_" + hashlib.md5(os.path.normcase(os.path.abspath(cfg_path)).encode()).hexdigest()
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    deadline = time.time() + (20 if os.environ.pop("MASKOT_UPDATED", None) else 0)
    while True:
        h = k32.CreateMutexW(None, False, key)
        if h and ctypes.get_last_error() != 183:          # 183: zaten var
            _INSTANCE_LOCK.append(h)                      # program kapanınca kendiliğinden bırakılır
            return True
        if h:
            k32.CloseHandle(h)
        if time.time() >= deadline:
            return False
        time.sleep(0.5)


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", help="ayar dosyası (aynı PC'de ikinci kopya için); "
                                     "verilmezse %%APPDATA%%\\AgMaskotu\\config.json")
    ap.add_argument("--port", type=int, help="ilk açılışta kullanılacak port")
    args = ap.parse_args()

    if args.config:
        cfg_path = args.config if os.path.isabs(args.config) else os.path.join(APP_DIR, args.config)
    else:
        cfg_path = default_config_path()
    if args.port and not os.path.exists(cfg_path):
        save_config(cfg_path, {"port": args.port})

    if not single_instance(cfg_path):            # zaten açık: onu öne getir, bu kopya kapansın
        try:
            port = load_config(cfg_path)["port"]
            with socket.create_connection(("127.0.0.1", port), timeout=2) as s:
                s.sendall(b'{"type": "show"}\n')
        except (OSError, ValueError):
            r = tk.Tk()
            r.withdraw()
            messagebox.showinfo("Ağ Maskotu", "Maskot zaten açık.", parent=r)
            r.destroy()
        return

    root = TkinterDnD.Tk() if TkinterDnD else tk.Tk()
    root.withdraw()
    # exe içinde paketlenen dosyalar sys._MEIPASS'e açılır
    icon = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "maskot.ico")
    if os.path.exists(icon):
        root.iconbitmap(default=icon)             # tüm pencereler (ayarlar, onaylar) bu ikonu alır
    if not TkinterDnD:
        messagebox.showwarning("Ağ Maskotu", "Dosya sürüklemek için:  py -m pip install tkinterdnd2")
    app = App(root, cfg_path)
    tray = Tray(app, icon)
    root.mainloop()
    tray.stop()                                   # simge ortada kalmasın


if __name__ == "__main__":
    main()
