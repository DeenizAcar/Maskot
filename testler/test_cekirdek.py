"""Çizim, döngü, fizik, ekran okuma ve iki maskotun buluşması.   py testler/test_cekirdek.py"""
import ctypes
import json
import os
import random
import sys
import tempfile
import time
import tkinter as tk
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import bos_port, kur, surdur, yukle      # noqa: E402
try:
    from PIL import Image, ImageChops
except ImportError:                                 # yazı tanıma testleri zaten atlanır
    pass

mk = yukle()
root = (mk.TkinterDnD.Tk if mk.TkinterDnD else tk.Tk)()
root.withdraw()


def temizle(*apps):
    for i in root.tk.splitlist(root.tk.call("after", "info")):
        root.after_cancel(i)
    for w in root.winfo_children():
        w.destroy()


class Dongu(unittest.TestCase):
    def setUp(self):
        self.app = kur(mk, root)
        self.o = self.app.own

    def tearDown(self):
        temizle(self.app)

    def dursun(self):
        o = self.o
        o.x, o.y, o.vx, o.vy, o.walk_dir, o.squash, o.dust = 600, o.floor(), 0, 0, 0, 0, []
        o.next_idle = time.time() + 1e6

    def test_dinlenirken_dongu_yavaslar(self):
        self.dursun()
        n, asil = [0], self.app.step
        self.app.step = lambda s: (n.__setitem__(0, n[0] + 1), asil(s))
        surdur(root, 0.4)
        n[0] = 0
        surdur(root, 1.5)
        self.assertTrue(self.o.resting())
        self.assertFalse(self.app.fast)
        self.assertLess(n[0], 22)

    def test_tutunca_hemen_uyanir(self):
        self.dursun()
        surdur(root, 0.4)
        t = time.perf_counter()
        self.o.canvas.event_generate("<ButtonPress-1>", x=5, y=5, rootx=600, rooty=600)
        self.assertTrue(surdur(root, 0.09, lambda: self.app.fast), "tutunca döngü hızlanmadı")
        self.assertLess(time.perf_counter() - t, 0.09)

    def test_hiz_gercek_zamana_bagli(self):
        """60 adım/sn: bilgisayar yavaşlasa da yürüyüş aynı sürede aynı yolu alır."""
        for gecikme in (0, 0.03):
            self.dursun()
            self.o.walk_dir = 1
            surdur(root, 0.3)
            x, t = self.o.x, time.perf_counter()
            while time.perf_counter() - t < 1.0:
                root.update()
                time.sleep(gecikme or 0.001)
            hiz = (self.o.x - x) / (time.perf_counter() - t)
            self.assertAlmostEqual(hiz, mk.WALK_SPEED * mk.FPS, delta=12)

    def test_hata_donguyu_durdurmaz(self):
        asil, n = self.o.update, [0]

        def bozuk(*a):
            n[0] += 1
            if n[0] == 3:
                raise ValueError("deneme")
            return asil(*a)
        self.o.update = bozuk
        surdur(root, 1.2)
        self.assertGreater(n[0], 6)

    def test_tam_ekranda_cizmez(self):
        self.app.fs_hidden = True
        self.o.walk_dir = 1
        self.o.drawn_at = None
        surdur(root, 0.4)
        self.assertIsNone(self.o.drawn_at)
        self.assertFalse(self.app.fast)

    def test_boyut_ve_resim_deposu(self):
        self.app.apply_size("buyuk")
        surdur(root, 0.2)
        self.assertEqual((self.o.layer.w, self.o.layer.h), self.o.win_size())
        for i in range(200):
            self.o.squash = i / 200
            self.o.draw()
        self.assertLessEqual(len(self.app.images), mk.IMAGES_MAX)
        self.app.apply_size("normal")
        self.assertLessEqual(abs(self.o.y - self.o.floor()), 1)

    def test_pencere_kaynagi_sizmaz(self):
        gdi = lambda: ctypes.windll.user32.GetGuiResources(ctypes.windll.kernel32.GetCurrentProcess(), 0)
        ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        ctypes.windll.user32.GetGuiResources.argtypes = [ctypes.c_void_p, ctypes.c_uint]

        def tur(n):
            for _ in range(n):
                m = mk.Mascot(self.app, "misafir", is_own=False)
                self.app.mascots.append(m)
                m.arrive("right", 0.5, 8, 0)
                self.app.fly_doc((100, 100), (120, 120), 1, 0, lambda: None)
                surdur(root, 0.05)
                m.destroy()
            surdur(root, 0.2)
        tur(5)
        once = gdi()
        tur(25)
        self.assertLessEqual(gdi() - once, 5)


