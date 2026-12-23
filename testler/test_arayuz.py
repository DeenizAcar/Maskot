"""
Maskot (PC) arayüz, sahne ve davranış testleri.

    py -m unittest testler.test_arayuz -v            # repodaki maskot.py
    set MASKOT_KAYNAK=C:\\yol\\baska_maskot.py        # başka bir kopyayı sınamak için

Ek paket gerektirmez, ağa çıkmaz, %APPDATA%\\AgMaskotu'na dokunmaz: her test geçici klasörde kendi ayarıyla
açılır; sahte monitörler ekranın çok dışındadır (pencereler görünmez), zaman ve root.after sanaldır.

Testler DOĞRU davranışı bekler. Rapor: docs/raporlar/hata-listesi.md. Sınıf → bulgu:
    AltF4               UI-01  maskota tıklayıp Alt+F4: pencere yok oluyor, döngü ölüyor
    BozukMesaj          UI-02  tek hata/bozuk mesaj döngüyü öldürüyor, hayalet misafir kalıyor
    TakilanTeslimat     UI-03  yükseklik farkı / sökülen monitör: iki maskot sonsuza dek takılı
    AsilDosya           UI-04  kullanıcının asıl dosyası İndirilenler'e taşınıyor
    YuksekDpi           UI-05  %125/%150'de Ayarlar kesiliyor
    TeslimatVeMesaj     UI-06  inmek üzereyken mesaj: gelen dosya kayboluyor
    KenarSeridi         UI-07  şerit sağ üst köşedeki X'e tıklamayı yutuyor
    CiftTik             UI-08  çift tık ayarları açmıyor
    GeriSekenMesaj      UI-09, UI-10  metin kutuda değil ama "kutuda" diyor; yanlış "iletildi"
    CikisVeOnay         UI-11, UI-12, UI-15  çıkışta kaydedilmemiş uyarısı, "Geri ver" onayı, yanlış kişi silme
    Donma               UI-13, UI-22  sunucu yavaşken pencere donuyor; ağ hatası uyarısı döngüyü durduruyor
    TamEkran            UI-14, UI-25  tam ekranda misafir/yazı/uçan dosya görünüyor; sürükleme takılı kalıyor
    Adresler            UI-16  geçersiz adres kabul ediliyor, bozuk adres maskotu kaybettiriyor
    Agiz                UI-17, UI-19, UI-26  ağız açık kalıyor, yoldayken yutulan kayboluyor, dosyadan kaçıyor
    Baloncuk            UI-18, UI-24  üst üste binen / ekrandan taşan baloncuk, her karede öne alma
    ClaudeYazisi        UI-20  aynı yazıya yeniden zıplama, ekranın üstünden taşma
    Birikme             UI-21, UI-27  bağlantı etiketleri ve geçici klasörler birikiyor
    Klavye              UI-23  düğmelere klavyeyle ulaşılamıyor
    YenidenEslesme      UI-28  silinip kaydedilmeden yeniden eşleşen kişi kaybediliyor
    Saglam              bulgu değil: çalışan davranışlar bozulmasın diye
"""
import ctypes
import heapq
import importlib.util
import itertools
import json
import os
import shutil
import tempfile
import time as gercek_zaman
import tkinter as tk
import traceback
import types
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KAYNAK = os.environ.get("MASKOT_KAYNAK") or os.path.join(KOK, "maskot.py")
X0 = 12000                                  # sahte monitörlerin sol kenarı (gerçek ekranın çok dışında)
TEK = [(X0, 0, X0 + 1920, 1040)]
ALI = {"name": "Ali", "addr": "127.0.0.1:5699"}
VELI = {"name": "Veli", "addr": "127.0.0.1:5698"}


_KOK = None                                 # tek Tk kökü bütün testlerde kullanılır (her biri 3 sn sürebiliyor)


def olay(x=0, y=0, **ek):
    return types.SimpleNamespace(x_root=x, y_root=y, x=0, y=0, action="copy", **ek)


class SahteAg:
    """Network yerine: hiç soket açmaz, gönderilenleri biriktirir."""
    def __init__(self, port, inbox, kabul):
        self.port, self.inbox = port, inbox
        self.peers = {"left": None, "right": None}
        self.online = {"left": False, "right": False}
        self.peer_version, self.giden = {}, []

    def send_mascot(self, addr, msg, paths, token):
        self.giden.append((addr, msg, paths, token))


