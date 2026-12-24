"""
Eksikler raporundan (docs/raporlar/eksikler.md) yapılan özelliklerin PC testleri.

    py -m unittest testler.test_eksikler -v

test_arayuz.py'deki kurulumu kullanır: ağa çıkmaz, gerçek ayarlara dokunmaz, pencereler ekranın dışındadır.
    KisiSecme        E-13  sağa/sola atanmamış kişiye dosya gönderme (sağ tık menüsü, Ayarlar > Genel)
    KendiAksesuarim  E-17  kendi çizimi "own_hat" alanıyla gönderme, gelen çizimi sıkı denetleme
    Erisilebilirlik  E-20  klavye ve ekran okuyucu
"""
import json
import os
import sys
import tempfile
import time
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_arayuz import ALI, VELI, X0, Temel, olay  # noqa: E402

CAN = {"name": "Can", "cloud": "c" * 32}


class KisiSecme(Temel):
    def ac(self, **ayar):
        Temel.ac(self, **{"contacts": [dict(ALI), dict(VELI), dict(CAN)], **ayar})
        self.acilan = []
        asil = self.M.tk.Menu.tk_popup
        self.M.tk.Menu.tk_popup = lambda menu, x, y, *a: self.acilan.append(menu)     # gerçek menü testi bekletir
        self.addCleanup(setattr, self.M.tk.Menu, "tk_popup", asil)
        self.own.files = [self.dosya()]
        return self.app

    def yazilar(self, menu):
        return [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) == "command"]

    def sec(self, ad):
        menu = self.acilan[-1]
        for i in range(menu.index("end") + 1):
            if menu.type(i) == "command" and menu.entrycget(i, "label").startswith(ad):
                return menu.invoke(i)
        self.fail(f"menüde {ad} yok: {self.yazilar(menu)}")

    def test_sag_tik_menusu(self):
        self.ac()
        self.app.cloud.online = {}
        self.own.on_menu(olay(X0 + 500, 500))
        self.assertIsNone(self.app.settings)
        yazilar = self.yazilar(self.acilan[0])
        self.assertEqual(yazilar[1:], ["Ali  (çevrimdışı)", "Veli", "Can  (çevrimdışı)", "Ayarlar…"])
        self.sec("Ayarlar")
        self.assertIsNotNone(self.app.settings)

    def test_dosya_yokken_sag_tik_eskisi_gibi(self):
        self.ac()
        self.own.files = []
        self.own.on_menu(olay())
        self.assertFalse(self.acilan)
        self.assertIsNotNone(self.app.settings)

    def test_misafire_sag_tik_menu_acmaz(self):
        self.ac()
        self.gelsin(_paths=[self.dosya("gelen.txt", gelen=True)], y=.05)
        self.ilerle(.5)
        self.misafirler()[0].on_menu(olay())
        self.assertFalse(self.acilan, "arkadaşın dosyası başkasına yollanabilirdi")

    def test_kenara_bagli_olmayana_gider(self):
        self.ac()
        dosya = self.own.files[0]
        self.own.on_menu(olay())
        self.sec("Veli")
        self.ilerle(8)
        self.assertEqual(len(self.app.net.giden), 1)
        adres, msg, yollar, jeton = self.app.net.giden[0]
        self.assertEqual((adres, yollar), (("127.0.0.1", 5698), [dosya]))
        self.assertNotIn("say", msg)
        self.assertEqual(self.own.trip, "Veli", "\"… sende\" yazısı yanlış kişiyi söylerdi")
        self.assertEqual((self.app.cfg["right"], self.app.cfg["left"]), ("Ali", None), "sağ/sol ayarı değişti")
        self.app.inbox.put({"type": "_sent", "token": jeton, "ok": True})
        self.ilerle(1)
        self.assertTrue(self.own.away)
        self.assertIsNone(self.own.send_to)

    def test_internet_kisisine_gider(self):
        self.ac()
        self.app.cloud.online = {CAN["cloud"]: True}
        giden = []
        self.app.cloud.send = lambda *a, **k: giden.append(a)
        self.app.cloud.lan = {}
        self.assertIsNone(self.app.send_files("Can"))
        self.ilerle(8)
        self.assertTrue(self.own.away)
        self.assertEqual(self.own.trip, "Can")

    def test_cevrimdisiysa_dosyalar_agzinda_kalir(self):
        self.ac()
        self.app.cloud.online = {}
        dosyalar = list(self.own.files)
        self.assertIsNone(self.app.send_files("Can"))
        self.ilerle(12)
        self.assertFalse(self.app.net.giden)
        self.assertFalse(self.own.away)
        self.assertEqual(self.own.files, dosyalar)
        self.assertIsNone(self.own.send_to)
        self.assertTrue(self.canli())

    def test_yoldayken_kisi_silinirse(self):
        self.ac()
        self.app.send_files("Veli")
        self.app.cfg["contacts"] = [dict(ALI)]
        self.ilerle(12)
        self.assertFalse(self.app.net.giden)
        self.assertFalse(self.own.away)
        self.assertEqual(len(self.own.files), 1)

    def test_gonderilemezse_dosya_geri_gelir(self):
        self.ac()
        self.app.send_files("Veli")
        self.ilerle(8)
        self.app.inbox.put({"type": "_sent", "token": self.app.net.giden[0][3], "ok": False})
        self.ilerle(8)
        self.assertFalse(self.own.away)
        self.assertEqual(len(self.own.files), 1)

    def test_mesgulken_ikinci_istek(self):
        self.ac()
        self.assertIsNone(self.app.send_files("Veli"))
        self.assertIn("meşgul", self.app.send_files("Can"))
        self.assertIn("meşgul", self.app.send_message("Ali", "selam"))
        self.ilerle(8)
        self.assertEqual(len(self.app.net.giden), 1)

    def test_bos_agizla_gitmez(self):
        self.ac()
        self.own.files = []
        self.assertIn("dosya yok", self.app.send_files("Veli"))
        self.ilerle(3)
        self.assertFalse(self.own.away)

    def test_ayarlardan_dosya_ver_ve_gonder(self):
        self.ac()
        self.own.files = []
        s = self.ayarlar(tab="Genel")
        yol = self.dosya("klavyeyle verilen.txt")
        self.M.filedialog = types.SimpleNamespace(askopenfilenames=lambda **k: (yol,))
        s.send_files()
        self.assertTrue(self.uyarilar, "dosya yokken neden gönderilemediği söylenmedi")
        s.give_files()
        self.ilerle(2)
        self.assertEqual(self.own.files, [yol])
        s.show_files()
        self.assertIn("klavyeyle verilen.txt", s.files_label["text"])
        s.send_files()
        self.assertNotIn("Ayarlar…", self.yazilar(self.acilan[-1]))
        self.sec("Veli")
        self.ilerle(8)
        self.assertEqual(self.app.net.giden[0][2], [yol])


