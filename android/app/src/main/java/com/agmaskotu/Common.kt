package com.agmaskotu

import android.content.Context
import android.graphics.Bitmap
import android.text.SpannableString
import android.text.Spanned
import android.text.TextPaint
import android.text.style.ClickableSpan
import android.view.View
import android.net.Uri
import android.provider.OpenableColumns
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

/*
 * UYUMLULUK KURALLARI (PC sürümündekiyle aynı; eski ve yeni sürümler birlikte çalışsın diye):
 *  1. Mesajlara yalnızca YENİ ve İSTEĞE BAĞLI alan eklenir; var olan alanın adı/anlamı değişmez.
 *  2. Alan okurken hep opt...(alan, varsayılan): eski sürüm o alanı göndermemiş olabilir.
 *  3. Bilinmeyen alanlar ve mesaj türleri sessizce yok sayılır, program çökmez.
 *  4. Ping'e "pong" + sürüm döneriz; cevap gelmezse karşı taraf 0.2 ya da öncesidir.
 *  5. Ayar dosyasına yalnızca yeni alan eklenir; bilmediğimiz alanlar silinmeden korunur.
 *
 * Hız birimi ağda: "PC'deki 5 px/piksel ölçeğinde, 60 Hz'de kare başına piksel".
 * Telefonda ekran ölçeği farklı olduğu için gönderirken k'ya bölünür, alırken k ile çarpılır.
 */
object Ver {
    const val APP = "0.8.10"
    const val PROTOCOL = 3
    const val DEFAULT_PORT = 5050
    const val CLOUD_URL = "https://maskot-bulut.debateastranger.workers.dev"   // server/ klasöründeki sunucu
}

const val IDLE_RETURN_MS = 10_000L       // misafir maskota bu kadar kimse dokunmazsa roketle evine döner
const val RETRY_HOME_AFTER_MS = 20_000L  // eve ulaşamadıysa tekrar denemeden önce ek bekleme

/** addr: aynı ağdaki IP:port (eski yol). cloud: internetten kodla eşleştiğimiz kişinin kimliği. */
data class Contact(var name: String, var addr: String, val cloud: String? = null)

fun parseAddr(text: String): Pair<String, Int>? {
    val t = text.trim()
    if (t.isEmpty()) return null
    val i = t.lastIndexOf(':')
    if (i <= 0) return t to Ver.DEFAULT_PORT
    val port = t.substring(i + 1).trim().toIntOrNull() ?: return null
    if (port !in 1..65535) return null
    val host = t.substring(0, i).trim()
    return if (host.isEmpty()) null else host to port
}

/** Kişi formundaki adres: IPv4 ya da makine adı, isteğe bağlı port (PC'deki valid_addr ile aynı). */
fun validAddr(text: String): Boolean {
    val host = parseAddr(text)?.first ?: return false
    if (host.all { it.isDigit() || it == '.' })
        return host.split(".").let { p -> p.size == 4 && p.all { (it.toIntOrNull() ?: 999) < 256 } }
    return host.length < 254 && Regex("[\\p{L}\\p{N}_-]{1,63}(\\.[\\p{L}\\p{N}_-]{1,63})*").matches(host)
}

/** PC'deki config.json ile aynı biçim. Ayarlar uygulamanın kendi klasöründe: güncellemede silinmez. */
class Config(private val file: File) {
    var port = Ver.DEFAULT_PORT
    var id = ""
    var cloudId = ""                        // sunucudaki kimliğim (eski kurulumlarda id ile aynı)
    var color = DEFAULT_COLOR
    var colors: List<String> = emptyList()  // kaydedilmiş özel renkler ("#rrggbb")
    var right: String? = null
    var left: String? = null
    var contacts: List<Contact> = emptyList()
    var openLinks = true                    // gelen bağlantılar tarayıcıda hemen açılsın
    var hat = DEFAULT_HAT                   // aksesuar
    var size = DEFAULT_SIZE                 // maskotların bu ekrandaki boyutu
    var name = ""                           // maskotun adı
    var sounds = true                       // küçük sesler
    var autostart = true                    // telefon açılınca kendiliğinden başlasın
    val msgLog = mutableListOf<JSONObject>()   // son mesajlar: {"id", "dir": in/out, "who", "text", "t", "ok"}
    var token = ""                          // sunucuda bu kurulumun gizli anahtarı (paylaşılmaz)
    val unpairTodo = mutableListOf<String>()   // silinmiş ama sunucuya henüz bildirilememiş eşleşmeler
    val extra = ExtraCfg()                  // yeni özelliklerin ayarları (Extras.kt)
    private var raw = JSONObject()          // bilmediğimiz (gelecek sürüm) alanları korumak için
    var unsaved = false                     // son kayıt yazılamadı (yer yok): servis yeniden dener
        private set