class Temel(unittest.TestCase):
    def ac(self, monitorler=TEK, olcek=None, ciz=False, **ayar):
        spec = importlib.util.spec_from_file_location("maskot_sinama", KAYNAK)
        M = self.M = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(M)
        self.klasor = tempfile.mkdtemp(prefix="arayuz_test_")
        self.addCleanup(shutil.rmtree, self.klasor, True)
        self.indirilen = os.path.join(self.klasor, "indirilenler")
        cfg = {"port": 5690, "server": "http://127.0.0.1:9", "id": "ben" + "0" * 29, "token": "x" * 64,
               "contacts": [dict(ALI)], "right": "Ali", "left": None, "bubble": False, "claude_jump": False,
               "sounds": False, "autostart": False}
        cfg.update(ayar)
        yol = os.path.join(self.klasor, "config.json")
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(cfg, f)

        # dışa dönük her şey taklit
        self.monitorler, self.tam_ekran = list(monitorler), False
        self.sorulan, self.cevap, self.uyarilar, self.hatalar = [], True, [], []
        M.monitors = lambda: sorted(self.monitorler)
        M.work_area = lambda: self.monitorler[-1]
        M.fullscreen_active = lambda: self.tam_ekran
        M.set_autostart = lambda on: None
        M.play_sound = lambda ad: None
        M.fetch_latest_release = lambda: (_ for _ in ()).throw(OSError("kapalı"))
        M.CLAUDE_OCR, M.websocket, M.TkinterDnD = False, None, None
        self.asil_gonder = M.Network.send_direct
        M.Network = SahteAg
        os_kopya = types.ModuleType("os_kopya")
        os_kopya.__dict__.update(os.__dict__)
        os_kopya.startfile = lambda p: None
        M.os = os_kopya
        M.subprocess = types.SimpleNamespace(Popen=lambda *a, **k: None)
        M.messagebox = types.SimpleNamespace(**{ad: (lambda *a, **k: self.uyarilar.append(a))
                                                for ad in ("showinfo", "showerror", "showwarning")})
        self.asil_ask = M.ask

        def sor(parent, baslik, yazi, evet, hayir):
            self.sorulan.append(yazi)
            return self.cevap(yazi) if callable(self.cevap) else self.cevap
        M.ask = sor
        if not ciz:
            M.Mascot.draw = lambda m: None

        # sanal saat
        self.simdi, self.kuyruk, self.iptal, self.sira = 1_790_000_000.0, [], set(), itertools.count()
        saat = types.ModuleType("saat")
        saat.__dict__.update(gercek_zaman.__dict__)
        saat.time = saat.monotonic = saat.perf_counter = lambda: self.simdi
        M.time = saat
        global _KOK
        if _KOK is None:
            _KOK = tk.Tk()
            _KOK.withdraw()
        kok = self.kok = _KOK
        kok.tk.call("tk", "scaling", (olcek or 1) * 96 / 72)
        kok.report_callback_exception = lambda *e: self.hatalar.append("".join(traceback.format_exception(*e)))
        kok.after = self.sonra
        kok.after_cancel = self.iptal.add
        self.addCleanup(self.kapat)
        self.app = M.App(kok, yol, downloads=self.indirilen, auto_open=False)
        self.own = self.app.own
        kok.update()
        return self.app

    def kapat(self):
        for w in list(self.kok.winfo_children()):
            w.destroy()
        for ad in ("after", "after_cancel", "report_callback_exception", "destroy"):
            self.kok.__dict__.pop(ad, None)

    def sonra(self, ms, fn=None, *args):
        n = next(self.sira)
        heapq.heappush(self.kuyruk, (self.simdi + max(0, ms) / 1000, n, fn, args))
        return n

    def ilerle(self, sn, dek=None):
        """Sanal zamanı ilerletir; dek() doğru olunca durur."""
        son = self.simdi + sn
        while self.kuyruk and self.kuyruk[0][0] <= son:
            t, n, fn, args = heapq.heappop(self.kuyruk)
            self.simdi = max(self.simdi, t)
            if n in self.iptal:
                continue
            try:
                fn(*args)
            except Exception:
                self.hatalar.append(traceback.format_exc())
            if dek and dek():
                self.kok.update()
                return True
        self.simdi = son
        self.kok.update()
        return False

    def canli(self):
        """Ana döngü hatasız dönüyor mu: maskotun yerçekimi işlemeli ve ağ kuyruğu okunmalı."""
        hata, o = len(self.hatalar), self.own
        o.away = o.busy = o.dragging = False
        o.x, o.y, o.vy = X0 + 700, 900, 0
        self.app.inbox.put({"type": "_yok"})
        self.ilerle(1.5)
        return self.app.inbox.empty() and o.y > 950 and len(self.hatalar) == hata

    def dosya(self, ad="a.txt", gelen=False):
        """gelen=True: arkadaştan gelmiş gibi maskot_ geçici klasöründe; değilse kullanıcının kendi dosyası."""
        d = tempfile.mkdtemp(prefix="maskot_") if gelen else os.path.join(self.klasor, "masaustu")
        if gelen:
            self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(d, exist_ok=True)
        yol = os.path.join(d, ad)
        with open(yol, "w", encoding="utf-8") as f:
            f.write("içerik")
        return yol

    def gelsin(self, **alan):
        m = {"type": "mascot", "owner": f"misafir{next(self.sira)}", "port": 5699, "y": .9, "vx": 8, "vy": 0,
             "_from": "127.0.0.1", "_sender": "Ali", "_paths": []}
        m.update(alan)
        self.app.inbox.put(m)

    def birak(self, m, yol):
        m.on_drop(olay(m.x, m.y, data=yol.replace("\\", "/")))

    def ayarlar(self, **ek):
        self.app.open_settings(self.own, **ek)
        self.kok.update()
        return self.app.settings

    def misafirler(self):
        return [m for m in self.app.mascots if not m.is_own]

    def inenler(self):
        return sorted(os.listdir(self.indirilen)) if os.path.isdir(self.indirilen) else []

    def gorunen(self, w):
        return bool(w.winfo_exists()) and w.state() == "normal"


class AltF4(Temel):
    def wm_close(self, w):
        """Alt+F4'ün pencereye yolladığı iletinin aynısı (yalnızca kendi penceremize)."""
        u = ctypes.WinDLL("user32")
        u.GetAncestor.restype = ctypes.c_void_p
        w.update()
        u.PostMessageW(ctypes.c_void_p(u.GetAncestor(ctypes.c_void_p(w.winfo_id()), 2)), 0x10, None, None)
        for _ in range(4):
            self.kok.update()

    def test_maskot_penceresi(self):
        self.ac()
        self.cevap = False                                   # "Programdan çıkmak istiyor musunuz?" → Vazgeç
        self.wm_close(self.own.win)
        self.ilerle(.1)
        self.assertTrue(self.own.win.winfo_exists(), "Alt+F4 maskotu sormadan yok etti")
        self.assertTrue(any("çıkmak" in s for s in self.sorulan), "çıkış onayı sorulmadı")
        self.assertTrue(self.canli())

    def test_yakalama_penceresi(self):
        self.ac()
        self.cevap = False
        self.own.y = 300
        self.ilerle(.1)
        self.wm_close(getattr(self.own, "hit", self.own.win))  # yeni çizimde ayrı yakalama penceresi yok
        self.assertTrue(self.canli(), "yakalama penceresi kapanınca ana döngü öldü")

    def test_kenar_seridi(self):
        self.ac()
        self.cevap = False
        self.wm_close(self.app.portals["right"][0])
        self.app.net.online["right"] = True
        self.assertTrue(self.canli(), "şerit kapanınca ana döngü öldü")

    def test_yeni_proje_baloncugu(self):
        self.ac()
        self.app.open_bubble(auto=False)
        self.wm_close(self.app.bubble.win)
        self.assertTrue(self.canli(), "baloncuk Alt+F4 ile kapanınca ana döngü öldü")

    def test_mesaj_baloncugu(self):
        self.ac()
        self.gelsin(say="selam")
        self.assertTrue(self.ilerle(8, dek=lambda: any(m.say_bubble for m in self.app.mascots)))
        m = self.misafirler()[0]
        self.wm_close(m.say_bubble.win)
        self.assertTrue(self.canli(), "mesaj baloncuğu Alt+F4 ile kapanınca ana döngü öldü")