class YarimKalanlar(unittest.TestCase):
    def test_gecici_klasorden_kurtarilir(self):
        """Geçen oturumdan kalan dosya bulunur; başkasınınki, yeni ve ilgisiz adlar yerinde kalır."""
        kok = tempfile.mkdtemp()
        def koy(ad, not_id=None, eski=False):
            yol = os.path.join(kok, ad)
            os.makedirs(yol)
            with open(os.path.join(yol, "a.txt"), "w") as f:
                f.write("x")
            if not_id:
                with open(yol + ".json", "w", encoding="utf-8") as f:
                    json.dump({"id": not_id, "folders": []}, f)
            if eski:
                os.utime(yol, (1, 1))
            return yol
        bizim, baska = koy("maskot_abcd1234", mk.OWNER_ID or "ben"), koy("maskot_abcd5678", "baskasi")
        eski, yeni = koy("maskot_out_abcd1234", eski=True), koy("maskot_out_abcd5678")
        ilgisiz = koy("baska_maskot_out_abcd1234", eski=True)
        asil, sahip = tempfile.gettempdir, mk.OWNER_ID
        tempfile.gettempdir, mk.OWNER_ID = (lambda: kok), sahip or "ben"
        try:
            self.assertEqual(mk.left_behind(), [os.path.join(bizim, "a.txt")])
        finally:
            tempfile.gettempdir, mk.OWNER_ID = asil, sahip
        self.assertEqual([os.path.exists(p) for p in (baska, eski, yeni, ilgisiz)], [True, False, True, True])


