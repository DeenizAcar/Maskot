"""
Yenilik önerilerinin (docs/raporlar/yenilik-onerileri.md) testleri. Sınıf adı → öneri numarası.

    py -m unittest testler.test_yenilik -v

Kurulum test_arayuz.py ile aynıdır: sahte ağ, sanal saat, ekranın dışında monitörler; ağa çıkmaz, gerçek ayarlara,
İndirilenler'e ve ~/.claude klasörüne dokunmaz.
"""
import ctypes
import json
import os
import re
import sys
import tempfile
import time
import tkinter as tk
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_arayuz as ta      # noqa: E402
import test_uyum as tu        # noqa: E402

X0, olay = ta.X0, ta.olay


def olay_xy(x, y):
    return types.SimpleNamespace(x=x, y=y)


class Temel(ta.Temel):
    def tikla(self, m):
        """Fareyle tek tık (bas, bırak); çift tık süresi beklenir."""
        m.on_press(olay(m.x + 5, m.y + 5))
        m.on_release(olay(m.x + 5, m.y + 5))
        self.ilerle(1.2)

    def bekle(self, kosul):
        """Dosya işleri gerçek iş parçacığında yapılır, sanal saatte beklenemez: ikisi de ilerler."""
        for _ in range(300):
            self.ilerle(0.3, dek=kosul)
            if kosul():
                return
            time.sleep(0.02)
        self.fail("olmadı")

    def cagri(self):
        """Ağdan yollanan son mesaj."""
        return self.app.net.giden[-1]


class Y03HizliMesaj(Temel):
    def ac(self, **k):
        r = super().ac(**k)
        self.app.net.online["right"] = True
        self.ilerle(2)
        return r

    def test_tek_tik_kutuyu_acar_ve_ziplatir(self):
        self.ac()
        o = self.own
        o.on_press(olay(o.x + 5, o.y + 5))
        o.on_release(olay(o.x + 5, o.y + 5))
        self.assertEqual(o.vy, -12, "tek tık eskisi gibi zıplatmalı")
        self.assertIsNone(self.app.extras.quick, "çift tık olabilir, hemen açılmamalı")
        self.ilerle(1)
        self.assertTrue(self.gorunen(self.app.extras.quick.win))

    def test_cift_tik_ayarlari_acar_kutuyu_acmaz(self):
        self.ac()
        o = self.own
        o.on_press(olay(o.x + 5, o.y + 5))
        o.on_release(olay(o.x + 5, o.y + 5))
        self.ilerle(.1)
        o.on_double(olay(o.x + 5, o.y + 5))
        o.on_release(olay(o.x + 5, o.y + 5))
        self.ilerle(2)
        self.assertIsNotNone(self.app.settings)
        self.assertIsNone(self.app.extras.quick)

    def test_surukleme_kutuyu_acmaz(self):
        self.ac()
        o = self.own
        o.on_press(olay(o.x + 5, o.y + 5))
        o.on_drag(olay(o.x + 80, o.y - 60))
        o.on_release(olay(o.x + 80, o.y - 60))
        self.ilerle(2)
        self.assertIsNone(self.app.extras.quick)

    def test_kapaliysa_acilmaz(self):
        self.ac(quick_msg=False)
        self.tikla(self.own)
        self.assertIsNone(self.app.extras.quick)

    def test_yaz_gonder(self):
        self.ac(contacts=[dict(ta.ALI), dict(ta.VELI)])
        self.tikla(self.own)
        q = self.app.extras.quick
        self.assertEqual(q.to_var.get(), "Ali")
        q.text.insert("1.0", "selam")
        q.send()
        self.assertIsNone(self.app.extras.quick)
        self.ilerle(10, dek=lambda: self.app.net.giden)
        self.assertEqual(self.cagri()[1]["say"], "selam")
        self.assertEqual(self.sorulan, [])

    def test_kapatirken_ve_cikarken_sorar(self):
        self.ac()
        self.tikla(self.own)
        q = self.app.extras.quick
        q.text.insert("1.0", "yarım")
        self.cevap = False
        self.assertFalse(q.close())
        self.assertIs(self.app.extras.quick, q)
        self.cevap = lambda yazi: "çıkmak" in yazi             # çıkışa evet, mesajı bırakmaya hayır
        kapandi = []
        self.kok.destroy = lambda: kapandi.append(1)
        self.app.quit()
        self.assertFalse(kapandi, "yarım mesaj sorulmadan program kapandı")
        self.assertFalse(self.app.update_ready(), "yarım mesaj varken güncelleme kurulmamalı")
        self.cevap = True
        self.app.quit()
        self.assertTrue(kapandi)

    def test_geri_seken_mesaj_kutuya_doner(self):
        self.ac()
        self.app.net.online["right"] = False
        self.tikla(self.own)
        self.app.extras.quick.text.insert("1.0", "gitmeyecek")
        self.app.extras.quick.send()
        self.ilerle(12)
        self.assertEqual(self.app.unsent, ("Ali", "gitmeyecek"))
        self.tikla(self.own)
        self.assertEqual(self.app.extras.quick.draft(), "gitmeyecek")

    def test_bos_kutu_kendiliginden_kapanir_yazili_kalir(self):
        self.ac()
        self.tikla(self.own)
        self.ilerle(40)
        self.assertIsNone(self.app.extras.quick)
        self.tikla(self.own)
        self.app.extras.quick.text.insert("1.0", "x")
        self.ilerle(60)
        self.assertIsNotNone(self.app.extras.quick)

    def test_tam_ekranda_gizlenir(self):
        self.ac()
        self.tikla(self.own)
        self.app.extras.quick.text.insert("1.0", "x")
        self.tam_ekran = True
        self.ilerle(1)
        self.assertFalse(self.gorunen(self.app.extras.quick.win))
        self.tam_ekran = False
        self.ilerle(1)
        self.assertTrue(self.gorunen(self.app.extras.quick.win))

    def test_ayar_kaydedilir(self):
        self.ac()
        s = self.ayarlar()
        self.assertEqual(s.snapshot(), s.saved)
        s.extra.vars["quick_msg"].set(False)
        self.assertNotEqual(s.snapshot(), s.saved)
        s.save()
        with open(self.app.cfg_path, encoding="utf-8") as f:
            self.assertIs(json.load(f)["quick_msg"], False)

    def test_bozuk_ayar(self):
        self.ac(quick_msg="evet")
        self.assertIs(self.app.cfg["quick_msg"], True)


class Y03GeriSeken(Temel):
    """Geri seken mesaj: başka kişiye gitmesin, çıkışta sorulsun."""
    def test_kisi_silindiyse_alici_secilir(self):
        self.ac(contacts=[{"name": "Veli", "addr": "127.0.0.1:5698"}], right="Veli")
        self.app.unsent = ("Ali", "gizli")
        self.app.extras.open_quick()
        k = self.app.extras.quick
        self.assertEqual((k.to_var.get(), k.draft()), ("", "gizli"))
        k.send()
        self.assertIsNone(self.own.say_to)
        k.to_var.set("Veli")
        k.send()
        self.assertEqual(self.own.say_to["name"], "Veli")

    def test_ayarlar_kutusunda_da(self):
        self.ac(contacts=[{"name": "Veli", "addr": "127.0.0.1:5698"}], right="Veli")
        self.app.unsent = ("Ali", "gizli")
        s = self.ayarlar(tab="Mesaj")
        s.refresh()
        s.send_msg()
        self.assertIsNone(self.own.say_to)
        self.assertEqual(s.draft(), "gizli")

    def test_cikista_sorulur(self):
        self.ac()
        self.app.unsent = ("Ali", "gitmeyen yazı")
        self.kok.destroy = lambda: self.fail("çıkmamalıydı")
        self.cevap = lambda yazi: "gitmeyen yazı" not in yazi
        self.app.quit()
        self.assertEqual(self.app.extras.quick.draft(), "gitmeyen yazı")

    def test_tiklayip_firlatinca_kutu_acilmaz(self):
        self.ac()
        self.app.extras.clicked(self.own)
        self.own.on_press(ta.olay(self.own.x, self.own.y))
        self.ilerle(2)
        self.assertIsNone(self.app.extras.quick)


