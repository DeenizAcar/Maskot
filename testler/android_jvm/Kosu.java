import android.os.Handler;
import com.agmaskotu.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import kotlin.Pair;
import kotlin.Unit;
import org.json.*;

/**
 * Android'in Cloud.kt sınıfını telefonsuz çalıştırır: test_bulut.py satır satır JSON komut verir, olaylar satır satır JSON çıkar.
 * Kullanım: Kosu <sunucu adresi> <çalışma klasörü> <ad> <yerel adres>
 */
public class Kosu {
    static final PrintStream CIK = new PrintStream(new FileOutputStream(FileDescriptor.out), true, StandardCharsets.UTF_8);
    static synchronized void yaz(JSONObject o) { CIK.println(o.toString()); }

    public static void main(String[] a) throws Exception {
        File is = new File(a[1]), onbellek = new File(is, "cache");
        onbellek.mkdirs();
        Config cfg = new Config(new File(is, "config.json"));
        cfg.load();
        Handler ana = new Handler();
        Cloud c = new Cloud(cfg, a[2], () -> a[3], onbellek, ana,
            ev -> { yaz(new JSONObject(Map.of("tur", "olay", "ev", ev))); return Unit.INSTANCE; },
            (ev, files) -> {
                JSONArray y = new JSONArray();
                for (File f : files) y.put(f.getPath());
                yaz(new JSONObject(Map.of("tur", "maskot", "ev", ev, "yollar", y)));
                return Unit.INSTANCE;
            });
        var taban = Cloud.class.getDeclaredField("base");        // adres derlemeye gömülü: testte yerel sunucuya çevrilir
        taban.setAccessible(true);
        taban.set(c, a[0]);
        c.start();
        yaz(new JSONObject(Map.of("tur", "hazir", "id", cfg.getCloudId())));
        BufferedReader gir = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        for (String s; (s = gir.readLine()) != null; ) {
            JSONObject k = new JSONObject(s);
            Object no = k.opt("no");
            switch (k.getString("is")) {
                case "istek" -> new Thread(() -> {
                    Cloud.Reply r = c.request(k.optString("yontem"), k.optString("yol"), k.optJSONObject("govde"), null, null);
                    yaz(new JSONObject(Map.of("tur", "yanit", "no", no, "durum", r.getStatus(), "j", r.getJson())));
                }).start();
                case "gonder" -> {
                    List<Pair<File, String>> d = new ArrayList<>();
                    JSONArray y = k.optJSONArray("dosyalar");
                    for (int i = 0; y != null && i < y.length(); i++) { File f = new File(y.getString(i)); d.add(new Pair<>(f, f.getName())); }
                    long[] giden = {0};
                    c.send(k.getString("kime"), k.getJSONObject("msg"), d, n -> { giden[0] += n; return Unit.INSTANCE; }, ok -> {
                        yaz(new JSONObject(Map.of("tur", "sonuc", "no", no, "ok", ok, "neden", c.getLastError(), "giden", giden[0])));
                        return Unit.INSTANCE;
                    });
                }
                case "onay" -> c.ack(k.getString("msgId"), k.getBoolean("ok"));
                case "cevrimici" -> yaz(new JSONObject(Map.of("tur", "cevrimici", "no", no, "var", Boolean.TRUE.equals(c.getOnline().get(k.getString("kime"))))));
                case "ag" -> c.networkChanged(true);
                default -> yaz(new JSONObject(Map.of("tur", "hata", "no", no)));
            }
        }
    }
}
