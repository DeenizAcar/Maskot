r"""
İnternet yolu uçtan uca: gerçek istemciler (PC'nin eski ve yeni sürümleri, Android'in Cloud.kt'si) yerel sunuculara karşı.

    py testler/test_bulut.py                       # yeni sunucu + canlıdaki sunucunun kopyası
    py testler/test_bulut.py TestYeni              # yalnızca yeni sunucu

Yerel wrangler çalıştırır (test_sunucu.mjs gibi: ilk seferde npx indirir). CANLIYA İSTEK ATMAZ. Eski sürümler git geçmişinden okunur.
Android bölümü derlenmiş uygulamayı ister (cd android; gradlew assembleDebug) ve Android Studio'nun Java'sıyla, telefonsuz çalışır;
yoksa atlanır. Kullandığı portlar: 8790-8797.
"""
import atexit
import glob
import importlib.util
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import uuid

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CANLI = "9413bff"                              # canlıdaki sunucunun kaynağı bu kayıttaki server/
ESKILER = {"0.7": "v0.7", "0.8": "v0.8", "0.8.6": "v0.8.6", "0.8.8": "6dbcd36", "0.8.9": "9413bff"}
KODLAR = []
ANA = tempfile.mkdtemp(prefix="maskot_bulut_test_")
SURECLER = []


def kapat():
    for p in SURECLER:                         # yalnızca kendi başlattığımız süreç ağaçları
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    for _ in range(20):
        shutil.rmtree(ANA, ignore_errors=True)
        if not os.path.exists(ANA):
            break
        time.sleep(0.25)


atexit.register(kapat)
tempfile.tempdir = ANA                         # PC istemcisinin indirdikleri de burada dursun, sonunda silinsin


def git(*a):
    return subprocess.run(["git", "-C", KOK, *a], capture_output=True, check=True).stdout


# ------------------------------------------------------------------ sunucular
def sunucu(kaynak, port):
    """kaynak: "yeni" ya da git kaydı. Yerel wrangler'da açar → adres."""
    d = os.path.join(ANA, f"sunucu-{port}")
    os.makedirs(os.path.join(d, "src"))
    for y in ("wrangler.toml", "src/index.js"):
        if kaynak == "yeni":
            shutil.copy(os.path.join(KOK, "server", y), os.path.join(d, y))
        else:
            with open(os.path.join(d, y), "wb") as f:
                f.write(git("show", f"{kaynak}:server/{y}"))
    arg = ["dev", "--local", "--ip", "127.0.0.1", "--port", str(port), "--inspector-port", str(port + 1), "--log-level", "error"]
    env = dict(os.environ, WRANGLER_SEND_METRICS="false", WRANGLER_HIDE_BANNER="true", CI="1", X_LOCAL_EXPLORER="false",
               X_LOCAL_OBSERVABILITY="false")
    w = os.environ.get("WRANGLER")
    p = subprocess.Popen(["node", w, *arg] if w else "npx --yes wrangler " + " ".join(arg), cwd=d, env=env, shell=not w,
                         stdout=open(os.path.join(d, "gunluk.txt"), "wb"), stderr=subprocess.STDOUT)
    SURECLER.append(p)
    url = f"http://127.0.0.1:{port}"
    son = time.time() + 90
    while time.time() < son and p.poll() is None:
        try:
            urllib.request.urlopen(url + "/", timeout=2)
            return url
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(open(os.path.join(d, "gunluk.txt"), encoding="utf-8", errors="replace").read())


class Kesici:
    """Sunucunun önünde duran, istenince bağlantıyı koparan aracı. kes(yöntem, yol) → (yukarı, aşağı) kaç bayttan sonra
    kopsun (None: hiç). Kopan istekler self.kesilen'de, hepsi self.gecen'de [(yöntem, yol, başlıklar)] birikir."""
    def __init__(self, hedef, kes=lambda y, p: (None, None)):
        self.hedef = ("127.0.0.1", int(hedef.rsplit(":", 1)[1]))
        self.kes, self.gecen, self.kesilen = kes, [], []
        self.s = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.s.getsockname()[1]}"
        self.acik, self.bekle, self.kapali = [], lambda y, p: 0, False      # kapali: internet kesik
        threading.Thread(target=self._dinle, daemon=True).start()

    def hepsini_kopar(self):
        for x in self.acik:
            try:
                x.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _dinle(self):
        while True:
            try:
                threading.Thread(target=self._biri, args=(self.s.accept()[0],), daemon=True).start()
            except OSError:
                return

    def _biri(self, i):
        bas = b""
        while b"\r\n\r\n" not in bas:
            p = i.recv(65536)
            if not p:
                return i.close()
            bas += p
        if self.kapali:
            return i.close()
        satir, *b = bas.split(b"\r\n\r\n")[0].decode("latin-1").split("\r\n")
        yontem, yol = satir.split()[:2]
        istek = (yontem, yol, {k.lower(): v.strip() for k, v in (x.split(":", 1) for x in b)})
        self.gecen.append(istek)
        yukari, asagi = self.kes(yontem, yol)
        d = socket.create_connection(self.hedef)

        self.acik += [i, d]

        def kopar():
            for x in (i, d):
                try:
                    x.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                x.close()

        def akit(a, c, ilk, sinir):
            n, p = 0, ilk
            try:
                while True:
                    if p:
                        time.sleep(self.bekle(yontem, yol))
                        n += len(p)
                        if sinir is not None and n > sinir:
                            self.kesilen.append(istek)
                            c.sendall(p[:max(0, len(p) - (n - sinir))])
                            time.sleep(0.05)
                            break
                        c.sendall(p)
                    p = a.recv(65536)
                    if not p:
                        break
            except OSError:
                pass
            kopar()
        threading.Thread(target=akit, args=(i, d, bas, yukari), daemon=True).start()
        akit(d, i, b"", asagi)