class BozukMesaj(Temel):
    def test_tek_hata_donguyu_durdurmaz(self):
        self.ac()
        asil = self.own.update

        def bozuk(*a):
            self.own.update = asil
            raise RuntimeError("bir kerelik")
        self.own.update = bozuk
        self.ilerle(.2)
        self.assertTrue(self.canli())

    def dene(self, ciz=False, **alan):
        self.ac(ciz=ciz)
        pencere = len(self.kok.winfo_children())
        self.app.net.online.update(left=True, right=True)
        self.gelsin(**alan)
        self.ilerle(60)                                      # misafir gelir, 10 sn durur, evine uçar
        for *_, token in list(self.app.net.giden):
            self.app.inbox.put({"type": "_sent", "token": token, "ok": True})
        self.ilerle(1)
        self.assertFalse(self.hatalar, self.hatalar[:1])
        self.assertTrue(self.canli(), "ana döngü öldü")
        self.assertEqual(self.misafirler(), [], "misafir evine dönemedi")
        self.assertLessEqual(len(self.kok.winfo_children()), pencere, "sahipsiz (hayalet) pencere kaldı")
        self.M.save_config(self.app.cfg_path, self.app.cfg)  # ayar dosyası hâlâ yazılabiliyor mu

    def test_renk_sonunda_satir_sonu(self):
        self.dene(ciz=True, color="#d97757\n")

    def test_sayi_degil(self):
        self.dene(vx=float("nan"), y=float("nan"))

    def test_sonsuz(self):
        self.dene(vy=float("inf"))

    def test_port_sonsuz(self):
        self.dene(port=float("inf"))

    def test_aksesuar_liste(self):
        self.dene(hat=["silindir"])

    def test_yarim_emoji(self):
        self.dene(say="selam \ud83d", mname="ad \ud83d")


class TakilanTeslimat(Temel):
    IKI = [(X0, 0, X0 + 1920, 1040), (X0 + 1920, 0, X0 + 3840, 1040)]

    def bitti_mi(self):
        self.assertEqual(self.inenler(), ["gelen.txt"], "dosya hiç kaydedilmedi")
        self.assertFalse(self.own.busy, "maskot sonsuza dek meşgul: tutulamıyor, mesaj gönderemiyor")

    def test_monitorler_arasi_basamak(self):
        """Sol ekran 300 px daha yüksekte bitiyor: alttaki maskot çıkamıyor."""
        self.ac(monitorler=[(X0, 0, X0 + 1920, 740), (X0 + 1920, 0, X0 + 3840, 1040)], left="Ali", right=None)
        self.own.x, self.own.y = X0 + 2900, 1000
        self.gelsin(_paths=[self.dosya("gelen.txt", gelen=True)])
        self.ilerle(90)
        self.bitti_mi()

    def test_bulusurken_monitor_sokulur(self):
        self.ac(monitorler=self.IKI)
        self.own.x = X0 + 2600
        self.gelsin(_paths=[self.dosya("gelen.txt", gelen=True)])
        self.assertTrue(self.ilerle(20, dek=lambda: self.own.target_x is not None))
        self.monitorler = self.IKI[:1]
        self.app.watch_monitors()                             # program bunu en geç birkaç saniyede fark ediyor
        self.ilerle(90)
        self.bitti_mi()


class AsilDosya(Temel):
    def kontrol(self, yol):
        self.assertTrue(os.path.exists(yol), "kullanıcının asıl dosyası yerinden taşındı")
        self.assertIn("gelen.txt", self.inenler(), "gelen dosya kaydedilmedi")

    def test_inen_misafire_dosya_birakmak(self):
        self.ac()
        self.gelsin(y=.1, _paths=[self.dosya("gelen.txt", gelen=True)])
        self.ilerle(1)
        asil = self.dosya("onemli.txt")
        self.birak(self.misafirler()[0], asil)
        self.ilerle(60)
        self.kontrol(asil)

    def test_donen_maskotuma_dosya_birakmak(self):
        self.ac()
        self.own.hide()
        self.gelsin(owner=self.app.cfg["id"], y=.1, _paths=[self.dosya("gelen.txt", gelen=True)])
        self.ilerle(1)
        asil = self.dosya("onemli.txt")
        self.birak(self.own, asil)
        self.ilerle(60)
        self.kontrol(asil)
        self.assertEqual([os.path.normpath(f) for f in self.own.files], [asil], "yutulan dosya gönderilmek üzere ağzında kalmalı")


class YuksekDpi(Temel):
    def sigar(self, olcek):
        self.ac(olcek=olcek, name="Pıtırcık", colors=[f"#{i * 20:02x}ff78" for i in range(12)])
        self.own.files = [self.dosya("Çok uzun adlı bir sunum dosyası son hali (3).pptx")]
        s = self.ayarlar()
        s.win.geometry(f"+{X0}+0")
        for ad in s.TABS:
            s.show(ad)
            self.kok.update()
            sayfa = s.pages[ad]
            with self.subTest(sekme=ad):
                self.assertLessEqual(sayfa.winfo_reqheight(), s.content.winfo_height(), "altı kesiliyor")
                self.assertLessEqual(sayfa.winfo_reqwidth(), s.content.winfo_width() + 10, "sağı kesiliyor")

    def test_100(self):
        self.sigar(1.0)

    def test_125(self):
        self.sigar(1.25)

    def test_150(self):
        self.sigar(1.5)