    fun load() {
        raw = try {
            JSONObject(file.readText().removePrefix("\uFEFF"))
        } catch (e: Throwable) {                // iç içe binlerce "[": StackOverflowError
            // bozuk dosya: varsayılanla açıl ama eskisi kenarda dursun
            if (file.exists()) try { file.copyTo(File(file.path + ".bozuk"), overwrite = true) } catch (_: Exception) {}
            JSONObject()
        }
        port = raw.optInt("port", Ver.DEFAULT_PORT).let { if (it in 1..65535) it else Ver.DEFAULT_PORT }
        id = raw.optString("id", "")
        cloudId = raw.optString("cloud_id", "")
        token = raw.optString("token", "")
        openLinks = raw.optBoolean("open_links", true)
        color = raw.optString("color", DEFAULT_COLOR).let { if (validColor(it)) it else DEFAULT_COLOR }
        colors = cleanColors(raw.optJSONArray("colors")?.let { a -> List(a.length()) { a.optString(it) } } ?: emptyList())
        if (color !in PALETTES) {               // tek özel renk tutan eski sürümden: listeye al
            color = color.lowercase()
            if (color !in colors) colors = (listOf(color) + colors).take(CUSTOM_COLORS_MAX)
        }
        hat = raw.optString("hat", DEFAULT_HAT).let { if (it in HATS) it else DEFAULT_HAT }
        size = raw.optString("size", DEFAULT_SIZE).let { if (it in SIZES) it else DEFAULT_SIZE }
        name = raw.optString("name", "").take(NAME_MAX)
        sounds = raw.optBoolean("sounds", true)
        autostart = raw.optBoolean("autostart", true)
        msgLog.clear()
        raw.optJSONArray("msg_log")?.let { a -> for (i in 0 until a.length()) a.optJSONObject(i)?.let { msgLog.add(it) } }
        right = raw.optNullString("right")
        left = raw.optNullString("left")
        val list = mutableListOf<Contact>()
        raw.optJSONArray("contacts")?.let { a ->
            for (i in 0 until a.length()) {
                val o = a.optJSONObject(i) ?: continue
                if (o.optString("name").isEmpty() || !o.has("addr") && !o.has("cloud")) continue      // PC ile aynı
                list.add(Contact(o.optString("name"), o.optString("addr"), o.optNullString("cloud")))
            }
        }
        contacts = list
        unpairTodo.clear()
        raw.optJSONArray("unpair_todo")?.let { a -> for (i in 0 until a.length()) unpairTodo.add(a.optString(i)) }
        extra.load(raw)
        var changed = false
        if (id.isEmpty()) {
            id = UUID.randomUUID().toString().replace("-", "")
            changed = true
        }
        if (cloudId.isEmpty()) {                // "id" her maskotla gider; yeni kurulumda sunucudaki kimlik ondan ayrı (PC ile aynı)
            cloudId = if (changed) UUID.randomUUID().toString().replace("-", "") else id
            changed = true
        }
        if (token.isEmpty()) {
            token = UUID.randomUUID().toString().replace("-", "") + UUID.randomUUID().toString().replace("-", "")
            changed = true
        }
        if (changed) save()
    }

    /** false: yazılamadı (telefonda yer yok). Uygulama kapanmaz, ayar bellekte kalır. */
    fun save(): Boolean {
        raw.put("port", port).put("id", id).put("cloud_id", cloudId).put("token", token).put("color", color)
            .put("colors", JSONArray(colors)).put("open_links", openLinks)
        raw.put("right", right ?: JSONObject.NULL).put("left", left ?: JSONObject.NULL)
        raw.put("contacts", JSONArray().apply {
            contacts.forEach {
                val o = JSONObject().put("name", it.name)
                if (it.cloud != null) o.put("cloud", it.cloud) else o.put("addr", it.addr)
                put(o)
            }
        })
        raw.put("unpair_todo", JSONArray(unpairTodo))
        raw.put("hat", hat).put("size", size).put("name", name).put("sounds", sounds).put("autostart", autostart)
        while (msgLog.size > MSG_LOG_MAX) msgLog.removeAt(0)
        raw.put("msg_log", JSONArray().apply { msgLog.forEach { put(it) } })
        extra.save(raw)
        // önce geçici dosyaya yaz, sonra tek hamlede değiştir: yarıda kalırsa eski ayar bozulmaz
        val tmp = File(file.path + ".tmp")
        try { tmp.writeText(raw.toString(2)) } catch (_: java.io.IOException) { tmp.delete(); unsaved = true; return false }
        if (!tmp.renameTo(file)) {
            file.delete()
            tmp.renameTo(file)
        }
        unsaved = false
        return true
    }