# ------------------------------------------------------------------ istemciler
_moduller, _kilit = {}, threading.Lock()


def modul(surum):
    with _kilit:
        if surum not in _moduller:
            yol = os.path.join(KOK, "maskot.py")
            if surum != "yeni":
                yol = os.path.join(ANA, f"maskot_{surum.replace('.', '_')}.py")
                with open(yol, "wb") as f:
                    f.write(git("show", f"{ESKILER[surum]}:maskot.py"))
            eski, sys.argv = sys.argv, [yol]
            try:
                spec = importlib.util.spec_from_file_location("mk_" + surum.replace(".", "_"), yol)
                mk = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mk)
            finally:
                sys.argv = eski
            mk.local_ip = lambda: "0.0.0.0"          # sunucu bunu yerel adres saymaz: hep internet yolu sınanır
            _moduller[surum] = mk
        return _moduller[surum]


def bekle(kosul, sn=10):
    son = time.time() + sn
    while time.time() < son:
        r = kosul()
        if r:
            return r
        time.sleep(0.02)
    return None


class PC:
    def __init__(self, url, surum, ad, kimlik=None):
        self.mk, self.ad, self.surum = modul(surum), ad, surum
        self.cfg = {"server": url, "id": uuid.uuid4().hex, "cloud_id": kimlik or uuid.uuid4().hex, "token": uuid.uuid4().hex * 2, "my_name": ad}
        self.kutu, self.gelen = queue.Queue(), []
        self.c = self.mk.Cloud(self.cfg, 5999, self.kutu)
        self.id = getattr(self.c, "id", None) or self.cfg["id"]
        threading.Thread(target=self._oku, daemon=True).start()

    def _oku(self):
        while True:
            self.gelen.append(self.kutu.get())

    def istek(self, yontem, yol, govde=None):
        return self.c.request(yontem, yol, govde)

    def bagli(self):
        return self.c.connected

    def gorur(self, kim):
        return self.c.online.get(kim)

    def gonder(self, kime, msg, dosyalar=(), **ek):
        t = uuid.uuid4().hex
        if hasattr(self.mk, "PROGRESS"):         # uygulamada _launch yapar
            self.mk.PROGRESS[t] = [0, sum(map(os.path.getsize, dosyalar)), time.time(), "", 0]
        self.c.send(kime, msg, list(dosyalar), t, **({"hold": True} if ek.get("beklet") else {}))
        return t

    def sonuc(self, t):
        return next(((e["ok"], e.get("why")) for e in list(self.gelen) if e.get("type") == "_sent" and e["token"] == t), None)

    def maskotlar(self):
        return [(e["ev"]["msgId"], e["ev"]["msg"], e["paths"]) for e in list(self.gelen) if e.get("type") == "_cloud_mascot"]

    def onay(self, mid, ok=True):
        self.c.ack(mid, ok)

    def dur(self, t):
        self.c.stop(t)

    def birakildi(self, t):
        return next((e["mid"] for e in list(self.gelen) if e.get("type") == "_held" and e["token"] == t), None)

    def birakilan_sonucu(self, mid):
        return next((e["ev"]["ok"] for e in list(self.gelen) if e.get("type") == "_cloud"
                     and e["ev"].get("type") == "held_done" and e["ev"]["msgId"] == mid), None)

    def geri_al(self, mid):
        r = []
        self.c.take_back(mid, r.append)
        assert bekle(lambda: [e["fn"]() for e in list(self.gelen) if e.get("type") == "_call"] and r)
        return r[-1] is True

    def gec(self, t):
        return any(e.get("type") == "_cloud" and e["ev"]["type"] in ("too_late", "not_stopped") and e["ev"]["token"] == t for e in list(self.gelen))

    def ilerleme(self, t):
        return self.mk.PROGRESS.get(t, [0] * 5)[4]