class TeslimatVeMesaj(Temel):
    def test_inmek_uzereyken_mesaj(self):
        self.ac()
        self.app.net.online["right"] = True
        self.own.hide()
        self.gelsin(owner=self.app.cfg["id"], y=.8, _paths=[self.dosya("gelen.txt", gelen=True)])
        self.assertTrue(self.ilerle(5, dek=lambda: not self.own.away and self.own.y > 975))
        self.assertTrue(self.own.deliver_pending)
        self.app.send_message("Ali", "selam")
        self.ilerle(10)
        for *_, token in list(self.app.net.giden):
            self.app.inbox.put({"type": "_sent", "token": token, "ok": True})
            self.gelsin(owner=self.app.cfg["id"])
        self.ilerle(40)
        self.assertFalse(self.own.held, "dosya maskotun başında takılı kaldı")
        self.assertEqual(self.inenler(), ["gelen.txt"], "arkadaşın gönderdiği dosya kayboldu")


class KenarSeridi(Temel):
    def test_kose_bos(self):
        """Büyütülmüş pencerenin X düğmesi sağ üst köşededir; şerit oradaki tıklamayı almamalı."""
        self.ac()
        w = self.app.portals["right"][0]
        w.update()
        self.assertGreaterEqual(w.winfo_rooty(), 30, "şerit sağ üst köşeyi kapatıyor")


class CiftTik(Temel):
    def test_ikinci_basis_yakalama_penceresine_duser(self):
        self.ac()
        o = self.own
        self.ilerle(1)
        o.walk_dir = o.vx = 0
        o.next_idle = self.simdi + 99
        x, y = int(o.x + 27), int(o.y + 20)

        def bas(w, tur, t):
            w.event_generate(tur, rootx=x, rooty=y, x=x - w.winfo_rootx(), y=y - w.winfo_rooty(), time=t, button=1)
            self.kok.update()
        bas(o.canvas, "<ButtonPress>", 1000)
        bas(o.canvas, "<ButtonRelease>", 1060)
        self.ilerle(.2)
        w = getattr(o, "hit", o.canvas)                       # ilk tıkta zıpladı: imlecin altında artık bu pencere var
        bas(w, "<ButtonPress>", 1260)
        bas(w, "<ButtonRelease>", 1320)
        self.assertIsNotNone(self.app.settings, "çift tık ayarları açmadı")
        self.assertFalse(o.dragging)


class GeriSekenMesaj(Temel):
    def hazirla(self, **ek):
        self.ac(contacts=[dict(ALI), dict(VELI)], **ek)
        s = self.ayarlar(tab="Mesaj")
        s.to_var.set("Ali")
        return s

    def test_kutu_bosken_geri_konur(self):
        s = self.hazirla()
        s.msg_text.insert("1.0", "birinci")
        s.send_msg()
        self.ilerle(12)
        self.assertEqual(s.draft(), "birinci")

    def test_kutu_doluyken_dogru_soyler(self):
        s = self.hazirla()
        s.msg_text.insert("1.0", "birinci")
        s.send_msg()
        s.msg_text.insert("1.0", "ikinci taslak")
        self.ilerle(12)
        self.assertIn("ikinci taslak", s.draft())
        if "birinci" not in s.draft():
            self.assertNotIn("kutuda duruyor", s.msg_status.cget("text"), "mesaj kutuda değil ama öyle diyor")

    def test_yanlis_kisiye_gitmesin(self):
        s = self.hazirla()
        s.msg_text.insert("1.0", "Ali'ye özel")
        s.send_msg()
        s.to_var.set("Veli")
        self.ilerle(12)
        if s.draft():
            self.assertEqual(s.to_var.get(), "Ali", "Ali'ye yazılan metin 'Kime: Veli' iken kutuya kondu")

    def test_ayarlar_kapaliyken(self):
        self.ac()
        self.app.send_message("Ali", "kapalıyken yazılan")
        self.ilerle(12)
        self.assertEqual(self.ayarlar(tab="Mesaj").draft(), "kapalıyken yazılan")

    def test_yanlis_iletildi(self):
        s = self.hazirla(msg_log=[{"id": "e", "dir": "out", "who": "Ali", "text": "eski", "t": 1, "ok": True}])
        s.to_var.set("Veli")
        s.msg_text.insert("1.0", "yeni")
        s.send_msg()
        self.app.log_message("in", "Ali", "naber", True)      # yeni mesaj yoldayken Ali'den mesaj geldi
        self.assertNotIn("iletildi", s.msg_status.cget("text"))


class CikisVeOnay(Temel):
    def test_cikista_kaydedilmemis(self):
        self.ac()
        s = self.ayarlar()
        s.name_var.set("Yeni ad")
        self.kok.destroy = lambda: self.uyarilar.append("KAPANDI")
        self.cevap = lambda yazi: "Kaydetmeden" not in yazi
        self.app.quit()
        self.assertIn("Kaydetmeden çıkılsın mı?", self.sorulan)
        self.assertNotIn("KAPANDI", self.uyarilar)

    def test_geri_ver_onay_sorar(self):
        self.ac()
        self.own.files = [self.dosya()]
        s = self.ayarlar()
        self.cevap = False
        s.give_back()
        self.assertTrue(self.sorulan, "onay sorulmadı")
        self.assertEqual(len(self.own.files), 1)

    def test_misafirin_dosyasi_kaybolmaz(self):
        self.ac()
        self.gelsin(y=.05, _paths=[self.dosya("gelen.txt", gelen=True)])
        self.ilerle(1.5)
        self.app.open_settings(self.misafirler()[0])
        self.app.settings.give_back()
        self.ilerle(40)
        self.assertEqual(self.inenler(), ["gelen.txt"], "arkadaşın dosyası geçici klasörde kayboldu")

    def test_onay_acikken_liste_degisirse(self):
        self.ac(contacts=[{"name": "Zeynep", "cloud": "c1"}, dict(ALI), dict(VELI)])
        s = self.ayarlar()
        s.listbox.selection_set(1)                            # Ali
        self.cevap = lambda yazi: (self.app.on_cloud_event({"type": "unpaired", "id": "c1"}), True)[1]
        s.delete()
        self.assertEqual([c["name"] for c in s.contacts], ["Veli"], "Ali yerine başka kişi silindi")