    fun contactByName(n: String?) = if (n == null) null else contacts.firstOrNull { it.name == n }

    fun contactBySide(side: String) = contactByName(if (side == "right") right else left)

    fun peerFor(side: String): Pair<String, Int>? =
        contactBySide(side)?.takeIf { it.cloud == null }?.let { parseAddr(it.addr) }

    fun cloudFor(side: String): String? = contactBySide(side)?.cloud

    fun contactByCloud(id: String?) = if (id.isNullOrEmpty()) null else contacts.firstOrNull { it.cloud == id }

    /** Gelen bağlantı tanıdık birinden mi? Önce IP+port, sonra sadece IP. */
    fun contactFor(ip: String, port: Int?): String? {
        val list = contacts.filter { it.cloud == null }
        list.firstOrNull { parseAddr(it.addr) == (ip to port) }?.let { return it.name }
        return list.firstOrNull { parseAddr(it.addr)?.first == ip }?.name
    }

    /** Makine adıyla eklenmiş kişi: adı çözüp bakar (PC ile aynı). Ağ iş parçacığında çağrılmalı.
     *  Kapalı bilgisayarın adı uzun sürebilir: hepsi birden sorulur, en çok 6 sn beklenir (gönderen 30 sn'de vazgeçer). */
    fun contactByHost(ip: String): String? {
        val named = contacts.filter { c ->
            val host = if (c.cloud == null) parseAddr(c.addr)?.first else null
            host != null && !host.all { it.isDigit() || it == '.' }
        }
        val found = java.util.concurrent.LinkedBlockingQueue<String>()
        for (c in named) kotlin.concurrent.thread(isDaemon = true) {
            val ok = try { java.net.InetAddress.getAllByName(parseAddr(c.addr)!!.first).any { Net.cleanIp(it.hostAddress ?: "") == ip } }
                     catch (_: Exception) { false }
            found.put(if (ok) c.name else "")
        }
        val end = System.nanoTime() + 6_000_000_000L
        repeat(named.size) {
            val n = found.poll(maxOf(0L, end - System.nanoTime()), java.util.concurrent.TimeUnit.NANOSECONDS) ?: return null
            if (n.isNotEmpty()) return n
        }
        return null
    }

    fun uniqueName(name: String?, among: List<Contact> = contacts): String {
        val base = (name ?: "").trim().take(40).ifEmpty { "Arkadaş" }
        var n = base
        var i = 2
        while (among.any { it.name == n }) n = "$base ${i++}"
        return n
    }

    fun sideOf(name: String?): String = when {
        name != null && right == name -> "right"
        name != null && left == name -> "left"
        else -> "right"
    }
}

fun JSONObject.optNullString(k: String): String? =
    if (!has(k) || isNull(k)) null else optString(k).ifEmpty { null }

/** Uygulama genelinde paylaşılan durum (servis ve ekranlar aynı süreçte). */
object AppState {
    @Volatile
    var service: MascotService? = null
    private var cfg: Config? = null

    /** Klasör olarak gönderilmiş (zip'lenmiş) gelen dosyalar: kaydederken klasör olarak açılır. */
    val folderZips: MutableSet<String> = java.util.concurrent.ConcurrentHashMap.newKeySet()

    /** Açık ayarlar ekranı: internet eşleşmesi değişince (kişi geldi/gitti, çevrimiçi oldu) haber alır. */
    var ui: CloudListener? = null
    var bouncedDraft: Pair<String, String>? = null     // gitmeyen mesaj (kime, yazı): ayarlar açılınca kutuya geri konur

    interface CloudListener {
        fun cloudAdded(c: Contact, side: String?)
        fun cloudRemoved(id: String)
        fun cloudChanged()
        fun messagesChanged() {}
        fun inboxChanged() {}
        fun extrasChanged() {}
        fun messageBounced(name: String, text: String) {}
    }

    fun config(ctx: Context): Config =
        cfg ?: Config(File(ctx.applicationContext.filesDir, "config.json")).also { it.load(); cfg = it }
}

