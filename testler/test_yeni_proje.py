"""
"Yeni proje" sahnesi (E-08) baştan sona, sahte bir masaüstüyle.

    py -m unittest testler.test_yeni_proje -v

Gerçek Chrome, GitHub, GitHub Desktop ve Claude'a hiç dokunulmaz: uiautomation, urlopen, Popen ve startfile
sahtedir; GitHub'da repo AÇILMAZ, tuş ve fare gönderilmez. Sahte pencereler gerçek programlardaki adları ve
kimlikleri (AutomationId) taşır; o programlar değişirse bunu bu test göremez.
"""
import contextlib
import io
import os
import sys
import threading
import time as gercek_zaman
import types
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_arayuz import X0, Temel  # noqa: E402

SAHIP = "ornek-kisi"


class Oge:
    """Sahte arayüz öğesi (uiautomation.Control'ün kullanılan kısmı)."""
    def __init__(self, tur, ad="", sinif="", kimlik="", basinca=None, icinde=(), deger=""):
        self.ControlTypeName, self.Name, self.ClassName, self.AutomationId = tur, ad, sinif, kimlik
        self.basinca, self.cocuklar, self.deger, self.odak = basinca, list(icinde), deger, None
        self.BoundingRectangle = types.SimpleNamespace(left=X0 + 700, top=500, right=X0 + 800, bottom=530)
        self.basildi = 0

    def GetChildren(self):
        return list(self.cocuklar)

    def ara(self, tur, **istek):
        return Arama(self, tur, istek)

    def __getattr__(self, ad):
        if ad.endswith("Control") and ad[0].isupper():
            return lambda **istek: self.ara(ad, **istek)
        raise AttributeError(ad)

    def Exists(self, *a):
        return True

    def SetFocus(self):
        Oge.odakta = self

    def IsMinimize(self):
        return False

    def SetActive(self):
        pass

    def SetTopmost(self, v):
        pass

    def GetValuePattern(self):
        return types.SimpleNamespace(Value=self.deger)

    def GetScrollItemPattern(self):
        return types.SimpleNamespace(ScrollIntoView=lambda: None)

    def Invoke(self):
        self.basildi += 1
        if self.basinca:
            self.basinca()

    def GetInvokePattern(self):
        return types.SimpleNamespace(Invoke=self.Invoke)

    def GetSelectionItemPattern(self):
        return types.SimpleNamespace(Select=self.Invoke)


class Arama:
    """Gerçekteki gibi tembel: öğe her kullanımda yeniden aranır, yoksa Exists False döner."""
    def __init__(self, kok, tur, istek):
        self.__dict__.update(kok=kok, tur=tur, istek={k: v for k, v in istek.items() if k != "searchDepth"})

    def bul(self):
        for o, _ in gez(self.kok):
            if o is not self.kok and o.ControlTypeName == self.tur and all(getattr(o, k) == v for k, v in self.istek.items()):
                return o

    def Exists(self, *a):
        return self.bul() is not None

    def __getattr__(self, ad):
        o = self.bul()
        if o is None:
            raise LookupError(f"öğe yok: {self.tur} {self.istek}")
        return getattr(o, ad)


def gez(o, derinlik=0):
    if isinstance(o, Arama):
        o = o.bul()
    yield o, derinlik
    for c in o.GetChildren():
        yield from gez(c, derinlik + 1)


