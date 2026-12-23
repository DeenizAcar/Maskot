r"""
Ağ ve güvenlik testleri (PC): dinleyici, gönderim, bulut istemcisi, gelen dosyalar, ayar dosyası.

    py testler/test_ag.py                                  # hepsi, dört süreçte yan yana (yaklaşık yarım dakika)
    py testler/test_ag.py TestBulut.test_ayni_olay_iki_kez  # tek test
    $env:MASKOT_KAYNAK = "yol\maskot.py"                    # başka bir maskot.py'yi sınamak için

Ek paket gerekmez. Her şey 127.0.0.1'de (port 5642-5649), geçici klasörde ve gizli pencerelerle çalışır:
%APPDATA%\AgMaskotu'ya, İndirilenler'e, panoya ve canlı sunucuya dokunmaz.

Bulgular: docs/raporlar/hata-listesi.md. "AG-.." yazan testler DÜZELTİLMİŞ hâli bekler;
0.8.8'de başarısızdır:
    AG-01 test_nan_sonsuz_hiz                      AG-02 test_dongu_istisnadan_sonra_surer
    AG-03 test_arkadas_kapaninca_maskot_doner      AG-04 test_teslimden_once_kapanirsa_dosya_kurtarilir
    AG-05 test_gonderim_hatasinda_sonuc_doner, test_begin_bozuk_yanit
    AG-06 test_yarim_inen_dosya_kabul_edilmez      AG-07 test_yarim_emoji_kayitlari_kilitlemez
    AG-08 test_indirilenler_yoksa_sahne_biter, test_acilamayan_zip_sahneyi_kilitlemez
    AG-09 test_ikiz_donunce_asil_dosya_yerinde     AG-10 test_bozuk_arkadas_listesi_kimseyi_silmez
    AG-11 test_sonu_gelmeyen_satir                 AG-12 test_ack_tekrar_denenir, test_donen_maskotun_mesaji_iletilmistir
    AG-13 test_ayar_kilitliyken_maskot_gelir       AG-14 test_dosya_adi_temizlenir
    AG-15 test_bozuk_port_hayalet_birakmaz, test_bozuk_sapka, test_sonsuz_boyut_iz_birakmaz
    AG-16 test_kod_olustur_arayuzu_dondurmaz       AG-17 test_eski_tarihli_dosya_paketlenir
    AG-18 test_gecici_klasor_kalmaz, test_dosyasiz_bulut_ziyareti_iz_birakmaz
    AG-19 test_ayni_olay_iki_kez                   AG-20 test_damla_damla_yanit
    AG-22 test_ic_alanlar_disaridan_gelemez        AG-23 test_kaynak_yoksa_dogru_neden
    AG-24 test_bozuk_ayarla_acilir                 AG-25 test_bozuk_adres_otekini_engellemez, test_makine_adiyla_kisi
    AG-26 test_surum_karsilastirma, test_exe_olmayan_guncelleme
    AG-27 test_calistirilabilir_isaretlenir        AG-28 test_yonlendirme_izlenmez
    AG-29 test_bozuk_olay_baglantiyi_dusurmez
AG-30 ve sonrası 0.8.9'da bulundu (orada başarısız); numarası testin açıklamasında yazar.
Kalanlar bekçidir: bugün geçer, bozulursa haber verir.
"""
import contextlib
import ctypes
import hashlib
import importlib.util
import io
import json
import math
import os
import queue
import shutil
import socket
import string
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import types
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KAYNAK = os.environ.get("MASKOT_KAYNAK") or os.path.join(KOK, "maskot.py")
PARCALAR = (("TestDinleyici",), ("TestBulut", "TestYardimcilar"), ("TestUygulama",), ("TestKayit",))
PARCA = os.environ.get("MASKOT_AG_PARCA")                # yan yana çalışan dört süreçten hangisi
PORTLAR = range(5642, 5650) if PARCA is None else range(5642 + 2 * int(PARCA), 5644 + 2 * int(PARCA))
BEN, DOST = "a" * 32, "d" * 32

m = None                 # yüklenen maskot modülü
ANA = None               # bütün geçici dosyalar burada
IPLIK_HATA = []          # iş parçacığında yakalanmayan istisnalar
PENCERE = []             # açılacak olan uyarı pencereleri
_geri = []               # tearDownModule'de geri alınacaklar
_dinleyen = []
_toplevel = tk.Toplevel


class GizliToplevel(_toplevel):
    """Testler sırasında ekranda hiçbir pencere görünmesin."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.withdraw()

    def deiconify(self):
        pass


def degistir(nesne, ad, yeni):
    _geri.append((nesne, ad, getattr(nesne, ad)))
    setattr(nesne, ad, yeni)


def setUpModule():
    global m, ANA
    ANA = tempfile.mkdtemp(prefix="agtest_")
    asil_bind = socket.socket.bind

    def bind(self, addr):                      # program 0.0.0.0'da dinler; testte yalnızca bu bilgisayar
        if isinstance(addr, tuple) and addr[0] == "0.0.0.0":
            _dinleyen.append(self)
            addr = ("127.0.0.1",) + tuple(addr[1:])
        return asil_bind(self, addr)
    degistir(socket.socket, "bind", bind)
    degistir(tk, "Toplevel", GizliToplevel)
    degistir(os, "startfile", lambda *a: None)
    degistir(threading, "excepthook", lambda a: IPLIK_HATA.append(f"{a.exc_type.__name__}: {a.exc_value}"))
    degistir(sys, "argv", [KAYNAK])
    spec = importlib.util.spec_from_file_location("maskot_test_ag", KAYNAK)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    def kapali():
        raise OSError("test: dış ağ kapalı")
    m.fetch_latest_release = kapali
    m.websocket = None                         # bulut döngüsü kendiliğinden bağlanmasın
    m.CLAUDE_OCR = False
    m.RETRY_WAITS = (0.05, 0.05)
    m.play_sound = lambda ad: None
    m.fullscreen_active = lambda: False
    m.project_tools_ready = lambda: False
    m.local_ip = lambda: "127.0.0.1"
    m.subprocess = types.SimpleNamespace(Popen=lambda *a, **k: None)
    m.messagebox = types.SimpleNamespace(**{k: (lambda *a, _k=k, **kw: PENCERE.append((_k,) + a))
                                            for k in ("showerror", "showinfo", "showwarning")})


def tearDownModule():
    kapat_dinleyenler()
    for nesne, ad, eski in reversed(_geri):
        setattr(nesne, ad, eski)
    tempfile.tempdir = None
    shutil.rmtree(ANA, ignore_errors=True)


def kapat_dinleyenler():
    while _dinleyen:
        _dinleyen.pop().close()


def bos_port():
    for p in PORTLAR:
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            return p
        except OSError:
            continue
        finally:
            s.close()
    raise AssertionError("5642-5649 arasında boş port yok")


def port_bekle(p):
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", p), timeout=0.3).close()
            return
        except OSError:
            time.sleep(0.03)
    raise AssertionError(f"port {p} dinlenmiyor")


def bekle(kosul, sn=3.0):
    son = time.time() + sn
    while time.time() < son:
        if kosul():
            return True
        time.sleep(0.01)
    return bool(kosul())


def maskot(**k):
    return {"type": "mascot", "owner": DOST, "port": 5999, "y": 0.5, "vx": 8, "vy": 0, "files": [], **k}


def yolla(port, mesaj, govde=b"", sure=5.0, kapat=False):
    """Ham bağlantı: bir JSON satırı ve ardından baytlar. Yanıt; None = yanıt gelmedi (zaman aşımı)."""
    veri = mesaj if isinstance(mesaj, bytes) else (json.dumps(mesaj) + "\n").encode()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.settimeout(sure)
        try:
            s.sendall(veri + govde)
            if kapat:
                s.shutdown(socket.SHUT_WR)
            return s.recv(4096)
        except TimeoutError:
            return None
        except OSError:
            return b""


class Taban(unittest.TestCase):
    def setUp(self):
        self.klasor = tempfile.mkdtemp(dir=ANA)
        self.tmp = os.path.join(self.klasor, "tmp")
        os.mkdir(self.tmp)
        tempfile.tempdir = self.tmp
        IPLIK_HATA.clear()
        PENCERE.clear()
        self.stderr = io.StringIO()
        y = contextlib.redirect_stderr(self.stderr)
        y.__enter__()
        self.addCleanup(y.__exit__, None, None, None)

    def dosya(self, ad, icerik=b"abc"):
        p = os.path.join(self.klasor, ad)
        with open(p, "wb") as f:
            f.write(icerik)
        return p

    def gecici_artik(self):
        """%TEMP%'te (burada: self.tmp) kalan maskot_ klasörleri."""
        return [a for a in os.listdir(self.tmp) if a.startswith("maskot_")]