class Donma(Temel):
    def test_kod_olustur_pencereyi_dondurmaz(self):
        self.ac()
        s = self.ayarlar()
        self.app.cloud.request = lambda *a, **k: (gercek_zaman.sleep(.8), (200, {"code": "mavi-kedi-42"}))[1]
        t = gercek_zaman.monotonic()
        s.create_code()
        sure = gercek_zaman.monotonic() - t
        self.assertLess(sure, .4, "sunucu yanıt verene kadar bütün pencereler dondu (gerçekte 20 sn'ye kadar)")
        for _ in range(30):
            gercek_zaman.sleep(.05)
            self.ilerle(.1)
            if self.uyarilar:
                break
        self.assertIn("mavi-kedi-42", str(self.uyarilar))

    def test_ag_hatasi_donguyu_durdurmaz(self):
        self.ac()
        kare = []

        def pencere(*a, **k):                                 # uyarı açıkken 1 sn geçiyor
            once = self.own.frame
            self.ilerle(1)
            kare.append(self.own.frame - once)
        self.M.messagebox.showerror = pencere
        self.app.inbox.put({"type": "_error", "text": "Port açılamadı"})
        self.ilerle(.2)
        self.assertTrue(kare and kare[0] > 10, "uyarı açıkken maskot dondu")


class TamEkran(Temel):
    def test_gelen_misafir_gorunmez(self):
        self.ac()
        self.tam_ekran = True
        self.ilerle(1)
        self.gelsin()
        self.ilerle(1)
        m = self.misafirler()[0]
        self.assertFalse(self.gorunen(m.win), "misafir oyunun/filmin üstünde göründü")
        self.tam_ekran = False
        self.ilerle(1)
        self.assertTrue(self.gorunen(m.win))

    def test_yazi_ve_ucan_dosya_gizlenir(self):
        self.ac()
        var = set(self.kok.winfo_children())
        self.app.toast(self.own, "yazı", 8000)
        self.app.fly_doc((X0, 300), (X0 + 900, 300), 300, 10, lambda: None)
        yeni = [w for w in self.kok.winfo_children() if w not in var]
        self.assertEqual(len(yeni), 2)
        self.tam_ekran = True
        self.ilerle(1)
        self.assertFalse([w for w in yeni if self.gorunen(w)], "tam ekranda ekranda kaldı")

    def test_surukleme_takili_kalmaz(self):
        self.ac()
        o = self.own
        o.on_press(olay(o.x + 5, o.y + 5))
        o.on_drag(olay(o.x + 5, 300))
        self.tam_ekran = True                                 # pencere gizlendi: bırakma olayı hiç gelmez
        self.ilerle(1)
        self.tam_ekran = False
        self.ilerle(10)
        self.assertFalse(o.dragging, "maskot havada asılı kaldı")

    def test_uzaktaki_maskot_geri_gelmez(self):
        self.ac()
        self.app.net.online["right"] = True
        self.app.send_away(self.own, "right")
        self.tam_ekran = True
        self.ilerle(1)
        self.tam_ekran = False
        self.ilerle(1)
        self.assertFalse(self.gorunen(self.own.win))
        self.assertFalse(self.gorunen(getattr(self.own, "hit", self.own.win)))


class Adresler(Temel):
    def form(self, ad, adres):
        """Kişi formunu doldurup Tamam'a basar; eklendiyse True."""
        s = self.app.settings or self.ayarlar()
        once = len(s.contacts)

        def doldur():
            d = [w for w in s.win.winfo_children() if w.winfo_class() == "Toplevel"][-1]
            tum = []

            def gez(w):
                for c in w.winfo_children():
                    tum.append(c)
                    gez(c)
            gez(d)
            for e, v in zip([w for w in tum if w.winfo_class() == "Entry"], (ad, adres)):
                e.delete(0, "end")
                e.insert(0, v)
            next(w for w in tum if w.winfo_class() == "Button" and w.cget("text") == "Tamam").invoke()
            if d.winfo_exists():
                d.destroy()
        s.win.after(30, doldur)
        s.add()
        return len(s.contacts) > once

    def test_form(self):
        self.ac()
        for i, adres in enumerate(("192.168.1.20", "192.168.1.20:5050", "arkadas-pc", "pc.local:5051")):
            with self.subTest(gecerli=adres):
                self.assertTrue(self.form(f"iyi{i}", adres))
        for i, adres in enumerate(("1.2.3.4:abc", "1.2.3.4:99999", "1.2.3.4:0", "1.2.3.4:-1", "a b c", ":5050",
                                   "192.168.1..20", "999.1.1.1", "::1", "")):
            with self.subTest(gecersiz=adres):
                self.assertFalse(self.form(f"kötü{i}", adres), "geçersiz adres kabul edildi")

    def test_ad(self):
        self.ac()
        for ad in ("", "Ali", "(kimse)"):
            with self.subTest(ad=ad):
                self.assertFalse(self.form(ad, "1.2.3.4"))

    def test_bozuk_adrese_gonderim_istisna_sizdirmaz(self):
        """Sızarsa iş parçacığı ölür, "_sent" hiç gelmez ve maskot bir daha geri dönmez."""
        self.ac()
        self.assertFalse(self.asil_gonder(("192.168.1..20", 5050), {"type": "mascot"}, [], connect_timeout=1))

    def test_elle_bozulmus_ayarla_acilir(self):
        self.ac(contacts=[{"name": "Ali", "addr": "1.2.3.4:abc"}])
        self.assertTrue(self.canli())


