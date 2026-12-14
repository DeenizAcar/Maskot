package com.agmaskotu

import android.content.Context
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
    const val APP = "0.5"
    const val PROTOCOL = 3
    const val DEFAULT_PORT = 5050
}

const val IDLE_RETURN_MS = 10_000L       // misafir maskota bu kadar kimse dokunmazsa roketle evine döner
const val RETRY_HOME_AFTER_MS = 20_000L  // eve ulaşamadıysa tekrar denemeden önce ek bekleme

data class Contact(var name: String, var addr: String)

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

/** PC'deki config.json ile aynı biçim. Ayarlar uygulamanın kendi klasöründe: güncellemede silinmez. */
class Config(private val file: File) {
    var port = Ver.DEFAULT_PORT
    var id = ""
    var color = DEFAULT_COLOR
    var right: String? = null
    var left: String? = null
    var contacts: List<Contact> = emptyList()
    private var raw = JSONObject()          // bilmediğimiz (gelecek sürüm) alanları korumak için

    fun load() {
        raw = try {
            JSONObject(file.readText().removePrefix("﻿"))
        } catch (e: Exception) {
            JSONObject()
        }
        port = raw.optInt("port", Ver.DEFAULT_PORT)
        id = raw.optString("id", "")
        color = raw.optString("color", DEFAULT_COLOR).let { if (it in PALETTES) it else DEFAULT_COLOR }
        right = raw.optNullString("right")
        left = raw.optNullString("left")
        val list = mutableListOf<Contact>()
        raw.optJSONArray("contacts")?.let { a ->
            for (i in 0 until a.length()) {
                val o = a.optJSONObject(i) ?: continue
                list.add(Contact(o.optString("name"), o.optString("addr")))
            }
        }
        contacts = list
        if (id.isEmpty()) {
            id = UUID.randomUUID().toString().replace("-", "")
            save()
        }
    }

    fun save() {
        raw.put("port", port).put("id", id).put("color", color)
        raw.put("right", right ?: JSONObject.NULL).put("left", left ?: JSONObject.NULL)
        raw.put("contacts", JSONArray().apply {
            contacts.forEach { put(JSONObject().put("name", it.name).put("addr", it.addr)) }
        })
        // önce geçici dosyaya yaz, sonra tek hamlede değiştir: yarıda kalırsa eski ayar bozulmaz
        val tmp = File(file.path + ".tmp")
        tmp.writeText(raw.toString(2))
        if (!tmp.renameTo(file)) {
            file.delete()
            tmp.renameTo(file)
        }
    }

    fun contactByName(n: String?) = if (n == null) null else contacts.firstOrNull { it.name == n }

    fun peerFor(side: String): Pair<String, Int>? =
        contactByName(if (side == "right") right else left)?.let { parseAddr(it.addr) }

    /** Gelen bağlantı tanıdık birinden mi? Önce IP+port, sonra sadece IP. */
    fun contactFor(ip: String, port: Int?): String? {
        val list = contacts
        list.firstOrNull { parseAddr(it.addr) == (ip to port) }?.let { return it.name }
        return list.firstOrNull { parseAddr(it.addr)?.first == ip }?.name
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
val MOUTH_PIXELS = listOf(4 to 4, 4 to 5, 4 to 6, 4 to 7, 5 to 5, 5 to 6)
val CHEEK_ROWS = listOf(3, 4, 5)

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

// Roket (sağa bakan hâli; sola giderken aynalanır). Gövdenin 7. satırından başlar, bacakların yerini alır.
val ROCKET = listOf(
    ".FWWWWWWWWWWRR..",
    "FFWWBBWWWWWWWRRR",
    ".FWWWWWWWWWWRR..",
    "..RR.......RR...",
)
val ROCKET_COLORS = mapOf('W' to 0xFFE8E8EC.toInt(), 'R' to 0xFFD63A3A.toInt(), 'B' to 0xFF4AA3DF.toInt())
val FLAME_COLORS = intArrayOf(0xFFFFB020.toInt(), 0xFFFF6A00.toInt())
const val ROCKET_ROW = 7
const val ROCKET_EXTRA_ROWS = 2          // gövdenin altına taşan satır
val IMAGE_EXT = setOf("jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "heif", "tif", "tiff")

val DOC = listOf("WWWW.", "WWWWW", "WGGGW", "WWWWW", "WGGGW", "WWWWW")
val DOC_COLORS = mapOf('W' to 0xFFF4F4F4.toInt(), 'G' to 0xFF9AA4B0.toInt())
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
fun safeName(n: String): String =
    n.substringAfterLast('/').substringAfterLast('\\')
        .replace(Regex("[\\u0000-\\u001f:*?\"<>|]"), "_").trim().ifEmpty { "dosya" }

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

    fun deleteAll(items: List<Pair<File, String>>) {
        for ((f, _) in items) {
            f.delete()
            f.parentFile?.let { if (it.list()?.isEmpty() == true) it.delete() }
        }
    }
}
