import com.agmaskotu.*;
import java.io.*;
import java.util.*;
import org.json.*;

/** Android'in arayüzsüz kurallarını telefonsuz çalıştırır: test_uyum.py'nin verdiği JSON dosyasını okur, sonuçları JSON yazar. */
public class Kurallar {
    /** Damla damla akan bağlantı: her 50 ms'de bir harf, satır hiç bitmez (en çok 3 sn sürer). */
    static class Damla extends InputStream {
        int n = 0;
        public int read() throws IOException {
            try { Thread.sleep(50); } catch (InterruptedException e) { throw new IOException(e); }
            return ++n > 60 ? -1 : 'x';
        }
    }

    static JSONObject ayar(File f, String icerik) throws Exception {
        try (Writer w = new OutputStreamWriter(new FileOutputStream(f), "UTF-8")) { w.write(icerik); }
        Config c = new Config(f);
        c.load();
        JSONArray k = new JSONArray();
        for (Contact x : c.getContacts()) k.put(x.getName());
        return new JSONObject().put("port", c.getPort()).put("kisiler", k);
    }

    static Object dene(java.util.concurrent.Callable<Object> f) {
        try { Object o = f.call(); return o == null ? JSONObject.NULL : o; }
        catch (java.lang.reflect.InvocationTargetException e) { return "HATA " + e.getCause(); }
        catch (Throwable e) { return "HATA " + e; }
    }

    public static void main(String[] a) throws Exception {
        JSONObject g = new JSONObject(new String(java.nio.file.Files.readAllBytes(new File(a[0]).toPath()), "UTF-8"));
        File is = new File(a[0]).getParentFile();
        JSONObject r = new JSONObject();
        JSONArray adlar = new JSONArray();
        for (int i = 0; i < g.getJSONArray("adlar").length(); i++) adlar.put(CommonKt.safeName(g.getJSONArray("adlar").getString(i)));
        r.put("adlar", adlar);
        JSONArray surum = new JSONArray();
        for (int i = 0; i < g.getJSONArray("surumler").length(); i++) {
            JSONArray s = g.getJSONArray("surumler").getJSONArray(i);
            surum.put(Updater.INSTANCE.isNewer(s.getString(0), s.getString(1)));
        }
        r.put("surumler", surum);
        JSONArray ayarlar = new JSONArray();
        for (int i = 0; i < g.getJSONArray("ayarlar").length(); i++) {
            String s = g.getJSONArray("ayarlar").getString(i);
            ayarlar.put(dene(() -> ayar(new File(is, "config.json"), s)));
        }
        r.put("ayarlar", ayarlar);
        // yazılamayan yer: ayar klasörü yok (telefonda disk dolunca da writeText aynı türden hata verir)
        r.put("kayit", dene(() -> {
            Config c = new Config(new File(new File(is, "olmayan"), "config.json"));
            Object o = Config.class.getMethod("save").invoke(c);
            boolean once = (boolean) Config.class.getMethod("getUnsaved").invoke(c);
            new File(is, "olmayan").mkdirs();
            Object s = Config.class.getMethod("save").invoke(c);
            return o + " " + once + " " + s + " " + Config.class.getMethod("getUnsaved").invoke(c);
        }));
        r.put("ip", dene(() -> {                          // IP ile eklenmiş kişi: bir kez söylenir, yeniden açılışta söylenmez
            File f = new File(is, "ip.json");
            ayar(f, "{\"right\":\"Ali\",\"left\":\"Ece\",\"contacts\":[{\"name\":\"Ali\",\"addr\":\"1.2.3.4\"},{\"name\":\"Ece\",\"cloud\":\"ece12345\"}]}");
            Config c = new Config(f);
            c.load();
            String o = c.ipGone() + " " + c.ipGone();
            Config d = new Config(f);
            d.load();
            return o + " " + d.ipGone() + " " + d.getRight() + " " + d.getLeft();
        }));
        r.put("gunler", dene(() -> {
            JSONArray o = new JSONArray();
            for (int i = 0; i < g.getJSONArray("gunler").length(); i++) {
                JSONArray s = g.getJSONArray("gunler").getJSONArray(i);
                var gun = java.time.LocalDate.parse(s.getString(0));
                String hat = ExtrasKt.seasonHat(gun, s.getString(2));
                o.put(new JSONArray().put(hat == null ? JSONObject.NULL : hat).put(ExtrasKt.sameSeason(gun, s.getString(1), s.getString(2))));
            }
            return o;
        }));
        r.put("yarim", dene(() -> {                       // yazılıp bırakılan hızlı mesajlar
            var q = QuickActivity.Companion;
            q.keep("Ali", "bir"); q.keep("Veli", "iki"); q.keep("Ali", "üç");
            return q.getLeft().toString();
        }));
        r.put("silinecek", dene(() -> {
            var f = new File(is, "yazi.txt");
            var asil = new kotlin.Pair<>(new File(is, "foto.jpg"), "foto.jpg");
            FileUtil.INSTANCE.getOnlyHere().add(f.getPath());
            return FileUtil.INSTANCE.lostNames(List.of(asil)) + "|" + FileUtil.INSTANCE.lostNames(List.of(asil, new kotlin.Pair<>(f, "yazi.txt")));
        }));
        long t = System.nanoTime();
        Object satir = dene(() -> {
            Net.Companion n = Net.Companion;
            return n.getClass().getMethod("readLine", InputStream.class, long.class).invoke(n, new Damla(), 300L);
        });
        r.put("damla", satir).put("sure", (System.nanoTime() - t) / 1e9);
        try (Writer w = new OutputStreamWriter(new FileOutputStream(a[1]), "UTF-8")) { w.write(r.toString()); }
        System.exit(0);
    }
}