class Cizim(unittest.TestCase):
    def setUp(self):
        self.app = kur(mk, root)

    def tearDown(self):
        temizle(self.app)

    def resim(self, **durum):
        o = self.app.own
        o.x, o.y = 600, o.floor()
        for k, v in durum.items():
            setattr(o, k, v)
        w, h = o.layer.w, o.layer.h
        b = mk.paint(bytearray(w * h * 4), w, h, o.pose_rects(o.pose()))
        return lambda x, y: tuple(b[(y * w + x) * 4:(y * w + x) * 4 + 4])

    def test_yerdeyken_cevresi_saydam_havadayken_tutulabilir(self):
        y = mk.CANOPY_H + mk.SPRITE_H // 2
        self.assertEqual(self.resim()(2, y), (0, 0, 0, 0))
        px = self.resim()
        self.app.own.y -= 60
        self.app.own.vy = 5
        o = self.app.own
        w, h = o.layer.w, o.layer.h
        b = mk.paint(bytearray(w * h * 4), w, h, o.pose_rects(o.pose()))
        self.assertEqual(tuple(b[(y * w + 2) * 4:(y * w + 2) * 4 + 4]), (0, 0, 0, 1))
        self.assertEqual(px(w // 2, y), mk_tuple(mk.PALETTES["orijinal"][1]))

    def test_her_aksesuar_ve_durum_cizilir(self):
        for hat in mk.HATS:
            for durum in ({}, {"chute": True, "chute_t": 9}, {"rocket": 1, "rocket_lit": True}, {"rocket": -1},
                          {"files": ["x"]}, {"held": ["x"]}, {"say_to": {"a": 1}}, {"mouth_open": True}):
                self.resim(hat=hat, **durum)
                for k, v in {"chute": False, "rocket": 0, "rocket_lit": False, "files": [], "held": [],
                             "say_to": None, "mouth_open": False}.items():
                    setattr(self.app.own, k, v)


def mk_tuple(renk):
    return tuple(mk.bgra(renk))


@unittest.skipUnless(mk.CLAUDE_OCR, "yazı tanıma kurulu değil")
class EkranOkuma(unittest.TestCase):
    """Gerçek ekran yerine elle doldurulan görüntülerle."""
    def okuyucu(self):
        r = mk.ScreenReader.__new__(mk.ScreenReader)
        r.max_side, r.page = 10000, None
        r.reset()
        r.screen, r.stride = (0, 0, 1024, 256), 2048
        r._open = lambda: None
        self.okunan = []
        r._read = lambda b: (self.okunan.append(b), [])[1]
        self.bak(r)                       # ilk bakış: boş ekran
        return r

    def bak(self, r, *kutular):
        """Sıradaki "ekran görüntüsü": verilen dikdörtgenler beyaz."""
        def al():
            dc = r.page[0]
            mk.G32.PatBlt(dc, 0, 0, 1024, 256, mk.BLACKNESS)
            for x, y, w, h in kutular:
                mk.G32.PatBlt(dc, x, y, w, h, 0x00FF0062)
        r._grab = al
        self.okunan.clear()
        return r.scan()

    def test_yalnizca_durulan_degisiklik_okunur(self):
        r = self.okuyucu()
        self.bak(r)
        self.assertEqual(self.okunan, [])
        _, taze = self.bak(r, (300, 40, 20, 10))
        self.assertTrue(taze)
        self.assertEqual(self.okunan, [], "daha durulmadan okudu")
        self.bak(r, (300, 40, 20, 10))
        self.assertEqual(self.okunan, [(128, 8, 640, 88)])
        self.bak(r, (300, 40, 20, 10))
        self.assertEqual(self.okunan, [], "değişmeyeni yeniden okudu")
        r.close()

    def test_oynayan_yer_okunmaz(self):
        r = self.okuyucu()
        for i in range(8):
            self.bak(r, (300, 40, 20 + i, 10))
            self.assertEqual(self.okunan, [])
        r.close()

    def test_goruntu_bakistan_sonra_tutulmaz(self):
        """İki bakış arasında tam görüntü bellekte durmaz; hata olsa da bırakılır."""
        r = self.okuyucu()
        self.bak(r, (300, 40, 20, 10))
        self.assertIsNone(r.page)
        self.assertLess(sum(len(t[1]) for t in r.tiles.values()), 1024 * 256 * 2 / 20)
        self.bak(r, (600, 40, 20, 10))
        r._read = lambda b: 1 / 0
        with self.assertRaises(ZeroDivisionError):
            self.bak(r, (600, 40, 20, 10))
        self.assertIsNone(r.page)
        r.close()

    def test_goruntu_bellegi_birakilir(self):
        r, asil, n = self.okuyucu(), (mk.new_bitmap, mk.free_bitmap), [0, 0]
        mk.new_bitmap = lambda *a: (n.__setitem__(0, n[0] + 1), asil[0](*a))[1]
        mk.free_bitmap = lambda b: (n.__setitem__(1, n[1] + 1), asil[1](b))[1]
        try:
            for i in range(4):
                self.bak(r, (300, 40, 20 + i, 10))
        finally:
            mk.new_bitmap, mk.free_bitmap = asil
        self.assertEqual(n, [4, 4])

    def test_kendi_penceremizin_yazisi_okunmaz(self):
        """Baloncuğumuzdaki "Claude" okunmasın: okunan görüntüde pencerelerimizin yeri siyah olmalı."""
        r = self.okuyucu()
        self.bak(r)                       # _grab yerine boş ekran
        beyaz = r._grab
        r._grab = lambda: (beyaz(), mk.G32.PatBlt(r.page[0], 0, 0, 1024, 256, 0x00FF0062))
        gorulen = []
        r._read = lambda b: (gorulen.append([ctypes.string_at(r.page[2] + 60 * r.stride + x * 2, 2) for x in (400, 700)]), [])[1]
        for _ in range(2):
            r.scan([(350, 50, 500, 100)])
        self.assertEqual(gorulen, [[b"\0\0", b"\xff\xff"]])
        r.close()

    def test_oynayan_kare_ham_durulan_sikisik(self):
        """Video her bakışta sıkıştırılmaz (işlemci), durunca sıkıştırılır (bellek)."""
        r, rnd = self.okuyucu(), random.Random(3)

        def bak(gurultu, genislik):        # (1, 1) karesinde gürültü, (3, 0) karesinde büyüyen düz kutu
            def al():
                ctypes.memset(r.page[2], 0, r.stride * 256)
                for s in range(32):
                    ctypes.memmove(r.page[2] + (32 + s) * r.stride + 512, gurultu[s * 512:s * 512 + 512], 512)
                mk.G32.PatBlt(r.page[0], 10, 100, genislik, 10, 0x00FF0062)
            r._grab = al
            r.scan()
        for i in range(5):
            bak(gurultu := rnd.randbytes(32 * 512), 20 + i)
        self.assertEqual((r.tiles[1, 1][2], r.tiles[3, 0][2]), (False, True))
        bak(gurultu, 24)
        self.assertTrue(r.tiles[1, 1][2])
        self.okunan.clear()
        bak(gurultu, 24)
        self.assertEqual(self.okunan, [])
        r.close()
        self.assertFalse(r.tiles or r.sums, "kapanınca eski görüntü kaldı")

    def test_bulunan_kareler_piksel_piksel_dogru(self):
        """Rastgele ekranlar ve gezen kendi pencerelerimiz: sonuç, ham karşılaştırmayla aynı olmalı."""
        rnd, W, H = random.Random(5), 1000, 230                    # kareye tam bölünmeyen ekran
        kutu = lambda: (rnd.randint(-40, W), rnd.randint(-40, H), rnd.randint(1, 300), rnd.randint(1, 90))
        r = mk.ScreenReader.__new__(mk.ScreenReader)
        r.reset()
        r.screen, r.stride = (-300, 50, W, H), 2000
        x0, y0 = r.screen[:2]
        ham, once, onceki = bytearray(r.stride * H), None, []         # 16 bit pikseller
        for tur in range(60):
            for _ in range(rnd.randint(0, 3)):
                x, y, w, h = kutu()
                renk = rnd.randrange(0x8000).to_bytes(2, "little")
                for s in range(max(0, y), min(H, y + h)):
                    a, b = s * r.stride + max(0, x) * 2, s * r.stride + min(W, x + w) * 2
                    if a < b:
                        ham[a:b] = renk * ((b - a) // 2)
            ekran = Image.frombytes("RGB", (W, H), bytes(ham), "raw", "BGR;15", r.stride, 1)
            maske = [(x + x0, y + y0, x + w + x0, y + h + y0) for x, y, w, h in
                     (kutu() for _ in range(rnd.randint(0, 3)))] if tur % 3 else onceki
            r.page = mk.new_bitmap(W, H + 1, 16)
            ctypes.memmove(r.page[2], bytes(ham), len(ham))
            r.streak = {(s, k): 5 for s in range(8) for k in range(4)}
            for t in rnd.sample(sorted(r.tiles), len(r.tiles) // 2):       # sıkışık ve ham karışık
                if r.tiles[t][2]:
                    r.tiles[t] = r.tiles[t][0], zlib.decompress(r.tiles[t][1]), False
            bulunan = r._changed(maske)
            mk.free_bitmap(r.page)
            beklenen = set()
            if once:
                a, b = once.copy(), ekran.copy()
                for l, t, s, d in onceki + maske:
                    for i in (a, b):
                        i.paste((0, 0, 0), (l - x0, t - y0, s - x0, d - y0))
                fark = ImageChops.difference(a, b)
                beklenen = {(s, k) for s in range(8) for k in range(4)
                            if fark.crop((k * 256, s * 32, min(W, k * 256 + 256), min(H, s * 32 + 32))).getbbox()}
            self.assertEqual(bulunan, beklenen, f"{tur}. tur")
            once, onceki = ekran, maske

    def test_uzak_degisiklikler_ayri_bolge(self):
        r = self.okuyucu()
        k = ((10, 5, 5, 5), (900, 200, 5, 5))
        self.bak(r, *k)
        self.bak(r, *k)
        self.assertEqual(len(self.okunan), 2)
        r.close()


class Bulusma(unittest.TestCase):
    """İki ayrı App, 127.0.0.1 üzerinden gerçek bağlantıyla."""
    def test_dosya_ve_mesaj_gidip_doner(self):
        p1, p2 = bos_port(), bos_port()
        ws, mk.websocket = mk.websocket, None             # sunucu yok: "aynı ağda" bilgisini test verir
        try:
            a = kur(mk, root, port=p1, contacts=[{"name": "B", "cloud": f"test{p2:028d}"}], right="B")
            b = kur(mk, root, port=p2, contacts=[{"name": "A", "cloud": f"test{p1:028d}"}], left="A")
        finally:
            mk.websocket = ws
        for x, kim, port in ((a, b, p2), (b, a, p1)):
            x.cloud.online[kim.cloud.id], x.cloud.lan[kim.cloud.id] = True, ("127.0.0.1", port)
        try:
            self.assertTrue(surdur(root, 6, lambda: a.side_online("right")), "karşı taraf çevrimiçi görünmedi")
            yol = os.path.join(tempfile.mkdtemp(), "Türkçe not.txt")
            with open(yol, "w", encoding="utf-8") as f:
                f.write("merhaba" * 1000)
            a.own.files = [yol]
            a.own.x, a.own.vx, a.own.vy, a.own.walk_dir = a.R - 200, 30, -4, 0
            inen = os.path.join(b.downloads, "Türkçe not.txt")
            self.assertTrue(surdur(root, 25, lambda: os.path.exists(inen)), "dosya teslim edilmedi")
            self.assertEqual(os.path.getsize(inen), os.path.getsize(yol))
            self.assertTrue(surdur(root, 15, lambda: not a.own.away), "maskot eve dönmedi")
            self.assertTrue(surdur(root, 3, lambda: len(b.mascots) == 1), "misafir gitti ama karşıda da kaldı")
            self.assertTrue(surdur(root, 15, lambda: a.own.on_ground() and not a.own.busy))
            self.assertIsNone(a.send_message("B", "selam"))
            self.assertTrue(surdur(root, 12, lambda: b.cfg["msg_log"]), "mesaj ulaşmadı")
            self.assertTrue(surdur(root, 8, lambda: any(m.say_bubble for m in b.mascots)), "baloncuk çıkmadı")
            next(m for m in b.mascots if m.say_bubble).say_bubble.tapped()
            self.assertTrue(surdur(root, 15, lambda: a.cfg["msg_log"][0].get("seen")), "görüldü bilgisi dönmedi")
        finally:
            temizle(a, b)


if __name__ == "__main__":
    unittest.main(verbosity=2)
