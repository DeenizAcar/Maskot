"""PC (maskot.py) ile Android (android/**/*.kt) ve sunucunun ortak tanımları aynı kaldı mı?   py testler/test_uyum.py

Pencere açmaz, ağa çıkmaz, ek paket istemez. Kotlin dosyaları yazı olarak okunur. AndroidKural sınıfı derlenmiş kodu
telefonsuz çalıştırır: önce "cd android; gradlew assembleDebug" gerekir (JAVA_HOME = Android Studio'nun jbr klasörü), yoksa atlanır.
MASKOT_KAYNAK: başka bir maskot.py; Android ve sunucu kodu onun klasöründen, orada yoksa repodan okunur."""
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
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
        return set(re.findall(r'"(\w+)":', g[i:g.index("msg.update", i)].replace('msg["cloud"] =', '"cloud":'))) | {"files"}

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


def govde(dosya, ad):
    """Kotlin işlevinin tamamı (kapanışı, başladığı satırla aynı girintide)."""
    s = KT[dosya]
    e = re.search(rf"^( *)[\w ]*fun {ad}\(", s, re.M)
    if not e:
        raise AssertionError(f"{dosya} içinde {ad} yok")
    return s[e.start():s.index(f"\n{e[1]}}}", e.start())]


class AndroidKural(unittest.TestCase):
    """Derlenmiş Kotlin'in arayüzsüz kuralları, telefonsuz (android_kurallar/Kurallar.java)."""
    ADLAR = ["foto\u202egpj.exe", "a\u200eb.txt", "x\u2066y\u2069.pdf", "ekran 12:30.png", "../../gizli.txt", "normal.txt"]
    UZUN = ["ş" * 200 + ".pdf", "😀" * 120 + ".png"]
    SURUMLER = [("0.8.8-1", "0.8.9"), ("0.8.10", "0.8.9"), ("v0.9", "0.8.9"), ("0.8.9.0", "0.8.9"), ("0.8.9-beta2", "0.8.9"), ("bozuk", "0.8.9")]
    AYARLAR = [{"port": 70000}, {"port": -1}, {"port": 6000}, {"contacts": [{"name": "", "addr": "1.2.3.4"}, {"name": "X"}, 5,
               {"name": "Ali", "addr": "1.2.3.4"}, {"name": "Ece", "cloud": "ece12345"}]}]

    GUNLER = [("2026-12-24", "", ""), ("2027-01-01", "2026-12-24", ""), ("2027-01-02", "2026-12-24", ""), ("2027-12-24", "2026-12-24", ""),
              ("2026-12-28", "2026-12-26", "12-28"), ("2026-12-29", "2026-12-26", "12-28"), ("2027-03-21", "bozuk", ""),
              ("2027-02-28", "2027-02-28", "02-29"), ("2028-02-28", "", "02-29")]

    @classmethod
    def setUpClass(cls):
        jbr = r"C:\Program Files\Android\Android Studio\jbr\bin"
        sdk = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk")
        sinif = os.path.join(TABAN, "android", "app", "build", "tmp", "kotlin-classes", "debug")
        kaynak = sorted(glob.glob(os.path.join(sdk, "sources", "android-*", "org", "json")))
        jar = sorted(glob.glob(os.path.join(sdk, "platforms", "android-*", "android.jar")))
        std = glob.glob(os.path.expanduser(
            r"~\.gradle\caches\modules-2\files-2.1\org.jetbrains.kotlin\kotlin-stdlib\2.2.20\*\kotlin-stdlib-2.2.20.jar"))
        derli = glob.glob(os.path.join(sinif, "com", "agmaskotu", "*.class"))
        if not (os.path.exists(os.path.join(jbr, "javac.exe")) and kaynak and jar and std and derli):
            raise unittest.SkipTest("derlenmiş Android kodu ya da Android Studio yok")
        if max(map(os.path.getmtime, glob.glob(os.path.join(TABAN, AND_ALT, "*.kt")))) > max(map(os.path.getmtime, derli)):
            raise unittest.SkipTest("Android sınıfları kaynaktan eski: önce gradlew assembleDebug")
        d = tempfile.mkdtemp(prefix="maskot_uyum_")
        cls.addClassCleanup(shutil.rmtree, d, True)
        src, out = os.path.join(d, "src"), os.path.join(d, "out")
        shutil.copytree(os.path.join(KOK, "testler", "android_kurallar"), src)
        os.makedirs(os.path.join(src, "org", "json"))
        for p in glob.glob(os.path.join(kaynak[-1], "*.java")):          # Android'in kendi JSON kodu, işaretlemeleri çıkarılmış
            with open(p, encoding="utf-8") as f:
                j = re.sub(r"^import (android|libcore|static android)[^\n]*\n", "", f.read(), flags=re.M)
            with open(os.path.join(src, "org", "json", os.path.basename(p)), "w", encoding="utf-8") as f:
                f.write(re.sub(r"@(UnsupportedAppUsage|NonNull|Nullable|SystemApi)(\([^)]*\))?", "", j))
        cp = os.pathsep.join([out, sinif, *std, jar[-1]])
        r = subprocess.run([os.path.join(jbr, "javac.exe"), "-nowarn", "-encoding", "utf-8", "-d", out, "-cp", cp,
                            *glob.glob(os.path.join(src, "**", "*.java"), recursive=True)], capture_output=True)
        if r.returncode:
            raise RuntimeError(r.stderr.decode("utf-8", "replace"))
        gir, cik = os.path.join(d, "gir.json"), os.path.join(d, "cik.json")
        with open(gir, "w", encoding="utf-8") as f:
            json.dump({"gunler": cls.GUNLER, "adlar": cls.ADLAR + cls.UZUN, "surumler": cls.SURUMLER,
                       "ayarlar": [json.dumps(x) for x in cls.AYARLAR] + ["[" * 200_000, '{"x":' * 200_000]}, f)
        r = subprocess.run([os.path.join(jbr, "java.exe"), "-cp", cp, "Kurallar", gir, cik], capture_output=True, timeout=60)
        if r.returncode:
            raise RuntimeError(r.stderr.decode("utf-8", "replace"))
        with open(cik, encoding="utf-8") as f:
            cls.r = json.load(f)

    def test_dosya_adlari_pc_ile_ayni(self):
        """AN-10: adı ters gösterip .exe'yi resim sandıran görünmez harfler Android'de temizlenmiyordu."""
        self.assertEqual(self.r["adlar"][:len(self.ADLAR)], [m.safe_name(x) for x in self.ADLAR])

    def test_ozel_gunler_pc_ile_ayni(self):
        self.assertEqual(self.r["gunler"], [[m.season_hat(g, d), m.same_season(g, a, d)] for g, a, d in self.GUNLER])

    def test_yarim_mesajlar_kisiye_gore_ayri(self):
        """Ali'ye geri seken mesaj, Veli'ye yarım bırakılan yazıya eklenip Veli'ye gidebiliyordu."""
        self.assertEqual(self.r["yarim"], "[(Veli, iki), (Ali, bir\nüç)]")

    def test_silinecek_dosyanin_adi(self):
        self.assertEqual(self.r["silinecek"], "|yazi.txt")

    def test_uzun_ad(self):
        """Android'de dosya adı en çok 255 bayt: uzun Türkçe ya da emojili ad kısalır, uzantısı kalır."""
        for ad, asil in zip(self.r["adlar"][len(self.ADLAR):], self.UZUN):
            self.assertLessEqual(len(ad.encode()), 200)          # yarım emoji kalsaydı encode hata verirdi
            self.assertGreater(len(ad.encode()), 150)
            self.assertEqual(ad[-4:], asil[-4:])

    def test_surum_karsilastirma_pc_ile_ayni(self):
        """AN-11: "0.8.8-1" 81 sayılıp 0.8.9'dan yeni görünüyordu."""
        self.assertEqual(self.r["surumler"], [m.version_tuple(a) > m.version_tuple(b) for a, b in self.SURUMLER])

    def test_bozuk_ayar(self):
        """AN-12: geçersiz port, adsız kişi ve iç içe bozuk dosya açılışta sorun çıkarmamalı."""
        self.assertEqual([x["port"] for x in self.r["ayarlar"][:3]], [5050, 5050, 6000])
        self.assertEqual(self.r["ayarlar"][3]["kisiler"], ["Ali", "Ece"])
        for x in self.r["ayarlar"][4:]:
            self.assertEqual(x, {"port": 5050, "kisiler": []})

    def test_yazilamayan_ayar(self):
        """AN-12: telefonda yer kalmayınca ayar kaydı uygulamayı kapatıyordu; yer açılınca yazılmalı."""
        self.assertEqual(self.r["kayit"], "false true true false")

    def test_makine_adi(self):
        """AN-07: makine adıyla eklenen kişiden gelen maskot tanınmıyordu."""
        self.assertEqual(self.r["makine"], "Ali null")

    def test_damla_damla_satir(self):
        """AN-09: satırı damla damla yollayan bağlantı, iş parçacığını sınırsız tutabiliyordu."""
        self.assertIn("IOException", str(self.r["damla"]))
        self.assertLess(self.r["sure"], 1.5)


