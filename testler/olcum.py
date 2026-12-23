"""
Maskot performans ölçümü (önce/sonra karşılaştırması için).

    py testler/olcum.py                 # geliştirme hâli (maskot.py)
    py testler/olcum.py --exe yol.exe   # derlenmiş exe
    py testler/olcum.py --kaynak eski_maskot.py --etiket once
    py testler/olcum.py --tur 5 --surum eski=eski_maskot.py --surum yeni=maskot.py    # .exe de olur

Son biçim sürümleri dönüşümlü ölçer (her turda sıra ters döner), ortancaları ve o sıradaki makine
yükünü yazar. Bilgisayar meşgulken tek ölçüme güvenme.

Gerçek ayarlara (%APPDATA%\\AgMaskotu) ve canlı sunucuya DOKUNMAZ: geçici klasörde ayrı bir ayar
dosyası, ayrı bir port ve kapalı bir sunucu adresi kullanır.
"""
import argparse
import collections
import ctypes
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import psutil

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ayar(klasor, port, **ek):
    yol = os.path.join(klasor, "config.json")
    cfg = {"port": port, "server": "http://127.0.0.1:9", "id": "olcum" + "0" * 27, "token": "x" * 64,
           "contacts": [{"name": "Olcum", "addr": "127.0.0.1:5999"}], "right": None, "left": None,
           "bubble": False, "claude_jump": False, "sounds": False, "autostart": False}
    cfg.update(ek)
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    return yol


def agac(p):
    """Süreç ve çocukları (PyInstaller tek dosya exe'si iki süreçtir)."""
    try:
        return [p] + p.children(recursive=True)
    except psutil.NoSuchProcess:
        return []


K32 = ctypes.WinDLL("kernel32")
K32.OpenProcess.restype = ctypes.c_void_p


def vurus(pid=None):
    """Sürecin harcadığı işlemci vuruşu. Windows'un saniye cinsinden sayacı 15,6 ms'lik adımlarla
    sayar ve kısa süren işlerde yanıltır; bu gerçek değerdir."""
    h = K32.OpenProcess(0x1000, False, pid or os.getpid())
    c = ctypes.c_uint64()
    K32.QueryProcessCycleTime(ctypes.c_void_p(h), ctypes.byref(c))
    K32.CloseHandle(ctypes.c_void_p(h))
    return c.value


def vurus_hizi():
    a, t = vurus(), time.perf_counter()
    while time.perf_counter() - t < 0.3:
        pass
    return (vurus() - a) / (time.perf_counter() - t)


HIZ = vurus_hizi()


def cpu_s(procs):
    t = 0.0
    for q in procs:
        try:
            c = q.cpu_times()
            t += c.user + c.system
        except psutil.NoSuchProcess:
            pass
    return t


def olc(komut, sure, isinma=8, bayrak=0):
    t0 = time.time()
    p = psutil.Process(subprocess.Popen(komut, cwd=KOK, creationflags=bayrak).pid)
    try:
        time.sleep(isinma)
        ps = agac(p)
        if not ps or not p.is_running():
            raise SystemExit("program açılmadı")
        baslangic = cpu_s(ps)
        c0, t0 = baslangic, time.time()
        v0 = sum(vurus(q.pid) for q in ps)
        cs0 = sum(q.num_ctx_switches().voluntary for q in ps)
        time.sleep(sure)
        ps = agac(p)
        v1 = sum(vurus(q.pid) for q in ps)
        c1, t1 = cpu_s(ps), time.time()
        cs1 = sum(q.num_ctx_switches().voluntary for q in ps)
        return {"acilis_cpu_sn": round(baslangic, 2), "cpu_yuzde_tek_cekirdek": round(100 * (c1 - c0) / (t1 - t0), 2),
                "cpu_yuzde_vurus": round(100 * (v1 - v0) / HIZ / (t1 - t0), 2),
                "uyanma_sn": round((cs1 - cs0) / (t1 - t0)),
                "bellek_mb": round(sum(q.memory_info().rss for q in ps) / 1e6, 1),
                "ozel_bellek_mb": round(sum(q.memory_info().private for q in ps) / 1e6, 1),
                "tepe_bellek_mb": round(sum(q.memory_info().peak_wset for q in ps) / 1e6, 1),
                "is_parcacigi": sum(q.num_threads() for q in ps), "tutamac": sum(q.num_handles() for q in ps)}
    finally:
        for q in reversed(agac(p)):
            try:
                q.kill()
            except psutil.NoSuchProcess:
                pass


def calistir(komut, sure, port, etiket=""):
    """Sakin ve "Claude" taraması açık hâli aynı anda ölçer (ayrı süreçler: birbirini etkilemez)."""
    out = []

    def durum(ad, ek, port):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            r = olc(komut + ["--config", ayar(d, port, **ek)], sure)
        out.append({"etiket": etiket, "durum": ad, **r})
        print(json.dumps(out[-1], ensure_ascii=False), flush=True)
    isler = [threading.Thread(target=durum, args=x) for x in (
        ("sakin", {}, port), ("claude taraması açık", {"claude_jump": True}, port + 1))]
    for t in isler:
        t.start()
    for t in isler:
        t.join()
    if len(out) < len(isler):
        raise SystemExit(f"{komut[-1]}: program açılmadı, ölçüm yarıda kaldı")
    return out


def karsilastir(surumler, tur, sure, port):
    top, yuk = collections.defaultdict(list), []
    for i in range(tur):
        for ad, yol in surumler[::-1] if i % 2 else surumler:
            yol = os.path.abspath(yol)
            psutil.cpu_percent()
            for r in calistir([yol] if yol.lower().endswith(".exe") else [sys.executable, yol], sure, port, ad):
                for k, v in r.items():
                    if k not in ("etiket", "durum"):
                        top[r["durum"], k, ad].append(v)
            yuk.append(round(psutil.cpu_percent()))
    print("\nOrtanca (en az – en çok)")
    for d, k in dict.fromkeys(x[:2] for x in top):
        print(f"{d:22}{k:24}" + "   ".join(
            f"{ad}: {statistics.median(top[d, k, ad])} ({min(top[d, k, ad])} – {max(top[d, k, ad])})" for ad, _ in surumler))
    print("makine yükü (bütün çekirdekler, %):", yuk)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe")
    ap.add_argument("--kaynak", default=os.path.join(KOK, "maskot.py"))
    ap.add_argument("--sure", type=int, default=30)
    ap.add_argument("--etiket", default="")
    ap.add_argument("--port", type=int, default=5980)
    ap.add_argument("--tur", type=int, default=4, help="çift sayı: sıra dengelenir")
    ap.add_argument("--surum", action="append", metavar="ad=yol")
    a = ap.parse_args()
    if a.surum:
        if not all("=" in s for s in a.surum):
            ap.error("--surum ad=yol biçiminde olmalı")
        return karsilastir([s.split("=", 1) for s in a.surum], a.tur, a.sure, a.port)
    komut = [os.path.abspath(a.exe)] if a.exe else [sys.executable, a.kaynak]
    calistir(komut, a.sure, a.port, a.etiket)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