class Y05RahatsizEtme(Temel):
    def sessiz(self, dk=60):
        self.app.extras.quiet_for(dk)

    def test_misafir_gorunmez_hemen_doner(self):
        self.ac()
        self.sessiz()
        self.gelsin(say="selam", say_id="m1", sid="s1")
        self.ilerle(1)
        self.assertTrue(all(m.away for m in self.misafirler()))
        self.ilerle(4)
        adres, msg, yollar, token = self.cagri()
        self.assertEqual((msg["said"], msg["seen"], msg["quiet"]), ("m1", False, True))
        self.app.inbox.put({"type": "_sent", "token": token, "ok": True})
        self.ilerle(1)
        self.assertEqual(self.misafirler(), [])
        self.assertFalse(any(m.say_bubble for m in self.app.mascots))

    def test_sure_bitince_mesaj_ve_dosya_gosterilir(self):
        self.ac()
        self.sessiz()
        self.gelsin(say="bir")
        self.gelsin(say="iki")
        self.gelsin(_paths=[self.dosya("rapor.txt", gelen=True)])
        self.gelsin(say="ben veli", _sender="Veli")
        self.ilerle(60 * 59)
        self.assertEqual(self.inenler(), [])
        self.assertIsNone(self.own.say_bubble)
        self.bekle(lambda: self.inenler())
        self.assertEqual(self.inenler(), ["rapor.txt"])
        self.ilerle(30, dek=lambda: self.own.say_bubble)
        self.assertEqual((self.own.say_from, self.own.say_text), ("Ali", "bir\niki"))
        self.own.say_bubble.tapped()
        self.ilerle(30, dek=lambda: self.own.say_bubble)
        self.assertEqual(self.own.say_text, "ben veli")
        self.own.say_bubble.tapped()
        self.ilerle(5)
        self.assertEqual((self.app.extras.held, self.app.cfg["quiet_held"]), ([], []))
        self.assertEqual(self.hatalar, [])

    def test_kapanip_acilinca_kaybolmaz(self):
        self.ac(quiet_until=self.gelecek(1800), quiet_held=[{"who": "Ali", "text": "bekleyen"}, "bozuk", {"who": 3}])
        self.assertTrue(self.app.extras.quiet())
        self.ilerle(1790)
        self.assertIsNone(self.own.say_bubble)
        self.ilerle(60, dek=lambda: self.own.say_bubble)
        self.assertEqual(self.own.say_text, "bekleyen")

    def test_cok_mesaj_parca_parca_ve_gorulene_kadar_sakli(self):
        """Uzun birikim tek baloncuğa sığdırılmaz; gösterilmeden diskten silinmez; kullanıcı yokken kapanmaz."""
        self.ac(quiet_held=[{"who": "Ali", "text": f"mesaj {i}"} for i in range(10)])
        self.ilerle(60, dek=lambda: self.own.say_bubble)
        self.assertEqual(self.own.say_text, "mesaj 0\nmesaj 1\nmesaj 2\nmesaj 3")
        self.assertEqual(len(self.app.cfg["quiet_held"]), 10)
        self.M.input_idle = lambda: 500
        self.ilerle(300)
        self.assertTrue(self.own.say_bubble)
        self.M.input_idle = lambda: 0
        gorulen = []
        for _ in range(3):
            self.ilerle(60, dek=lambda: self.own.say_bubble)
            gorulen += self.own.say_text.split("\n")
            self.own.say_bubble.tapped()
            self.ilerle(1)
        self.ilerle(5)
        self.assertEqual(gorulen, [f"mesaj {i}" for i in range(10)])
        self.assertEqual(self.app.cfg["quiet_held"], [])

    def test_kullanici_yokken_sakli_mesaj_misafiri_kilitlemez(self):
        self.ac(quiet_held=[{"who": "Ali", "text": "saklı"}])
        self.app.net.online["right"] = True
        self.ilerle(60, dek=lambda: self.own.say_bubble)
        self.assertEqual(self.own.say_text, "saklı")
        self.M.input_idle = lambda: 500
        self.gelsin(say="ben geldim", say_id="m1")
        self.ilerle(30, dek=lambda: self.misafirler() and self.misafirler()[0].say_bubble)
        self.assertTrue(self.misafirler()[0].say_bubble)
        self.assertIsNone(self.own.say_bubble)
        self.assertEqual([h["text"] for h in self.app.cfg["quiet_held"]], ["saklı"])       # görülmedi: diskte duruyor
        self.ilerle(90, dek=lambda: self.own.say_bubble)   # misafir gidince yeniden gösterilir
        self.assertEqual(self.own.say_text, "saklı")
        self.assertEqual(self.hatalar, [])

    def test_okunurken_misafir_baloncugu_kapatmaz(self):
        self.ac(quiet_held=[{"who": "Ali", "text": "saklı"}])
        self.ilerle(60, dek=lambda: self.own.say_bubble)
        self.gelsin(say="ben geldim", say_id="m1")
        self.ilerle(3)
        self.assertTrue(self.own.say_bubble)

    def test_saat_geri_alinirsa_takilmaz(self):
        self.ac()
        self.sessiz()
        self.simdi -= 5 * 86400
        self.assertFalse(self.app.extras.quiet())

    def test_ayarlar_acikken_sure_biterse_yazi_degisir(self):
        self.ac()
        self.sessiz()
        s = self.ayarlar(tab="Ekstra")
        self.assertEqual(len(s.extra.quiet_row.winfo_children()), 2)
        self.ilerle(3601)
        self.assertEqual(len(s.extra.quiet_row.winfo_children()), 3)

    def test_maskot_adli_klasorumdeki_dosyam_tasinmaz(self):
        self.ac()
        d = os.path.join(self.klasor, "maskot_notlarim")
        os.makedirs(d)
        benim = os.path.join(d, "tez.docx")
        with open(benim, "w") as f:
            f.write("tez")
        self.assertFalse(self.M.is_received(benim))
        self.own.files = [benim]
        self.sessiz()
        self.gelsin(_paths=[self.dosya("gelen.txt", gelen=True)])
        self.ilerle(1)
        self.app.extras.quiet_end()
        self.bekle(self.inenler)
        self.assertEqual((self.inenler(), self.own.files), (["gelen.txt"], [benim]))
        self.assertTrue(os.path.exists(benim))

    def test_yazarken_sakli_mesaj_bekler(self):
        self.ac()
        self.app.extras.open_quick()
        self.app.extras.held.append({"who": "Ali", "text": "saklı", "paths": []})
        self.app.extras.quick.text.insert("1.0", "yazıyorum")
        self.ilerle(60)
        self.assertIsNone(self.own.say_bubble)
        self.app.extras.quick.close(force=True)
        self.ilerle(10, dek=lambda: self.own.say_bubble)
        self.assertEqual(self.own.say_text, "saklı")

    def test_evdeyken_donen_ikiz_de_sessiz(self):
        self.ac()
        self.sessiz()
        self.gelsin(owner=self.app.cfg["id"], _paths=[self.dosya("d.txt", gelen=True)])
        self.ilerle(5)
        time.sleep(0.2)
        self.ilerle(5)
        self.assertEqual(self.inenler(), [])
        self.app.extras.quiet_end()
        self.bekle(self.inenler)

    def gelecek(self, sn):
        return 1_790_000_000.0 + sn

    def test_mesaj_dosyaya_hemen_yazilir(self):
        self.ac()
        self.sessiz()
        self.gelsin(say="önemli")
        self.ilerle(1)
        with open(self.app.cfg_path, encoding="utf-8") as f:
            c = json.load(f)
        self.assertEqual([h["text"] for h in c["quiet_held"]], ["önemli"])
        self.assertGreater(c["quiet_until"], self.simdi)

    def test_kendi_maskotum_dosyayla_donerse_dosya_bekler(self):
        self.ac()
        self.own.hide()
        self.own.trip = "Ali"
        self.sessiz()
        self.gelsin(owner=self.app.cfg["id"], _paths=[self.dosya("d.txt", gelen=True)])
        self.ilerle(20)
        self.assertFalse(self.own.away)
        self.assertEqual(self.inenler(), [])
        self.app.extras.quiet_end()
        self.bekle(self.inenler)
        self.assertEqual(self.inenler(), ["d.txt"])

    def test_donus_basarisizsa_gorunmeden_yeniden_dener(self):
        self.ac()
        self.sessiz()
        self.gelsin(say="x")
        self.ilerle(4)
        self.app.inbox.put({"type": "_sent", "token": self.cagri()[3], "ok": False})
        self.ilerle(1)
        self.assertTrue(self.misafirler()[0].away)
        n = len(self.app.net.giden)
        self.ilerle(25)
        self.assertEqual(len(self.app.net.giden), n + 1)

    def test_gonderen_ogrenir(self):
        self.ac()
        self.own.hide()
        self.own.trip = "Ali"
        yazilar = []
        self.app.toast = lambda m, yazi, ms=0: yazilar.append(yazi)
        self.gelsin(owner=self.app.cfg["id"], quiet=True)
        self.ilerle(3)
        self.assertTrue(any("rahatsız" in y for y in yazilar), yazilar)

    def test_ayardan_ac_kapat(self):
        self.ac()
        s = self.ayarlar()
        dugme = lambda: [w for w in s.extra.quiet_row.winfo_children() if w.cget("cursor") == "hand2"]
        self.assertEqual(len(dugme()), 3)
        self.app.extras.quiet_for(30)
        s.extra.draw_quiet()
        self.assertEqual([w.cget("text") for w in dugme()], ["Şimdi bitir"])
        self.assertEqual(s.snapshot(), s.saved, "sessizlik kaydedilmemiş değişiklik sayılmamalı")

    def test_bozuk_sure(self):
        for deger in ("x", None, 9e99, -5, True):
            self.ac(quiet_until=deger)
            self.assertFalse(self.app.extras.quiet(), deger)