class Android:
    """Kosu.java üzerinden, derlenmiş Cloud.kt."""
    _cp = None

    @classmethod
    def hazir(cls):
        with _kilit:
            return cls._cp if cls._cp is not None else cls._hazirla()

    @classmethod
    def _hazirla(cls):
        jbr = os.environ.get("JAVA_HOME") or r"C:\Program Files\Android\Android Studio\jbr"
        if not os.path.exists(os.path.join(jbr, "bin", "javac.exe")) or "Android" not in jbr:
            jbr = r"C:\Program Files\Android\Android Studio\jbr"
        sdk = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk")
        sinif = os.path.join(KOK, "android", "app", "build", "tmp", "kotlin-classes", "debug")
        kaynak = sorted(glob.glob(os.path.join(sdk, "sources", "android-*", "org", "json")))
        jar = sorted(glob.glob(os.path.join(sdk, "platforms", "android-*", "android.jar")))
        std = sorted(glob.glob(os.path.expanduser(
            r"~\.gradle\caches\modules-2\files-2.1\org.jetbrains.kotlin\kotlin-stdlib\2.2.20\*\kotlin-stdlib-2.2.20.jar")))
        if not (os.path.exists(os.path.join(jbr, "bin", "javac.exe")) and os.path.isdir(sinif) and kaynak and jar and std):
            cls._cp = ()
            return ()
        kt = glob.glob(os.path.join(KOK, "android", "app", "src", "main", "java", "com", "agmaskotu", "*.kt"))
        if max(map(os.path.getmtime, kt)) > max(os.path.getmtime(p) for p in glob.glob(os.path.join(sinif, "com", "agmaskotu", "*.class"))):
            print("UYARI: Android sınıfları kaynaktan eski, önce 'gradlew assembleDebug' çalıştır", file=sys.stderr)
        src, out = os.path.join(ANA, "jvm-src"), os.path.join(ANA, "jvm")
        shutil.copytree(os.path.join(KOK, "testler", "android_jvm"), src)
        os.makedirs(os.path.join(src, "org", "json"))
        for p in glob.glob(os.path.join(kaynak[-1], "*.java")):          # Android'in kendi JSON kodu, işaretlemeleri çıkarılmış
            s = open(p, encoding="utf-8").read()
            s = re.sub(r"^import (android|libcore|static android)[^\n]*\n", "", s, flags=re.M)
            s = re.sub(r"@(UnsupportedAppUsage|NonNull|Nullable|SystemApi)(\([^)]*\))?", "", s)
            open(os.path.join(src, "org", "json", os.path.basename(p)), "w", encoding="utf-8").write(s)
        cp = os.pathsep.join([out, sinif, *std, *os.environ.get("MASKOT_JAR", "").split(os.pathsep), jar[-1]])
        r = subprocess.run([os.path.join(jbr, "bin", "javac.exe"), "-nowarn", "-encoding", "utf-8", "-d", out, "-cp", cp,
                            *glob.glob(os.path.join(src, "**", "*.java"), recursive=True)], capture_output=True)
        if r.returncode:
            raise RuntimeError(r.stderr.decode("utf-8", "replace"))
        cls._cp = (os.path.join(jbr, "bin", "java.exe"), cp)
        return cls._cp

    def __init__(self, url, surum, ad, klasor=None):
        java, cp = self.hazir()
        self.ad, self.surum, self.no = ad, "Android", 0
        self.klasor = klasor or tempfile.mkdtemp(prefix="and_", dir=ANA)
        self.p = subprocess.Popen([java, "-Dhttp.keepAlive=false", "-cp", cp, "Kosu", url, self.klasor, ad, "0.0.0.0:5999"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=open(os.path.join(self.klasor, "hata.txt"), "wb"))
        SURECLER.append(self.p)
        self.gelen = []
        threading.Thread(target=self._oku, daemon=True).start()
        self.id = bekle(lambda: self._bul("hazir"), 20)["id"]

    def _oku(self):
        for s in self.p.stdout:
            self.gelen.append(json.loads(s))

    def _bul(self, tur, **k):
        return next((e for e in list(self.gelen) if e["tur"] == tur and all(e.get(a) == v for a, v in k.items())), None)

    def komut(self, **k):
        self.no += 1
        self.p.stdin.write((json.dumps(dict(k, no=self.no)) + "\n").encode())
        self.p.stdin.flush()
        return self.no

    def istek(self, yontem, yol, govde=None):
        n = self.komut(**{"is": "istek", "yontem": yontem, "yol": yol, "govde": govde})
        r = bekle(lambda: self._bul("yanit", no=n), 20)
        return r["durum"], r["j"]

    def bagli(self):
        son = [e["ev"]["type"] for e in list(self.gelen) if e["tur"] == "olay" and e["ev"]["type"] in ("connected", "disconnected")]
        return bool(son) and son[-1] == "connected"

    def gorur(self, kim):
        n = self.komut(**{"is": "cevrimici", "kime": kim})
        return bekle(lambda: self._bul("cevrimici", no=n), 5)["var"]

    def gonder(self, kime, msg, dosyalar=(), beklet=False):
        return self.komut(**{"is": "gonder", "kime": kime, "msg": msg, "dosyalar": list(dosyalar), "beklet": beklet})

    def sonuc(self, t):
        e = self._bul("sonuc", no=t)
        return e and (e["ok"], e["neden"])

    def maskotlar(self):
        return [(e["ev"]["msgId"], e["ev"]["msg"], e["yollar"]) for e in list(self.gelen) if e["tur"] == "maskot"]

    def dur(self, t):
        self.komut(**{"is": "dur", "hangi": t})

    def birakildi(self, t):
        return (self._bul("birakildi", no=t) or {}).get("mid")

    def birakilan_sonucu(self, mid):
        return next((e["ev"]["ok"] for e in list(self.gelen) if e["tur"] == "olay"
                     and e["ev"]["type"] == "held_done" and e["ev"]["msgId"] == mid), None)

    def geri_al(self, mid):
        n = self.komut(**{"is": "gerial", "msgId": mid})
        return bekle(lambda: self._bul("gerial", no=n))["neden"] == ""

    def gec(self, t):
        return self._bul("gec", hangi=t) is not None

    def ilerleme(self, t):
        return max([e["inen"] / e["toplam"] for e in list(self.gelen) if e["tur"] == "ilerleme"], default=0)

    def onay(self, mid, ok=True):
        self.komut(**{"is": "onay", "msgId": mid, "ok": ok})


def istemci(url, surum, ad):
    return (Android if surum == "Android" else PC)(url, surum, ad)


def esles(a, b):
    assert bekle(a.bagli) and bekle(b.bagli), f"{a.surum}/{b.surum} bağlanamadı"
    s, k = a.istek("POST", "/pair/create", {"name": a.ad})
    assert s == 200, k
    KODLAR.append(k["code"])
    s, r = b.istek("POST", "/pair/join", {"code": k["code"], "name": b.ad})
    assert s == 200, r
    assert bekle(lambda: a.gorur(b.id) and b.gorur(a.id)), f"{a.surum}/{b.surum} birbirini çevrimiçi görmedi"


def dosya(boyut, ad="a.bin"):
    yol = os.path.join(tempfile.mkdtemp(dir=ANA), ad)
    with open(yol, "wb") as f:
        f.write(os.urandom(boyut))
    return yol


def ayni(p, q):
    with open(p, "rb") as f, open(q, "rb") as g:
        return f.read() == g.read()


def maskot(a, **ek):
    return dict({"type": "mascot", "owner": a.id, "cloud": a.id, "port": 5999, "y": 0.5, "vx": 8, "vy": 0, "color": "mavi",
                 "sid": uuid.uuid4().hex}, **ek)


def gidis(a, b, dosyalar=(), **ek):
    """a → b: varış, içerik, onay ve gönderenin sonucu."""
    once = len(b.maskotlar())
    t = a.gonder(b.id, maskot(a, **ek), dosyalar)
    assert bekle(lambda: len(b.maskotlar()) > once or (a.sonuc(t) and not a.sonuc(t)[0]), 30), "varmadı"
    assert len(b.maskotlar()) > once, a.sonuc(t)
    mid, msg, yollar = b.maskotlar()[once]
    assert len(yollar) == len(dosyalar) and all(ayni(p, q) for p, q in zip(dosyalar, yollar)), "dosya bozuk"
    for k, v in ek.items():
        assert msg.get(k) == v, f"{k}: {msg.get(k)!r}"
    b.onay(mid)
    assert bekle(lambda: a.sonuc(t)), "gönderen sonucu öğrenemedi"
    assert a.sonuc(t)[0] is True, a.sonuc(t)
    return msg


class Ortak:
    KAYNAK = PORT = None

    @classmethod
    def setUpClass(cls):
        KODLAR.clear()                          # öbür sınıfın sunucusundan kalan kodlar karışmasın
        cls.url = sunucu(cls.KAYNAK, cls.PORT)

    def cift(self, x="yeni", y="yeni"):
        if "Android" in (x, y) and not Android.hazir():
            self.skipTest("derlenmiş Android uygulaması ya da Android Studio yok")
        a, b = istemci(self.url, x, "Ali " + x), istemci(self.url, y, "Ayşe " + y)
        esles(a, b)
        return a, b

    def test_surumler_birbiriyle(self):
        """Her sürüm bu sunucuda, yeni PC ile iki yönde: dosyasız, dosyalı (0 bayt ve 3 MB) ve klasör işaretli gidiş."""
        ciftler = [(e, "yeni") for e in [*ESKILER, "yeni"]] + [("0.7", "0.8.9")]
        if Android.hazir():
            ciftler += [("Android", "yeni"), ("Android", "0.8.6"), ("Android", "Android")]
        hata, kalan = {}, []
        for s in {x for c in ciftler for x in c} - {"Android"}:
            modul(s)                                # yükleme sırayla (sys.argv değişiyor)

        def dene(x, y):
            try:
                a, b = self.cift(x, y)
                for p, q in ((a, b), (b, a)):
                    gidis(p, q, say="merhaba ğüşİ 👋", say_id="x1")
                    gidis(p, q, [dosya(3 * 1048576 + 17), dosya(0, "boş dosya.txt")])
            except (Exception, AssertionError) as e:
                hata[f"{x} ↔ {y}"] = repr(e)
        for c in ciftler:
            t = threading.Thread(target=dene, args=c)
            t.start()
            kalan.append(t)
        for t in kalan:
            t.join()
        self.assertEqual(hata, {})
        # SU-41: kodu her sürüm hem alabildi hem girebildi; yeni sunucuda kod üç kelimelik
        self.assertEqual({k.count("-") for k in KODLAR}, {3 if self.KAYNAK == "yeni" else 2})

    def test_kopan_inis_yeniden_denenir(self):
        """SU-31: inerken bir kez kopan dosya (yarım yanıt) yeniden denenir ve sağlam gelir."""
        self.sirayla(lambda s: self.kopan_inis(s), ("yeni", "Android"))

    def kopan_inis(self, surum):
        kez = []
        k = Kesici(self.url, lambda y, p: (None, 1_000_000) if p.startswith("/file/") and not kez and not kez.append(1) else (None, None))
        a, b = PC(self.url, "yeni", "Ali"), istemci(k.url, surum, "Ayşe")
        esles(a, b)
        gidis(a, b, [dosya(3 * 1048576)])
        self.assertEqual(len(k.kesilen), 1)

    def test_yeniden_yollanan_maskot_ikiz_olmaz(self):
        """SU-32: onaylanmadan bağlantı yenilenirse sunucu maskotu yeniden yollar; ikinci kez gösterilmez."""
        self.sirayla(self.ikiz, ("Android",))

    def ikiz(self, surum):
        a, b = self.cift("yeni", surum)
        a.gonder(b.id, maskot(a, say="bir"))
        self.assertTrue(bekle(lambda: b.maskotlar()))
        b.komut(**{"is": "ag"})
        self.assertTrue(bekle(lambda: sum(e["tur"] == "olay" and e["ev"]["type"] == "connected" for e in list(b.gelen)) == 2))
        time.sleep(0.5)
        self.assertEqual(len(b.maskotlar()), 1)

    def test_kaybolan_commit_yaniti(self):
        """Commit'in yanıtı yolda kaybolursa maskot gitmiştir: gönderen "gitmedi" sanıp ikizini çıkarmamalı."""
        self.sirayla(self.kaybolan_commit, ("yeni", "Android"))

    def kaybolan_commit(self, surum):
        kez = []
        k = Kesici(self.url, lambda y, p: (None, 0) if p == "/send/commit" and not kez and not kez.append(1) else (None, None))
        a, b = istemci(k.url, surum, "Ali"), PC(self.url, "yeni", "Ayşe")
        esles(a, b)
        gidis(a, b, say="bir")
        time.sleep(0.3)
        self.assertEqual((len(k.kesilen), len(b.maskotlar())), (1, 1))
        # yanıt kaybolduktan sonra internet 10 sn kesik kalırsa da ikizi çıkmamalı
        kez.clear()
        threading.Thread(target=lambda: (bekle(lambda: len(k.kesilen) > 1, 20), setattr(k, "kapali", True), k.hepsini_kopar(),
                                         time.sleep(10), setattr(k, "kapali", False)), daemon=True).start()
        t = a.gonder(b.id, maskot(a, say="iki"))
        self.assertTrue(bekle(lambda: len(b.maskotlar()) > 1))
        if self.KAYNAK != "yeni":                    # eski sunucu, gönderen kopukken gelen onayı saklamıyor
            self.assertTrue(bekle(lambda: k.kapali) and bekle(lambda: not k.kapali and a.bagli(), 40))
        b.onay(b.maskotlar()[1][0])
        self.assertTrue(bekle(lambda: a.sonuc(t), 40))
        self.assertTrue(a.sonuc(t)[0], a.sonuc(t))

    def test_arkadas_listesi(self):
        """SU-47: bağlanınca liste gelir (yeni sunucuda ayrı istek olmadan), kapalıyken silinen arkadaş da öğrenilir."""
        self.sirayla(self.arkadas_listesi, ("yeni", "Android"))

    def arkadas_listesi(self, surum):
        k = Kesici(self.url)
        a, b = istemci(k.url, surum, "Ali"), PC(self.url, "yeni", "Ayşe")
        def listeler():
            return [e["ev"]["friends"] for e in list(a.gelen) if (e.get("type") == "_cloud" or e.get("tur") == "olay") and e["ev"]["type"] == "friends"]
        self.assertTrue(bekle(listeler))
        self.assertEqual(listeler()[0], {})
        esles(a, b)
        k.kes = lambda y, p: (None, 0)
        k.hepsini_kopar()
        self.assertTrue(bekle(lambda: not a.bagli()))
        k.kes = lambda y, p: (None, None)
        self.assertTrue(bekle(lambda: len(listeler()) > 1, 20))
        self.assertEqual(listeler()[-1], {b.id: "Ayşe"})
        self.assertEqual(any(y == "/friends" for _, y, _ in k.gecen), self.KAYNAK != "yeni")

    def test_vazgecme(self):
        """SU-48: yüklenirken vazgeçince maskot hemen döner; indirilirken yalnızca yeni sunucuda; ulaştıysa "geç kaldın"."""
        self.sirayla(self.vazgec, ("yeni", "Android"))

    def vazgec(self, surum):
        yeni, yavas = self.KAYNAK == "yeni", []
        k = Kesici(self.url)
        k.bekle = lambda y, p: 0.1 if yavas and p.startswith(yavas[0]) else 0       # 64 KB'ta bir beklet
        a, b = istemci(k.url, surum, "Ali"), PC(k.url, "yeni", "Ayşe")
        esles(a, b)
        # 1. yüklenirken
        yavas[:] = ["/send/file/"]
        t = a.gonder(b.id, maskot(a), [dosya(8 * 1048576)])
        self.assertTrue(bekle(lambda: any(p.startswith("/send/file/") for _, p, _ in k.gecen)))
        time.sleep(0.5)
        a.dur(t)
        self.assertTrue(bekle(lambda: a.sonuc(t), 5), "vazgeçince hemen bitmedi")
        self.assertEqual(a.sonuc(t), (False, "vazgeçtin"))
        # 2. karşı taraf indirirken
        yavas[:] = ["/file/"]
        t = a.gonder(b.id, maskot(a), [dosya(40 * 1048576)])
        self.assertTrue(bekle(lambda: any(p.startswith("/file/") for _, p, _ in k.gecen), 20))
        if yeni:
            self.assertTrue(bekle(lambda: a.ilerleme(t) > 0.05, 15), "indirme yüzdesi gelmedi")
        a.dur(t)
        self.assertTrue(bekle(lambda: a.sonuc(t) or a.gec(t), 5))
        yavas.clear()
        self.assertEqual((a.sonuc(t), a.gec(t)), ((False, "vazgeçtin"), False) if yeni else (None, True))
        if yeni:
            time.sleep(4)                            # alıcı bir kez daha dener, 404 görür
            self.assertEqual(b.maskotlar(), [])
        else:
            self.assertTrue(bekle(b.maskotlar, 30))  # eski sunucu geri alamaz: maskot ulaşır
        # 3. ulaştıktan sonra
        once = len(b.maskotlar())
        t = a.gonder(b.id, maskot(a), [dosya(1000)])
        self.assertTrue(bekle(lambda: len(b.maskotlar()) > once))
        a.dur(t)
        self.assertTrue(bekle(lambda: a.gec(t), 5))
        b.onay(b.maskotlar()[-1][0])
        self.assertTrue(bekle(lambda: a.sonuc(t)))
        self.assertTrue(a.sonuc(t)[0])

    def test_cevrimdisina_mesaj(self):
        """E-10: çevrimdışına bırakılan mesaj, arkadaş (eski sürüm de olsa) bağlanınca gider; eski sunucuda eskisi gibi seker."""
        self.sirayla(self.cevrimdisi, ("yeni", "Android"))

    def cevrimdisi(self, surum):
        k = Kesici(self.url)                         # alıcının interneti: k.kapali iken bağlanamaz
        a, b = istemci(self.url, surum, "Ali"), PC(k.url, "yeni" if surum == "yeni" else "0.8.8", "Ayşe")
        esles(a, b)
        k.kapali = True
        k.hepsini_kopar()
        self.assertTrue(bekle(lambda: not a.gorur(b.id)))
        giden = maskot(a, say="merhaba", say_id="m1")
        sid = giden["sid"]
        t = a.gonder(b.id, giden, beklet=True)
        if self.KAYNAK != "yeni":
            self.assertTrue(bekle(lambda: a.sonuc(t)))
            self.assertEqual(a.sonuc(t), (False, "çevrimdışı"))
            return
        self.assertTrue(bekle(lambda: a.birakildi(t)), "posta kutusuna bırakılmadı")
        self.assertIsNone(a.sonuc(t))
        self.assertEqual(a.istek("POST", "/send/begin", {"to": b.id, "hold": True, "msg": {"say": "merhaba", "sid": sid}})[1]["msgId"],
                         a.birakildi(t), "yinelenen istek ikinci kez bırakıldı")
        t2 = a.gonder(b.id, maskot(a, say="vazgeçtim", say_id="m2"), beklet=True)
        self.assertTrue(bekle(lambda: a.birakildi(t2)))
        self.assertTrue(a.geri_al(a.birakildi(t2)))
        k.kapali = False
        self.assertTrue(bekle(b.maskotlar, 40), "bağlanınca gelmedi")
        time.sleep(1)
        (mid, msg, _), = b.maskotlar()
        self.assertEqual((msg["say"], abs(msg["held"] / 1000 - time.time()) < 120), ("merhaba", True))
        self.assertFalse(a.geri_al(mid), "gösterilen mesaj geri alınamaz")
        b.onay(mid)
        self.assertTrue(bekle(lambda: a.birakilan_sonucu(mid) is True), "gönderen öğrenemedi")

    def test_buyuk_dosya_kaldigi_yerden(self):
        """E-11: yeni sunucuda 75 MB'lık bölümler; iki yönde de kopan aktarım kaldığı yerden sürer. Eski sunucu 95 MB'ı aşanı geri çevirir."""
        self.sirayla(self.buyuk, ("yeni", "Android"))

    def buyuk(self, surum):
        yeni, M = self.KAYNAK == "yeni", 1048576
        kez = {"PUT": 0, "GET": 0}

        def kes(y, p):                               # her yönde iki kez, ortasında
            if y in kez and p.startswith("/send/file/" if y == "PUT" else "/file/") and kez[y] < 2:
                kez[y] += 1
                return (20 * M, None) if y == "PUT" else (None, 30 * M)
            return None, None
        k = Kesici(self.url, kes if yeni else lambda y, p: (None, None))
        a, b = istemci(k.url, surum, "Ali"), istemci(k.url, "Android" if surum == "yeni" and Android.hazir() else "yeni", "Ayşe")
        esles(a, b)
        d = dosya(110 * M + 5)
        t = a.gonder(b.id, maskot(a), [d])
        if not yeni:
            self.assertTrue(bekle(lambda: a.sonuc(t)))
            self.assertEqual(a.sonuc(t), (False, "bir dosya en çok 95 MB olabilir"))
            return
        self.assertTrue(bekle(lambda: b.maskotlar() or a.sonuc(t), 100), "varmadı")
        self.assertTrue(b.maskotlar(), a.sonuc(t))
        mid, _, (yol,) = b.maskotlar()[0]
        self.assertTrue(ayni(d, yol), "içerik bozuk")
        self.assertEqual(kez, {"PUT": 2, "GET": 2})
        gelen = [h.get("range") for y, p, h in k.gecen if y == "GET" and p.startswith("/file/")]
        self.assertEqual((len(gelen), gelen[0]), (3, None))
        self.assertGreater(int(gelen[2][6:-1]), int(gelen[1][6:-1]))      # hep ileriden sürdü
        b.onay(mid)
        self.assertTrue(bekle(lambda: a.sonuc(t)))
        self.assertTrue(a.sonuc(t)[0])

    def test_kimligi_baskasi_almis(self):
        """SU-43: kimliğimi sunucuda başkası sahiplenmişse (403) istemci bunu öğrenir."""
        self.sirayla(self.kimlik_alinmis, ("yeni", "Android"))

    def kimlik_alinmis(self, surum):
        kim = uuid.uuid4().hex
        r = urllib.request.Request(self.url + "/friends", headers={"X-Id": kim, "X-Token": "h" * 32})
        self.assertEqual(urllib.request.urlopen(r).status, 200)          # hırsız önce davrandı
        if surum == "Android":
            d = tempfile.mkdtemp(dir=ANA)
            with open(os.path.join(d, "config.json"), "w") as f:
                json.dump({"id": kim, "token": "b" * 32}, f)             # eski kurulumun ayarı: cloud_id yok
            a = Android(self.url, surum, "Ali", d)
        else:
            a = PC(self.url, surum, "Ali", kim)
        self.assertEqual(a.id, kim, "eski kurulumun kimliği değişti")
        self.assertTrue(bekle(lambda: any(e["ev"]["type"] == "denied" for e in list(a.gelen) if "ev" in e), 15))

    def sirayla(self, f, surumler):
        """Verilen istemcilerin her biriyle, yan yana."""
        hata, isler = {}, []

        def biri(s):
            try:
                f(s)
            except (Exception, AssertionError) as e:
                hata[s] = repr(e)
        for s in surumler:
            if s != "Android" or Android.hazir():
                isler.append(threading.Thread(target=biri, args=(s,)))
                isler[-1].start()
        for t in isler:
            t.join()
        self.assertEqual(hata, {})


class TestKimlik(unittest.TestCase):
    """SU-43: sunucudaki kimlik, her maskotla giden "owner"dan ayrı (sunucu gerekmez)."""
    def ayar(self, **o):
        yol = os.path.join(tempfile.mkdtemp(dir=ANA), "config.json")
        if o:
            with open(yol, "w") as f:
                json.dump(o, f)
        cfg = modul("yeni").load_config(yol)
        with open(yol, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["cloud_id"], cfg["cloud_id"], "kaydedilmedi")
        return yol, cfg

    def test_yeni_ve_eski_kurulum(self):
        yol, cfg = self.ayar()
        self.assertNotEqual(cfg["cloud_id"], cfg["id"])
        self.assertEqual(modul("yeni").load_config(yol)["cloud_id"], cfg["cloud_id"])
        self.assertEqual(self.ayar(id="e" * 32, token="t" * 64)[1]["cloud_id"], "e" * 32, "eski kurulumun eşleşmeleri kaybolurdu")

    def test_alinmis_kimlik_yenilenir(self):
        from types import SimpleNamespace as N
        mk = modul("yeni")
        for kisi, degisir in (([], True), ([{"name": "Ece", "cloud": "ece12345"}], False)):
            yol, cfg = self.ayar(id="e" * 32, token="t" * 64, contacts=kisi)
            app = N(cfg=cfg, cfg_path=yol, cloud=N(id=cfg["cloud_id"]), update_edges=lambda: None, settings=None, own=None)
            try:
                mk.App.on_cloud_event(app, {"type": "denied"})
            except AttributeError as e:
                print(e)
            self.assertEqual(app.cloud.id != "e" * 32, degisir)
            self.assertEqual(mk.load_config(yol)["cloud_id"], app.cloud.id)


class TestYeni(Ortak, unittest.TestCase):
    KAYNAK, PORT = "yeni", 8790


class TestCanlininKopyasi(Ortak, unittest.TestCase):
    KAYNAK, PORT = CANLI, 8794


if __name__ == "__main__":
    for akis in (sys.stdout, sys.stderr):
        akis.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) == 1:                     # iki sunucu yan yana, ayrı süreçlerde
        surec = [subprocess.Popen([sys.executable, os.path.abspath(__file__), s], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                 for s in ("TestYeni", "TestCanlininKopyasi", "TestKimlik")]
        for p in surec:
            print(p.communicate()[0].decode("utf-8", "replace"))
        kapat()
        sys.stdout.flush()
        os._exit(any(p.returncode for p in surec))
    if sys.argv[1:] in (["TestYeni"], ["TestCanlininKopyasi"]):       # testler aynı sunucuda yan yana
        sinif, kalan = globals()[sys.argv[1]], []
        sinif.setUpClass()
        Android.hazir()

        def biri(ad):
            r, t = unittest.TestResult(), time.time()
            sinif(ad)(r)
            sorun = [x[1] for x in r.errors + r.failures] + (["ATLANDI: " + x[1] for x in r.skipped])
            kalan.extend([ad] * (not r.wasSuccessful()))
            print("GEÇTİ " if r.wasSuccessful() else "KALDI ", sinif.__name__, ad, f"({time.time() - t:.1f} sn)", *sorun, flush=True)
        isler = [threading.Thread(target=biri, args=(ad,)) for ad in unittest.defaultTestLoader.getTestCaseNames(sinif)]
        for t in isler:
            t.start()
        for t in isler:
            t.join()
        kapat()
        sys.stdout.flush()
        os._exit(bool(kalan))
    unittest.main(warnings="ignore", verbosity=2)