class YeniProje(Temel):
    def kur(self, **secim):
        """secim: görünürlük, var olan repo, Chrome izin sorusu, sayfadaki bağlantı, klonlama... senaryoya göre."""
        self.sec = {"gorunurluk": "Public", "giris": True, "izin_sorusu": True, "baglanti": True, "klon": True,
                    "yazim": lambda ch: ch, **secim}
        self.ac()
        M = self.M
        self.repolar, self.acilan, self.gosterilen = set(self.sec.get("var", ())), [], []
        gorev = Oge("PaneControl", sinif="Shell_TrayWnd", icinde=[
            Oge("ButtonControl", "Google Chrome", kimlik="Appid: Chrome"),
            Oge("ButtonControl", "Claude", kimlik="Appid: Claude_abc!Claude")])
        self.masa = Oge("PaneControl", "Masaüstü", icinde=[gorev])

        auto = types.ModuleType("uiautomation")
        auto.UIAutomationInitializerInThread = contextlib.nullcontext
        auto.GetRootControl = lambda: self.masa
        auto.PaneControl = lambda **k: self.masa.ara("PaneControl", **k)
        auto.WindowControl = lambda **k: self.masa.ara("WindowControl", **k)
        auto.WalkControl = lambda c, maxDepth=99: list(gez(c))
        auto.SendKeys = lambda ch, **k: setattr(Oge.odakta, "deger", Oge.odakta.deger + self.sec["yazim"](ch))
        eski = sys.modules.get("uiautomation")
        sys.modules["uiautomation"] = auto
        self.addCleanup(lambda: sys.modules.__setitem__("uiautomation", eski) if eski else sys.modules.pop("uiautomation"))

        def urlopen(istek, timeout=None):
            ad = istek.full_url.removeprefix("https://api.github.com/repos/")
            if ad in self.repolar:
                return contextlib.nullcontext()
            raise urllib.error.HTTPError(istek.full_url, 404, "yok", {}, io.BytesIO())
        asil = urllib.request.urlopen
        urllib.request.urlopen = urlopen
        self.addCleanup(setattr, urllib.request, "urlopen", asil)
        M.chrome_path = lambda: "chrome.exe"
        M.subprocess = types.SimpleNamespace(Popen=self.popen)
        M.os.startfile = self.startfile
        M.time.sleep = lambda sn: gercek_zaman.sleep(.001)       # süreler sanal saatte akar
        asil_yazi = self.app.toast
        self.app.toast = lambda m, yazi, ms=2500: (self.gosterilen.append(yazi), asil_yazi(m, yazi, ms))
        self.klasor_yolu = os.path.join(self.klasor, "GitHub", "deneme-projesi")

    # ---- sahte programlar
    def popen(self, komut, **k):
        self.acilan.append(komut)
        if not self.sec["giris"]:
            self.masa.cocuklar.append(Oge("PaneControl", "Sign in to GitHub - Google Chrome", "Chrome_WidgetWin_1"))
            return
        self.ad_kutusu = Oge("EditControl", kimlik="repository-name-input")
        self.olustur = Oge("ButtonControl", "Create repository", basinca=self.repo_acildi)
        self.chrome = Oge("PaneControl", "New repository - Google Chrome", "Chrome_WidgetWin_1", icinde=[
            Oge("ButtonControl", f"{SAHIP}, sahip", kimlik="owner-dropdown-header-button"), self.ad_kutusu,
            Oge("ButtonControl", self.sec["gorunurluk"], kimlik="visibility-anchor-button"), self.olustur])
        self.masa.cocuklar.append(self.chrome)

    def repo_acildi(self):
        ad = f"{SAHIP}/{self.ad_kutusu.deger}"
        self.repolar.add(ad)
        self.chrome.Name = f"{ad} - Google Chrome"
        self.chrome.cocuklar = [Oge("HyperlinkControl", "Set up in Desktop", basinca=self.izin)] if self.sec["baglanti"] else []

    def izin(self):
        if self.sec["izin_sorusu"]:
            self.chrome.cocuklar.append(Oge("ButtonControl", "GitHub Desktop uygulamasını aç", basinca=self.desktop))
        else:
            self.desktop()

    def desktop(self):
        self.masa.cocuklar.append(Oge("WindowControl", "GitHub Desktop", icinde=[
            Oge("EditControl", kimlik="__TextBox_Local_path", deger=self.klasor_yolu),
            Oge("ButtonControl", "Clone", basinca=self.klonla)]))

    def klonla(self):
        if self.sec["klon"]:
            os.makedirs(os.path.join(self.klasor_yolu, ".git"))

    def startfile(self, adres):
        self.acilan.append(adres)
        if adres.startswith("x-github-client:"):
            self.desktop()
        elif adres == "claude://code/new":
            self.masa.cocuklar.append(Oge("PaneControl", "Claude", "Chrome_WidgetWin_1", icinde=[
                Oge("RadioButtonControl", "Code"), Oge("HyperlinkControl", "New session")]))

    # ---- akış
    def calistir(self, ad="Deneme Projesi", her_turda=lambda: None):
        """Baloncuğa adı yazıp Enter'a basar gibi başlatır, sahne bitene kadar döngüyü çevirir."""
        self.app.open_bubble(auto=False)
        self.app.bubble.entry.insert(0, ad)
        self.app.bubble.send()
        self.assertIsNotNone(self.app.project, self.gosterilen)
        son = gercek_zaman.monotonic() + 40
        while self.app.project and gercek_zaman.monotonic() < son:
            self.ilerle(.05)
            her_turda()
            gercek_zaman.sleep(.001)
        self.ilerle(3)
        self.assertIsNone(self.app.project, f"sahne bitmedi: {self.gosterilen}")
        self.assertFalse(self.own.busy or self.own.scripted, "maskot kilitli kaldı")
        self.assertFalse([t for t in threading.enumerate() if getattr(t, "_target", None) and
                          getattr(t._target, "__name__", "") == "run" and "ProjectRun" in repr(t._target)])
        self.assertTrue(self.canli(), self.hatalar)

    def test_bastan_sona(self):
        self.kur()
        self.calistir()
        self.assertIn("herkese açık", self.sorulan[0])
        self.assertEqual(self.repolar, {f"{SAHIP}/Deneme-Projesi"})
        self.assertEqual(self.olustur.basildi, 1)
        self.assertEqual(self.acilan[0], ["chrome.exe", "--new-window", "https://github.com/new"])
        self.assertTrue(os.path.isdir(os.path.join(self.klasor_yolu, ".git")))
        self.assertEqual(self.acilan[-1], "claude://code/new?folder=" + self.M.urllib.parse.quote(self.klasor_yolu, safe=""))
        self.assertIn("Hazır!", self.gosterilen[-1])
        self.assertFalse([a for a in self.acilan if str(a).startswith("x-github-client")], "sayfadaki düğme yetmişti")

    def test_izin_sorusu_cikmazsa(self):
        self.kur(izin_sorusu=False)
        self.calistir()
        self.assertIn("Hazır!", self.gosterilen[-1])

    def test_sayfada_baglanti_yoksa_desktop_dogrudan(self):
        self.kur(baglanti=False)
        self.calistir()
        self.assertIn(f"x-github-client://openRepo/https://github.com/{SAHIP}/Deneme-Projesi", self.acilan)
        self.assertIn("Hazır!", self.gosterilen[-1])

    def test_ayni_adda_repo_varsa_hicbir_sey_acmaz(self):
        self.kur(var=[f"{SAHIP}/Deneme-Projesi"])
        self.calistir()
        self.assertIn("zaten var", self.gosterilen[-1])
        self.assertEqual((self.olustur.basildi, self.ad_kutusu.deger), (0, ""))

    def test_ozel_repo_secili_kalmissa_durur(self):
        self.kur(gorunurluk="Private")
        self.calistir()
        self.assertIn("Public", self.gosterilen[-1])
        self.assertEqual(self.olustur.basildi, 0)

    def test_yazi_baska_yere_giderse_durur(self):
        self.kur(yazim=lambda ch: "" if ch == "e" else ch)
        self.calistir()
        self.assertIn("adı yazamadım", self.gosterilen[-1])
        self.assertEqual(self.olustur.basildi, 0)

    def test_giris_yapilmamissa_soyler(self):
        self.kur(giris=False)
        self.calistir()
        self.assertIn("giriş yapılmış mı", self.gosterilen[-1])

    def test_klon_inmezse_soyler(self):
        self.kur(klon=False)
        self.calistir()
        self.assertIn("klasörüne inmedi", self.gosterilen[-1])

    def test_yazarken_durdurulursa_repo_acilmaz(self):
        self.kur()

        def durdur():
            kutu = getattr(self, "ad_kutusu", None)
            if kutu and len(kutu.deger) >= 4 and self.app.project and not self.app.project.cancelled:
                self.app.ask_cancel_project()
        self.calistir(her_turda=durdur)
        self.assertIn("bıraktım", self.gosterilen[-1])
        self.assertEqual((self.olustur.basildi, self.repolar), (0, set()))
        self.assertFalse(self.own.typing)

    def test_onay_verilmezse_baslamaz(self):
        self.kur()
        self.cevap = False
        self.app.open_bubble(auto=False)
        self.app.bubble.entry.insert(0, "deneme")
        self.app.bubble.send()
        self.ilerle(2)
        self.assertIsNone(self.app.project)
        self.assertFalse(self.acilan)

    def test_sahne_surerken_menu_ve_gonderim_kapali(self):
        self.kur()
        gorulen = []

        def dene():
            if not gorulen and self.app.project:
                self.own.files = [self.dosya()]
                gorulen.append(self.app.send_files("Ali"))
        self.calistir(her_turda=dene)
        self.assertIn("meşgul", gorulen[0])
        self.assertIn("Hazır!", self.gosterilen[-1])


if __name__ == "__main__":
    unittest.main()