class Y22ClaudeHabercisi(Temel):
    def ac(self, var=None, **k):
        d = tempfile.mkdtemp(prefix="maskot_claude_")
        self.addCleanup(ta.shutil.rmtree, d, True)
        self.ayar = os.path.join(d, "settings.json")
        if var is not None:
            with open(self.ayar, "w", encoding="utf-8") as f:
                f.write(var if isinstance(var, str) else json.dumps(var, ensure_ascii=False))
        r = super().ac(**k)
        self.M.claude_settings_path = lambda: self.ayar
        self.haber = self.app.extras.news.path
        os.makedirs(self.haber, exist_ok=True)
        self.app.extras.news.on = True
        self.yazilar = []
        self.app.toast = lambda m, yazi, ms=0: self.yazilar.append(yazi)
        self.ilerle(2)
        return r

    def oku(self):
        with open(self.ayar, encoding="utf-8") as f:
            return json.load(f)

    def gelsin_haber(self, **veri):
        with open(os.path.join(self.haber, f"{next(self.sira)}.json"), "w", encoding="utf-8") as f:
            json.dump(veri, f)

    VAR = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "benim.exe"}]}],
                                      "PreToolUse": [{"matcher": "Bash", "hooks": []}]}, "ğ": "ü"}

    def test_kur_ve_kaldir_eskileri_korur(self):
        self.ac(self.VAR)
        n = self.app.extras.news
        self.assertFalse(n.installed())
        n.install(self.kok)
        self.assertIn(n.command(), self.sorulan[0], "eklenecek komut önceden gösterilmeli")
        self.assertIn(self.ayar, self.sorulan[0])
        c = self.oku()
        self.assertTrue(n.installed())
        self.assertEqual(c["hooks"]["Stop"][0], self.VAR["hooks"]["Stop"][0])
        self.assertEqual((len(c["hooks"]["Stop"]), len(c["hooks"]["Notification"])), (2, 1))
        self.assertEqual((c["model"], c["ğ"], c["hooks"]["PreToolUse"]), ("opus", "ü", self.VAR["hooks"]["PreToolUse"]))
        with open(self.ayar + ".maskot-yedek", encoding="utf-8") as f:
            self.assertEqual(json.load(f), self.VAR)
        n.install(self.kok)                                     # iki kez kurulmaz
        self.assertEqual(len(self.oku()["hooks"]["Stop"]), 2)
        n.uninstall(self.kok)
        self.assertEqual(self.oku(), self.VAR)

    def test_vazgecince_dokunmaz(self):
        self.ac(self.VAR)
        self.cevap = False
        self.app.extras.news.install(self.kok)
        self.assertEqual(self.oku(), self.VAR)
        self.assertFalse(os.path.exists(self.ayar + ".maskot-yedek"))

    def test_dosya_yoksa_olusur(self):
        self.ac()
        self.app.extras.news.install(self.kok)
        self.assertEqual(list(self.oku()), ["hooks"])
        self.app.extras.news.uninstall(self.kok)
        self.assertEqual(self.oku(), {})

    def test_bozuk_dosyaya_dokunmaz(self):
        for bozuk in ("{ // not\n}", "[]", '{"hooks": []}', '{"hooks": {"Stop": {}}}'):
            self.ac(bozuk)
            self.app.extras.news.install(self.kok)
            with open(self.ayar, encoding="utf-8") as f:
                self.assertEqual(f.read(), bozuk)
            self.assertTrue(self.uyarilar)

    def test_komut_gercekten_calisir(self):
        """Kurulan komut, Claude Code'un kullandığı kabukta girdiyi haber dosyasına yazar ve hep 0 döner."""
        import subprocess
        self.ac()
        kabuk = self.M.git_bash()
        if not kabuk:
            self.skipTest("Git Bash yok")
        komut = self.app.extras.news.command()
        r = subprocess.run([kabuk, "-c", komut], input='{"hook_event_name": "Stop", "cwd": "C:/x/Deneme"}'.encode(), capture_output=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
        self.ilerle(3)
        self.assertEqual(self.yazilar, ["Claude işini bitirdi  ·  Deneme"])
        ta.shutil.rmtree(os.path.dirname(self.haber))            # maskot kaldırılmış: hata vermeden geçmeli
        r = subprocess.run([kabuk, "-c", komut], input=b"{}", capture_output=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))

    def test_haber_ziplatir_ve_silinir(self):
        self.ac()
        self.gelsin_haber(hook_event_name="Stop", cwd="C:\\GitHub\\Maskot", last_assistant_message="gizli")
        self.ilerle(3, dek=lambda: self.yazilar)
        self.assertLess(self.own.vy, 0)
        self.assertEqual(self.yazilar, ["Claude işini bitirdi  ·  Maskot"])
        self.assertEqual(os.listdir(self.haber), [])

    def test_yalniz_kullaniciyi_bekleyen_bildirim(self):
        self.ac()
        for tur, beklenen in (("auth_success", 0), ("idle_prompt", 0), ("permission_prompt", 1)):
            self.gelsin_haber(hook_event_name="Notification", notification_type=tur, cwd="C:/a/b")
            self.ilerle(3)
            self.assertEqual(len(self.yazilar), beklenen, tur)
        self.assertIn("bekliyor", self.yazilar[0])

    def test_sessizde_bekler(self):
        self.ac()
        self.app.extras.quiet_for(30)
        self.yazilar.clear()
        for _ in range(2):
            self.gelsin_haber(hook_event_name="Stop", cwd="C:/a/b")
            self.ilerle(3)
        self.assertEqual(self.yazilar, [])
        self.ilerle(1800)
        self.assertEqual([y for y in self.yazilar if "Claude" in y], ["Claude işini bitirdi  ·  b  (2 haber)"])

    def test_bozuk_haber(self):
        self.ac()
        for veri in ("", "{", "[1]", "[" * 200000, '{"cwd": 5, "hook_event_name": "Stop"}'):
            with open(os.path.join(self.haber, "x.json"), "w") as f:
                f.write(veri)
            self.ilerle(3)
            self.assertEqual(os.listdir(self.haber), [], veri)
        self.assertEqual(self.hatalar, [])
        self.assertTrue(self.canli())

    def test_eski_haber_acilista_atilir(self):
        self.ac()
        self.gelsin_haber(hook_event_name="Stop", cwd="C:/a/b")
        self.M.ClaudeNews(self.app)
        self.assertFalse(os.path.exists(self.haber))             # kurulu değilken klasör de açılmaz

    def test_bos_hooks_kurulu_sayilmaz(self):
        self.ac({"hooks": {}, "a": 1})
        n = self.app.extras.news
        self.assertFalse(n.installed())
        n.uninstall(self.kok)
        self.assertEqual(self.oku(), {"hooks": {}, "a": 1})

    def test_silinemeyen_haber_yinelenmez(self):
        self.ac()
        self.M.os.remove = lambda p: (_ for _ in ()).throw(PermissionError())
        self.gelsin_haber(hook_event_name="Stop", cwd="C:/a/b")
        self.ilerle(10)
        self.assertEqual(len(self.yazilar), 1)

    def test_ilk_yedek_korunur(self):
        self.ac(self.VAR)
        n = self.app.extras.news
        for _ in range(2):
            n.install(self.kok)
            n.uninstall(self.kok)
        with open(self.ayar + ".maskot-yedek", encoding="utf-8") as f:
            self.assertEqual(json.load(f), self.VAR)

    def test_cevap_bekleyen_haber_ezilmez(self):
        self.ac()
        self.app.extras.quiet_for(30)
        self.gelsin_haber(hook_event_name="Notification", notification_type="permission_prompt", cwd="C:/a/bir")
        self.gelsin_haber(hook_event_name="Stop", cwd="C:/a/iki")
        self.ilerle(1900)
        self.assertEqual([y for y in self.yazilar if "Claude" in y], ["Claude senden cevap bekliyor  ·  bir  (2 haber)"])

    def test_ayni_anda_gelen_haberler_bozulmaz(self):
        import subprocess
        self.ac()
        kabuk = self.M.git_bash()
        if not kabuk:
            self.skipTest("Git Bash yok")
        isler = [subprocess.Popen([kabuk, "-c", self.app.extras.news.command()], stdin=subprocess.PIPE) for _ in range(8)]
        for i, p in enumerate(isler):
            p.stdin.write(json.dumps({"hook_event_name": "Stop", "cwd": f"C:/x/{i}", "uzun": "ğ" * 50000}).encode())
        for p in isler:
            p.stdin.close()
        for p in isler:
            p.wait()
        self.ilerle(3)
        self.assertRegex(self.yazilar[0], r"\(8 haber\)$")

    def test_powershell_komutu_turkce_klasor(self):
        import subprocess
        self.ac()
        self.M.git_bash = lambda: None
        komut = self.app.extras.news.command()
        veri = json.dumps({"hook_event_name": "Stop", "cwd": "C:/x/İş ğş"}, ensure_ascii=False).encode()
        r = subprocess.run(["powershell", "-NoProfile", "-Command", komut], input=veri, capture_output=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
        self.ilerle(3)
        self.assertEqual(self.yazilar, ["Claude işini bitirdi  ·  İş ğş"])


class Y07PanodanYedirme(Temel):
    def pano(self, deger):
        self.M.read_clipboard = lambda: deger

    def bekle_yutulsun(self, n=1):
        self.bekle(lambda: len(self.own.files) >= n)
        return self.own.files

    def test_resim_png_olur_ve_gidince_silinir(self):
        self.ac()
        px = bytes([1, 2, 3, 0, 250, 251, 252, 0, 0, 0, 0, 0, 9, 8, 7, 0, 10, 20, 30, 0, 40, 50, 60, 0])
        self.pano(("image", (3, 2, px)))
        self.assertTrue(self.app.extras.feed_clipboard())
        yol, = self.bekle_yutulsun()
        self.assertTrue(yol.endswith(".png"))
        img = tk.PhotoImage(file=yol, master=self.kok)
        self.assertEqual((img.width(), img.height()), (3, 2))
        self.assertEqual([tuple(img.get(x, y)) for y in range(2) for x in range(3)],
                         [(3, 2, 1), (252, 251, 250), (0, 0, 0), (7, 8, 9), (30, 20, 10), (60, 50, 40)])
        self.M.forget_made([yol])
        self.assertFalse(os.path.exists(yol))

    def test_yazi_dosya_olur(self):
        self.ac()
        self.pano(("text", "alınacaklar\nsüt"))
        self.app.extras.feed_clipboard()
        yol, = self.bekle_yutulsun()
        with open(yol, encoding="utf-8-sig") as f:
            self.assertEqual(f.read(), "alınacaklar\nsüt")

    def test_cikarken_silinecegi_soylenir(self):
        self.ac()
        self.own.files = [self.dosya("benim.txt")]
        self.assertTrue(self.app.extras.may_quit())        # kendi dosyası yerinde kalır, sorulmaz
        self.assertEqual(self.sorulan, [])
        self.own.files.append(self.M.text_to_file("yalnız burada"))
        self.cevap = False
        self.assertFalse(self.app.extras.may_quit())
        self.assertIn("silinir", self.sorulan[-1])
        self.assertTrue(os.path.exists(self.own.files[-1]))

    def test_yutarken_silinen_dosya(self):
        self.ac()
        p = self.dosya("a.txt")
        self.own.swallow([p], [p], [])
        os.remove(p)
        self.bekle(lambda: self.own.files)
        self.assertFalse(self.own.mouth_open)
        self.assertEqual(self.hatalar, [])

    def test_dosya_yerinde_kalir(self):
        self.ac()
        asil = self.dosya("asil.txt")
        self.pano(("files", [asil, os.path.join(self.klasor, "yok.txt")]))
        self.app.extras.feed_clipboard()
        self.assertEqual(self.bekle_yutulsun(), [asil])
        self.M.forget_made([asil])
        self.assertTrue(os.path.exists(asil))

    def test_bos_pano_ve_mesgul_maskot(self):
        self.ac()
        soz = []
        say = lambda t, k="muted": soz.append((t, k))
        self.pano(None)
        self.app.extras.feed_clipboard(say)
        self.pano(("files", [os.path.join(self.klasor, "yok.txt")]))
        self.app.extras.feed_clipboard(say)
        self.pano(("text", "x"))
        self.own.hide()
        self.app.extras.feed_clipboard(say)
        self.assertEqual([k for _, k in soz], ["bad"] * 3)
        self.assertEqual(self.own.files, [])

    def test_kutuda_ctrl_v(self):
        """Resim ve dosya maskota gider, yazı kutuya yapışır."""
        self.ac()
        self.tikla(self.own)
        kutu = self.app.extras.quick
        asil = self.dosya("a.txt")
        self.M.clipboard_has = lambda *f: True
        self.pano(("files", [asil]))
        kutu.text.event_generate("<<Paste>>")
        self.assertEqual(self.bekle_yutulsun(), [asil])
        self.assertEqual(kutu.draft(), "")
        self.pano(("text", "yazı"))
        self.assertFalse(self.app.extras.feed_clipboard(kutu.say, text_too=False))
        self.assertEqual(self.own.files, [asil])
        self.assertEqual(self.hatalar, [])

    def test_gercek_bitmap(self):
        """Windows'un kendi bitmap'inden pikseller doğru okunuyor mu (panoya dokunmadan)?"""
        self.ac()
        dc, bmp, adres = self.M.new_bitmap(5, 4, 32)
        px = bytes(range(80))
        ctypes.memmove(adres, px, 80)
        w, h, son = self.M.bitmap_pixels(bmp)
        self.M.G32.DeleteDC(dc)
        self.M.G32.DeleteObject(bmp)
        self.assertEqual((w, h), (5, 4))
        self.assertEqual([son[i:i + 3] for i in range(0, 80, 4)], [px[i:i + 3] for i in range(0, 80, 4)])


class Y09SonGelenler(Temel):
    def test_gelen_dosya_listeye_yazilir(self):
        self.ac()
        self.gelsin(_paths=[self.dosya("resim.txt", gelen=True)])
        self.bekle(lambda: self.app.cfg["inbox_log"])
        e, = self.app.cfg["inbox_log"]
        self.assertEqual((e["who"], os.path.basename(e["path"])), ("Ali", "resim.txt"))
        self.assertEqual(e["path"], os.path.join(self.indirilen, "resim.txt"))
        with open(self.app.cfg_path, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["inbox_log"]), 1)
        self.assertEqual(self.M.SENT_BY, {})

    def ornek(self, *adlar):
        os.makedirs(self.indirilen, exist_ok=True)
        yollar = [os.path.join(self.indirilen, a) for a in adlar]
        for y in yollar:
            with open(y, "w") as f:
                f.write("x")
        self.app.extras.log_saved(yollar)
        return yollar

    def test_acma(self):
        """Belge açılır; program çalıştırabilen tür yalnızca klasöründe gösterilir."""
        self.ac()
        acilan, gosterilen = [], []
        self.M.os.startfile = acilan.append
        self.M.subprocess.Popen = lambda a, **k: gosterilen.append(a[-1])
        belge, prog, kisayol = self.ornek("a.pdf", "kur.EXE", "x.url")
        x = self.app.extras
        self.assertTrue(x.open_logged(belge) and x.open_logged(prog) and x.open_logged(kisayol))
        self.assertEqual((acilan, gosterilen), ([belge], [prog, kisayol]))     # .url içinde web adresi yok: açılmaz
        os.remove(belge)
        self.assertFalse(x.open_logged(belge))

    def test_sekme(self):
        self.ac()
        a, b = self.ornek("a.txt", "b.txt")
        os.remove(a)
        s = self.ayarlar(tab="Gelenler")
        yazi = s.got.list.get("1.0", "end")
        self.assertLess(yazi.index("b.txt"), yazi.index("a.txt"))              # yeni olan üstte
        self.assertEqual(yazi.count("yerinde yok"), 1)
        self.assertEqual(s.snapshot(), s.saved)
        self.cevap = False
        s.got.clear()
        self.assertEqual(len(self.app.cfg["inbox_log"]), 2)
        self.cevap = True
        s.got.clear()
        self.assertEqual(self.app.cfg["inbox_log"], [])
        self.assertTrue(os.path.exists(b))                                     # dosyaya dokunulmaz
        self.assertEqual(self.hatalar, [])

    def test_sinir_ve_bozuk_ayar(self):
        self.ac(inbox_log=[1, {"path": 3}, {"who": "Ali", "path": "C:/yok.txt", "t": "x", "size": "?"}])
        self.assertEqual(len(self.app.cfg["inbox_log"]), 1)
        self.ayarlar(tab="Gelenler")
        self.ornek(*[f"d{i}.txt" for i in range(self.M.INBOX_LOG_MAX + 3)])
        self.assertEqual(len(self.app.cfg["inbox_log"]), self.M.INBOX_LOG_MAX)
        self.assertEqual(self.hatalar, [])


