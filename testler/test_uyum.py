"""PC (maskot.py) ile Android (android/**/*.kt) ve sunucunun ortak tanımları aynı kaldı mı?   py testler/test_uyum.py

Pencere açmaz, ağa çıkmaz, ek paket istemez. Kotlin dosyaları yazı olarak okunur.
MASKOT_KAYNAK: başka bir maskot.py; Android ve sunucu kodu onun klasöründen, orada yoksa repodan okunur."""
import importlib.util
import json
import os
import re
import sys
import unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KAYNAK = os.path.abspath(os.environ.get("MASKOT_KAYNAK") or os.path.join(KOK, "maskot.py"))
AND_ALT = os.path.join("android", "app", "src", "main", "java", "com", "agmaskotu")
TABAN = os.path.dirname(KAYNAK) if os.path.isdir(os.path.join(os.path.dirname(KAYNAK), AND_ALT)) else KOK

# Bilerek farklı olanlar (değişirse buraya yazılsın)
YALNIZ_ANDROID_RESIM = {"heif"}       # galeriden gelir; PC'de olmaması yalnızca "tek resimse aç" davranışını etkiler
ESKI_ALANLAR = {"type", "owner", "port", "y", "vx", "vy", "files"}      # 0.2'den beri: hiç kaldırılamaz
YENI_ALANLAR = {"v", "app", "color", "cloud", "hat", "mname"}           # isteğe bağlı, sonradan eklendi


def oku(*yol):
    with open(os.path.join(TABAN, *yol), encoding="utf-8-sig") as f:
        return f.read()


def yukle():
    eski, sys.argv = sys.argv, [KAYNAK]
    try:
        spec = importlib.util.spec_from_file_location("maskot_uyum", KAYNAK)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.argv = eski


m = yukle()
with open(KAYNAK, encoding="utf-8-sig") as _f:
    PY = _f.read()
KT = {f: oku(AND_ALT, f) for f in os.listdir(os.path.join(TABAN, AND_ALT)) if f.endswith(".kt")}
C, HEPSI = KT["Common.kt"], "\n".join(KT.values())


# ------------------------------------------------------------------ Kotlin okuma
def renk(s):
    return f"#{int(s, 16) & 0xFFFFFF:06x}"


def yazilar(s):
    return [json.loads(f'"{x}"') for x in re.findall(r'"((?:[^"\\]|\\.)*)"', s)]


def blok(bas, kaynak=None):
    """bas konumundan sonraki ilk parantez çiftinin tamamı (yazıların içindeki parantezler sayılmaz)."""
    s, derin, yazi, i = kaynak or C, 0, False, bas
    while i < len(s):
        ch = s[i]
        if yazi:
            i += ch == "\\"
            yazi = ch != '"'
        elif ch == '"':
            yazi = True
        elif ch == "'":                       # 'x' harf değişmezi
            i += 3 if s[i + 1] == "\\" else 2
        elif ch == "(":
            derin += 1
        elif ch == ")":
            derin -= 1
            if not derin:
                return s[bas:i + 1]
        i += 1
    raise AssertionError("kapanmayan parantez")


def deger(ad):
    e = re.search(rf"val {ad}\b[^=\n]*=\s*", C)
    if not e:
        raise AssertionError(f"Common.kt içinde {ad} yok")
    return blok(e.end())


def renk_esleme(s):
    return {k: renk(v) for k, v in re.findall(r"'(.)' to 0x([0-9A-Fa-f]{8})", s)}


def sayi(ad):
    e = re.search(rf"const val {ad} = ([\d_]+)", HEPSI)
    if not e:
        raise AssertionError(f"Kotlin'de {ad} yok")
    return int(e[1].replace("_", ""))


def metin(ad):
    return re.search(rf'const val {ad} = "([^"]*)"', HEPSI)[1]


def kucuk(d):
    return {k: tuple(x.lower() if isinstance(x, str) and x.startswith("#") else x for x in v) for k, v in d.items()}