// ------------------------------------------------------------------ renkler ve çizimler
class Palette(val label: String, val body: Int, val eye: Int, val mouth: Int)

const val DEFAULT_COLOR = "orijinal"
val PALETTES: Map<String, Palette> = linkedMapOf(
    "orijinal" to Palette("Orijinal", 0xFFD97757.toInt(), 0xFF1A1A1A.toInt(), 0xFF5A1E10.toInt()),
    "kirmizi" to Palette("Kırmızı", 0xFFD63A3A.toInt(), 0xFF1A1A1A.toInt(), 0xFF560C0C.toInt()),
    "mavi" to Palette("Mavi", 0xFF3D7FD9.toInt(), 0xFF1A1A1A.toInt(), 0xFF0D2650.toInt()),
    "siyah" to Palette("Siyah", 0xFF2E2E2E.toInt(), 0xFFF2F2F2.toInt(), 0xFFC0392B.toInt()),
)
private val HEX_COLOR = Regex("^#[0-9a-fA-F]{6}$")

const val CUSTOM_COLORS_MAX = 12            // ayarlarda saklanan özel renk sayısı

/** Kayıtlı özel renkler: bozuklar ve tekrarlar atılır, küçük harfe çevrilir (PC ile aynı). */
fun cleanColors(items: List<String>): List<String> =
    items.filter { HEX_COLOR.matches(it) }.map { it.lowercase() }.distinct().take(CUSTOM_COLORS_MAX)

/** Hazır renk adı ya da serbest renk "#rrggbb" (PC ile aynı). */
fun validColor(c: String?) = c != null && (c in PALETTES || HEX_COLOR.matches(c))

fun paletteOf(c: String?): Palette {
    PALETTES[c]?.let { return it }
    if (!validColor(c)) return PALETTES.getValue(DEFAULT_COLOR)
    val v = c!!.substring(1).toInt(16)
    val r = (v shr 16) and 255; val g = (v shr 8) and 255; val b = v and 255
    val dark = 0.299 * r + 0.587 * g + 0.114 * b < 70
    val mouth = if (dark) 0xFFC0392B.toInt()
                else (0xFF shl 24) or ((r * 35 / 100) shl 16) or ((g * 35 / 100) shl 8) or (b * 35 / 100)
    return Palette("Özel", (0xFF shl 24) or v, if (dark) 0xFFF2F2F2.toInt() else 0xFF1A1A1A.toInt(), mouth)
}

/** Aksesuarlar (PC ile aynı): başladığı satır (eksi = başın üstü), satırlar, renkler. */
class Hat(val label: String, val row: Int, val lines: List<String>, val colors: Map<Char, Int>) {
    val runs = runsOf(lines, colors)
}

/** Piksel resmini yan yana aynı renkli parçalara böler: [satır, sütun, uzunluk, renk] dörtlüleri.
 *  Her parça tek dikdörtgenle çizilir; çizerken nesne üretilmez (PC'deki runs() ile aynı fikir). */
fun runsOf(rows: List<String>, colors: Map<Char, Int>): IntArray {
    val out = ArrayList<Int>()
    for ((r, line) in rows.withIndex()) {
        var c = 0
        while (c < line.length) {
            val v = colors[line[c]]
            val from = c
            while (c < line.length && colors[line[c]] == v) c++
            if (v != null) { out.add(r); out.add(from); out.add(c - from); out.add(v) }
        }
    }
    return out.toIntArray()
}

const val DEFAULT_HAT = "yok"

/** Arkadaşın kendi çizdiği aksesuar (PC'den "own_hat" alanıyla gelir; burada yalnızca gösterilir). Hücre başına k piksel. */
class OwnHat(val k: Int, val width: Int, private val pixels: IntArray) {
    val height get() = pixels.size / width
    val above = pixels.asList().subList(0, OWN_ROWS_ABOVE * k * width).any { it != 0 }      // başın üstüne taşıyor mu

    /** Maskotun rengi ve gözü yerine konmuş resim; göz kırparken eye yerine body verilir. */
    fun bitmap(body: Int, eye: Int): Bitmap = Bitmap.createBitmap(
        IntArray(pixels.size) { when (val v = pixels[it]) { BODY_MARK -> body; EYE_MARK -> eye; else -> v } },
        width, height, Bitmap.Config.ARGB_8888)