class Agiz(Temel):
    def test_mesgulken_birakilirsa_agiz_kapanir(self):
        self.ac()
        o = self.own
        o.on_drop_enter(olay())
        o.busy = True                                         # tam o sırada bir teslimat başladı
        self.birak(o, self.dosya())
        self.assertFalse(o.mouth_open, "ağız açık kaldı")

    def test_yoldayken_yutulan_kaybolmaz(self):
        """Dosya ağza uçarken (0,2 sn) maskot kenardan çıkarsa: gönderilmemiş dosya silinmemeli."""
        self.ac()
        self.app.net.online["right"] = True
        o = self.own
        o.x, o.y, o.vx = X0 + 1915, 600, 30
        self.birak(o, self.dosya())
        self.ilerle(1)
        self.assertEqual([len(g[2]) for g in self.app.net.giden], [0])
        self.app.inbox.put({"type": "_sent", "token": self.app.net.giden[0][3], "ok": True})
        self.ilerle(.5)
        self.assertEqual(len(o.files), 1, "yutulan dosya gönderilmeden ağzından silindi")

    def test_silinmis_dosya_nedeni_soylenir(self):
        self.ac()
        o, yol, yazilar = self.own, self.dosya("rapor.txt"), []
        o.files = [yol]
        os.remove(yol)
        self.app.toast = lambda m, yazi, ms=0: yazilar.append(yazi)
        self.app._launch(o, ("127.0.0.1", 5699), "right", .5, 8, 0, False)
        self.app.on_sent(next(iter(self.app.pending)), False)
        self.assertNotIn("kişilerinde ekli mi", " ".join(yazilar), "yanıltıcı neden")

    def test_dosya_gelince_durur(self):
        self.ac()
        o = self.own
        self.ilerle(1)
        o.walk_dir, o.next_idle = 1, self.simdi + 9
        o.on_drop_enter(olay())
        x = o.x
        self.ilerle(1)
        self.assertLess(abs(o.x - x), 20, "maskot, üstüne getirilen dosyadan kaçıyor")


class Baloncuk(Temel):
    def konus(self, yazi, kimden="Ali"):
        b = self.M.SayBubble(self.app, self.own, kimden, yazi, 9000, lambda: None)
        self.kok.update()
        return b

    def test_cok_satirli_mesaj_ekrana_sigar(self):
        self.ac()
        b = self.konus("\n".join("x" * 250))
        self.assertLess(b.H, 1040, "baloncuk ekrandan uzun: 'cevap yaz' ve 'kapat' görünmüyor")

    def test_uzun_gonderen_adi_kesilmez(self):
        self.ac()
        b = self.konus("selam", "Zeynep Karahasanoğlu Bilgisayar Laboratuvarı 3 (Pıtırcık)")
        for i in b.canvas.find_all():
            if b.canvas.type(i) == "text":
                self.assertLessEqual(b.canvas.bbox(i)[2], b.W, b.canvas.itemcget(i, "text"))

    def test_500_harf_tamami_gorunur(self):
        self.ac()
        for yazi in (("Bugün hava çok güzel dışarı çıkalım mı " * 13)[:500], "a" * 500):
            b = self.konus(yazi)
            t = next(w for w in b.canvas.winfo_children() if w.winfo_class() == "Text")
            son = t.dlineinfo("end-1c")
            self.assertIsNotNone(son, "son satır görünmüyor")
            self.assertLess(b.H, 1040)

    def test_ayni_anda_tek_baloncuk(self):
        self.ac()
        for i in range(5):
            self.gelsin(say=f"mesaj {i}", say_id=str(i))
        self.ilerle(4)
        acik = [m.say_bubble.win.geometry().split("+", 1)[1] for m in self.app.mascots if m.say_bubble]
        self.assertTrue(acik)
        self.assertEqual(len(acik), len(set(acik)), "baloncuklar aynı yerde, üst üste")

    def test_her_karede_one_alinmaz(self):
        self.ac()
        b, n = self.konus("selam"), []
        asil = b.win.deiconify
        b.win.deiconify = lambda: (n.append(1), asil())
        for _ in range(20):
            b.place()
        self.assertLessEqual(len(n), 1, "deiconify her karede çağrılıyor (ölçüldü: 8 ms/kare)")


class ClaudeYazisi(Temel):
    def hazirla(self):
        self.ac()
        self.ilerle(1)
        self.app.claude_seen, self.app.claude_last, self.app.claude_done = None, 0, {}

    def test_ayni_yazi_biraz_kayinca_ziplamaz(self):
        self.hazirla()
        self.app.on_claude_boxes([(X0 + 311, 300, 50, 15)])
        self.simdi += 30
        self.app.on_claude_boxes([(X0 + 313, 300, 50, 15)])   # OCR 2 px farklı ölçtü, 24'lük hücre değişti
        self.assertFalse(self.own.scripted, "ekranda zaten duran yazıyı yeni sandı")

    def test_yeni_yaziya_ziplar_ve_iner(self):
        self.hazirla()
        self.app.on_claude_boxes([])
        self.app.on_claude_boxes([(X0 + 900, 500, 50, 15)])
        self.assertTrue(self.own.scripted)
        self.ilerle(3)
        self.assertIsNotNone(self.own.perched)
        self.app.on_claude_boxes([])
        self.ilerle(8)
        self.assertGreater(self.own.y, 990)

    def test_ekranin_ustunden_tasmaz(self):
        self.hazirla()
        self.app.on_claude_boxes([])
        self.app.on_claude_boxes([(X0 + 900, 12, 60, 16)])    # büyütülmüş pencerenin başlığı
        self.ilerle(3)
        self.assertGreaterEqual(self.own.y, 0, "maskotun çoğu ekranın üstünden taştı")