# ------------------------------------------------------------------ dinleyici ve doğrudan gönderim
class TestDinleyici(Taban):
    """Pencere gerekmeyen kısım: Network."""

    def setUp(self):
        super().setUp()
        self.port, self.kutu, self.kisi = bos_port(), queue.Queue(), "Ali"
        self.net = m.Network(self.port, self.kutu, lambda ip, port: self.kisi)
        port_bekle(self.port)
        self.addCleanup(kapat_dinleyenler)
        self.addCleanup(self.net.peers.update, left=None, right=None)

    def gelen(self, sn=2.0):
        try:
            return self.kutu.get(timeout=sn)
        except queue.Empty:
            return None

    def test_ping(self):
        r = json.loads(yolla(self.port, {"type": "ping"}))
        self.assertEqual((r["type"], r["app"]), ("pong", m.APP_VERSION))

    def test_cop_veri_dinleyiciyi_durdurmaz(self):
        for veri in (b"\x00\xff\xfe\n", b"POST / HTTP/1.1\r\n\r\n", b"[1]\n", b"5\n", b'{"type": "yeni"}\n', b'{"yarim'):
            with self.subTest(veri=veri):
                self.assertEqual(yolla(self.port, veri, kapat=True), b"")
        self.assertIn(b"pong", yolla(self.port, {"type": "ping"}))
        self.assertTrue(self.kutu.empty())

    def test_taninmayan_adres_reddedilir(self):
        self.kisi = None
        self.assertEqual(yolla(self.port, maskot(files=[{"name": "a", "size": 3}]), b"abc"), b"")
        self.assertIsNone(self.gelen(0.3))
        self.assertEqual(self.gecici_artik(), [])

    def test_sonu_gelmeyen_satir(self):
        """AG-11: satır sonu hiç gelmeyen veri sınırsız belleğe alınmamalı; bağlantı kapatılmalı."""
        self.kisi = None
        self.assertEqual(yolla(self.port, b"x" * (4 << 20), sure=6), b"", "4 MB'lık satır hâlâ bekleniyor")

    def test_dosya_gonderimi(self):
        icerik = os.urandom(2_000_000)
        p = self.dosya("Ödev 😀.bin", icerik)
        self.assertTrue(m.Network.send_direct(("127.0.0.1", self.port), maskot(), [p, self.dosya("boş.txt", b"")]))
        yollar = self.gelen()["_paths"]
        self.assertEqual([os.path.basename(x) for x in yollar], ["Ödev 😀.bin", "boş.txt"])
        with open(yollar[0], "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).digest(), hashlib.sha256(icerik).digest())

    def test_yarida_kopan_aktarim_iz_birakmaz(self):
        yolla(self.port, maskot(files=[{"name": "a.bin", "size": 1000}]), b"x" * 10, kapat=True)
        self.assertTrue(bekle(lambda: not self.gecici_artik()))
        self.assertIsNone(self.gelen(0.2))

    def test_sonsuz_boyut_iz_birakmaz(self):
        """AG-15"""
        yolla(self.port, maskot(files=[{"name": "a.bin", "size": math.inf}]), b"x", kapat=True)
        time.sleep(0.3)
        self.assertEqual((self.gecici_artik(), IPLIK_HATA), ([], []))

    def test_yol_disina_cikamaz(self):
        for ad in ("..\\..\\x.txt", "../../x.txt", "C:\\x.txt", "\\\\sunucu\\pay\\x.txt", "a/b.txt", "..", ".", ""):
            with self.subTest(ad=ad):
                self.assertEqual(yolla(self.port, maskot(files=[{"name": ad, "size": 3}]), b"abc"), b"ok\n")
                p = os.path.realpath(self.gelen()["_paths"][0])
                self.assertEqual(os.path.commonpath([p, os.path.realpath(self.klasor)]), os.path.realpath(self.klasor))
                self.assertEqual(os.path.getsize(p), 3)

    def test_dosya_adi_temizlenir(self):
        """AG-14: Windows'un kabul etmediği ad yüzünden dosya reddedilmemeli, "x:y" gizli akışa yazılmamalı."""
        for ad in ("12:30 foto.jpg", "x.txt:gizli", "soru?.pdf", 'a<b>|"*.txt', "satır\nsonu.txt", "u" * 300 + ".txt"):
            with self.subTest(ad=ad[:20]):
                self.assertEqual(yolla(self.port, maskot(files=[{"name": ad, "size": 3}]), b"abc"), b"ok\n")
                p = self.gelen()["_paths"][0]
                self.assertIn(os.path.basename(p), os.listdir(os.path.dirname(p)))    # gizli akış değil, gerçek dosya
                self.assertEqual(os.path.splitext(p)[1], os.path.splitext(ad.replace(":gizli", "_gizli"))[1])
        for ad in ("CON", "con.txt", "NUL.tar.gz", "com1.log", "LPT9", "aux .txt"):
            with self.subTest(ad=ad):
                self.assertEqual(m.safe_name(ad), "_" + ad)
        self.assertEqual([m.safe_name(ad) for ad in ("console.txt", "com.txt")], ["console.txt", "com.txt"])

    def test_emojili_uzun_ad(self):
        """AG-30: Windows'un sınırı 255 harftir ve emoji iki sayılır; 150 emojili ad yüzünden dosya geri çevriliyordu."""
        self.assertEqual(yolla(self.port, maskot(files=[{"name": "😀" * 150 + ".png", "size": 3}]), b"abc"), b"ok\n")
        self.assertTrue(self.gelen()["_paths"][0].endswith("😀.png"))

    def test_ic_alanlar_disaridan_gelemez(self):
        """AG-22: "_home" maskotun döneceği adresi belirler; ağdan gelen mesaj bunu yazamamalı."""
        yolla(self.port, maskot(_home=["10.1.2.3", 80]))
        self.assertNotIn("_home", self.gelen())

    def test_gonderim_hatasinda_sonuc_doner(self):
        """AG-05: "a..b" gibi adres UnicodeError verir; sonuç dönmezse maskot sonsuza dek kaybolur."""
        self.net.send_mascot(("a..b", 5050), maskot(), [], "t1")
        r = self.gelen(3)
        self.assertIsNotNone(r, f"_sent hiç gelmedi: {IPLIK_HATA}")
        self.assertEqual((r["type"], r["ok"]), ("_sent", False))

    def test_beklenmeyen_gonderim_hatasi(self):
        """AG-31: aynı ağdaki yolda ağ dışı bir hata sonucu yutuyor, maskot kayboluyordu."""
        self.net.send_mascot(("127.0.0.1", self.port), {"type": {1}}, [], "t1")      # JSON'a çevrilemez: TypeError
        r = self.gelen(3)
        self.assertIsNotNone(r, f"_sent hiç gelmedi: {IPLIK_HATA}")
        self.assertIs(r["ok"], False)

    def test_not_yazilamazsa_dosya_gelir(self):
        """AG-32: "ok" dendikten sonra kurtarma notu yazılamazsa (disk doldu) inen dosya silinmemeli."""
        asil = m.json.dump

        def dolu(*a, **k):
            raise OSError(28, "No space left on device")
        m.json = types.SimpleNamespace(**{**vars(json), "dump": dolu})
        try:
            self.assertEqual(yolla(self.port, maskot(files=[{"name": "a.txt", "size": 3}]), b"abc"), b"ok\n")
            r = self.gelen()
        finally:
            m.json = json
        self.assertIs(m.json.dump, asil)
        self.assertIsNotNone(r, "alındı denilen maskot ve dosyası kayboldu")
        self.assertTrue(os.path.exists(r["_paths"][0]))

    def test_damla_damla_onay(self):
        """AG-33: "ok" yerine damla damla bayt yollayan, gönderimi en çok 30 sn bekletebilir (16 × 30 sn değil)."""
        kotu = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(kotu.close)

        def damla():
            with contextlib.suppress(OSError):
                c = kotu.accept()[0]
                for _ in range(12):
                    c.sendall(b"x")
                    time.sleep(0.25)
                c.close()
        threading.Thread(target=damla, daemon=True).start()
        asil, t = m.read_line, time.time()
        m.read_line = lambda c, sinir, sn: asil(c, sinir, sn / 60)      # testte 30 sn yerine 0,5 sn
        try:
            self.assertFalse(m.Network.send_direct(kotu.getsockname(), maskot(), []))
        finally:
            m.read_line = asil
        self.assertLess(time.time() - t, 2)

    def test_damla_damla_yanit(self):
        """AG-20: yanıtını damla damla veren kişi, öbür kenarın çevrimiçi bilgisini durdurmamalı."""
        kotu = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(kotu.close)

        def damla():
            with contextlib.suppress(OSError):
                c = kotu.accept()[0]
                while True:
                    c.sendall(b"x")
                    time.sleep(0.3)
        threading.Thread(target=damla, daemon=True).start()
        self.net.peers.update(left=kotu.getsockname(), right=("127.0.0.1", self.port))
        self.assertTrue(bekle(lambda: self.net.online["right"], 6), "sağdaki sağlam kişi hiç yoklanmadı")


# ------------------------------------------------------------------ bütün uygulama (gizli pencere)
class UygulamaTaban(Taban):
    def setUp(self):
        super().setUp()
        self.app = self.root = None
        self.addCleanup(self.kapat)

    def ac(self, **ek):
        self.port = bos_port()
        self.cfg_yol = os.path.join(self.klasor, "config.json")
        cfg = {"port": self.port, "server": "http://127.0.0.1:9", "id": BEN, "token": "t" * 64, "right": "Ali", "left": None,
               "contacts": [{"name": "Ali", "addr": "127.0.0.1:5999"}, {"name": "Ece", "cloud": "ece12345"}],
               "bubble": False, "claude_jump": False, "sounds": False, "autostart": False, **ek}
        with open(self.cfg_yol, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        self.yeniden_ac()
        port_bekle(self.app.port)
        return self.app

    def yeniden_ac(self):
        self.root = m.TkinterDnD.Tk() if m.TkinterDnD else tk.Tk()
        self.root.withdraw()
        self.tkhata = []
        self.root.report_callback_exception = lambda t, v, tb: self.tkhata.append(f"{t.__name__}: {v}")
        self.inen = os.path.join(self.klasor, "inen")
        a = self.app = m.App(self.root, self.cfg_yol, downloads=self.inen, auto_open=False)
        self.yazi = []
        a.toast = lambda mm, metin, ms=0: self.yazi.append(metin)
        # sahneler hızlı oynansın: dosya uçuşu ve yürüyüş anında biter
        a.fly_doc = lambda bas, son, frames, arc, then: then()
        return a

    def kapat(self):
        if self.app and self.app.settings:
            self.app.settings.close()
        if self.root:                            # App açılırken hata vermiş olsa da
            for i in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                self.root.after_cancel(i)
            self.root.destroy()
            self.app = self.root = None
        kapat_dinleyenler()

    def don(self, sn, kosul=lambda: False):
        """Tk döngüsünü koşul sağlanana ya da süre bitene kadar çalıştırır."""
        son = time.time() + sn

        def bak():
            if kosul() or time.time() >= son:
                self.root.quit()
            else:
                self.root.after(10, bak)
        self.root.after(1, bak)
        self.root.mainloop()
        return bool(kosul())

    def dongu_canli(self):
        isaret = []
        self.app.inbox.put({"type": "_call", "fn": lambda: isaret.append(1)})
        return self.don(1.5, lambda: bool(isaret))

    def misafir(self):
        return [x for x in self.app.mascots if not x.is_own]

    def birak(self, yollar, sn=8):
        """Kendi maskotumun başındaki dosyaları klasöre bırakma sahnesi; bittiyse True."""
        o, bitti = self.app.own, []
        o.walk_to = lambda x, then=None: then and then()
        o.busy, o.held = True, list(yollar)
        self.app.to_folder(o, after=lambda: bitti.append(1))
        return self.don(sn, lambda: bool(bitti))

    def gelen_zip(self, icerik, ad="Proje.zip"):
        d = tempfile.mkdtemp(prefix="maskot_")
        p = os.path.join(d, ad)
        with open(p, "wb") as f:
            f.write(icerik)
        m.RECEIVED_FOLDERS.add(p)
        return p


class TestUygulama(UygulamaTaban):
    """Gelen ve giden maskotlar, kişiler."""

    # ---- döngü
    def test_nan_sonsuz_hiz(self):
        """AG-01: kişiden gelen tek bir NaN bütün maskotları kalıcı olarak dondurmamalı."""
        self.ac()
        for alan in ({"vx": math.nan}, {"vx": "NaN"}, {"vy": math.nan}, {"vy": math.inf}, {"vy": -math.inf}):
            with self.subTest(alan=alan):
                self.assertEqual(yolla(self.port, maskot(**alan)), b"ok\n")
                self.don(2, lambda: bool(self.misafir()))
                self.don(0.3)
                canli = self.dongu_canli()
                for x in self.misafir():
                    x.destroy()
                if not canli:
                    self.app.tick()              # sonraki deneme için yeniden başlat
                self.assertTrue(canli, f"tick döngüsü durdu: {self.tkhata}")
                self.assertNotIn("hatası", self.stderr.getvalue())     # döngü hatayı yutup sürse de değer hiç girmemeli

    def test_dongu_istisnadan_sonra_surer(self):
        """AG-02"""
        a = self.ac()
        asil, kez = a.show_progress, []

        def bozuk():
            if not kez:
                kez.append(1)
                raise RuntimeError("deneme")
            asil()
        a.show_progress = bozuk
        self.don(1, lambda: bool(kez))
        self.assertTrue(self.dongu_canli(), "tek bir istisna döngüyü sonsuza dek durdurdu")

    # ---- gelen maskot
    def test_maskot_gelir_ve_evi_dogrudur(self):
        self.ac()
        self.assertEqual(yolla(self.port, maskot(files=[{"name": "a.txt", "size": 3}], hat="tac", color="mavi"), b"abc"), b"ok\n")
        self.assertTrue(self.don(3, lambda: bool(self.misafir())))
        g = self.misafir()[0]
        self.assertEqual((g.home, g.hat, g.color, len(g.files), g.deliver_pending), (("127.0.0.1", 5999), "tac", "mavi", 1, True))

    def test_bozuk_port_hayalet_birakmaz(self):
        """AG-15: "ok" denmiş maskot evsiz (hiç dönemeyen) kalmamalı, dosyası kaybolmamalı."""
        self.ac()
        yolla(self.port, maskot(port=math.inf, files=[{"name": "a.txt", "size": 3}]), b"abc")
        self.don(1.5, lambda: bool(self.misafir()))
        g = self.misafir()
        self.assertEqual([(bool(x.home), len(x.files)) for x in g], [(True, 1)], self.stderr.getvalue())

    def test_bozuk_sapka(self):
        """AG-15"""
        self.ac()
        yolla(self.port, maskot(hat=[]))
        self.assertTrue(self.don(1.5, lambda: bool(self.misafir())), self.stderr.getvalue())

    def test_yarim_emoji_kayitlari_kilitlemez(self):
        """AG-07: dosyaya yazılamayan tek karakter, sonraki bütün ayar kayıtlarını ve mesajları bozmamalı."""
        a = self.ac()
        yolla(self.port, maskot(say="selam \ud83d"))
        self.don(1)
        yolla(self.port, maskot(say="ikinci mesaj"))
        self.don(1.5, lambda: any(x.say_text == "ikinci mesaj" for x in self.misafir()))
        self.assertTrue(any(x.say_text == "ikinci mesaj" for x in self.misafir()), self.stderr.getvalue())
        a.cfg["contacts"].append({"name": "Yeni", "addr": "10.0.0.9:5050"})
        m.save_config(self.cfg_yol, a.cfg)
        with open(self.cfg_yol, encoding="utf-8") as f:
            self.assertIn("Yeni", [c["name"] for c in json.load(f)["contacts"]])

    def test_ayar_kilitliyken_maskot_gelir(self):
        """AG-13: ayar dosyasını o an başka program okuyorsa gelen mesaj kaybolmamalı."""
        self.ac()
        k = ctypes.WinDLL("kernel32")
        k.CreateFileW.restype = ctypes.c_void_p
        k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                  ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k.CreateFileW(self.cfg_yol, 0x80000000, 3, None, 3, 0, None)     # okuma; silme paylaşımı yok
        try:
            yolla(self.port, maskot(say="selam"))
            self.assertTrue(self.don(3, lambda: bool(self.misafir())), self.stderr.getvalue())
        finally:
            k.CloseHandle(h)

    def test_kilit_kalkinca_ayar_yazilir(self):
        """AG-34: yazılamayan ayar, dosya serbest kalınca kendiliğinden yazılmalı (sonraki değişikliği beklemeden)."""
        a = self.ac()
        asil = os.replace
        m.os.replace = lambda *x: (_ for _ in ()).throw(PermissionError("kilitli"))
        try:
            a.cfg["name"] = "Pıtır"
            self.assertFalse(m.save_config(self.cfg_yol, a.cfg))
        finally:
            m.os.replace = asil
        self.assertTrue(self.don(6, lambda: "Pıtır" in open(self.cfg_yol, encoding="utf-8").read()), "hiç yeniden denenmedi")

    # ---- kendi maskotum
    def test_arkadas_kapaninca_maskot_doner(self):
        """AG-03: maskotum arkadaşımdayken onun programı kapanırsa maskotum bir süre sonra eve dönmeli."""
        a = self.ac()
        a.own.hide()
        self.don(0.8)
        asil = time.time
        m.time = types.SimpleNamespace(**{k: getattr(time, k) for k in ("sleep", "strftime", "localtime", "perf_counter")},
                                       time=lambda: asil() + 3600)            # bir saat sonra, arkadaş hâlâ kapalı
        try:
            self.assertTrue(self.don(3, lambda: not a.own.away), "1 saat sonra bile maskot yok")
        finally:
            m.time = time

    def test_ikiz_donunce_asil_dosya_yerinde(self):
        """AG-09: maskot evdeyken ikizi dosyayla dönerse, benim yeni yutturduğum dosya yerinden oynamamalı."""
        a = self.ac()
        benim = self.dosya("benim.xlsx")
        a.own.files = [benim]
        a.own.walk_to = lambda x, then=None: then and then()
        yolla(self.port, maskot(owner=BEN, files=[{"name": "hediye.txt", "size": 3}]), b"abc")
        self.assertTrue(self.don(8, lambda: os.path.exists(os.path.join(self.inen, "hediye.txt"))))
        self.don(0.5)
        self.assertTrue(os.path.exists(benim), f"İndirilenler'e taşınmış: {os.listdir(self.inen)}")
        self.assertEqual(a.own.files, [benim])

    def test_donen_maskotun_mesaji_iletilmistir(self):
        """AG-12: maskot eve döndüyse mesaj gitmiştir; sonradan gelen "teslim alınmadı" bunu değiştirmemeli."""
        a = self.ac()
        mid = a.log_message("out", "Ali", "selam")
        a.own.say_to = {"addr": ("127.0.0.1", 5999), "side": "right", "name": "Ali", "text": "selam", "mid": mid}
        a.own.hide()
        a.pending["t"] = (a.own, "right", 0.3, 12, 0, False)
        a.receive({**maskot(owner=BEN, said=mid, seen=True), "_from": "127.0.0.1", "_sender": "Ali", "_paths": []})
        a.inbox.put({"type": "_sent", "token": "t", "ok": False, "why": "teslim alınmadı"})
        self.don(0.5)
        self.assertIs(a.cfg["msg_log"][-1]["ok"], True)
        self.assertFalse([y for y in self.yazi if "gitmedi" in y])

    def test_gitmedi_denen_mesaj_iletilmisse(self):
        """AG-35: önce "gitmedi" denmiş mesaj söylenip maskot döndüyse (dokunulmamış olsa da) "iletildi" olmalı."""
        a = self.ac()
        for goruldu in (False, True):
            with self.subTest(goruldu=goruldu):
                mid = a.log_message("out", "Ali", "selam", False)
                a.receive({**maskot(owner=BEN, said=mid, seen=goruldu), "_from": "127.0.0.1", "_sender": "Ali", "_paths": []})
                e = a.cfg["msg_log"][-1]
                self.assertEqual((e["ok"], bool(e.get("seen"))), (True, goruldu))

    def test_kaynak_yoksa_dogru_neden(self):
        """AG-23: dosya silinmişse "kişilerinde ekli mi?" denmemeli."""
        a = self.ac()
        a.own.files = [os.path.join(self.klasor, "silinmis.txt")]
        a._launch(a.own, ("127.0.0.1", self.port), "right", 0.5, 10, 0, False)
        self.assertTrue(self.don(5, lambda: bool(self.yazi)))
        self.assertNotIn("kişilerinde ekli", self.yazi[-1])

    # ---- kişiler
    def test_bozuk_adres_otekini_engellemez(self):
        """AG-25"""
        a = self.ac()
        a.cfg["contacts"].insert(0, {"name": "Bozuk", "addr": "x:y"})
        self.assertEqual(yolla(self.port, maskot()), b"ok\n")

    def test_makine_adiyla_kisi(self):
        """AG-25: "ali-pc" gibi makine adıyla eklenen kişinin maskotu da kabul edilmeli."""
        a = self.ac()
        a.cfg["contacts"] = [{"name": "Ali", "addr": f"localhost:{self.port}"}]
        a.apply_peers()
        self.assertTrue(self.don(7, lambda: a.contact_for("127.0.0.1", 5999) == "Ali"))

    def test_kenarda_olmayan_makine_adi(self):
        """AG-36: makine adıyla eklenen kişi sağa/sola atanmamışsa hiç yoklanmaz, IP'si bilinmez: yine de tanınmalı."""
        a = self.ac(right=None)
        a.cfg["contacts"] = [{"name": "Yok", "addr": "olmayan-makine.invalid"}, {"name": "Ali", "addr": "localhost:5050"}]
        a.apply_peers()
        self.assertEqual(a.contact_for("127.0.0.1", 5999), "Ali")
        self.assertIsNone(a.contact_for("10.9.8.7", 5999))

    def test_yavas_ad_cozme(self):
        """AG-36: kapalı PC'lerin adları uzun sürse de gönderen vazgeçmeden yanıt verilmeli (yoksa maskot ikiye çıkar)."""
        a = self.ac(right=None)
        a.cfg["contacts"] = [{"name": f"K{i}", "addr": f"kapali{i}"} for i in range(6)] + [{"name": "Ali", "addr": "ali-pc"}]
        a.apply_peers()
        asil, sorulan, m.LOOKUP_LIMIT = m.socket.gethostbyname_ex, [], 1

        def coz(ad):
            sorulan.append(ad)
            if ad == "ali-pc":
                return ad, [], ["10.1.1.1"]
            time.sleep(1.5)
            raise OSError("bulunamadı")
        m.socket.gethostbyname_ex = coz
        try:
            t = time.time()
            self.assertEqual(a.contact_for("10.1.1.1", 5999), "Ali")
            self.assertIsNone(a.contact_for("10.9.9.9", 5999))
            self.assertLess(time.time() - t, 2)
            time.sleep(1.8)
            sorulan.clear()
            a.contact_for("10.9.9.9", 5999)
            self.assertEqual(sorulan, ["ali-pc"], "bulunamayan ad hemen yeniden soruldu")
        finally:
            m.socket.gethostbyname_ex, m.LOOKUP_LIMIT = asil, 6

    def test_arkadas_listesinde_bozuk_ad(self):
        """AG-37: listedeki tek bir bozuk ad, sonraki kişilerin eklenmesini engellememeli."""
        a = self.ac()
        a.on_cloud_event({"type": "friends", "friends": {"ece12345": "Ece", "x1": 5, "x2": None, "x3": "Can"}, "at": time.time()})
        self.assertLessEqual({"Ece", "Can"}, {c["name"] for c in a.cfg["contacts"]})

    def test_bozuk_arkadas_listesi_kimseyi_silmez(self):
        """AG-10"""
        a = self.ac()
        for liste in (None, ["x"], 5):
            with self.subTest(liste=liste):
                a.inbox.put({"type": "_cloud", "ev": {"type": "friends", "friends": liste, "at": time.time()}})
                self.don(0.3)
                self.assertIn("Ece", [c["name"] for c in a.cfg["contacts"]])

    def test_kod_olustur_arayuzu_dondurmaz(self):
        """AG-16: sunucu yavaşsa pencere (ve bütün maskotlar) donmamalı."""
        a = self.ac()
        a.cloud.request = lambda *x, **k: (time.sleep(1.2), (500, {"error": "yok"}))[1]
        a.open_settings(a.own)
        a.settings.copy = lambda metin: None     # panoya dokunma
        t = time.time()
        a.settings.create_code()
        self.assertLess(time.time() - t, 0.5)
        self.assertTrue(self.don(4, lambda: bool(PENCERE)))


class TestKayit(UygulamaTaban):
    """Dosyaların kaydedilmesi ve ayar dosyası."""

    # ---- kaydetme
    def test_zip_acilir_yol_disina_cikmaz(self):
        self.ac()
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for ad in ("a.txt", "alt/ığ.txt", "../../kacti1.txt", "..\\..\\kacti2.txt", "C:/kacti3.txt"):
                z.writestr(ad, "x")
        self.assertTrue(self.birak([self.gelen_zip(b.getvalue())]))
        proje = os.path.join(self.inen, "Proje")
        self.assertTrue(os.path.exists(os.path.join(proje, "alt", "ığ.txt")))
        self.assertEqual(os.listdir(self.inen), ["Proje"])
        self.assertFalse([f for f in os.listdir(self.klasor) + os.listdir("C:\\") if f.startswith("kacti")])

    def test_acilamayan_zip_sahneyi_kilitlemez(self):
        """AG-08: şifreli zip RuntimeError verir; maskot kilitlenmemeli, dosya zip olarak kaydedilmeli."""
        self.ac()
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("gizli.txt", "x" * 50)
        v = bytearray(b.getvalue())
        v[6] |= 1
        v[v.find(b"PK\x01\x02") + 8] |= 1
        self.assertTrue(self.birak([self.gelen_zip(bytes(v))], 4), f"sahne bitmedi: {self.tkhata}")
        self.assertEqual(os.listdir(self.inen), ["Proje.zip"])

    def test_indirilenler_yoksa_sahne_biter(self):
        """AG-08: İndirilenler çıkarılmış bir diskteyse maskot kilitlenmemeli, kullanıcıya söylenmeli."""
        a = self.ac()
        harf = next(h for h in reversed(string.ascii_uppercase) if not os.path.exists(h + ":\\"))
        a.downloads = harf + ":\\Indirilenler"
        d = tempfile.mkdtemp(prefix="maskot_")
        p = os.path.join(d, "odev.pdf")
        with open(p, "wb") as f:
            f.write(b"x")
        self.assertTrue(self.birak([p], 4), f"sahne bitmedi: {self.tkhata}")
        self.don(0.3)
        self.assertTrue(PENCERE, "kullanıcıya hiçbir şey söylenmedi")
        self.assertTrue(os.path.exists(p))

    def test_teslimden_once_kapanirsa_dosya_kurtarilir(self):
        """AG-04: "ok" denmiş dosya, sahne bitmeden program kapanırsa yeniden açılışta kaydedilmeli."""
        self.ac()
        self.assertEqual(yolla(self.port, maskot(files=[{"name": "odev.pdf", "size": 3}]), b"abc"), b"ok\n", self.stderr.getvalue())
        self.don(2, lambda: bool(self.misafir()))
        self.kapat()
        self.yeniden_ac()
        self.assertTrue(self.don(5, lambda: os.path.exists(os.path.join(self.inen, "odev.pdf"))), "dosya geçici klasörde unutuldu")

    # ---- ayar dosyası
    def test_bozuk_ayarla_acilir(self):
        """AG-24: tek bir bozuk değer programın hiç açılmamasına ya da dinlememesine yol açmamalı."""
        for ek in ({"contacts": ["Veli", {"addr": "1.2.3.4:5050"}, {"name": "Can", "addr": "1.2.3.4:"}, {"name": "Ali", "addr": "127.0.0.1:5999"}],
                    "right": "Can", "hat": [], "size": 7, "server": 5, "msg_log": [{"dir": "in", "t": "dün"}, 5]}, {"port": "abc"}):
            with self.subTest(ek=ek):
                IPLIK_HATA.clear()
                try:
                    a = self.ac(**ek) if "port" not in ek else self._ac_portsuz(ek)
                    if "port" not in ek:
                        a.open_settings(a.own)
                        self.assertEqual(yolla(self.port, maskot()), b"ok\n")     # sağlam kişi çalışmaya devam eder
                    self.assertEqual(IPLIK_HATA, [])
                finally:
                    self.kapat()

    def _ac_portsuz(self, ek):
        varsayilan, m.DEFAULT_PORT = m.DEFAULT_PORT, bos_port()              # 5050'yi (asıl maskotu) rahatsız etme
        try:
            self.ac_yazmadan(ek)
            self.don(0.2)
            return self.app
        finally:
            m.DEFAULT_PORT = varsayilan

    def ac_yazmadan(self, ek):
        self.cfg_yol = os.path.join(self.klasor, "config.json")
        with open(self.cfg_yol, "w", encoding="utf-8") as f:
            json.dump({"server": "http://127.0.0.1:9", "contacts": [{"name": "Ali", "addr": "127.0.0.1:5999"}], "autostart": False,
                       "sounds": False, "claude_jump": False, **ek}, f)
        self.yeniden_ac()

    def test_acilista_kilitli_ayar(self):
        """AG-38: ayar dosyası açılışta bir an kilitliyse program açılmalı; kilit sürerse boş ayarla üstüne yazmamalı."""
        yol, kez = self.dosya("config.json", json.dumps({"contacts": [{"name": "Ali", "addr": "1.2.3.4"}]}).encode()), []

        def ac(y, *a, **k):
            if y == yol and len(kez) < sinir:
                kez.append(1)
                raise PermissionError("kilitli")
            return open(y, *a, **k)
        m.open = ac
        self.addCleanup(lambda: delattr(m, "open"))
        sinir = 1
        self.assertEqual([c["name"] for c in m.load_config(yol)["contacts"]], ["Ali"])
        sinir = 99
        m.time = types.SimpleNamespace(**{**vars(time), "sleep": lambda sn: None})
        try:
            with self.assertRaises(OSError):
                m.load_config(yol)
        finally:
            m.time = time
        with open(yol, encoding="utf-8") as f:
            self.assertIn("Ali", f.read())

    def test_bozuk_ayar_dosyasi_yedeklenir(self):
        yol = self.dosya("config.json", b'{"contacts": [{"na')
        cfg = m.load_config(yol)
        self.assertEqual(cfg["contacts"], [])
        self.assertEqual(len([f for f in os.listdir(self.klasor) if ".bozuk-" in f]), 1)


# ------------------------------------------------------------------ bulut istemcisi
class SahteBulut:
    """Yalnızca HTTP; kural[yol parçası] = işlev(istek) ile davranış bozulur."""
    def __init__(self):
        dis = self
        self.kural, self.istek, self.dosya = {}, [], {}

        class Istek(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def yanit(self, o, kod=200, **baslik):
                b = o if isinstance(o, bytes) else json.dumps(o).encode()
                self.send_response(kod)
                for k, v in {"Content-Length": len(b), **baslik}.items():
                    self.send_header(k, str(v))
                self.end_headers()
                self.wfile.write(b)

            def ham(self, b):
                self.wfile.write(b)
                self.wfile.flush()
                self.close_connection = True
                self.connection.shutdown(socket.SHUT_RDWR)

            def isle(self):
                self.govde = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                dis.istek.append((self.path, self.govde, dict(self.headers)))
                for parca, f in dis.kural.items():
                    if parca in self.path:
                        return f(self)
                if self.path == "/send/begin":
                    return self.yanit({"msgId": "f" * 32})
                if self.path.startswith("/file/"):
                    return self.yanit(dis.dosya.get(self.path, b"abc"))
                self.yanit({"ok": True})
            do_GET = do_POST = do_PUT = isle
        self.sunucu = ThreadingHTTPServer(("127.0.0.1", 0), Istek)
        self.sunucu.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.sunucu.server_port}"
        threading.Thread(target=self.sunucu.serve_forever, daemon=True).start()

    def istenen(self, yol):
        return [json.loads(g) for y, g, _ in self.istek if y == yol]

    def kapat(self):
        self.sunucu.shutdown()
        self.sunucu.server_close()


class TestBulut(Taban):
    def setUp(self):
        super().setUp()
        self.b = SahteBulut()
        self.addCleanup(self.b.kapat)
        self.kutu = queue.Queue()
        self.c = m.Cloud({"server": self.b.url, "id": BEN, "token": "gizli" * 10}, 5999, self.kutu)
        self.c.connected = True

    def al(self, sn=2.0):
        try:
            return self.kutu.get(timeout=sn)
        except queue.Empty:
            return None

    def olay(self, dosyalar=(), mid="1" * 32):
        self.c._event({"type": "mascot", "msgId": mid, "from": "ece12345",
                       "msg": maskot(files=[{"name": a, "size": n} for a, n in dosyalar])})

    def test_gonderim_ve_yaris(self):
        """Teslim bilgisi ("sent"), commit yanıtından ÖNCE gelse de kaybolmaz; dosya aynen gider."""
        icerik = os.urandom(300_000)

        def commit(istek):
            self.c._event({"type": "sent", "msgId": "f" * 32, "ok": True})
            istek.yanit({"ok": True})
        self.b.kural["/send/commit"] = commit
        self.c.send("ece12345", maskot(), [self.dosya("a.bin", icerik)], "t1")
        r = self.al(5)
        self.assertEqual((r["type"], r["token"], r["ok"]), ("_sent", "t1", True))
        self.assertEqual([g for y, g, _ in self.b.istek if y.startswith("/send/file/")], [icerik])

    def test_begin_bozuk_yanit(self):
        """AG-05: yanıt yarıda koparsa ya da beklenmedikse maskot geri sekmeli (sonuç mutlaka dönmeli)."""
        for ad, f in {"yarıda koptu": lambda i: i.ham(b'HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{"msg'),
                      "çöp": lambda i: i.ham(b"SELAM\r\n\r\n"), "boş nesne": lambda i: i.yanit({}), "liste": lambda i: i.yanit([1]),
                      "500 html": lambda i: i.yanit(b"<html>", 500)}.items():
            with self.subTest(ad):
                self.b.kural["/send/begin"] = f
                self.c.send("ece12345", maskot(), [], "t1")
                r = self.al(1.5)
                self.assertIsNotNone(r, f"sonuç hiç dönmedi: {IPLIK_HATA}")
                self.assertFalse(r["ok"])

    def test_yarim_inen_dosya_kabul_edilmez(self):
        """AG-06: 100 baytın 40'ı geldiyse dosya "alındı" sayılmamalı ve gönderene bildirilmeli."""
        for ad, bas in {"Content-Length": b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n",
                        "chunked": b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n28\r\n"}.items():
            with self.subTest(ad):
                self.b.istek.clear()
                self.b.kural["/file/"] = lambda i, bas=bas: i.ham(bas + b"x" * 40)
                self.olay([("rapor.pdf", 100)], mid=hashlib.md5(ad.encode()).hexdigest())
                self.assertTrue(bekle(lambda: self.b.istenen("/ack"), 2), f"gönderene haber verilmedi: {IPLIK_HATA}")
                self.assertIs(self.b.istenen("/ack")[0]["ok"], False)
                self.assertTrue(self.kutu.empty())

    def test_dosyali_maskot_alinir(self):
        self.olay([("..\\..\\a.txt", 3)])
        r = self.al()
        self.assertEqual([os.path.basename(p) for p in r["paths"]], ["a.txt"])

    def test_ic_alanlar_buluttan_da_gelemez(self):
        """AG-22: aynı kural internet yolunda da geçerli."""
        self.c._event({"type": "mascot", "msgId": "3" * 32, "from": "ece12345", "msg": maskot(_home=["10.1.2.3", 80], _paths=["C:/x"])})
        self.assertFalse([k for k in self.al()["ev"]["msg"] if k.startswith("_")])

    def test_ayni_olay_iki_kez(self):
        """AG-19"""
        self.olay([("a.txt", 3)])
        self.olay([("a.txt", 3)])
        self.assertIsNotNone(self.al())
        self.assertIsNone(self.al(0.7), "aynı maskot iki kez teslim edildi")

    def test_ack_tekrar_denenir(self):
        """AG-12: ack kaybolursa gönderen 5 dakika bekleyip "teslim alınmadı" der; tekrar denenmeli."""
        kez = []
        self.b.kural["/ack"] = lambda i: (kez.append(1), i.yanit({}, 200 if len(kez) > 1 else 500))
        self.c.ack("1" * 32, True)
        self.assertTrue(bekle(lambda: len(kez) >= 2, 5))

    def test_dosyasiz_bulut_ziyareti_iz_birakmaz(self):
        """AG-18"""
        self.olay()
        self.assertIsNotNone(self.al())
        self.assertEqual(self.gecici_artik(), [])

    def test_yonlendirme_izlenmez(self):
        """AG-28: sunucu başka yere yönlendirirse gizli anahtar oraya gitmemeli."""
        baska = SahteBulut()
        self.addCleanup(baska.kapat)
        self.b.kural["/pair/create"] = lambda i: i.yanit({}, 302, Location=baska.url.replace("127.0.0.1", "localhost") + "/x")
        self.c.request("POST", "/pair/create", {"name": "x"})
        self.assertEqual([b.get("X-Token") for _, _, b in baska.istek], [])

    def test_bozuk_olay_baglantiyi_dusurmez(self):
        """AG-29"""
        kapandi, gelecek = [], ["{bozuk", "[1]", json.dumps({"type": "paired", "id": "z" * 8, "name": "Can"})]

        class Zaman(Exception):
            pass

        class Ws:
            def recv(self):
                if gelecek:
                    return gelecek.pop(0)
                time.sleep(0.05)
                raise Zaman

            def close(self):
                kapandi.append(1)
            settimeout = send = lambda self, x: None
            getheaders = lambda self: {}
        self.b.kural["/friends"] = lambda i: i.yanit({"friends": {}})
        m.websocket = types.SimpleNamespace(create_connection=lambda *a, **k: Ws(), WebSocketTimeoutException=Zaman)
        eski = sys.modules.get("websocket")
        sys.modules["websocket"] = m.websocket          # kitaplığı kullanırken içe aktaran sürümler için
        try:
            m.Cloud({"server": self.b.url, "id": BEN, "token": "t" * 64}, 5999, self.kutu)
            self.assertTrue(bekle(lambda: any(e.get("ev", {}).get("type") == "paired" for e in list(self.kutu.queue)), 1.5),
                            "bozuk olaydan sonraki geçerli olay kayboldu")
            self.assertEqual(kapandi, [])
        finally:
            m.websocket = None
            if eski:
                sys.modules["websocket"] = eski
            else:
                del sys.modules["websocket"]


# ------------------------------------------------------------------ dosya ve sürüm yardımcıları
class TestYardimcilar(Taban):
    def test_eski_tarihli_dosya_paketlenir(self):
        """AG-17: 1980 öncesi / 2107 sonrası tarihli tek dosya bütün klasörü engellememeli."""
        for ad, zaman in (("1970", 0), ("2109", 4.4e9)):
            with self.subTest(ad):
                k = os.path.join(self.klasor, ad)
                os.mkdir(k)
                p = self.dosya(os.path.join(ad, "a.jpg"))
                os.utime(p, (zaman, zaman))
                with zipfile.ZipFile(m.zip_folder(k)) as z:
                    self.assertEqual(z.namelist(), ["a.jpg"])

    def test_gecici_klasor_kalmaz(self):
        """AG-18"""
        k = os.path.join(self.klasor, "k")
        os.mkdir(k)
        m.forget_made([m.zip_folder(k), m.text_to_file("merhaba")])
        self.assertEqual(self.gecici_artik(), [])

    def test_kullanicinin_dosyasi_silinmez(self):
        p = self.dosya("benim.txt")
        m.forget_made([p])
        self.assertTrue(os.path.exists(p))

    def test_yalnizca_web_adresi_acilir(self):
        for adres, acilir in (("https://x.com/a?b=1", True), ("file:///C:/Windows/System32/calc.exe", False), ("javascript:1", False),
                              ("\\\\sunucu\\pay", False), ('https://x.com" & calc', False)):
            with self.subTest(adres):
                p = self.dosya("a.url", f"[InternetShortcut]\nURL={adres}\n".encode())
                self.assertEqual(m.url_of(p), adres if acilir else None)

    def test_surum_karsilastirma(self):
        """AG-26: "0.8.8-1" ve "0.8.8.0" 0.8.8'den yeni sayılmamalı."""
        t = m.version_tuple
        self.assertTrue(t("0.8.9") > t("0.8.8") and t("v0.10") > t("0.9") and not t("") > t("0.1"))
        self.assertFalse(t("0.8.8-1") > t("0.8.8") or t("0.8.8.0") > t("0.8.8"))

    def test_exe_olmayan_guncelleme(self):
        """AG-26: boyutu tutsa da exe olmayan indirme kurulmamalı; yarım indirme zaten reddedilir."""
        b = SahteBulut()
        self.addCleanup(b.kapat)
        hedef = os.path.join(self.klasor, "Maskot.exe.new")
        b.kural["/x"] = lambda i: i.yanit(b"MZ" + b"x" * 98)
        m.download(b.url + "/x", hedef, 100)
        with self.assertRaises(OSError):
            m.download(b.url + "/x", hedef, 101)
        b.kural["/x"] = lambda i: i.yanit(b"<html>" + b"x" * 94)
        with self.assertRaises(OSError):
            m.download(b.url + "/x", hedef, 100)

    def test_tek_kopya(self):
        yol = os.path.join(self.klasor, "config.json")
        self.assertTrue(m.single_instance(yol))
        self.assertFalse(m.single_instance(yol.upper()))
        self.assertTrue(m.single_instance(yol + "2"))

    def test_calistirilabilir_isaretlenir(self):
        """AG-27: gelen .exe'de Windows'un "internetten geldi" işareti olmalı (SmartScreen uyarsın)."""
        inen = os.path.join(self.klasor, "inen")
        a = types.SimpleNamespace(downloads=inen, root=None)
        for ad in ("save_files", "unpack"):
            if hasattr(m.App, ad):
                setattr(a, ad, types.MethodType(getattr(m.App, ad), a))
        yol = a.save_files([self.dosya("kur.exe", b"MZ")])[0][0]
        self.assertTrue(os.path.exists(yol + ":Zone.Identifier"))

    def kaydet(self, *yollar):
        """Dosyaları gerçek save_files ile kaydeder; "internetten geldi" işareti olanların adları."""
        a = types.SimpleNamespace(downloads=os.path.join(self.klasor, "inen"))
        saved, failed = m.App.save_files(a, yollar)
        self.assertEqual(failed, [])
        tum = [os.path.join(b, f) for s in saved for b, _, fs in os.walk(s) for f in fs] + [s for s in saved if os.path.isfile(s)]
        return {os.path.basename(p) for p in tum if os.path.exists(p + ":Zone.Identifier")}

    def test_klasordeki_program_da_isaretlenir(self):
        """AG-27: klasörle gelen program da işaretlenmeli."""
        z = os.path.join(self.klasor, "Oyun.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("oku.txt", "x")
            f.writestr("alt/kur.exe", "MZ")
        m.RECEIVED_FOLDERS.add(z)
        self.assertEqual(self.kaydet(z), {"kur.exe"})

    def test_arsiv_ve_kisayol_isaretlenir(self):
        """AG-39: arşiv işaretlenmezse içinden çıkan program da uyarısız açılır; web dışı .url program çalıştırabilir."""
        bozuk = self.dosya("Klasör.zip", b"PK bozuk")
        m.RECEIVED_FOLDERS.add(bozuk)                          # açılamayan klasör: zip olarak kaydedilir
        self.assertEqual(self.kaydet(
            self.dosya("oyun.zip"), self.dosya("oyun.RAR"), self.dosya("a.py"), self.dosya("b.msp"), self.dosya("foto.jpg"),
            self.dosya("kotu.url", b"[InternetShortcut]\nURL=file:///C:/x.exe\n"), bozuk,
            self.dosya("site.url", b"[InternetShortcut]\nURL=https://x.com/\n")),
            {"oyun.zip", "oyun.RAR", "a.py", "b.msp", "kotu.url", "Klasör.zip"})


def yan_yana():
    """Testlerin çoğu bekleyerek geçer: dört süreçte yan yana çalıştırınca toplam süre üçte bire iner."""
    basla = time.time()
    surec = [subprocess.Popen([sys.executable, os.path.abspath(__file__), *siniflar], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env={**os.environ, "MASKOT_AG_PARCA": str(i)})
             for i, siniflar in enumerate(PARCALAR)]
    for p in surec:
        print(p.communicate()[0].decode("utf-8", "replace"))
    kalan = [" ".join(s) for p, s in zip(surec, PARCALAR) if p.returncode]
    print("KALAN VAR: " + ", ".join(kalan) if kalan else "HEPSİ GEÇTİ", f"({time.time() - basla:.0f} sn)")
    return bool(kalan)


if __name__ == "__main__":
    for akis in (sys.stdout, sys.stderr):
        akis.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) == 1:
        sys.exit(yan_yana())
    unittest.main(warnings="ignore")