    companion object {
        const val OWN_ROWS_ABOVE = 7
        const val OWN_ROWS = 16
        private const val BODY_MARK = 1                    // gerçek renkler hep opak (0xFF……), karışmaz
        private const val EYE_MARK = 2
        private const val CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"

        /** Sıkı denetim (PC'deki unpack_hat ile aynı kurallar): tek bir şey bile bozuksa null, aksesuarsız görünür. */
        fun parse(o: JSONObject?): OwnHat? {
            val k = (o ?: return null).opt("k") as? Int ?: return null
            val used = o.opt("c") as? JSONArray ?: return null
            val lines = o.opt("r") as? JSONArray ?: return null
            if (k !in 1..4 || used.length() !in 1..CHARS.length || lines.length() != k * OWN_ROWS) return null
            val colors = IntArray(used.length()) {
                val c = used.opt(it) as? String ?: return null
                when {
                    c == "body" -> BODY_MARK
                    c == "eye" -> EYE_MARK
                    HEX_COLOR.matches(c) -> (0xFF shl 24) or c.substring(1).toInt(16)
                    else -> return null
                }
            }
            val w = (lines.opt(0) as? String ?: return null).length
            if (w != 12 * k && w != 16 * k) return null
            val px = IntArray(w * lines.length())
            for (r in 0 until lines.length()) {
                val line = lines.opt(r) as? String ?: return null
                if (line.length != w) return null
                for (i in 0 until w) {
                    if (line[i] == '.') continue
                    px[r * w + i] = colors.getOrNull(CHARS.indexOf(line[i])) ?: return null
                }
            }
            return OwnHat(k, w, px)
        }
    }
}

/** Maskotların bu ekrandaki boyutu (PC ile aynı adlar ve oranlar). */
const val DEFAULT_SIZE = "normal"
val SIZES: Map<String, Pair<String, Float>> =
    linkedMapOf("kucuk" to ("Küçük" to 0.78f), "normal" to ("Normal" to 1f), "buyuk" to ("Büyük" to 1.44f))
val HATS: Map<String, Hat> = linkedMapOf(
    "yok" to Hat("Yok", 0, emptyList(), emptyMap()),
    "silindir" to Hat("Silindir şapka", -4, listOf("....KKKK....", "....KKKK....", "....RRRR....", "..KKKKKKKK.."),
        mapOf('K' to 0xFF1F1F24.toInt(), 'R' to 0xFFC0392B.toInt())),
    "kep" to Hat("Kep", -2, listOf("...BBBBBB...", "..BBBBBBDDDD"),
        mapOf('B' to 0xFF3D7FD9.toInt(), 'D' to 0xFF22488A.toInt())),
    "tac" to Hat("Taç", -3, listOf("..Y..YY..Y..", "..YYYYYYYY..", "..YYRYYRYY.."),
        mapOf('Y' to 0xFFF2C230.toInt(), 'R' to 0xFFD63A3A.toInt())),
    "parti" to Hat("Parti şapkası", -5, listOf(".....WW.....", ".....PP.....", "....PYPP....", "....PPYP....", "...PPPPPP..."),
        mapOf('P' to 0xFFE0559B.toInt(), 'Y' to 0xFFFFD84A.toInt(), 'W' to 0xFFFFFFFF.toInt())),
    "fiyonk" to Hat("Fiyonk", -3, listOf("......R...R.", "......RRDRR.", "......R...R."),
        mapOf('R' to 0xFFE23B5B.toInt(), 'D' to 0xFF8A1C33.toInt())),
    "gozluk" to Hat("Güneş gözlüğü", 2, listOf(".KKKKKKKKKK.", "..KKK..KKK.."), mapOf('K' to 0xFF141414.toInt())),
    "yilbasi" to Hat("Yılbaşı şapkası", -4, listOf("........WW..", "....RRRRWW..", "...RRRRRR...", "..WWWWWWWW.."),
        mapOf('R' to 0xFFD6313F.toInt(), 'W' to 0xFFFFFFFF.toInt())),
    "pasta" to Hat("Doğum günü pastası", -5, listOf("...F....F...", "...C....C...", "..WWWWWWWW..", "..PWPPWPPW..", "..PPPPPPPP.."),
        mapOf('F' to 0xFFFFB52E.toInt(), 'C' to 0xFF5FB3E6.toInt(), 'W' to 0xFFFFF6EA.toInt(), 'P' to 0xFFE88BB0.toInt())),
    "cicek" to Hat("Çiçek tacı", -2, listOf("..PP.YY.PP..", "..PPGYYGPP.."),
        mapOf('P' to 0xFFF08FB4.toInt(), 'Y' to 0xFFFFD23E.toInt(), 'G' to 0xFF4F9D4F.toInt())),
)
const val NAME_MAX = 20
const val MSG_MAX = 500
const val MSG_LOG_MAX = 60
val ENVELOPE = listOf("GGGGGGG", "GGWWWGG", "GWGRGWG", "GWWWWWG", "GGGGGGG")
val ENVELOPE_COLORS = mapOf('G' to 0xFF7D8591.toInt(), 'W' to 0xFFFDFDFD.toInt(), 'R' to 0xFFD63A3A.toInt())
val ENVELOPE_RUNS = runsOf(ENVELOPE, ENVELOPE_COLORS)
val DUST_COLOR = 0xFFB9B2A8.toInt()