class Birikme(Temel):
    def test_baglanti_etiketleri(self):
        self.ac(msg_log=[{"id": str(i), "dir": "in", "who": "Ali", "text": f"bak ornek.com/{i}", "t": 1, "ok": True}
                         for i in range(20)])
        s = self.ayarlar()
        s.refresh_messages()
        once = len(s.log_text.tag_names())
        for _ in range(10):
            s.refresh_messages()
        self.assertEqual(len(s.log_text.tag_names()), once, "her yenilemede eski bağlantı etiketleri kalıyor")

    def test_gecici_klasor(self):
        self.ac()
        yol = self.M.text_to_file("sürüklenen yazı")
        self.M.forget_made([yol])
        klasor = os.path.dirname(yol)
        self.addCleanup(shutil.rmtree, klasor, True)
        self.assertFalse(os.path.isdir(klasor), "boş maskot_out_ klasörü %TEMP%'te kaldı")

    def test_pencere_birikmez(self):
        self.ac(ciz=True)
        self.app.net.online.update(left=True, right=True)
        once = len(self.kok.winfo_children())
        for i in range(3):
            self.gelsin(_paths=[self.dosya(f"d{i}.txt", gelen=True)])
            self.gelsin(say="merhaba ornek.com", say_id="1")
        for _ in range(8):
            self.ilerle(10)
            for *_, token in list(self.app.net.giden):
                if token in self.app.pending:
                    self.app.inbox.put({"type": "_sent", "token": token, "ok": True})
        self.ilerle(16)
        self.assertFalse(self.hatalar, self.hatalar[:1])
        self.assertEqual(self.misafirler(), [])
        self.assertEqual(len(self.kok.winfo_children()), once)


class Klavye(Temel):
    def test_dugmelere_tab_ile_ulasilir(self):
        self.ac()
        s = self.ayarlar()
        yazilar, w, gorulen = [], s.win, set()
        while True:
            w = w.tk_focusNext()
            if w is None or str(w) in gorulen:
                break
            gorulen.add(str(w))
            if w.winfo_class() in ("Label", "Button", "TButton"):
                yazilar.append(w.cget("text"))
        for ad in ("Kaydet", "İptal", "Ekle"):
            self.assertIn(ad, yazilar)


class YenidenEslesme(Temel):
    def test_silinip_yeniden_eslesen(self):
        self.ac(contacts=[dict(ALI), {"name": "Zeynep", "cloud": "c1"}])
        s = self.ayarlar()
        s.listbox.selection_set(1)
        s.delete()
        self.app.add_cloud_contact("c1", "Zeynep")            # "Kod gir": "Zeynep kişilerine eklendi" yazar
        self.assertIn("Zeynep", [c["name"] for c in s.contacts], "eklendi denildi ama listede yok, Kaydet siler")


class Saglam(Temel):
    """Şu an doğru çalışan davranışlar."""
    def firlat(self, cevrimici):
        self.ac()
        o = self.own
        self.app.net.online["right"] = cevrimici
        o.x, o.y = X0 + 1500, 500
        o.on_press(olay(o.x + 10, 510))
        for i in range(6):
            self.ilerle(.016)
            o.on_drag(olay(X0 + 1510 + i * 50, 500 - i * 8))
        o.on_release(olay(X0 + 1810, 452))
        self.ilerle(5)
        return o

    def test_firlatma_cevrimici(self):
        self.assertTrue(self.firlat(True).away)
        self.assertEqual(len(self.app.net.giden), 1)

    def test_firlatma_cevrimdisi_geri_seker(self):
        self.assertFalse(self.firlat(False).away)

    def test_teslimat(self):
        self.ac()
        self.gelsin(_paths=[self.dosya("a.txt", gelen=True)])
        self.ilerle(40)
        self.assertEqual(self.inenler(), ["a.txt"])
        self.assertFalse(self.own.busy)

    def test_yirmi_misafir_dosyayla(self):
        self.ac()
        for i in range(20):
            self.gelsin(_paths=[self.dosya(f"d{i}.txt", gelen=True)])
        self.ilerle(60)
        self.assertEqual(len(self.inenler()), 20)
        self.assertFalse(self.own.busy)

    def test_suruklerken_teslimat(self):
        self.ac()
        o = self.own
        o.on_press(olay(o.x + 5, o.y + 5))
        o.on_drag(olay(o.x + 5, 300))
        self.gelsin(_paths=[self.dosya("a.txt", gelen=True)])
        self.ilerle(25)
        self.assertEqual(self.inenler(), ["a.txt"])
        self.assertTrue(o.dragging)

    def test_monitor_sokulunce_gorunen_ekrana_gecer(self):
        self.ac(monitorler=TakilanTeslimat.IKI)
        self.own.x = X0 + 3000
        self.ilerle(.5)
        self.monitorler = TakilanTeslimat.IKI[:1]
        self.ilerle(5)
        self.assertLess(self.own.x, X0 + 1920)

    def test_iptal_ve_ad_degisimi(self):
        self.ac()
        s = self.ayarlar()
        s.name_var.set("Yeni")
        self.cevap = False
        s.cancel()
        self.assertEqual(self.sorulan, ["Kaydetmeden çıkılsın mı?"])
        self.assertIsNotNone(self.app.settings)
        s.contacts[0]["name"] = "Ali"
        s.contact_form = lambda *a: ("Ali Yeni", "127.0.0.1:5699")
        s.listbox.selection_set(0)
        s.edit()
        self.assertEqual(s.side_vars["right"][0].get(), "Ali Yeni")
        s.save()
        self.assertEqual(self.app.cfg["right"], "Ali Yeni")

    def test_disaridan_kisi_eklenip_silinince_kirli_olmaz(self):
        self.ac()
        s = self.ayarlar()
        self.app.on_cloud_event({"type": "paired", "id": "c1", "name": "Zeynep"})
        self.assertEqual(s.snapshot(), s.saved)
        self.app.on_cloud_event({"type": "unpaired", "id": "c1"})
        self.assertEqual(s.snapshot(), s.saved)

    def test_silmeler_onay_ister(self):
        self.ac(colors=["#112233"], msg_log=[{"id": "1", "dir": "in", "who": "Ali", "text": "x", "t": 1}])
        s = self.ayarlar()
        self.cevap = False
        s.listbox.selection_set(0)
        s.delete()
        s.delete_color("#112233")
        s.clear_log()
        self.assertEqual(len(self.sorulan), 3)
        self.assertEqual((len(s.contacts), s.colors, len(self.app.cfg["msg_log"])), (1, ["#112233"], 1))

    def test_baloncuk_suresi_tam_ekranda_durur(self):
        self.ac()
        self.gelsin(say="selam")
        self.ilerle(8, dek=lambda: any(m.say_bubble for m in self.app.mascots))
        b = self.misafirler()[0].say_bubble
        self.tam_ekran = True
        self.ilerle(60)
        self.assertGreater(b.left, 5)
        self.tam_ekran = False
        self.ilerle(1)
        self.assertTrue(self.gorunen(b.win))

    def test_repo_adi(self):
        self.ac()
        for yazi, beklenen in (("Çok Güzel Proje", "Cok-Guzel-Proje"), ("a/b", None), ("..", None), (" ", None),
                               ("a" * 101, None), ("proje!", None), ("İĞÜŞÖÇ", "IGUSOC")):
            self.assertEqual(self.M.clean_repo_name(yazi), beklenen)

    def test_boyut_havadayken(self):
        self.ac(ciz=True)
        self.own.y = 200
        for boyut in ("buyuk", "kucuk", "normal"):
            self.app.apply_size(boyut)
            self.ilerle(.3)
        self.ilerle(10)
        self.assertFalse(self.hatalar)
        self.assertAlmostEqual(self.own.y, 1040 - self.M.SPRITE_H, delta=1)


