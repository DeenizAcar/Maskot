"""
Ayrı ayrı yazılmış özelliklerin birlikte doğru çalıştığının testleri (0.8.10 birleştirmesi).

    py -m unittest testler.test_birlesim -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_arayuz as ta      # noqa: E402

X0 = ta.X0


class Temel(ta.Temel):
    def bekle_is(self, sn):
        """Dosya işleri gerçek iş parçacığında, sahne sanal saatte: ikisi de ilerler."""
        for _ in range(sn * 2):
            self.ilerle(.5)
            ta.gercek_zaman.sleep(.005)


class Teslimat(Temel):
    def test_misafir_teslim_edecek_maskotu_bekleyip_takilmaz(self):
        """Maskotum dosyayla dönerken gelen misafir onu bekleyip kilitleniyor, dosyası İndirilenler'e inmiyordu."""
        self.ac(left="Veli", contacts=[dict(ta.ALI), dict(ta.VELI)])
        for y, gec in ((.1, 0), (.1, 1), (.3, .5), (.5, 0), (.5, 1), (.6, .5)):
            with self.subTest(y=y, gec=gec):
                once = len(self.inenler())
                self.own.hide()
                self.gelsin(owner=self.app.cfg["id"], y=y, _paths=[self.dosya("bana.txt", gelen=True)])
                self.ilerle(gec)
                self.gelsin(y=.98, _sender="Veli", _paths=[self.dosya("misafir.txt", gelen=True)])
                self.bekle_is(40)
                self.assertEqual(len(self.inenler()) - once, 2)
                self.assertFalse([m for m in self.app.mascots if m.busy and not m.away], "takıldı")
                for *_, jeton in self.app.net.giden:
                    self.app.on_sent(jeton, True)
                self.ilerle(5)


class Sessizlik(Temel):
    def test_yoldayken_yuttugu_kendi_dosyasi_agzinda_kalir(self):
        """Rahatsız etme açıkken eve dönen maskotun getirdiği saklanır, kullanıcının verdiği dosya saklanmaz."""
        self.ac()
        self.ilerle(2)
        benim = self.dosya("benim.txt")
        self.own.hide()
        self.own.trip, self.own.files = "Ali", [benim]
        self.app.extras.quiet_for(60)
        self.gelsin(owner=self.app.cfg["id"], _paths=[self.dosya("gelen.txt", gelen=True)])
        self.ilerle(10)
        self.assertEqual(self.own.files, [benim])
        self.assertEqual([os.path.basename(p) for h in self.app.extras.held for p in h["paths"]], ["gelen.txt"])
        self.assertEqual((self.inenler(), self.hatalar), ([], []))


class PostaKutusu(Temel):
    def hazirla(self):
        self.ac(contacts=[{"name": "Zeynep", "cloud": "c1"}, {"name": "Can", "cloud": "c2"}], right="Zeynep")
        self.giden, self.yazilar, self.app.cloud.connected = [], [], True
        self.app.cloud.send = lambda kime, msg, yollar, token, hold=False: self.giden.append((kime, msg, token, hold))
        self.app.toast = lambda m, yazi, ms=0: self.yazilar.append(yazi)
        self.ilerle(2)

    def test_turda_birakilan_mesaj_gitti_sayilmaz(self):
        """Birkaç kişiye giderken çevrimdışı olana mesaj bırakılır: tur sürer, sonunda "gitti" denmez."""
        self.hazirla()
        self.assertIsNone(self.app.extras.start_tour(["Zeynep", "Can"], "selam"))
        for i, mid in enumerate(("m1", "m2")):
            self.assertTrue(self.ilerle(60, dek=lambda: len(self.giden) > i))
            self.app.inbox.put({"type": "_held", "token": self.giden[i][2], "mid": mid})
        self.ilerle(20)
        self.assertIsNone(self.app.extras.tour)
        self.assertEqual([g[0] for g in self.giden], ["c1", "c2"])
        self.assertIn("Zeynep, Can: açılınca iletilecek", self.yazilar)
        self.assertEqual((self.app.unsent, self.hatalar), (None, []))

    def test_birakilan_mesaja_tepki(self):
        """Posta kutusundan okunan mesajın kopyası dönerken tepkisini de getirir; evdeki maskotum ikizlenmez."""
        self.hazirla()
        kimlik = self.app.log_message("out", "Zeynep", "selam")
        self.app.set_held(kimlik, held="m1", ok=True)
        self.gelsin(owner=self.app.cfg["id"], said=kimlik, seen=True, react="heart", _home="c1", _sender="Zeynep")
        self.ilerle(5)
        self.assertEqual((self.app.cfg["msg_log"][-1]["react"], len(self.app.mascots)), ("heart", 1))
        self.app.open_settings(self.own, tab="Mesaj")
        yazi = self.app.settings.log_text.get("1.0", "end")
        self.assertIn("✓✓ görüldü  " + self.M.REACTION_TEXT["heart"], yazi)
        self.assertEqual(self.hatalar, [])


class Resim(Temel):
    def test_hazirlanirken_yola_cikmaz(self):
        """Pano resmi hazırlanırken mesaj gönderilince resim sessizce kayboluyordu."""
        self.ac()
        self.app.net.online["right"] = True
        self.ilerle(2)
        isler = []
        self.app.in_background = lambda is_, sonra: isler.append((is_, sonra))
        self.app.extras.feed_image((1, 1, b"\1\2\3\0"), "resim", lambda *a: None)
        self.assertIn("hazırlanıyor", self.app.send_message("Ali", "selam"))
        self.assertFalse(self.app.update_ready())
        is_, sonra = isler.pop()
        sonra(is_())
        self.ilerle(3)
        self.assertEqual(len(self.own.files), 1)
        self.assertIsNone(self.app.send_message("Ali", "selam"))
        self.M.forget_made(self.own.files)


class Dongu(Temel):
    def test_tam_ekran_bakisi_katlanmaz(self):
        """Her bakış sıradakini bir kez kurmalı: iki kez kurarsa sayıları katlanıp bilgisayarı kilitler."""
        self.ac()
        self.ilerle(10)
        self.assertEqual(sum(fn == self.app.check_fullscreen for t, n, fn, args in self.kuyruk if n not in self.iptal), 1)

    def test_geri_seken_mesaj_varken_guncellenmez(self):
        self.ac()
        self.ilerle(2)
        self.assertTrue(self.app.update_ready())
        self.app.unsent = ("Ali", "gitmeyen")
        self.assertFalse(self.app.update_ready(), "yeniden başlayınca yazı silinir")
        self.app.unsent = None


if __name__ == "__main__":
    unittest.main()