val SPRITE_BODY = listOf(
    "...XXXXXX...",
    "..XXXXXXXX..",
    ".XXEXXXXEXX.",
    ".XXEXXXXEXX.",
    "XXXXXXXXXXXX",
    "XXXXXXXXXXXX",
    ".XXXXXXXXXX.",
)
val LEGS_A = listOf(".X.X....X.X.", ".X.X....X.X.")
val LEGS_B = listOf("X.X......X.X", "X.X......X.X")
val CHEEK_ROWS = intArrayOf(3, 4, 5)

// çizim için hazır parçalar (renk 0: rengi çizerken verilir)
private val ONE_COLOR = mapOf('X' to 0, 'E' to 0)
val BODY_RUNS = runsOf(SPRITE_BODY, ONE_COLOR)
val LEGS_A_RUNS = runsOf(LEGS_A, ONE_COLOR)
val LEGS_B_RUNS = runsOf(LEGS_B, ONE_COLOR)
val EYE_RUNS = runsOf(SPRITE_BODY, mapOf('E' to 0))
val MOUTH_RUNS = intArrayOf(4, 4, 4, 0, 5, 5, 2, 0)

val CANOPY = listOf(
    ".....WWCCWW.....",
    "...CCWWCCWWCC...",
    "..CCCWWCCWWCCC..",
    ".CCCWWWCCWWWCCC.",
    "CCCCWWWCCWWWCCCC",
)
val CHUTE_ORANGE = 0xFFD4643C.toInt()
val CHUTE_CREAM = 0xFFF2DCC0.toInt()
val STRING_COLOR = 0xFF9A9A9A.toInt()
val CANOPY_RUNS = runsOf(CANOPY, mapOf('C' to CHUTE_ORANGE, 'W' to CHUTE_CREAM))

