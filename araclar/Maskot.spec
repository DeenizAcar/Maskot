# -*- mode: python ; coding: utf-8 -*-
# Maskot derleme tarifi:  py -m PyInstaller --noconfirm --clean --distpath dist/<sürüm> araclar/Maskot.spec
# Ortam (isteğe bağlı): MASKOT_KAYNAK (maskot.py yolu), MASKOT_AD (exe adı), MASKOT_MOD = tam | ince | klasor
import os
kaynak = os.path.abspath(os.environ.get("MASKOT_KAYNAK") or os.path.join(SPECPATH, "..", "maskot.py"))
ico = os.path.join(os.path.dirname(kaynak), "maskot.ico")
mod = os.environ.get("MASKOT_MOD", "ince")
ad = os.environ.get("MASKOT_AD", "Maskot")

# Programın hiç kullanmadığı, bilgisayarda kurulu olduğu için derlemeye sızan paketler
dis = [] if mod == "tam" else [
    "numpy", "setuptools", "pkg_resources", "_distutils_hack", "PyInstaller", "altgraph", "pefile", "win32ctypes", "packaging",
    "yaml", "psutil", "charset_normalizer", "typing_inspection",
    "PIL._avif", "PIL.AvifImagePlugin", "PIL._webp", "PIL.WebPImagePlugin", "PIL._imagingcms", "PIL.ImageCms",
    "PIL._imagingtk", "PIL.ImageTk", "PIL._imagingmath", "PIL.ImageMath", "PIL.ImageQt",
    "unittest", "doctest", "pdb", "bdb", "pydoc", "pydoc_data", "_pyrepl", "xmlrpc", "ftplib", "lib2to3", "test", "tkinter.test",
    "multiprocessing", "curses", "sqlite3"]          # _decimal KALMALI: comtypes (uiautomation) onsuz açılmıyor
a = Analysis([kaynak], datas=[(ico, ".")], excludes=dis, optimize=0 if mod == "tam" else 1)

if mod != "tam":
    at = ("_tcl_data/tzdata", "_tcl_data/msgs", "_tk_data/msgs", "_tk_data/demos", "_tk_data/images")
    def gereksiz(ad):
        ad = ad.replace("\\", "/")
        return (ad.startswith(at) or ".dist-info/" in ad or ad.endswith((".pyi", "py.typed", "_X86.dll"))   # .pywinrt KALMALI: yazı tanıma onsuz yüklenmiyor
               
                or "/__pyinstaller/" in ad
                or (ad.startswith("tkinterdnd2/tkdnd/") and "win-x64" not in ad)        # başka işletim sistemlerinin kitaplıkları
                or (ad.startswith("tkinterdnd2/tkdnd/win-x64-tcl9")))                      # Python'un kendi tkinter'ı Tcl 8.6
    a.datas = [x for x in a.datas if not gereksiz(x[0])]
    a.binaries = [x for x in a.binaries if not gereksiz(x[0])]
pyz = PYZ(a.pure)
ortak = dict(name=ad, icon=ico, console=False, upx=False, debug=False, strip=False)
if mod == "klasor":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **ortak)
    COLLECT(exe, a.binaries, a.datas, upx=False, name=ad)
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **ortak)
