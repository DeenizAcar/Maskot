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


if __name__ == "__main__":
    unittest.main()