class KisiSecmeSinir(Temel):
    ac, yazilar = KisiSecme.ac, KisiSecme.yazilar

    """Denetimde bulunan sınır durumları."""
    def test_kalkista_geri_verilmez(self):
        self.ac()
        s = self.ayarlar(tab="Genel")
        self.assertIsNone(self.app.send_files("Veli"))
        s.give_back()
        self.assertEqual(len(self.own.files), 1, "dosyasız uçup giderdi")
        self.ilerle(8)
        self.assertEqual(len(self.app.net.giden[0][2]), 1)

    def test_yolda_silinen_kisinin_nedeni(self):
        self.ac()
        self.app.send_files("Veli")
        self.app.cfg["contacts"] = [c for c in self.app.cfg["contacts"] if c["name"] != "Veli"]
        yazilar = []
        asil = self.app.toast
        self.app.toast = lambda m, yazi, ms=2500: (yazilar.append(yazi), asil(m, yazi, ms))
        self.ilerle(8)
        self.assertIn("Veli artık kişilerinde yok", yazilar[-1])
        self.assertEqual(len(self.own.files), 1)

    def test_suruklerken_menu_acilmaz(self):
        self.ac()
        self.own.dragging = True
        self.own.on_menu(olay())
        self.assertFalse(self.acilan)

    def test_cok_dosyada_dugmeler_sikismaz(self):
        self.ac()
        s = self.ayarlar(tab="Genel")
        self.kok.update()
        once = s.send_button.winfo_height()
        self.own.files = [self.dosya(f"IMG_20261220_153005_HDR_uzun_bir_dosya_adi_{i}.jpg") for i in range(10)]
        s.show_files()
        self.kok.update()
        self.assertTrue(s.send_button.winfo_ismapped())
        self.assertEqual(s.send_button.winfo_height(), once)
        self.assertIn("ve 7 dosya daha", s.files_label["text"])