class AndroidEski(unittest.TestCase):
    """0.8.9'da düzelen Android hataları (docs/raporlar/hata-listesi.md, Android tablosu): düzeltme koddan silinmesin."""
    S = "MascotService.kt"

    def var(self, dosya, ad, *desenler):
        g = govde(dosya, ad) if ad else KT[dosya]
        for x in desenler:
            self.assertRegex(g, x, f"{ad}: {x}")

    def test_teslim_edilmemis_dosya_kurtarilir(self):
        g = govde(self.S, "cleanCache")
        self.assertIn("rescueReceived()", g)
        self.assertNotRegex(g[:g.index("deleteRecursively")], r'startsWith\("got_|Net\.GOT')
        self.var(self.S, "rescueReceived", r"startsWith\(Net\.GOT\)", r"saveToDownloads\(")
        self.var(self.S, "onDestroy", r"!Net\.isReceived\(it\.first\)", r"rescueReceived\(\)")
        self.var("Net.kt", "handle", r"tmp = received\(")

    def test_arkadas_kapaninca_eve_doner(self):
        self.var(self.S, None, r"t - seenOn >= AWAY_OFFLINE", r"t - awaySince >= AWAY_MAX", r"postDelayed\(awayWatch")
        self.assertEqual((sayi("AWAY_OFFLINE"), 45), (m.AWAY_OFFLINE * 1000, m.AWAY_MAX / 60))

    def test_ic_ice_bozuk_veri(self):
        """StackOverflowError bir Exception değildir: Throwable yakalanmalı."""
        self.var("Net.kt", "handle", r"JSONObject\(line\) \} catch \(_: Throwable\)")
        self.var("Net.kt", "pingLoop", r"catch \(_: Throwable\)")

    def test_zip_bombasi(self):
        self.var(self.S, "saveFolderZip", r"room -= n\s+if \(room < 0\) throw", r"usableSpace - DISK_SPARE", r"made\.forEach .*delete")

    def test_kendi_dosyasi_yedirilemez(self):
        self.var("Common.kt", "copyUris", r'u\.scheme != "content"\) throw')

    def test_ayni_maskot_iki_kez(self):
        self.var(self.S, "receive", r"if \(sid in receivedSids\) \{.*return \}", r"receivedSids\.addLast\(sid\)")

    def test_yarim_yazilan_silinir(self):
        self.var(self.S, "insertDownload", r"IS_PENDING, 1", r"catch \(_: Exception\) \{\s+uri\?\.let \{.*contentResolver\.delete")

    def test_ekran_yeniden_kurulunca_taslak(self):
        g = govde("MainActivity.kt", "onSaveInstanceState")
        for alan in ("contacts", "right", "left", "color", "colors", "links", "hat", "name", "size", "sounds", "autostart", "msg"):
            self.assertIn(f'put("{alan}"', g)
            self.assertRegex(govde("MainActivity.kt", "restoreDraft") + govde("MainActivity.kt", "onCreate"), rf'opt\w+\("{alan}"', alan)

    def test_ekran_kapaliyken_durur(self):
        self.var(self.S, None, r"net\.setPaused\(!screenOn\)", r"val hidden get\(\) = fsHidden \|\| !screenOn", r"private fun render\(\) \{ if \(screenOn\)")
        self.var(self.S, "rest", r"!hidden &&", r"else -> return")
        self.var("Net.kt", "pingLoop", r"if \(paused\) pingNow\.acquire\(\)")

    def test_ag_degisince_baglanir(self):
        self.var(self.S, None, r"registerDefaultNetworkCallback\(netWatch\)", r"cloud\.networkChanged\(")

    def test_yavas_acilan_servis(self):
        g = govde("ShareActivity.kt", "feed")
        n, ms = re.search(r"attempt\((\d+)\)", g)[1], re.search(r"attempt\(left - 1\) \}, (\d+)\)", g)[1]
        self.assertGreaterEqual(int(n) * int(ms), 6000)

    def test_yarim_inen_dosya(self):
        self.var("Cloud.kt", None, r'throw IOException\("yarım indi"\)')
        self.var("Cloud.kt", "ack", r"for \(wait in longArrayOf\(\d+, \d+")

    def test_cubuklarin_altina_girmez(self):
        self.var("MainActivity.kt", "buildUi", r"systemBars\(\) or WindowInsets\.Type\.displayCutout\(\) or WindowInsets\.Type\.ime\(\)", r"v\.setPadding\(b\.left, b\.top")