class Gorunum(unittest.TestCase):
    maxDiff = None

    def test_renkler(self):
        kt = {k: (ad, renk(g), renk(e), renk(a)) for k, ad, g, e, a in re.findall(
            r'"(\w+)" to Palette\("([^"]+)", 0x(\w+)\.toInt\(\), 0x(\w+)\.toInt\(\), 0x(\w+)\.toInt', C)}
        self.assertEqual(kucuk(m.PALETTES), kt)
        self.assertEqual(list(m.PALETTES), list(kt), "ayarlardaki sıra")

    def test_serbest_renk_esigi(self):
        """Göz/ağız rengi: parlaklık katsayıları, eşik ve ağzın koyuluğu iki tarafta aynı."""
        govde = C[C.index("fun paletteOf"):]
        govde = govde[:govde.index("\n}")]
        kr, kg, kb, esik = map(float, re.search(
            r"([\d.]+) \* r \+ ([\d.]+) \* g \+ ([\d.]+) \* b < (\d+)", govde).groups())
        koyu, acik = re.search(r"if \(dark\) 0xFF(\w{6})\.toInt\(\) else 0xFF(\w{6})", govde).groups()
        oran = int(re.search(r"r \* (\d+) / 100", govde)[1])
        koyu_agiz = re.search(r"if \(dark\) 0xFF(\w{6})\.toInt\(\)\s*\n?\s*else \(0xFF", govde)[1]
        for c in ["#000000", "#ffffff", "#ff0000", "#00ff00", "#0000ff", "#464646", "#474747", "#454545", "#b4b4b4",
                  "#123456", "#eac100", "#7700c0", "#3b4a1f"]:
            r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
            karanlik = kr * r + kg * g + kb * b < esik
            _, _, goz, agiz = m.palette_of(c)
            self.assertEqual(goz.lower(), "#" + (koyu if karanlik else acik).lower(), c)
            if karanlik:
                self.assertEqual(agiz.lower(), "#" + koyu_agiz.lower(), c)
            else:                              # yuvarlama yüzünden en çok 1 basamak oynayabilir (bilinen, görünmez)
                for i, v in zip((1, 3, 5), (r, g, b)):
                    self.assertLessEqual(abs(int(agiz[i:i + 2], 16) - v * oran // 100), 1, c)

    def test_aksesuarlar(self):
        kt = {}
        for e in re.finditer(r'"(\w+)" to Hat\(', C):
            b = blok(e.end() - 1)
            ad, satir = re.match(r'\("([^"]+)", (-?\d+)', b).groups()
            harita = b.find("mapOf(")
            kt[e[1]] = (ad, int(satir), yazilar(b[:harita] if harita >= 0 else b)[1:], renk_esleme(b))
        pc = {k: (v[0], v[1], list(v[2]), {h: r.lower() for h, r in v[3].items()}) for k, v in m.HATS.items()}
        self.assertEqual(list(pc), list(kt), "aksesuarların adı ya da sırası")
        for k in pc:
            with self.subTest(aksesuar=k):
                self.assertEqual(pc[k], kt[k])

    def test_cizimler(self):
        for ad in ("SPRITE_BODY", "LEGS_A", "LEGS_B", "CANOPY", "ROCKET", "DOC", "EXCL", "FOLDER", "ENVELOPE"):
            with self.subTest(cizim=ad):
                self.assertEqual(list(getattr(m, ad)), yazilar(deger(ad)))
        for ad in ("ROCKET_COLORS", "DOC_COLORS", "EXCL_COLORS", "FOLDER_COLORS", "ENVELOPE_COLORS"):
            with self.subTest(renk=ad):
                self.assertEqual({k: v.lower() for k, v in getattr(m, ad).items()}, renk_esleme(deger(ad)))

    def test_agiz_yanak_alev(self):
        if re.search(r"val MOUTH_PIXELS\b", C):
            kt = {(int(a), int(b)) for a, b in re.findall(r"(\d+) to (\d+)", deger("MOUTH_PIXELS"))}
        else:                                  # [satır, sütun, uzunluk, renk] dörtlüleri
            s = list(map(int, re.findall(r"\d+", deger("MOUTH_RUNS"))))
            kt = {(s[i], s[i + 1] + x) for i in range(0, len(s), 4) for x in range(s[i + 2])}
        self.assertEqual({tuple(p) for p in m.MOUTH_PIXELS}, kt)
        self.assertEqual(list(m.CHEEK_ROWS), list(map(int, re.findall(r"\d+", deger("CHEEK_ROWS")))))
        self.assertEqual([c.lower() for c in m.FLAME_COLORS],
                         [renk(x) for x in re.findall(r"0x(\w+)", deger("FLAME_COLORS"))])
        for pc, ad in (("CHUTE_ORANGE",) * 2, ("CHUTE_CREAM",) * 2, ("STRING", "STRING_COLOR"), ("DUST_COLOR",) * 2):
            self.assertEqual(getattr(m, pc).lower(), renk(re.search(rf"val {ad} = 0x(\w+)", C)[1]), pc)

    def test_boyutlar(self):
        kt = {k: (ad, float(o)) for k, ad, o in re.findall(r'"(\w+)" to \("([^"]+)" to ([\d.]+)f\)', C)}
        taban = m.SIZES["normal"][1]
        self.assertEqual({k: (v[0], round(v[1] / taban, 2)) for k, v in m.SIZES.items()}, kt)


class Kurallar(unittest.TestCase):
    def test_sinirlar(self):
        for ad in ("CUSTOM_COLORS_MAX", "NAME_MAX", "MSG_MAX", "MSG_LOG_MAX", "ROCKET_ROW", "DEFAULT_PORT"):
            with self.subTest(sinir=ad):
                self.assertEqual(getattr(m, ad), sayi(ad))
        self.assertEqual(m.IDLE_RETURN * 1000, sayi("IDLE_RETURN_MS"))
        self.assertEqual(m.RETRY_HOME_AFTER * 1000, sayi("RETRY_HOME_AFTER_MS"))
        self.assertEqual(m.PROTOCOL_VERSION, sayi("PROTOCOL"))

    def test_varsayilanlar(self):
        for ad in ("DEFAULT_COLOR", "DEFAULT_HAT", "DEFAULT_SIZE", "CLOUD_URL"):
            with self.subTest(varsayilan=ad):
                self.assertEqual(getattr(m, ad), metin(ad))

    def test_surum_numarasi_her_yerde_ayni(self):
        self.assertEqual(m.APP_VERSION, metin("APP"))
        self.assertEqual(m.APP_VERSION, re.search(r'versionName = "([^"]+)"', oku("android", "app", "build.gradle.kts"))[1])

    def test_baglanti_tanima(self):
        self.assertEqual(set(m.COMMON_TLDS), set(yazilar(deger("COMMON_TLDS"))))
        kt = re.search(r'Regex\("""(\^\[a-z0-9-\].*?)"""', C) or re.search(r'Regex\("(\^\[a-z0-9-\](?:[^"\\]|\\.)*)"', C)
        kural = kt[1] if '"""' in kt[0] else json.loads(f'"{kt[1]}"')
        self.assertEqual(m.BARE_URL_RE.pattern, kural)

    def test_satir_sonlu_www_baglanti_degil(self):
        """UY-06: "www." ile başlayan çok satırlı yazı iki tarafta da bağlantı sayılmaz."""
        self.assertIsNone(m.as_url("www.site.com\nbak"))

    def test_resim_uzantilari(self):
        pc, kt = {e.lstrip(".") for e in m.IMAGE_EXT}, set(yazilar(deger("IMAGE_EXT")))
        self.assertEqual(kt - pc - YALNIZ_ANDROID_RESIM, set(), "yalnız Android'de")
        self.assertEqual(pc - kt, set(), "yalnız PC'de")

    def test_sesler(self):
        ms, kt = KT["Messages.kt"], {}
        for e in re.finditer(r'"(\w+)" to listOf\(\s*Triple', ms):
            b = blok(ms.index("(", e.start()), ms)
            kt[e[1]] = [(float(a), float(c), int(d)) for a, c, d in re.findall(r"Triple\(([\d.]+), ([\d.]+), (\d+)\)", b)]
        self.assertEqual({k: [tuple(map(float, n)) for n in v] for k, v in m.SOUNDS.items()},
                         {k: [tuple(map(float, n)) for n in v] for k, v in kt.items()})


class Protokol(unittest.TestCase):
    """Maskot mesajının alanları (yazan ve okuyan taraf). Uyumluluk kuralı: alan eklenir, hiç kaldırılmaz."""

    @staticmethod
    def pc_govde(ad):
        i = PY.index(f"    def {ad}(")
        return PY[i:PY.index("\n    def ", i + 10)]

    def pc_yazan(self):
        g = self.pc_govde("_launch")
        i = g.index('msg = {"type": "mascot"')
        return set(re.findall(r'"(\w+)":', g[i:g.index("msg.update", i)])) | {"files"}

    def kt_yazan(self):
        s = KT["MascotService.kt"]
        i = s.index("fun launch(")
        return set(re.findall(r'\.put\("(\w+)"', s[i:s.index("\n    }", i)])) | {"files"}

    def test_alanlar_iki_tarafta_ayni(self):
        istege_bagli = {"say", "say_id", "said", "seen"}
        self.assertEqual(self.pc_yazan(), self.kt_yazan() - istege_bagli)
        self.assertLessEqual(istege_bagli, self.kt_yazan())
        for a in istege_bagli:
            self.assertIn(f'"{a}":', PY, f"PC {a} alanını yazmıyor")

    def test_eski_alanlar_kaldirilmadi(self):
        for kim, alanlar in (("PC", self.pc_yazan()), ("Android", self.kt_yazan())):
            self.assertLessEqual(ESKI_ALANLAR | YENI_ALANLAR, alanlar, kim)

    def test_okunan_alanlar(self):
        for a in ("say", "say_id", "said", "seen", "hat", "mname", "color", "cloud", "folder"):
            with self.subTest(alan=a):
                self.assertTrue(re.search(rf'''\.get\("{a}"|\["{a}"\]''', PY), "PC okumuyor")
                self.assertTrue(re.search(rf'opt\w+\("{a}"', HEPSI), "Android okumuyor")

    def test_kendi_aksesuar_alani(self):
        """own_hat: yalnızca PC yazar (ayardan açılınca), iki taraf da aynı sınırlarla okur."""
        self.assertTrue(re.search(r'msg\["own_hat"\] = ', PY), "PC yazmıyor")
        self.assertIn('msg.get("own_hat")', PY)
        self.assertIn('OwnHat.parse(msg.optJSONObject("own_hat"))', HEPSI)
        kt = lambda ad: re.search(rf"const val {ad} = (.+)", C).group(1).split("//")[0].strip()
        self.assertEqual(kt("CHARS"), f'"{m.HAT_CHARS}"')
        self.assertEqual((int(kt("OWN_ROWS_ABOVE")), int(kt("OWN_ROWS"))), (m.OWN_ROWS_ABOVE, m.OWN_ROWS))
        self.assertEqual(re.search(r'val HEX_COLOR = Regex\("(.+)"\)', HEPSI).group(1), m.HEX_COLOR_RE.pattern)
        self.assertIn(f'c == "{m.BODY_MARK}" -> BODY_MARK', C)
        self.assertIn(f'c == "{m.EYE_MARK}" -> EYE_MARK', C)
        self.assertIn("k !in 1..4 ||", C)
        self.assertIn("w != 12 * k && w != 16 * k", C)

    def test_pong_surum_bildirir(self):
        self.assertTrue(re.search(r'"type": "pong",\s*"v": PROTOCOL_VERSION,\s*"app": APP_VERSION', PY), "PC")
        self.assertTrue(re.search(r'"type", "pong"\)\s*\.put\("v", Ver\.PROTOCOL\)\s*\.put\("app", Ver\.APP\)', KT["Net.kt"]), "Android")

    def test_sunucu_klasor_bilgisini_atmaz(self):
        """UY-01: sunucu dosya listesini yeniden kurarken "folder" alanını atarsa internetten giden klasör
        karşıda .zip kalıyor."""
        yol = os.path.join(TABAN, "server", "src", "index.js")
        if not os.path.exists(yol):
            self.skipTest("sunucu kodu yok")
        js = oku("server", "src", "index.js")
        kurulan = [s for s in re.findall(r"\.map\(\((\w+)\) => \(\{(.*?)\}\)\)", js, re.S) if "name:" in s[1] and "size:" in s[1]]
        self.assertTrue(kurulan, "dosya listesinin kurulduğu yer bulunamadı (kod değişmiş: testi güncelle)")
        for degisken, govde in kurulan:
            self.assertTrue(f"...{degisken}" in govde or "folder" in govde, "sunucu \"folder\" alanını atıyor: " + govde.strip())


if __name__ == "__main__":
    unittest.main(verbosity=2)