class Y11Simge(Temel):
    def is_(self, ad):
        """Menüdeki iş (alt menüler dahil)."""
        def ara(oge):
            for o in oge:
                if o and isinstance(o[1], list):
                    yield from ara(o[1])
                elif o:
                    yield o
        return dict(ara(self.app.extras.tray_menu()))[ad]

    def test_gizle_goster(self):
        self.ac()
        self.is_("Maskotu gizle")()
        self.assertFalse(self.gorunen(self.own.win))
        self.assertFalse(any(self.gorunen(w) for w, _ in self.app.portals.values()))
        self.gelsin(say="gizliyken")
        self.ilerle(60)
        self.assertFalse(self.gorunen(self.own.win))
        self.assertIsNone(self.is_("Panodakini yedir"))
        self.is_("Maskotu göster")()
        self.assertTrue(self.gorunen(self.own.win))
        self.ilerle(30, dek=lambda: self.own.say_bubble)
        self.assertEqual(self.own.say_text, "gizliyken")
        self.assertEqual(self.hatalar, [])

    def test_gizliyken_simge_ve_ikinci_kopya_gosterir(self):
        self.ac()
        self.app.extras.set_hidden(True)
        self.app.extras.tray_click()
        self.assertFalse(self.app.extras.hidden)
        self.assertIsNone(self.app.settings)
        self.app.extras.tray_click()
        self.assertTrue(self.app.settings)
        self.app.settings.close()
        self.app.extras.set_hidden(True)
        self.app.inbox.put({"type": "_show"})
        self.ilerle(1)
        self.assertTrue(self.gorunen(self.own.win))

    def test_gizliyken_sessizlik_suresi_dolarsa(self):
        self.ac()
        self.is_("30 dakika")()
        self.app.extras.set_hidden(True)
        self.ilerle(3600)
        self.assertTrue(self.app.extras.quiet())
        self.app.extras.set_hidden(False)
        self.ilerle(2)
        self.assertEqual((self.app.extras.quiet(), self.app.cfg["quiet_until"]), (False, 0))
        self.is_("1 saat")()
        self.is_("Sessizliği bitir")()
        self.assertFalse(self.app.extras.quiet())

    def test_mesaj_yaz(self):
        self.ac()
        self.app.extras.set_hidden(True)
        self.is_("Mesaj yaz…")()
        self.assertTrue(self.app.extras.quick)
        self.app.extras.quick.close(force=True)
        self.own.hide()
        self.is_("Mesaj yaz…")()                      # maskot yokken Ayarlar > Mesaj açılır
        self.assertEqual(self.app.settings.current_tab, "Mesaj")

    def test_tam_ekranda_mesaj_yaz_ayarlari_acar(self):
        self.ac()
        self.tam_ekran = True
        self.app.update_hidden()
        self.is_("Mesaj yaz…")()                      # kutu görünmezdi
        self.assertIsNone(self.app.extras.quick)
        self.assertEqual(self.app.settings.current_tab, "Mesaj")

    def test_gercek_simge_eklenir_ve_silinir(self):
        """Windows'a gerçekten bir simge eklenir, menüsü kurulur ve kapanınca geride kalmaz."""
        self.ac()
        t = self.M.Tray(self.app, os.path.join(ta.KOK, "maskot.ico"))
        self.assertTrue(t.ready.wait(5) and t.hwnd)
        jobs = []
        menu = t.build(self.app.extras.tray_menu(), jobs)
        self.assertEqual(self.M.U32.GetMenuItemCount(ctypes.c_void_p(menu)), 10)
        self.M.U32.DestroyMenu(menu)
        self.M.U32.PostMessageW(t.hwnd, t.CALLBACK, 1, t.CLICK)
        for _ in range(100):
            self.ilerle(0.5)
            if self.app.settings:
                break
            time.sleep(0.02)
        self.assertTrue(self.app.settings)
        t.stop()
        self.assertFalse(t.thread.is_alive())
        self.assertFalse(t.notify(2))                 # zaten silinmiş