class AndroidEkran(unittest.TestCase):
    """Telefon ister diye yalnızca koddan denetlenen kurallar (emülatörde denenenler raporda yazar)."""
    S, A = "MascotService.kt", "MainActivity.kt"

    def var(self, dosya, ad, *desenler):
        g = govde(dosya, ad)
        for x in desenler:
            self.assertRegex(g, x, f"{ad}: {x}")

    def yok(self, dosya, ad, *desenler):
        g = govde(dosya, ad)
        for x in desenler:
            self.assertNotRegex(g, x, f"{ad}: {x}")

    def test_geri_ver_sorar(self):
        """AN-02: "Geri ver" sormadan siliyor, arkadaştan gelen dosyayı da götürüyordu."""
        self.var(self.A, "giveBack", r"confirm\(")
        self.assertEqual(len(re.findall(r"\.giveBack\(\)", KT[self.A])), 1)
        self.var(self.S, "giveBack", r"own\.mine\(\)", r"if \(own\.away \|\| own\.busy\) return \"")

    def test_yalniz_gidenler_silinir(self):
        """AN-03: yoldayken yedirilen dosya, önceki gönderim bitince ya da maskot dönünce siliniyordu."""
        for ad in ("launch", "receive"):
            self.var(self.S, ad, r"dropSent\(")
            self.yok(self.S, ad, r"files\.clear\(\)", r"deleteAll\((own|m)\.files\)")

    def test_yalniz_gelenler_teslim_edilir(self):
        """AN-04: ağzındaki kendi dosyam da teslimatla birlikte İndirilenler'e gidiyordu."""
        self.var(self.S, "handOver", r"from\.gifts\(\)")
        for ad in ("spit", "spitToSelf"):
            self.yok(self.S, ad, r"\.files\)")

    def test_teslim_edilmemis_hediye_gonderilmez(self):
        """AN-05: daha teslim edilmemiş dosya, maskot yeniden gönderilince geri gidip siliniyordu."""
        self.var(self.S, "launch", r"m\.gifts\(\) \+ m\.held", r"saveQuietly\(")
        for ad in ("sendMessage", "sendFiles"):
            self.var(self.S, ad, r"blocker\(name\)\?\.let \{ return it \}")
        self.var(self.S, "blocker", r"m\.deliverPending", r"m\.held\.isNotEmpty\(\)")

    def test_iletilen_mesaj(self):
        """AN-06: "gitmedi" denen mesaj söylenip dönünce, dokunulmadıysa "gitmedi" kalıyordu."""
        self.yok(self.S, "messageSaid", r'isEmpty\(\) \|\| !msg\.optBoolean\("seen"\)')

    def test_bozuk_arkadas_listesi(self):
        """AN-08: nesne olmayan liste "hiç arkadaşın yok" sayılıp bütün internet kişilerini siliyordu."""
        self.var(self.S, "onCloudEvent", r'optJSONObject\("friends"\) \?: return')

    def test_tam_ekranda_ucan_dosya(self):
        """AN-13: tam ekran videonun üstünde dosya simgesi uçuyordu."""
        self.var(self.S, "flyDoc", r"if \(fsHidden\) v\.visibility = View\.INVISIBLE", r"flying\.add", r"flying\.remove")
        self.var(self.S, "setFullscreen", r"flying\.forEach")

    def test_gecmis_silinirken_gelen(self):
        """AN-14: silme sorusu açıkken gelen mesaj da siliniyordu."""
        self.yok(self.A, "clearLog", r"msgLog\.clear\(\)")

    def test_tek_baloncuk_ve_uzun_mesaj(self):
        """AN-15: baloncuklar üst üste biniyor, uzun mesajın sonu okunamıyordu."""
        self.var(self.S, "tick", r"mascots\.none \{ it\.sayBubble != null \}")
        ms = KT["Messages.kt"]
        self.assertIn("ScrollView(s)", ms)
        self.assertNotIn("maxLines = 8", ms)

    def test_yeniden_eslesen_kisi(self):
        """AN-16: silinip kaydedilmeden yeniden eşleşen kişi listeye geri gelmiyordu."""
        g = govde(self.S, "addCloudContact")
        self.assertIn("cloudAdded", g[:g.index("return it.name")])

    def test_geri_seken_mesaj(self):
        """AN-01: kutuda başka yazı varken "yazdığın kutuda duruyor" deniyordu; kime alanı da değişmiyordu."""
        self.var(self.A, "messageBounced", r"msgEdit\.text\.isNotBlank\(\)", r"geçmişte", r"replyTo = name")

    def test_kaybolan_dosya(self):
        """AN-17: önbellekten silinmiş dosya yüzünden gidemeyince "kişilerinde ekli mi?" deniyordu."""
        self.var(self.S, "launch", r"first\.exists\(\)", r"artık yok")

    def test_sahne_yuruyusu_bitmek_zorunda(self):
        """AN-18: hedefe varamayan maskot sahneyi sonsuza dek kilitleyebiliyordu."""
        self.var("Mascot.kt", "walkTo", r"walkUntil = now\(\)")
        self.var("Mascot.kt", "step", r"now\(\) > walkUntil")

    def test_guncelleme_kaydedilmemisi_sorar(self):
        """AN-19: güncelleme, kaydedilmemiş ayar ve yazılmış mesaj varken sormadan uygulamayı yeniden başlatıyordu."""
        self.var(self.A, "startUpdate", r"if \(dirty\(\) \|\| msgEdit\.text\.isNotBlank\(\)\)\s+confirm\(")
        self.var(self.S, "updateBlocker", r"it\.sayText != null")        # sırada bekleyen mesaj söylenmeden kurulmaz
        self.var(self.A, "discard", r"refreshTo\(\)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
