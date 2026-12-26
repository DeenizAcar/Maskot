"""Testlerin ortak parçası: maskot.py'yi yükler ve gerçek ayarlara, canlı sunucuya, İndirilenler'e
dokunmayan geçici bir App kurar. MASKOT_KAYNAK ortam değişkeni başka bir maskot.py gösterebilir."""
import ctypes
import importlib.util
import json
import os
import socket
import sys
import tempfile
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KAYNAK = os.environ.get("MASKOT_KAYNAK") or os.path.join(KOK, "maskot.py")


def yukle(ad="maskot_test"):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    eski, sys.argv = sys.argv, [KAYNAK]
    try:
        spec = importlib.util.spec_from_file_location(ad, KAYNAK)
        mk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mk)
    finally:
        sys.argv = eski
    mk.fullscreen_active = lambda: False          # testi koşan tam ekran video izliyor olabilir
    return mk


def bos_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ayar(klasor, port, **ek):
    os.makedirs(klasor, exist_ok=True)
    yol = os.path.join(klasor, "config.json")
    cfg = {"port": port, "server": "http://127.0.0.1:9", "id": f"test{port:028d}", "token": "x" * 64,
           "contacts": [{"name": "Kimse", "cloud": "kimse123"}], "right": None, "left": None,
           "bubble": False, "claude_jump": False, "sounds": False, "autostart": False}
    cfg.update(ek)
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)
    return yol


def kur(mk, root, klasor=None, **ek):
    klasor = klasor or tempfile.mkdtemp(prefix="maskot_test_")
    port = ek.pop("port", None) or bos_port()
    inen = os.path.join(klasor, "inen")
    os.makedirs(inen, exist_ok=True)
    return mk.App(root, ayar(klasor, port, **ek), downloads=inen, auto_open=False)


def surdur(root, sn, kosul=None):
    """Tk'yı en çok sn saniye çalıştırır; kosul() doğru olunca erken döner."""
    son = time.time() + sn
    while time.time() < son:
        root.update()
        if kosul and kosul():
            return True
        time.sleep(0.002)
    return bool(kosul and kosul())