class PostaKutusu(Temel):
    """E-10: çevrimdışı internet arkadaşına bırakılan mesaj."""
    def hazirla(self):
        self.ac(contacts=[{"name": "Zeynep", "cloud": "c1"}], right="Zeynep")
        self.giden, self.app.cloud.connected = [], True
        self.app.cloud.send = lambda kime, msg, yollar, token, hold=False: self.giden.append((kime, msg, token, hold))

    def kayit(self):
        return self.app.cfg["msg_log"][-1]

    def test_birak_ve_ogren(self):
        self.hazirla()
        self.app.send_message("Zeynep", "selam")
        self.assertTrue(self.ilerle(20, dek=lambda: self.giden))
        _, msg, token, hold = self.giden[0]
        self.assertEqual((msg["say"], hold), ("selam", True))
        self.app.inbox.put({"type": "_held", "token": token, "mid": "m1"})
        self.ilerle(8)
        self.assertFalse(self.own.away)
        self.assertEqual((self.kayit()["held"], self.kayit()["ok"]), ("m1", None))
        self.app.on_cloud_event({"type": "held_done", "msgId": "m1", "ok": True})
        self.assertTrue(self.kayit()["ok"])
        self.assertFalse(self.hatalar)

    def test_kopya_suren_gonderimi_bozmaz(self):
        """Bıraktığım mesajı söyleyen kopya dönerken yoldaki dosyam "ulaştı" sayılmasın, evde ikinci maskot belirmesin."""
        self.hazirla()
        kimlik = self.app.log_message("out", "Zeynep", "selam")
        self.app.set_held(kimlik, held="m1", ok=True)
        self.own.files = [self.dosya()]
        self.app.send_away(self.own, "right")
        self.app.receive({"type": "mascot", "owner": self.app.cfg["id"], "sid": "k1", "said": kimlik, "seen": True, "y": .2, "vx": 8, "vy": 0,
                          "_sender": "Zeynep", "_home": "c1", "_paths": []})
        self.assertTrue(self.own.away)
        self.assertEqual((len(self.app.pending), len(self.own.files)), (1, 1))
        self.assertTrue(self.kayit()["seen"])
        self.assertFalse(self.hatalar)

    def test_geri_al(self):
        self.hazirla()
        kimlik = self.app.log_message("out", "Zeynep", "selam")
        self.app.set_held(kimlik, held="m1")
        self.app.open_settings(self.own)
        alinan = []
        self.app.cloud.take_back = lambda mid, then: (alinan.append(mid), then(True))
        self.cevap = False
        self.app.settings.take_back(self.kayit())
        self.assertEqual(alinan, [])
        self.assertIn("selam", self.sorulan[-1])
        self.cevap = True
        self.app.settings.take_back(self.kayit())
        self.assertEqual((alinan, self.kayit()["ok"], self.kayit()["back"]), (["m1"], False, True))
        self.assertIn("geri alındı", self.app.settings.log_text.get("1.0", "end"))
        self.assertFalse(self.hatalar)

    def test_bekleyenler_sirayla(self):
        self.hazirla()
        self.app.cloud.ack = lambda mid, ok: None
        for i in range(2):
            self.app.on_cloud_mascot({"from": "c1", "msgId": f"g{i}", "msg": {"type": "mascot", "owner": "z", "sid": f"s{i}", "y": .5, "vx": 8,
                                      "vy": 0, "say": f"not {i}", "say_id": f"k{i}", "held": self.simdi * 1000 - 3.6e6}}, [], None)
        misafir = [m for m in self.app.mascots if not m.is_own]
        self.assertEqual([m.say_text for m in misafir], ["not 0"])
        self.assertAlmostEqual(self.kayit()["t"], self.simdi - 3600, delta=2)      # ne zaman yazıldıysa o
        misafir[0].say_seen = True
        self.assertTrue(self.ilerle(120, dek=lambda: self.giden))                  # evine dönerken "görüldü" bilgisi bırakılabilir
        self.assertTrue(self.giden[0][3])
        self.app.inbox.put({"type": "_sent", "token": self.giden[0][2], "ok": False, "why": "ulaşılamadı"})
        self.assertTrue(self.ilerle(10, dek=lambda: any(m.say_text == "not 1" for m in self.app.mascots)))
        self.assertEqual(len(self.app.mascots), 2, "evine dönemeyen misafir ekranda kaldı")
        self.assertFalse(self.hatalar)


if __name__ == "__main__":
    unittest.main()
