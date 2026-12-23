"""
Yenilik önerilerinin (docs/raporlar/yenilik-onerileri.md) testleri. Sınıf adı → öneri numarası.

    py -m unittest testler.test_yenilik -v

Kurulum test_arayuz.py ile aynıdır: sahte ağ, sanal saat, ekranın dışında monitörler; ağa çıkmaz, gerçek ayarlara,
İndirilenler'e ve ~/.claude klasörüne dokunmaz.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_arayuz as ta      # noqa: E402

X0, olay = ta.X0, ta.olay


class Temel(ta.Temel):
    def tikla(self, m):
        """Fareyle tek tık (bas, bırak); çift tık süresi beklenir."""
        m.on_press(olay(m.x + 5, m.y + 5))
        m.on_release(olay(m.x + 5, m.y + 5))
        self.ilerle(1.2)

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
        self.ilerle(90, dek=lambda: self.inenler())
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
        self.ilerle(30, dek=self.inenler)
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


if __name__ == "__main__":
    unittest.main()