class Y15Tepkiler(Temel):
    def misafir(self, **k):
        self.app.net.online["right"] = True
        self.gelsin(**k)
        self.ilerle(4)
        return self.misafirler()[0]

    def test_misafire_tikla_tepki_ver_evine_gotursun(self):
        self.ac()
        m = self.misafir()
        self.tikla(m)
        bar = self.app.extras.bar
        self.assertTrue(bar and self.gorunen(bar.win))
        bar.pick("heart")
        self.assertIsNone(self.app.extras.bar)
        self.assertIn(("react", "heart"), self.app.extras.look(m))
        self.ilerle(40, dek=lambda: self.app.net.giden)
        self.assertEqual(self.cagri()[1]["react"], "heart")
        self.assertEqual(self.hatalar, [])

    def test_baloncuktan_tepki(self):
        self.ac()
        m = self.misafir(say="selam", say_id="m1")
        c = m.say_bubble.canvas
        x0, y0, x1, y1 = c.bbox("like")
        self.kok.update()
        c.event_generate("<Motion>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
        c.event_generate("<Button-1>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
        self.assertEqual((m.react, m.say_seen, m.say_bubble), ("like", True, None))
        self.ilerle(20, dek=lambda: self.app.net.giden)
        i = self.cagri()[1]
        self.assertEqual((i["react"], i["said"], i["seen"]), ("like", "m1", True))

    def test_buyuk_olcekte_tepkiler_yazilarla_cakismaz(self):
        for olcek in (1, 1.25, 1.5, 2):
            self.ac(olcek=olcek)
            b = self.misafir(say="selam", say_id="m1").say_bubble
            c = b.canvas
            yazi = [c.bbox(i) for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "text") in ("↩ cevap yaz", "kapat ✕")]
            self.assertEqual(len(yazi), 2)
            for key in self.M.REACTIONS:
                x0, y0, x1, y1 = c.bbox(key)
                self.assertTrue(0 <= x0 and x1 <= b.W and y1 <= b.H - b.TAIL, (olcek, key))
                for a in yazi:
                    self.assertFalse(x0 < a[2] and a[0] < x1 and y0 < a[3] and a[1] < y1, (olcek, key))
            self.kapat()

    def test_tepki_yoksa_alan_da_yok(self):
        self.ac()
        self.misafir()
        self.ilerle(40, dek=lambda: self.app.net.giden)
        self.assertNotIn("react", self.cagri()[1])

    def donus(self, **k):
        self.app.toast = lambda m, yazi, ms=0: self.yazi.append(yazi)
        self.yazi = []
        self.own.hide()
        self.own.trip = "Ali"
        self.gelsin(owner=self.app.cfg["id"], **k)
        self.ilerle(4)

    def test_maskotum_tepkiyle_doner(self):
        self.ac(msg_log=[{"id": "m1", "dir": "out", "who": "Ali", "text": "x", "t": 1, "ok": True}])
        self.donus(react="laugh", said="m1", seen=True)
        self.assertIn(("react", "laugh"), self.app.extras.look(self.own))
        self.assertIn("Ali: 😂", self.yazi)
        self.assertIn("😂", self.ayarlar(tab="Mesaj").log_text.get("1.0", "end"))
        self.ilerle(10)
        self.assertIsNone(self.app.extras.look(self.own))
        self.assertEqual(self.hatalar, [])

    def test_bozuk_tepki(self):
        self.ac(msg_log=[{"id": "m1", "dir": "out", "who": "Ali", "text": "x", "t": 1, "react": []}])
        self.ayarlar(tab="Mesaj")
        for v in ("yok", 5, None, ["heart"], {}):
            self.donus(react=v)
            self.assertFalse(self.app.extras.look(self.own))
        self.assertEqual(self.hatalar, [])

    def test_dosya_getiren_mesgul_misafire_de_verilir(self):
        self.ac()
        self.gelsin(_paths=[self.dosya("a.txt", gelen=True)])
        self.ilerle(20, dek=lambda: self.misafirler() and self.misafirler()[0].busy)
        m = self.misafirler()[0]
        m.on_press(olay(m.x + 5, m.y + 5))
        self.app.extras.bar.pick("like")
        self.assertEqual(m.react, "like")
        self.assertFalse(m.dragging)

    def test_cubuk_kendiliginden_kapanir(self):
        self.ac()
        m = self.misafir()
        self.tikla(m)
        self.ilerle(7)
        self.assertIsNone(self.app.extras.bar)
        self.app.extras.open_react(self.own)                 # kendi maskotuma tepki verilmez
        self.assertIsNone(self.app.extras.bar)


class Y18Uyku(Temel):
    GUNDUZ, GECE = (2026, 9, 21, 14), (2026, 9, 22, 1)

    def ac(self, saat=GUNDUZ, **k):
        super().ac(**k)
        self.ilerle(3)
        self.simdi = max(self.simdi, time.mktime((*saat, 0, 0, 0, 0, -1)))
        self.own.last_touch = self.simdi
        self.ilerle(1)
        self.x = self.app.extras

    def test_gunduz_on_dakikada_uyur_dokununca_uyanir(self):
        self.ac()
        self.ilerle(500)
        self.assertFalse(self.x.asleep)
        self.ilerle(150)
        self.assertTrue(self.x.asleep)
        yer = self.own.x
        self.ilerle(120)
        self.assertEqual((self.own.x, self.own.walk_dir), (yer, 0), "uyurken gezmemeli")
        self.assertTrue(self.own.pose()[5], "gözleri kapalı olmalı")
        self.assertNotIn("bag", self.x.look(self.own))
        self.assertTrue(self.own.resting(), "uyurken döngü yavaş kalmalı")
        self.own.on_press(olay(self.own.x + 5, self.own.y + 5))
        self.own.on_release(olay(self.own.x + 5, self.own.y + 5))
        self.ilerle(.5)
        self.assertFalse(self.x.asleep)
        self.assertIsNone(self.x.look(self.own))
        self.assertEqual(self.hatalar, [])

    def test_gece_tulumla_erken_uyur(self):
        self.ac(self.GECE)
        self.ilerle(140)
        self.assertTrue(self.x.asleep)
        self.assertIn("bag", self.x.look(self.own))
        self.own.pose_rects(self.own.pose())

    def test_misafir_uyandirir_sonra_yeniden_dalar(self):
        self.ac()
        self.ilerle(700)
        self.app.net.online["right"] = True
        self.gelsin()
        self.ilerle(3)
        self.assertFalse(self.x.asleep)
        self.ilerle(60, dek=lambda: self.app.net.giden)
        self.app.on_sent(self.cagri()[3], True)
        self.assertEqual(self.misafirler(), [])
        self.ilerle(100)
        self.assertTrue(self.x.asleep)

    def test_uyurken_gelen_mesaj_gosterilir(self):
        self.ac()
        self.ilerle(700)
        self.gelsin(say="kalk")
        self.ilerle(20, dek=lambda: any(m.say_bubble for m in self.app.mascots))
        self.assertTrue(any(m.say_bubble for m in self.app.mascots))

    def test_kapaliysa_uyumaz(self):
        self.ac(sleep=False)
        self.ilerle(1500)
        self.assertFalse(self.x.asleep)

    def test_dosya_tutarken_uyumaz(self):
        self.ac()
        self.birak(self.own, self.dosya())
        self.ilerle(1000)
        self.assertFalse(self.x.asleep)


class Y19OzelGunler(Temel):
    def gun(self, *ymd, **k):
        self.ac(**k)
        self.simdi = time.mktime((*ymd, 12, 0, 0, 0, 0, -1))
        self.ilerle(3)

    def test_gunler(self):
        self.ac()
        h = self.M.season_hat
        self.assertEqual([h("2026-12-23"), h("2026-12-24"), h("2026-12-31"), h("2027-01-01"), h("2027-01-02"), h("2027-03-21")],
                         [None, "yilbasi", "yilbasi", "yilbasi", None, "cicek"])
        self.assertEqual([h("2027-05-04", "05-04"), h("2026-12-31", "12-31"), h("2027-02-28", "02-29"), h("2028-02-28", "02-29"),
                          h("2028-02-29", "02-29")], ["pasta", "pasta", "pasta", None, "pasta"])

    def test_takar_ertesi_gun_geri_doner_ayar_degismez(self):
        self.gun(2027, 1, 1, hat="tac")
        self.assertEqual((self.own.hat, self.app.cfg["hat"]), ("yilbasi", "tac"))
        self.simdi += 86400
        self.ilerle(3)
        self.assertEqual(self.own.hat, "tac")

    def test_o_gun_baska_secilirse_o_kalir(self):
        self.gun(2026, 12, 31)
        s = self.ayarlar(tab="Görünüm")
        s.hat_var.set("kep")
        s.on_look_change()
        self.ilerle(3)
        self.assertEqual(self.own.hat, "kep")
        s.save()
        self.ilerle(3)
        self.assertEqual(self.own.hat, "kep")
        self.simdi += 86400                                # yılbaşı dönemi sürüyor (1 Ocak): yine onunki
        self.ilerle(3)
        self.assertEqual(self.own.hat, "kep")

    def test_cikarma_o_donem_icin_gecerli(self):
        self.ac()
        f = self.M.season_skipped
        self.assertTrue(f("2026-12-24", "2026-12-24"))
        self.assertTrue(f("2027-01-01", "2026-12-24"))
        self.assertFalse(f("2027-12-24", "2027-01-01"))    # gelecek yılbaşı yeniden takar
        self.assertFalse(f("2027-03-21", "2026-12-31"))
        self.assertFalse(f("2026-12-28", "2026-12-24", "12-28"))       # doğum günü ayrı gün
        self.assertTrue(f("2026-12-29", "2026-12-24", "12-28"))
        self.assertFalse(f("2026-12-24", ""))
        self.assertFalse(f("2026-12-24", "bozuk"))

    def test_bugunkunu_cikar_ve_yeniden_tak(self):
        self.gun(2026, 12, 25, hat="tac")
        self.assertEqual(self.own.hat, "yilbasi")

        def bas(s):
            w = s.extra.season_row.winfo_children()[-1]
            for _ in range(50):                            # odağı başka bir program kapmış olabilir
                w.focus_force()
                self.kok.update()
                if w.focus_get() is w:
                    break
            w.event_generate("<Return>")
        x = self.app.extras
        s = self.ayarlar(tab="Ekstra")
        self.assertEqual(len(s.extra.season_row.winfo_children()), 2)
        bas(s)
        self.assertEqual(s.snapshot(), s.saved)            # hemen uygulandı, "kaydetmeden çıkılsın mı" sorulmaz
        s.close()
        self.ilerle(3)
        self.assertEqual((self.own.hat, self.app.cfg["season_skip"]), ("tac", "2026-12-25"))
        self.simdi += 3 * 86400
        self.ilerle(3)
        self.assertEqual(self.own.hat, "tac")
        s = self.ayarlar(tab="Ekstra")
        bas(s)
        s.close()
        self.ilerle(3)
        self.assertEqual((self.own.hat, x.todays_hat()), ("yilbasi", "yilbasi"))

    def test_siradan_gunde_dugme_yok(self):
        self.gun(2027, 5, 4)
        self.assertEqual(self.ayarlar(tab="Ekstra").extra.season_row.winfo_children(), [])

    def test_ayarlara_bakip_kapatmak_bozmaz(self):
        self.gun(2026, 12, 31)
        self.ayarlar().close()
        self.ilerle(3)
        self.assertEqual(self.own.hat, "yilbasi")

    def test_kapali(self):
        self.gun(2026, 12, 31, season_hats=False)
        self.assertEqual(self.own.hat, "yok")

    def test_dogum_gunu_secimi(self):
        self.ac()
        s = self.ayarlar(tab="Ekstra")
        x = s.extra
        x.day_var.set("30")
        self.assertEqual((s.dirty() if hasattr(s, "dirty") else False, x.birthday()), (False, ""))
        self.assertTrue(x.birth_hint.cget("text"))
        x.month_var.set("Şubat")
        self.assertEqual((x.birthday(), x.birth_hint.cget("text")), ("", "Böyle bir gün yok"))
        x.day_var.set("9")
        self.assertEqual((x.birthday(), x.birth_hint.cget("text")), ("02-09", ""))
        s.save()
        self.assertEqual(self.app.cfg["birthday"], "02-09")
        s = self.ayarlar(tab="Ekstra")
        self.assertEqual((s.extra.day_var.get(), s.extra.month_var.get()), ("9", "Şubat"))

    def test_ekstra_sekmesi_kayar_tekerlek_secimi_degistirmez(self):
        self.ac()
        s = self.ayarlar(tab="Ekstra")
        s.content.config(height=250)                        # küçük ekran
        s.sheet_size = s.sheet_size[0], 250
        s.lay_out()
        self.kok.update()
        tuval = s.view
        kutu = next(w for r in s.extra.page.winfo_children() for w in r.winfo_children() if w.winfo_class() == "TCombobox")
        self.assertGreater(s.extra.page.winfo_reqheight(), tuval.winfo_height())
        self.assertEqual(tuval.canvasy(0), 0)
        kutu.event_generate("<MouseWheel>", delta=-120)
        self.assertGreater(tuval.canvasy(0), 0)
        self.assertEqual(s.extra.day_var.get(), "–")
        self.assertGreaterEqual(tuval.winfo_width(), s.extra.page.winfo_reqwidth())

    def test_bozuk_ayar(self):
        for v in ("13-40", "abc", "1-1", 5, None, "02-30"):
            self.ac(birthday=v, season_skip=3)
            self.assertEqual((self.app.cfg["birthday"], self.app.cfg["season_skip"]), ("", ""))
            self.kapat()

    def test_yeni_aksesuar_adi_eski_surumde_bos_gorunur(self):
        """Eski sürüm tanımadığı adı "yok" sayar; biz de tanımadığımızı öyle sayarız."""
        self.ac()
        self.gelsin(hat="henuz_olmayan")
        self.ilerle(3)
        self.assertEqual(self.misafirler()[0].hat, "yok")


class Y06EkranYedirme(Temel):
    """Gerçek ekran okunmaz: capture_screen taklit edilir, yalnızca hangi alanın istendiğine bakılır."""
    def ac(self, **k):
        super().ac(**k)
        self.istenen = []
        self.M.virtual_screen = lambda: (X0, 0, 1920, 1080)          # karartma kullanıcının ekranında açılmasın
        self.M.capture_screen = lambda *a: self.istenen.append((a, self.gorunen(self.own.win))) or (2, 2, b"\0" * 16)
        self.ilerle(2)

    def sec(self, x0, y0, x1, y1):
        s = self.app.extras.snip
        s.press(olay_xy(x0, y0))
        s.drag(olay_xy(x1, y1))
        s.release(olay_xy(x1, y1))

    def test_secilen_alan_yutulur_maskot_resimde_yok(self):
        self.ac()
        self.app.extras.open_quick()
        q = self.app.extras.quick
        q.text.insert("1.0", "bak")
        self.app.extras.feed_screen(q.say)
        s = self.app.extras.snip
        self.kok.update()
        self.assertFalse(self.gorunen(self.own.win))
        self.assertFalse(self.gorunen(q.win))
        self.sec(300, 200, 100, 80)                          # ters yönde çizmek de olur
        self.ilerle(1)
        self.assertEqual(self.istenen, [((s.x + 100, s.y + 80, 200, 120), False)])
        self.bekle(lambda: self.own.files)
        self.assertRegex(os.path.basename(self.own.files[0]), r"^ekran-.*\.png$")
        self.assertTrue(self.gorunen(self.own.win) and self.gorunen(q.win))
        self.assertEqual(q.draft(), "bak")
        self.assertFalse(self.app.extras.hidden)
        self.assertEqual(self.hatalar, [])

    def test_vazgecmek_ve_yanlislikla_tik(self):
        self.ac()
        self.app.extras.feed_screen()
        self.sec(50, 50, 52, 51)
        self.assertTrue(self.app.extras.snip, "küçük tık seçim sayılmaz")
        self.app.extras.snip.cancel()
        self.ilerle(1)
        self.assertEqual((self.istenen, self.own.files, self.app.extras.snip), ([], [], None))
        self.assertTrue(self.gorunen(self.own.win))

    def test_mesgulken_acilmaz(self):
        self.ac()
        self.own.busy = True
        self.app.extras.feed_screen()
        self.assertIsNone(self.app.extras.snip)

    def test_ekran_okunamazsa_maskot_geri_gelir(self):
        self.ac()
        self.M.capture_screen = lambda *a: (_ for _ in ()).throw(OSError("yok"))
        self.app.extras.feed_screen()
        self.sec(0, 0, 50, 50)
        self.ilerle(1)
        self.assertTrue(self.gorunen(self.own.win))
        self.assertEqual((self.own.files, self.hatalar), ([], []))

    def test_kutu_secerken_acik_kalir_kapanirsa_hatayi_maskot_soyler(self):
        self.ac()
        x = self.app.extras
        x.open_quick()
        q, soylenen = x.quick, []
        x.feed_screen(q.say)
        q.left()                                           # odak seçim penceresine geçti
        self.assertIs(x.quick, q)
        q.close(force=True)
        self.app.toast = lambda m, yazi, ms=0: soylenen.append(yazi)
        self.M.capture_screen = lambda *a: (_ for _ in ()).throw(OSError("yok"))
        x.snip.close((0, 0, 50, 50))
        self.ilerle(1)
        self.assertEqual(soylenen, ["Ekran okunamadı: yok"])
        self.assertIsNone(x.snip)
        self.assertEqual(self.hatalar, [])

    def test_secerken_gelen_mesaj_bekler(self):
        self.ac()
        self.app.extras.feed_screen()
        self.gelsin(say="selam")
        self.ilerle(10)
        self.assertFalse(any(m.say_bubble for m in self.app.mascots))
        self.app.extras.snip.cancel()
        self.ilerle(20, dek=lambda: any(m.say_bubble for m in self.app.mascots))
        self.assertTrue(any(m.say_bubble for m in self.app.mascots))

    def test_gercek_yakalama_calisir(self):
        """Tek pikselden küçük bir köşe okunur; içeriğine bakılmaz, yalnızca boyu denetlenir."""
        super().ac()
        w, h, veri = self.M.capture_screen(0, 0, 4, 3)
        self.assertEqual((w, h, len(veri)), (4, 3, 48))


class Y08BirkacKisiye(Temel):
    KISILER = [{"name": n, "addr": f"127.0.0.1:{5690 + i}"} for i, n in enumerate(("Ali", "Veli", "Ayşe"))]

    def ac(self, **k):
        super().ac(contacts=self.KISILER, right="Ali", **k)
        self.app.contact_online = lambda c: c["name"] not in self.kapali
        self.kapali, self.yazilar = set(), []
        self.app.toast = lambda m, yazi, ms=0: self.yazilar.append(yazi)
        self.ilerle(2)

    def git_don(self, n):
        """n. gönderim olsun, karşı taraf alsın, maskot eve dönsün."""
        self.ilerle(60, dek=lambda: len(self.app.net.giden) == n)
        self.assertEqual(len(self.app.net.giden), n)
        adres, ileti, yollar, jeton = self.cagri()
        self.assertTrue(all(os.path.exists(p) for p in yollar))
        self.app.on_sent(jeton, True)
        self.gelsin(owner=self.app.cfg["id"])
        self.ilerle(1)
        return adres[1], ileti.get("say"), [os.path.basename(p) for p in yollar]

    def test_mesaj_ve_dosya_hepsine_gider(self):
        self.ac()
        self.own.files = [self.dosya("rapor.txt"), self.M.text_to_file("not")]
        yapilan = self.own.files[1]
        self.app.extras.open_quick()
        q = self.app.extras.quick
        q.text.insert("1.0", "selam")
        self.M.pick_people = lambda *a: ["Ali", "Veli", "Ayşe"]
        q.pick_many()
        self.assertEqual(q.to_var.get(), "3 kişi")
        q.send()
        self.assertIsNone(self.app.extras.quick)
        gidenler = [self.git_don(i) for i in (1, 2, 3)]
        self.assertEqual([(p, s, d[0], len(d)) for p, s, d in gidenler], [(5690 + i, "selam", "rapor.txt", 2) for i in range(3)])
        self.ilerle(10)
        self.assertIsNone(self.app.extras.tour)
        self.assertEqual((self.own.files, os.path.exists(yapilan)), ([], False), "geçici dosya ancak tur bitince silinir")
        self.assertTrue(os.path.exists(self.dosya("rapor.txt")))
        self.assertIn("Ali, Veli, Ayşe: gitti ✓", self.yazilar)
        self.assertEqual([e["ok"] for e in self.app.cfg["msg_log"]], [True] * 3)
        self.assertEqual(self.hatalar, [])

    def test_cevrimdisi_atlanir_sonunda_soylenir(self):
        self.ac()
        self.kapali = {"Veli"}
        self.own.files = [self.dosya()]
        self.assertIsNone(self.app.extras.start_tour(["Veli", "Ayşe"], "selam"))
        self.assertEqual(self.git_don(1)[0], 5692)
        self.ilerle(15)
        self.assertIn("Ayşe: gitti ✓  ·  Veli: çevrimdışı ✗", self.yazilar)
        self.assertEqual((len(self.own.files), self.app.unsent), (1, ("Veli", "selam")), "yeniden denenebilmeli")

    def test_yalniz_dosya(self):
        self.ac()
        self.own.files = [self.dosya()]
        self.app.extras.start_tour(["Ali", "Veli"], "")
        self.assertEqual([self.git_don(i)[1] for i in (1, 2)], [None, None])
        self.ilerle(10)
        self.assertEqual(self.app.cfg["msg_log"], [])

    def test_tur_bitirilir(self):
        self.ac()
        self.app.extras.start_tour(["Ali", "Veli", "Ayşe"], "selam")
        self.git_don(1)
        self.app.extras.ask_tour()
        self.assertIn("Veli, Ayşe", self.sorulan[-1])
        self.ilerle(30)
        self.assertIsNone(self.app.extras.tour)
        self.assertEqual(len(self.app.net.giden), 1)

    def test_turda_geri_alinan_dosya_kalanlara_gitmez(self):
        self.ac()
        self.own.files = [self.dosya("gizli.txt")]
        self.app.extras.start_tour(["Ali", "Veli"], "selam")
        self.assertEqual(self.git_don(1)[2], ["gizli.txt"])
        self.app.open_settings(self.own)                   # açıkken tur bekler
        s = self.app.settings
        self.own.files = list(self.app.extras.tour.files)
        self.ilerle(5)
        s.give_back()
        s.close()
        self.assertEqual(self.git_don(2)[1:], ("selam", []))
        self.assertTrue(os.path.exists(self.dosya("gizli.txt")))
        self.assertEqual(self.hatalar, [])

    def test_bos_ve_cikis(self):
        self.ac()
        self.assertTrue(self.app.extras.start_tour(["Ali", "Veli"], ""))
        self.app.extras.start_tour(["Ali", "Veli"], "selam")
        self.assertFalse(self.app.update_ready())
        self.cevap = lambda yazi: "uğramadı" not in yazi
        self.kok.destroy = lambda: self.fail("çıkmamalıydı")
        self.app.quit()

    def test_kisi_secme_penceresi(self):
        self.ac()
        sonuc = []

        def bekle(d):
            d.box.selection_set(2)
            d.done(True)
        self.own.win.wait_window = bekle
        sonuc = self.M.pick_people(self.own.win, self.app, ["Ali"])
        self.assertEqual(sonuc, ["Ali", "Ayşe"])


class Uyum(unittest.TestCase):
    """Android'deki karşılıklar (Extras.kt) PC ile aynı mı? Kotlin yazı olarak okunur."""
    with open(os.path.join(ta.KOK, "android", "app", "src", "main", "java", "com", "agmaskotu", "Extras.kt"), encoding="utf-8") as _f:
        KT = _f.read()

    def cizim(self, ad):
        govde = re.search(rf"val {ad} = listOf\((.*?)\)", self.KT, re.S)[1]
        return re.findall(r'"([^"]*)"', govde)

    def test_ayar_adlari(self):
        bayrak = re.search(r"val flags = linkedMapOf\((.*?)\n    \)", self.KT, re.S)[1]
        for ad, deger in re.findall(r'"(\w+)" to (true|false)', bayrak):
            self.assertEqual(tu.m.EXTRA_DEFAULTS[ad], deger == "true", ad)

    def test_sureler(self):
        kt = re.findall(r'(\d+) to "([^"]+)"', re.search(r"val QUIET_CHOICES = listOf\((.*)\)", self.KT)[1])
        self.assertEqual([(int(a), b) for a, b in kt], list(tu.m.QUIET_CHOICES))

    def test_rozetler(self):
        self.assertEqual(self.cizim("MOON"), tu.m.MOON)

    def test_uyku(self):
        self.assertEqual((self.cizim("SLEEP_Z1"), self.cizim("SLEEP_Z2"), self.cizim("SLEEP_BAG")), (*tu.m.SLEEP_Z, tu.m.SLEEP_BAG))
        for ad in ("SLEEP_AFTER", "SLEEP_NIGHT", "SLEEP_AGAIN", "SLEEP_BAG_ROW"):
            self.assertEqual(int(re.search(rf"val {ad} = (\d+)", self.KT)[1]), getattr(tu.m, ad), ad)

    def test_tepkiler(self):
        kt = {ad: (yazi, re.findall(r'"([^"]*)"', satirlar)) for ad, yazi, satirlar in
              re.findall(r'"(\w+)" to Reaction\("([^"]+)", listOf\((.*?)\)\)', self.KT)}
        self.assertEqual(kt, {k: (tu.m.REACTION_TEXT[k], v) for k, v in tu.m.REACTIONS.items()})
        renk = dict(re.findall(r"'(\w)' to 0xFF(\w{6})", re.search(r"REACTION_COLORS = mapOf\((.*)\)", self.KT)[1]))
        self.assertEqual({k: "#" + v.lower() for k, v in renk.items()}, tu.m.REACTION_COLORS)


if __name__ == "__main__":
    unittest.main()