// Roket (sağa bakan hâli; sola giderken aynalanır). Gövdenin 7. satırından başlar, bacakların yerini alır.
val ROCKET = listOf(
    ".FWWWWWWWWWWRR..",
    "FFWWBBWWWWWWWRRR",
    ".FWWWWWWWWWWRR..",
    "..RR.......RR...",
)
val ROCKET_COLORS = mapOf('W' to 0xFFE8E8EC.toInt(), 'R' to 0xFFD63A3A.toInt(), 'B' to 0xFF4AA3DF.toInt())
val FLAME_COLORS = intArrayOf(0xFFFFB020.toInt(), 0xFFFF6A00.toInt())
val ROCKET_RIGHT_RUNS = runsOf(ROCKET, ROCKET_COLORS + ('F' to 0))                      // 0: alev (rengi titrer)
val ROCKET_LEFT_RUNS = runsOf(ROCKET.map { it.reversed() }, ROCKET_COLORS + ('F' to 0))
const val ROCKET_ROW = 7
const val ROCKET_EXTRA_ROWS = 2          // gövdenin altına taşan satır
val IMAGE_EXT = setOf("jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "heif", "tif", "tiff")

val DOC = listOf("WWWW.", "WWWWW", "WGGGW", "WWWWW", "WGGGW", "WWWWW")
val DOC_COLORS = mapOf('W' to 0xFFF4F4F4.toInt(), 'G' to 0xFF9AA4B0.toInt())
val DOC_RUNS = runsOf(DOC, DOC_COLORS)
/** Dosya taşıyan maskotun başındaki ünlem. */
val EXCL = listOf("KKK", "KYK", "KYK", "KYK", "KKK", "...", "KKK", "KYK", "KKK")
val EXCL_COLORS = mapOf('K' to 0xFF2B2B2B.toInt(), 'Y' to 0xFFFFCC00.toInt())
val EXCL_RUNS = runsOf(EXCL, EXCL_COLORS)
val FOLDER = listOf(
    "YYYY......",
    "YYYYYYYYYY",
    "YLLLLLLLLY",
    "YLLLLLLLLY",
    "YLLLLLLLLY",
    "YLLLLLLLLY",
    "YYYYYYYYYY",
)
val FOLDER_COLORS = mapOf('Y' to 0xFFD99A1E.toInt(), 'L' to 0xFFF5C94A.toInt())

// ------------------------------------------------------------------ dosya yardımcıları
private val BAD_CHARS = Regex("[\\u0000-\\u001f:*?\"<>|\\u200e\\u200f\\u202a-\\u202e\\u2066-\\u2069]")   // son bölüm: "gpj.exe"yi ters gösterenler
private const val NAME_BYTES = 200        // Android'de dosya adı en çok 255 BAYT (Türkçe harf 2 bayt); " (1)" payı kalsın

fun safeName(n: String): String {
    val name = n.substringAfterLast('/').substringAfterLast('\\').replace(BAD_CHARS, "_").trim()
        .ifEmpty { "dosya" }.let { if (it.all { c -> c == '.' }) "dosya" else it }      // "." ve ".." klasördür
    if (name.toByteArray().size <= NAME_BYTES) return name
    val dot = name.lastIndexOf('.')           // uzun adı kısalt, uzantısı kalsın
    val ext = if (dot > 0 && name.length - dot <= 12) name.substring(dot) else ""
    var base = name.removeSuffix(ext)
    while (base.isNotEmpty() && (base + ext).toByteArray().size > NAME_BYTES)
        base = base.dropLast(if (base.length > 1 && base.last().isLowSurrogate()) 2 else 1)
    return base.trim() + ext
}

/** Var olan dosyanın üzerine yazmamak için "ad (1).uzantı" gibi yeni ad bulur. */
fun uniqueFile(dir: File, name: String): File {
    val dot = name.lastIndexOf('.')
    val base = if (dot > 0) name.substring(0, dot) else name
    val ext = if (dot > 0) name.substring(dot) else ""
    var f = File(dir, name)
    var i = 1
    while (f.exists()) {
        f = File(dir, "$base ($i)$ext")
        i++
    }
    return f
}

fun humanSize(n: Long): String {
    var v = n.toDouble()
    for (u in listOf("B", "KB", "MB", "GB")) {
        if (v < 1024) return "%.0f %s".format(v, u)
        v /= 1024
    }
    return "%.1f TB".format(v)
}

object FileUtil {
    /** Yalnızca maskotun ağzında duranlar (paylaşılan yazı, panodan verilenler): çıkarılınca asılları kalmaz. */
    val onlyHere: MutableSet<String> = java.util.Collections.synchronizedSet(HashSet())

    /** Silinirse kaybolacakların adları; yoksa boş. */
    fun lostNames(files: List<Pair<File, String>>): String {
        val lost = files.filter { it.first.path in onlyHere }.map { it.second }
        return lost.take(3).joinToString(", ") + if (lost.size > 3) " ve ${lost.size - 3} dosya daha" else ""
    }

    private fun displayName(ctx: Context, uri: Uri): String {
        try {
            ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                if (it.moveToFirst()) it.getString(0)?.let { n -> return safeName(n) }
            }
        } catch (_: Exception) {
        }
        return safeName(uri.lastPathSegment ?: "dosya")
    }

    /** Paylaşılan/seçilen dosyaları kendi önbelleğimize kopyalar (izin sonra düşse de elimizde kalsın). */
    fun copyUris(ctx: Context, uris: List<Uri>): List<Pair<File, String>> {
        val dir = File(ctx.cacheDir, "out_" + UUID.randomUUID().toString().take(8))
        dir.mkdirs()
        val out = uris.mapNotNull { u ->
            val name = displayName(ctx, u)
            val f = uniqueFile(dir, name)
            try {
                // sadece content: file:// ile kendi gizli dosyalarımız (config.json) maskota yedirilebilirdi
                if (u.scheme != "content") throw java.io.IOException("desteklenmeyen adres")
                ctx.contentResolver.openInputStream(u)!!.use { inp -> f.outputStream().use { inp.copyTo(it) } }
                f to name
            } catch (_: Exception) {
                f.delete()                         // okunamadı (izin yok vb.): yarım dosya kalmasın
                null
            }
        }
        if (out.isEmpty()) dir.delete()
        return out
    }

    /** Yazı tek başına bir web adresiyse https'li hâli (PC'deki as_url ile aynı kural), değilse null.
     *  Tarayıcı adres çubuğu "https://" kısmını gizler; "not.txt" gibi adlar karışmasın diye
     *  ya adresin devamı (/ ? #) olmalı ya da bilinen bir uzantı. */
    fun bareUrl(text: String): String? {
        val t = text.trim()
        if (Regex("^https?://\\S+$", RegexOption.IGNORE_CASE).matches(t)) return t
        if (t.lowercase().startsWith("www.") && !t.contains(Regex("\\s"))) return "https://$t"
        val m = Regex("^[a-z0-9-]+(\\.[a-z0-9-]+)*\\.([a-z]{2,24})(:\\d{1,5})?([/?#]\\S*)?$", RegexOption.IGNORE_CASE)
            .matchEntire(t) ?: return null
        val tld = m.groupValues[2].lowercase()
        return if (m.groupValues[4].isNotEmpty() || tld in COMMON_TLDS) "https://$t" else null
    }

    private val COMMON_TLDS = setOf("com", "net", "org", "tr", "io", "dev", "app", "co", "me", "tv", "gg", "edu",
        "gov", "info", "xyz", "ly", "be", "ai", "uk", "de", "eu", "us", "biz", "site", "online", "store")

    /** Paylaşılan yazıdan dosya (PC ile aynı): içinde bir web adresi varsa .url, değilse .txt. */
    fun textToFile(ctx: Context, text: String): Pair<File, String>? = writeText(ctx, text)?.also { onlyHere.add(it.first.path) }

    private fun writeText(ctx: Context, text: String): Pair<File, String>? {
        val t = text.trim()
        if (t.isEmpty()) return null
        val dir = File(ctx.cacheDir, "out_" + UUID.randomUUID().toString().take(8))
        dir.mkdirs()
        // Chrome "başlık\nadres" ya da sadece adres paylaşır: tek adres varsa bağlantı sayılır
        val bare = bareUrl(t)                          // "youtube.com/watch?v=..." (https gizli kopyalanmış)
        val urls = if (bare != null) listOf(bare)
            else Regex("https?://[^\\s\"'<>]+", RegexOption.IGNORE_CASE).findAll(t).map { it.value }.toList()
        val onlyUrl = bare != null ||
            urls.size == 1 && t.replace(urls[0], "").lines().all { it.isBlank() || it.length < 200 }
        return if (onlyUrl) {
            val host = (Uri.parse(urls[0]).host ?: "baglanti").removePrefix("www.")
            val name = host.replace(Regex("[^\\w.-]"), "_").take(60) + ".url"
            File(dir, name).apply { writeText("[InternetShortcut]\r\nURL=${urls[0]}\r\n") } to name
        } else {
            val words = t.lineSequence().first().replace(Regex("[^\\p{L}\\p{N}\\s-]"), "").split(Regex("\\s+"))
                .filter { it.isNotEmpty() }.take(5)
            val name = (words.joinToString("-").take(40).ifEmpty { "not" }) + ".txt"
            File(dir, name).apply { writeText("\uFEFF" + t) } to name
        }
    }

    fun deleteAll(items: List<Pair<File, String>>) {
        for ((f, _) in items) {
            f.delete()
            f.parentFile?.let { if (it.list()?.isEmpty() == true) it.delete() }
        }
    }
}

/** Mesaj yazısındaki web adreslerini mavi, altı çizili ve tıklanabilir yapar (PC'deki split_links ile aynı
 *  kural: https'siz "youtube.com/..." da sayılır; sondaki noktalama ve çevreleyen parantez/tırnak dahil edilmez).
 *  TextView'e movementMethod = LinkMovementMethod verilmeli. */
fun linkify(text: String, open: (String) -> Unit): CharSequence {
    val sb = SpannableString(text)
    for (m in Regex("\\S+").findAll(text)) {
        val tok = m.value
        val lead = tok.length - tok.trimStart('(', '[', '{', '"', '\'', '«').length
        val core = tok.substring(lead).trimEnd('.', ',', ';', ':', '!', '?', ')', ']', '}', '"', '\'', '»')
        if (core.isEmpty()) continue
        val url = FileUtil.bareUrl(core) ?: continue
        val start = m.range.first + lead
        sb.setSpan(object : ClickableSpan() {
            override fun onClick(w: View) { open(url) }
            override fun updateDrawState(ds: TextPaint) { super.updateDrawState(ds); ds.color = 0xFF3D7FD9.toInt() }
        }, start, start + core.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
    }
    return sb
}