class KendiAksesuarim(Temel):
    def ciz(self, ad="Benim.png", olcu=(24, 32), renkler=3):
        """Ayar klasörüne kullanıcının çizimi gibi bir PNG koyar (ac'tan sonra yüklenir)."""
        from PIL import Image
        klasor = self.M.own_hats_dir(self.app.cfg_path)
        os.makedirs(klasor, exist_ok=True)
        im = Image.new("RGBA", olcu, (0, 0, 0, 0))
        for i in range(renkler):
            im.putpixel((i % olcu[0], i // olcu[0]), (i % 256, (i * 7) % 256, 90, 255))
        im.putpixel((0, olcu[1] - 1), (0xd9, 0x77, 0x57, 255))
        im.putpixel((1, olcu[1] - 1), (0x1a, 0x1a, 0x1a, 255))
        im.save(os.path.join(klasor, ad))
        self.M.load_own_hats(klasor)
        return next(k for k in self.M.HATS if k.startswith("ozel:"))

    def gonder(self, acik, hat=None):
        self.ac()
        self.own.hat = hat or self.ciz()
        self.app.cfg["own_hat_send"] = acik
        self.app._launch(self.own, ("127.0.0.1", 5699), "right", .5, 8, 0, False)
        return self.app.net.giden[0][1]

    def test_varsayilan_kapali(self):
        self.ac()
        self.assertIs(self.app.cfg["own_hat_send"], False)
        msg = self.gonder(False)
        self.assertNotIn("own_hat", msg)
        self.assertEqual(msg["hat"], "yok")

    def test_acikken_gider_eski_surum_aksesuarsiz_gorur(self):
        msg = self.gonder(True)
        self.assertEqual(msg["hat"], "yok")
        self.assertEqual(msg["own_hat"]["k"], 2)
        self.assertLess(len(json.dumps(msg)), 16 * 1024)
        self.assertNotIn("Benim", json.dumps(msg), "dosyanın adı gitmesin")

    def test_hazir_aksesuarda_alan_yok(self):
        msg = self.gonder(True, "tac" if "tac" in self.M_adlari() else self.M_adlari()[1])
        self.assertNotIn("own_hat", msg)
        self.assertNotEqual(msg["hat"], "yok")

    def M_adlari(self):
        self.ac()
        return [k for k in self.M.HATS if not k.startswith("ozel:")]

    def test_gidis_gelis_ayni_cizim(self):
        self.ac()
        hat = self.ciz()
        key = self.M.unpack_hat(json.loads(json.dumps(self.M.pack_hat(hat))))
        self.assertTrue(key.startswith("gelen:"))
        for body, eye in (("#112233", "#445566"), ("#ffffff", "#000000")):
            self.assertEqual(sorted(self.M.hat_pixels(hat, body, eye)), sorted(self.M.hat_pixels(key, body, eye)))

    def test_en_buyuk_ve_cok_renkli(self):
        self.ac()
        for olcu in ((64, 64), (48, 64), (12, 16), (16, 16)):
            hat = self.ciz(olcu=olcu, renkler=min(800, olcu[0] * (olcu[1] - 1)))
            veri = self.M.pack_hat(hat)
            self.assertLessEqual(len(veri["c"]), 62)
            self.assertIn("body", veri["c"])
            self.assertIn("eye", veri["c"])
            self.assertLess(len(json.dumps(veri)), 8 * 1024)
            self.assertTrue(self.M.unpack_hat(veri), olcu)

    def test_bozuk_veri_kabul_edilmez(self):
        self.ac()
        iyi = {"k": 1, "c": ["#ff0000", "body"], "r": ["." * 11 + "A"] * 16}
        self.assertTrue(self.M.unpack_hat(iyi))
        for bozuk in (None, 5, "x", [], {}, {**iyi, "k": 0}, {**iyi, "k": 5}, {**iyi, "k": True}, {**iyi, "k": 1.0},
                      {**iyi, "k": 2}, {**iyi, "k": 10 ** 30}, {**iyi, "c": []}, {**iyi, "c": ["red"]},
                      {**iyi, "c": ["#ff0000\n"]}, {**iyi, "c": [["#ff0000"]]}, {**iyi, "c": ["#ff0000"] * 63},
                      {**iyi, "c": "#ff0000"}, {**iyi, "c": ["#ff00zz"]}, {**iyi, "r": iyi["r"][:-1]},
                      {**iyi, "r": iyi["r"] + ["." * 12]}, {**iyi, "r": ["." * 13] * 16}, {**iyi, "r": ["C" * 12] * 16},
                      {**iyi, "r": [["."] * 12] * 16}, {**iyi, "r": ["." * 12] * 15 + ["." * 11]},
                      {**iyi, "r": ["." * 12] * 15 + [None]}, {**iyi, "r": "." * 16}, {**iyi, "r": [" " * 12] * 16}):
            self.assertIsNone(self.M.unpack_hat(bozuk), bozuk)

    def test_misafirde_gorunur_ve_birikmez(self):
        self.ac(ciz=True)
        for i in range(5):
            self.gelsin(own_hat={"k": 1, "c": [f"#0000{i:02x}"], "r": ["A" * 12] * 16}, hat="yok")
            self.ilerle(.3)
        m = self.misafirler()
        self.assertTrue(all(x.hat in self.M.GUEST_HATS for x in m))
        for x in m:
            x.home = None
        self.ilerle(60)
        self.gelsin(own_hat={"k": 9}, hat="yok")
        self.ilerle(.3)
        self.assertLessEqual(len(self.M.GUEST_HATS), len(self.misafirler()))
        self.assertEqual(self.misafirler()[-1].hat, "yok")
        self.assertTrue(self.canli(), self.hatalar)

    def test_misafirin_cizimi_geri_yollanmaz(self):
        self.ac()
        self.app.cfg["own_hat_send"] = True
        self.gelsin(own_hat={"k": 1, "c": ["#ff0000"], "r": ["A" * 12] * 16}, hat="yok")
        self.ilerle(.3)
        self.app.return_home(self.misafirler()[0])
        msg = self.app.net.giden[-1][1]
        self.assertNotIn("own_hat", msg)
        self.assertEqual(msg["hat"], "yok")

    def test_ayarda_onay_kutusu(self):
        self.ac()
        s = self.ayarlar(tab="Görünüm")
        kutular = [w for w in s.pages["Görünüm"].winfo_children() if w.winfo_class() == "Checkbutton"]
        self.assertFalse(kutular, "kendi çizimi olmayana gereksiz ayar gösterilmesin")
        s.close()
        self.ciz()
        s = self.ayarlar(tab="Görünüm")
        s.own_hat_var.set(True)
        self.assertNotEqual(s.snapshot(), s.saved)
        s.save()
        self.assertIs(self.M.load_config(self.app.cfg_path)["own_hat_send"], True)


class BozukAyar(Temel):
    def test_bozuk_ac_kapa_ayari_ayarlari_engellemez(self):
        varsayilan = {"bubble": False, "claude_jump": True, "open_links": True, "sounds": True, "autostart": True}
        self.ac()
        for bozuk in ("evet", None, [1], {}, 7):
            with open(self.app.cfg_path, "w", encoding="utf-8") as f:
                json.dump(dict(self.app.cfg, **dict.fromkeys(varsayilan, bozuk)), f)
            cfg = self.M.load_config(self.app.cfg_path)
            self.assertEqual({k: cfg[k] for k in varsayilan}, varsayilan, bozuk)
        self.app.cfg.update({k: cfg[k] for k in varsayilan})
        self.assertTrue(self.ayarlar())
        ters = {k: not v for k, v in varsayilan.items()}           # geçerli seçimlere dokunulmaz
        with open(self.app.cfg_path, "w", encoding="utf-8") as f:
            json.dump(dict(self.app.cfg, **ters), f)
        cfg = self.M.load_config(self.app.cfg_path)
        self.assertEqual({k: cfg[k] for k in ters}, ters)


class KenardaVerilenDosya(Temel):
    def test_misafir_cikarken_ucan_dosya_kaybolmaz(self):
        self.ac()
        self.app.net.online["right"] = True
        self.gelsin()
        self.ilerle(4)
        m = self.misafirler()[0]
        yol = os.path.join(tempfile.mkdtemp(prefix="maskot_test_"), "not.txt")
        with open(yol, "w") as f:
            f.write("x")
        yazilar = []
        self.app.toast = lambda kim, yazi, ms=0: yazilar.append((kim, yazi))
        self.birak(m, yol)                                # dosya ağzına doğru uçuyor
        self.app.return_home(m)                           # o sırada ekrandan çıktı
        self.ilerle(2)
        self.assertEqual(m.files, [], "gitmiş misafir dosyayı yutmamalı")
        self.assertFalse(m.mouth_open)
        self.assertTrue(os.path.exists(yol))
        self.assertTrue([y for kim, y in yazilar if kim is self.own and "not.txt" in y], yazilar)

    def test_yetismeyen_yazi_indirilenlere_kaydedilir(self):
        self.ac()
        self.app.net.online["right"] = True
        self.gelsin()
        self.ilerle(4)
        m = self.misafirler()[0]
        m.on_drop(types.SimpleNamespace(x_root=m.x, y_root=m.y, action="copy", data="yalnız burada duran yazı"))
        self.app.return_home(m)
        for _ in range(100):
            self.ilerle(0.3)
            if os.path.isdir(self.app.downloads) and os.listdir(self.app.downloads):
                break
            time.sleep(0.02)
        adlar = os.listdir(self.app.downloads)
        self.assertEqual(len(adlar), 1)
        with open(os.path.join(self.app.downloads, adlar[0]), encoding="utf-8-sig") as f:
            self.assertIn("yalnız burada duran yazı", f.read())
        self.assertEqual(m.files, [])


class Erisilebilirlik(Temel):
    def bas(self, w, tus):
        for _ in range(50):                               # odağı başka bir program kapmış olabilir
            w.focus_force()
            self.kok.update()
            if w.focus_get() is w:
                break
        w.event_generate(tus)
        self.kok.update()

    def hepsi(self, w):
        yield w
        for c in list(w.children.values()):
            yield from self.hepsi(c)

    def test_odaklanan_her_sey_adli(self):
        self.ac(colors=["#123456"])
        s = self.ayarlar()
        for sekme in s.TABS:
            s.show(sekme)
            self.kok.update()
            w, gorulen = s.win, set()
            while True:
                w = w.tk_focusNext()
                if w is None or str(w) in gorulen:
                    break
                gorulen.add(str(w))
                bilgi = self.M.Access.describe(w, False)
                self.assertTrue(bilgi and bilgi["name"], f"{sekme}: {w} adsız")
                self.assertTrue(bilgi["state"] & 0x100000, f"{sekme}: {bilgi['name']} odaklanamaz görünüyor")
            self.assertGreater(len(gorulen), 5)

    def test_windowsa_bildirilir(self):
        """Durum değişince Windows'a yazılır ve duyurulur (dışarıdan okunması elle UI Automation ile denendi)."""
        self.ac()
        s = self.ayarlar(tab="Genel")
        erisim = self.M.access()
        self.assertTrue(erisim.svc, "Windows erişilebilirlik hizmeti açılamadı")
        olaylar = []
        asil, erisim.notify = erisim.notify, lambda n, *a: olaylar.append(n)
        self.addCleanup(setattr, erisim, "notify", asil)
        kutu = next(w for w in self.hepsi(s.win) if w.winfo_class() == "Checkbutton" and w["text"] == "Sesler")
        self.bas(kutu, "<space>")
        erisim.sync(s.win)
        self.assertTrue(s.sounds_var.get())
        self.assertTrue(kutu.acc_old["state"] & 0x10, "işaretlendiği bildirilmedi")
        self.assertIn(0x8005, olaylar, "odak duyurulmadı")
        self.assertIn(0x800A, olaylar, "durum değişikliği duyurulmadı")
        s.show("Mesaj")
        self.kok.update()
        s.set_status("Önce bir şey yaz.", "bad")
        olaylar.clear()
        erisim.sync(s.win)
        self.assertIn(0x8019, olaylar, "durum yazısı kendiliğinden okunmaz")

    def test_isareti_kaldirilan_kutu(self):
        """Tk değişkeni "0" yazısı döndürür; işaretsiz kutu işaretli okunuyordu."""
        self.ac()
        s = self.ayarlar(tab="Genel")
        kutu = next(w for w in self.hepsi(s.win) if w.winfo_class() == "Checkbutton" and w["text"] == "Sesler")
        for _ in range(2):
            kutu.invoke()
            self.assertEqual(bool(self.M.Access.describe(kutu, False)["state"] & 0x10), s.sounds_var.get())

    def test_ctrl_tab_mesaj_kutusundan(self):
        self.ac()
        s = self.ayarlar(tab="Mesaj")
        self.bas(s.msg_text, "<Control-Tab>")
        self.assertEqual(s.current_tab, "Gelenler")
        s.show("Mesaj")
        self.bas(s.log_text, "<Control-Shift-Tab>")
        self.assertEqual(s.current_tab, "Kişiler")

    def test_listede_etkin_satir_ve_renkte_odak(self):
        self.ac(contacts=[dict(ALI), dict(VELI), dict(CAN)], colors=["#123456"])
        s = self.ayarlar()
        s.listbox.selection_set(2)
        s.refresh()
        self.assertEqual(s.listbox.index("active"), 2)
        s.show("Görünüm")
        self.bas(s.custom_swatches["#123456"], "<Delete>")
        for _ in range(20):
            self.kok.update()
        self.assertIn(s.win.focus_lastfor(), s.swatches.values())

    def test_sekmeler_klavyeyle(self):
        self.ac()
        s = self.ayarlar()
        self.bas(s.nav_items["Kişiler"][2], "<Down>")
        self.assertEqual(s.current_tab, "Mesaj")
        self.assertIs(s.win.focus_lastfor(), s.nav_items["Mesaj"][2], "oklarla gezerken odak sekmelerde kalmalı")
        self.bas(s.nav_items["Mesaj"][2], "<Down>")
        self.assertEqual(s.current_tab, "Gelenler")
        self.bas(s.nav_items["Gelenler"][2], "<Control-Tab>")
        self.assertEqual(s.current_tab, "Görünüm")
        self.assertTrue(s.win.focus_lastfor().winfo_viewable(), "odak gizli sayfada kaldı")

    def test_gorunum_klavyeyle(self):
        self.ac(colors=["#123456"])
        s = self.ayarlar(tab="Görünüm")
        renkler = list(s.swatches) + ["#123456"]
        self.bas(s.swatches[s.color_var.get()], "<Right>")
        self.assertEqual(s.color_var.get(), renkler[1])
        self.bas(s.swatches[renkler[1]], "<Left>")
        self.bas(s.swatches[renkler[0]], "<Left>")
        self.assertEqual(s.color_var.get(), "#123456")
        self.bas(s.custom_swatches["#123456"], "<Delete>")
        self.assertIn("#123456", self.sorulan[-1])
        self.assertEqual(s.colors, [])
        hat = list(s.hat_items)
        self.bas(s.hat_items[hat[0]], "<Right>")
        self.assertEqual(s.hat_var.get(), hat[1])
        boy = list(s.size_items)
        self.bas(s.size_items[s.size_var.get()], "<Right>")
        self.assertIn(s.size_var.get(), boy)
        for kume in (s.size_items, s.hat_items, {**s.swatches, **s.custom_swatches}):
            self.assertEqual(sum(int(w["takefocus"]) for w in kume.values()), 1, "kümede tek Tab durağı olmalı")

    def test_kisi_listesi_klavyeyle(self):
        self.ac(contacts=[dict(ALI), dict(VELI)])
        s = self.ayarlar()
        self.bas(s.listbox, "<Down>")
        self.assertIsNotNone(s.selected())
        acilan = []
        s.edit = lambda: acilan.append(1)
        self.bas(s.listbox, "<Return>")
        self.assertTrue(acilan)
        ad = s.contacts[s.selected()]["name"]
        self.bas(s.listbox, "<Delete>")
        self.assertIn(ad, self.sorulan[-1])
        self.assertNotIn(ad, [c["name"] for c in s.contacts])

    def test_mesaj_kutusundan_tab_ile_cikilir(self):
        self.ac()
        s = self.ayarlar(tab="Mesaj")
        self.bas(s.msg_text, "<Tab>")
        self.assertEqual(s.draft(), "")
        self.assertIsNot(s.win.focus_lastfor(), s.msg_text)

    def test_onayda_enter_silmez(self):
        """Onay penceresi "Vazgeç"te açılır; Enter odaktaki düğmeye basar."""
        self.ac()
        s = self.ayarlar()
        for tuslar, beklenen in ((("<Return>",), False), (("<Shift-Tab>", "<Return>"), True), (("<Escape>",), False)):
            def surdur(tur=1):
                """Tuşları pencere kapanana kadar yeniden dener: odak başka bir programa kaçmış olabilir."""
                acik = [w for w in s.win.children.values() if w.winfo_class() == "Toplevel" and w.winfo_viewable()]
                if tur > 100:                             # takılıp kalmasın
                    for w in acik:
                        w.destroy()
                    return
                s.win.after(40, lambda: acik and not acik[0].winfo_exists() or surdur(tur + 1))
                gorulen.extend(acik)
                if len(gorulen) > 2:                      # odak pencere açıldıktan birkaç ms sonra oturur
                    ilk = next(w for w in self.hepsi(acik[0]) if w.winfo_class() == "Button" and w["text"] == "Vazgeç")
                    self.assertTrue(ilk.acc["hint"], "soru ekran okuyucuya verilmedi")
                    if not odak:
                        odak.append(acik[0].focus_lastfor() is ilk)
                    ilk.focus_force()
                    for tus in tuslar:
                        if acik[0].winfo_exists():
                            (acik[0].focus_get() or ilk).event_generate(tus)
            odak, gorulen = [], []
            s.win.after(50, surdur)
            self.assertIs(self.asil_ask(s.win, "Sil", "Silinsin mi?", "Sil", "Vazgeç"), beklenen, tuslar)
            self.assertNotIn(False, odak, "pencere güvenli düğmede açılmadı")


if __name__ == "__main__":
    unittest.main()
