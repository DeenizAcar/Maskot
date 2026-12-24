package com.agmaskotu

import android.content.Intent
import android.graphics.Typeface
import android.view.View
import android.widget.CheckBox
import android.widget.LinearLayout
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/*
 * Yenilikler (PC'deki Extras / ExtraPage ile aynı düzen ve aynı ayar adları). Geri kalan koda yalnızca
 * küçük `extras....` çağrıları eklenir; yeni özellik bu dosyada yaşar.
 */

/** Yeni özelliklerin ayarları (config.json'da PC ile aynı alanlar). */
class ExtraCfg {
    /** Ayarlar ekranındaki açık/kapalı seçenekler. */
    val flags = linkedMapOf(
        "quick_msg" to true,            // maskota dokununca mesaj kutusu açılsın (Y-03)
        "season_hats" to true,          // özel günlerde o günün aksesuarını kendiliğinden taksın (Y-19)
        "sleep" to true,                // uzun süre dokunulmayınca uyusun (Y-18)
    )
    val inbox = InboxLog()              // son gelen dosyalar (Y-09)
    var birthday = ""                   // doğum günü "AA-GG"; boş: yok
    var seasonSkip = ""                 // o günkü aksesuar istenmedi: "YYYY-AA-GG" (dönemi bitene dek geçerli)
    var quickTo = ""                    // hızlı mesajda son seçilen kişi
    var quietUntil = 0.0                // bu ana kadar sessiz (saniye) (Y-05)
    val quietHeld = mutableListOf<JSONObject>()    // sessizken gelen, daha gösterilmemiş mesajlar

    fun load(raw: JSONObject) {
        for (k in flags.keys) flags[k] = raw.optBoolean(k, flags.getValue(k))
        inbox.load(raw)
        quickTo = raw.optString("quick_to")
        birthday = raw.optString("birthday").takeIf { validBirthday(it) } ?: ""
        seasonSkip = raw.optString("season_skip")
        val nowS = System.currentTimeMillis() / 1000.0
        quietUntil = raw.optDouble("quiet_until", 0.0).takeIf { it > nowS && it < nowS + QUIET_MAX } ?: 0.0
        quietHeld.clear()
        raw.optJSONArray("quiet_held")?.let { a ->
            for (i in 0 until a.length()) a.optJSONObject(i)?.takeIf { it.has("who") && it.optString("text").isNotEmpty() }
                ?.let { quietHeld.add(it) }
        }
    }

    fun save(raw: JSONObject) {
        flags.forEach { (k, v) -> raw.put(k, v) }
        inbox.save(raw)
        raw.put("birthday", birthday).put("season_skip", seasonSkip)
        raw.put("quick_to", quickTo).put("quiet_until", quietUntil).put("quiet_held", JSONArray(quietHeld))
    }
}

val QUIET_CHOICES = listOf(30 to "30 dakika", 60 to "1 saat", 180 to "3 saat")     // PC ile aynı
const val HELD_CHARS = 300              // sessizken gelenler gösterilirken bir baloncuğa sığanlar
const val HELD_LINES = 4
const val QUIET_MAX = 24 * 3600         // saat değişse bile sessizlik bundan uzun sürmez

/** Maskotun üstüne eklenen rozetler: Extras.look() bitleri. */
const val LOOK_MOON = 1
const val LOOK_Z1 = 16                   // uyuyor: z'lerin iki karesi, gece tulum
const val LOOK_Z2 = 32
const val LOOK_BAG = 64
const val LOOK_RIGHT = 128               // maskot ekranın sol kenarında: ay ve z'ler sağ köşede dursun, kesilmesin
const val LOOK_REACT = 2                 // sonraki iki bit: hangi tepki (REACTIONS sırası)
private const val ACT_HIDE = "gizle"
private const val ACT_QUIET = "sessiz"
private const val ACT_QUIET_END = "sessiz_bitir"
val MOON = listOf("..MMM..", ".MMM...", "MMM....", "MMM....", "MMMM..M", ".MMMMM.", "..MMM..")
val MOON_RUNS = runsOf(MOON, mapOf('M' to 0xFFF2C230.toInt()))

/** Tepkiler (Y-15), PC ile aynı: dönüş iletisindeki ad → yazı ve çizim. */
class Reaction(val text: String, val lines: List<String>) {
    val runs = runsOf(lines, REACTION_COLORS)
}
private val REACTION_COLORS = mapOf('R' to 0xFFE23B5B.toInt(), 'W' to 0xFFFFFFFF.toInt(), 'Y' to 0xFFFFCC33.toInt(), 'K' to 0xFF4A2B10.toInt(), 'B' to 0xFF3D7FD9.toInt(), 'S' to 0xFFFFD49A.toInt())
val REACTIONS = linkedMapOf(
    "heart" to Reaction("❤", listOf(".RR...RR.", "RWRR.RRRR", "RWRRRRRRR", "RRRRRRRRR", ".RRRRRRR.", "..RRRRR..", "...RRR...", "....R....")),
    "laugh" to Reaction("😂", listOf("..YYYYY..", ".YYYYYYY.", "YKKYYYKKY", "YYYYYYYYY", "BYKKKKKYB", "BYKWWWKYB", ".YYKKKYY.", "..YYYYY..")),
    "like" to Reaction("👍", listOf("....SS...", "....SS...", "...SSS...", "BBSSSSSS.", "BBSSSSSSS", "BBSSSSSS.", "BBSSSSSSS", "BBSSSSSS.")),
)

/** Misafire dokununca üstünde çıkan üç tepki düğmesi. Birkaç saniye dokunulmazsa kapanır. */
@android.annotation.SuppressLint("ViewConstructor")
class ReactBar(private val s: MascotService, val m: Mascot, private val onPick: (String) -> Unit) {
    private val until = now() + 6000
    private val view = reactRow(s, (4 * s.density).toInt(), 10) { onPick(it) }.apply {
        val p = (6 * s.density).toInt()
        setPadding(p, p, p, p)
        background = android.graphics.drawable.GradientDrawable().apply {
            setColor(0xFFFFFDF8.toInt()); cornerRadius = 12 * s.density; setStroke((2 * s.density).toInt(), 0xFF2B2B2B.toInt())
        }
        measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED)
    }
    private val lp = s.overlayParams(view.measuredWidth, view.measuredHeight, touchable = true)
    private var shown = false

    /** false: kapandı. */
    fun place(): Boolean {
        if (m.away || m.rocket != 0 || m.sayBubble != null || s.fsHidden || now() > until) { close(); return false }
        val x = (m.x + s.spriteW / 2f - lp.width / 2f).toInt().coerceIn(s.L, maxOf(s.L, s.R - lp.width))
        val y = maxOf(s.T, (m.y - s.canopyH * 0.6f - lp.height).toInt())
        if (shown && x == lp.x && y == lp.y) return true
        lp.x = x; lp.y = y
        try { if (shown) s.wm.updateViewLayout(view, lp) else { s.wm.addView(view, lp); shown = true } } catch (_: Exception) {}
        return true
    }

    fun close() { if (shown) try { s.wm.removeView(view) } catch (_: Exception) {}; shown = false }
}

/** Yan yana tepki düğmeleri (baloncukta ve ReactBar'da). */
fun reactRow(ctx: android.content.Context, scale: Int, gapDp: Int, pick: (String) -> Unit) = LinearLayout(ctx).apply {
    val gap = (gapDp * ctx.resources.displayMetrics.density).toInt()
    for ((key, r) in REACTIONS) addView(SpriteView(ctx, r.runs, scale).apply {
        contentDescription = r.text
        setOnClickListener { pick(key) }
    }, LinearLayout.LayoutParams(9 * scale, 8 * scale).apply { setMargins(gap / 2, 0, gap / 2, 0) })
}

// Uyku (Y-18), PC ile aynı: süreler saniye
private const val SLEEP_AFTER = 600
private const val SLEEP_NIGHT = 120
private const val SLEEP_AGAIN = 60
private const val SLEEP_BAG_ROW = 5
private val SLEEP_Z1 = listOf(".........", ".........", ".........", ".........", ".........", "..ZZZ....", "...Z.....", "..ZZZ....")
private val SLEEP_Z2 = listOf("ZZZZ.....", "..Z......", ".Z.......", "ZZZZ.....", ".........", "..ZZZ....", "...Z.....", "..ZZZ....")
private val SLEEP_BAG = listOf("LLLLLLLLLLLLLL", "BBBBBBBBBBBBBB", "BYBBBBYBBBBYBB", ".BBBBBBBBBBBB.")
private val SLEEP_COLORS = mapOf('Z' to 0xFF6D93D6.toInt())
private val SLEEP_Z1_RUNS = runsOf(SLEEP_Z1, SLEEP_COLORS)
private val SLEEP_Z2_RUNS = runsOf(SLEEP_Z2, SLEEP_COLORS)
private val SMALL_Z_RUNS = runsOf(listOf("ZZZ", ".Z.", "Z..", "ZZZ"), SLEEP_COLORS)      // tek z: gövdenin köşesine sığar
private val SLEEP_BAG_RUNS = runsOf(SLEEP_BAG, mapOf('L' to 0xFFDFE8F7.toInt(), 'B' to 0xFF4A6FA5.toInt(), 'Y' to 0xFFF2C230.toInt()))

val MONTHS = listOf("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")

fun validBirthday(text: String) = Regex("\\d\\d-\\d\\d").matches(text) &&
    try { java.time.LocalDate.parse("2000-$text"); true } catch (_: Exception) { false }          // 2000: 29 Şubat da olur

/** O günün aksesuarı, özel gün değilse null. 29 Şubat doğumlular öbür yıllarda 28'inde kutlar. PC'deki season_hat ile aynı. */
fun seasonHat(day: java.time.LocalDate, birthday: String): String? {
    val md = day.toString().substring(5)
    return when {
        birthday.isNotEmpty() && md == (if (birthday == "02-29" && !day.isLeapYear) "02-28" else birthday) -> "pasta"
        md >= "12-24" || md == "01-01" -> "yilbasi"
        md == "03-21" -> "cicek"
        else -> null
    }
}

/** skip günü istenmeyen aksesuar, day günündekiyle aynı dönemin mi (yılbaşı şapkası 24 Aralık - 1 Ocak)? PC'deki same_season. */
fun sameSeason(day: java.time.LocalDate, skip: String, birthday: String): Boolean {
    val d = try { java.time.LocalDate.parse(skip) } catch (_: Exception) { return false }        // boş ya da bozuk
    return kotlin.math.abs(java.time.temporal.ChronoUnit.DAYS.between(d, day)) < 10 && seasonHat(day, birthday) == seasonHat(d, birthday)
}

private val REACT_KEYS = REACTIONS.keys.toList()
private val REACT_RUNS = REACTIONS.values.map { it.runs }

/** Aynı mesajı ve ağızdaki dosyaları birkaç kişiye götürme (Y-08): maskot sırayla uğrar, her seferinde eve döner. PC ile aynı. */
class Tour(names: List<String>, val text: String, val files: List<Pair<File, String>>) {
    val todo = names.toMutableList()
    var now: String? = null
    val ok = mutableListOf<String>()
    val bad = mutableListOf<Pair<String, String>>()
    val waits = mutableListOf<String>()                        // çevrimdışıydı: mesaj posta kutusunda bekliyor
    var rest = 0L                                              // eve inince kısa bir soluk: dokunup durdurulabilsin
    fun left() = (listOfNotNull(now) + todo).joinToString(", ")
}

/** Servisin yeni özellikleri: dokunma, döngüdeki küçük işler, sessizlik. */
class Extras(private val s: MascotService) {
    private val cfg get() = s.cfg.extra

    // ---- servisten gelen çağrılar
    /** Döngünün her adımında (kare başına): nesne üretme. */
    fun step() {
        if (cfg.quietUntil != 0.0 && !quiet()) quietEnd()
        if (held.isNotEmpty()) showHeld()
        bar?.let { if (!it.place()) bar = null }
        if (tour != null) stepTour()
        nap()
        if (AppState.ui != null) dressAt = 0                   // ayarlarda seçilen önizleniyor; kapanınca hemen bakılır
        else if (now() >= dressAt) {
            dressAt = now() + 60_000
            s.own.hat = todaysHat() ?: s.cfg.hat
        }
    }

    // ---- özel günler (Y-19): ayarlardaki seçim değişmez, dönem bitince ona döner
    private var dressAt = 0L

    fun todaysHat(): String? {
        val day = java.time.LocalDate.now()
        return if (cfg.flags["season_hats"] == true && !sameSeason(day, cfg.seasonSkip, cfg.birthday)) seasonHat(day, cfg.birthday) else null
    }

    /** Bugünkü özel gün aksesuarı çıkarılır; dönemi bitene dek kendi aksesuarı kalır. */
    fun undress(hat: String) {
        cfg.seasonSkip = java.time.LocalDate.now().toString()
        s.cfg.save()
        s.own.hat = hat
        s.wake()
    }

    /** Maskotun ek görünümü (LOOK_... bitleri). */
    fun look(m: Mascot): Int {
        var v = if (m.isOwn && timed()) LOOK_MOON else 0
        if (m.isOwn && asleep) v = v or (if (now() / 1000 % 2 == 1L) LOOK_Z1 else LOOK_Z2) or (if (night) LOOK_BAG else 0)
        if (m.react.isNotEmpty() && (!m.isOwn || now() < m.reactUntil)) v = v or LOOK_REACT or (REACT_KEYS.indexOf(m.react) shl 2)
        if (v and (LOOK_MOON or LOOK_Z1 or LOOK_Z2) != 0 && m.x < s.L + s.pad) v = v or LOOK_RIGHT
        return v
    }

    /** Rozet pencerenin yukarı uzamasını gerektiriyor mu? Uzayan pencerenin boş yeri dokunuşu yutar: saatlerce duran ay ve
     *  z'ler bu yüzden gövdenin boş sol üst köşesine çizilir, yalnızca birkaç saniyelik tepki yukarı uzatır. */
    fun tall(m: Mascot) = look(m) and LOOK_REACT != 0

    fun draw(m: Mascot, c: android.graphics.Canvas, p: android.graphics.Paint, top: Int) {
        val look = look(m)
        if (look and LOOK_BAG != 0) m.pxRuns(c, p, SLEEP_BAG_RUNS, SLEEP_BAG_ROW, -1, 0)
        if (look == 0) return
        val right = look and LOOK_RIGHT != 0
        if (top == 0) {                                        // başın üstünde yer yok: köşe (gövdenin solunda 3, üstte 5 kare boş)
            if (look and LOOK_MOON != 0) corner(c, p, MOON_RUNS, 7, right, 0f, s.S * 0.43f)
            else if (look and LOOK_Z1 != 0) corner(c, p, SMALL_Z_RUNS, 3, right, s.S * 1.6f, s.S * 0.6f)
            else if (look and LOOK_Z2 != 0) corner(c, p, SMALL_Z_RUNS, 3, right, 0f, s.S * 0.95f)
            return
        }
        val ds = s.S * 0.6f
        if (look and LOOK_REACT != 0) drawRuns(c, p, REACT_RUNS[look shr 2 and 3], 0f, top - 8 * ds - s.S * 0.4f, ds)
        else if (look and LOOK_MOON != 0) corner(c, p, MOON_RUNS, 7, right, top - MOON.size * ds - s.S * 0.4f, ds)   // başın sol üstü
        else if (look and (LOOK_Z1 or LOOK_Z2) != 0)
            corner(c, p, if (look and LOOK_Z2 != 0) SLEEP_Z2_RUNS else SLEEP_Z1_RUNS, 7, right, top - 8 * ds - s.S * 0.4f, ds)
    }

    /** Pencerenin sol (ya da sağ) kenarına yaslar; cols: çizimin eni. */
    private fun corner(c: android.graphics.Canvas, p: android.graphics.Paint, runs: IntArray, cols: Int, right: Boolean, y: Float, ds: Float) =
        drawRuns(c, p, runs, if (right) s.winW - cols * ds else 0f, y, ds)

    // ---- uyku (Y-18)
    private var asleep = false
    private var night = false
    private var nightAt = 0L                                   // saat dakikada bir okunur
    private var awakeUntil = 0L                                // dokunma dışında bir şey uyandırdı

    /** Uzun süre dokunulmayan maskot olduğu yerde uyur. Dokunmak, misafir ya da mesaj uyandırır. */
    private fun nap() {
        val o = s.own
        val t = now()
        if (o.away || o.busy || o.dragging || o.chute || o.rocket != 0 || o.files.isNotEmpty() || o.held.isNotEmpty() ||
            o.sayTo != null || o.sayBubble != null || o.targetX != null || QuickActivity.open || s.mascots.size > 1)
            awakeUntil = t + SLEEP_AGAIN * 1000L
        if (t >= nightAt) { nightAt = t + 60_000; night = java.time.LocalTime.now().hour !in 7..22 }
        if (!asleep && !o.onGround()) return                   // keyfinden zıpladı: inince
        if (cfg.flags["sleep"] != true || t < awakeUntil || t - o.lastTouch < (if (night) SLEEP_NIGHT else SLEEP_AFTER) * 1000L) {
            if (asleep) { asleep = false; o.blinkUntil = 0 }
            return
        }
        asleep = true
        o.walkDir = 0
        o.nextIdle = t + 2000
        o.blinkUntil = t + 1500
    }

    // ---- tepkiler (Y-15)
    private var bar: ReactBar? = null

    /** Misafire dokunuldu: üstünde kalp, gülen yüz, beğeni çıkar. Mesaj baloncuğunda zaten vardır. */
    fun openReact(m: Mascot) {
        if (m.isOwn || m.away || m.rocket != 0 || m.sayBubble != null || m.sayText != null) return
        closeBar()
        bar = ReactBar(s, m) { react(m, it); closeBar() }
        s.wake()
    }

    fun closeBar() { bar?.close(); bar = null }

    fun react(m: Mascot, key: String) { m.react = key; m.lastTouch = now(); s.wake() }

    private fun reacted(msg: JSONObject, who: String) {
        val r = REACTIONS[msg.optString("react")] ?: return
        val said = msg.optString("said")
        s.cfg.msgLog.firstOrNull { said.isNotEmpty() && it.optString("id") == said && it.optString("dir") == "out" }?.let {
            it.put("react", msg.optString("react"))
            s.cfg.save()
            AppState.ui?.messagesChanged()
        }
        s.main.postDelayed({
            s.own.react = msg.optString("react"); s.own.reactUntil = now() + 8000
            s.toast("$who: ${r.text}")
            s.wake()
        }, 2500)
    }

    // ---- birkaç kişiye (Y-08)
    var tour: Tour? = null
        private set

    fun tourKeeps(f: Pair<File, String>) = tour?.files?.contains(f) == true

    /** Sorun varsa metni döner. */
    fun startTour(names: List<String>, text: String): String? {
        val o = s.own
        return when {
            tour != null -> "Maskotun turda, önce şunlara uğrayacak: ${tour?.left()}"
            o.away -> "Maskotun şu an başka yerde; dönünce tekrar dene"
            o.busy || o.dragging || o.rocket != 0 || o.sayTo != null || o.mouthOpen -> "Maskot şu an meşgul, birazdan tekrar dene"
            text.isEmpty() && o.files.isEmpty() -> "Önce bir şey yaz ya da maskota dosya ver"
            else -> { tour = Tour(names, text, o.files.toList()); s.wake(); null }
        }
    }

    /** Gidemedi. true: tur sürüyor, mesaj kutuya geri konmasın. */
    fun tourFailed(name: String, why: String): Boolean {
        val t = tour ?: return false
        if (t.now != name) return false
        t.now = null
        t.bad.add(name to why)
        return true
    }

    /** Çevrimdışı olana mesaj bırakıldı. true: tur sürüyor. */
    fun tourLeftNote(name: String): Boolean {
        val t = tour ?: return false
        if (t.now != name) return false
        t.now = null
        t.waits.add(name)
        return true
    }

    /** Kalanlara gidilmez. */
    fun stopTour() { tour?.let { t -> t.todo.forEach { t.bad.add(it to "gidilmedi") }; t.todo.clear() } }

    private fun stepTour() {
        val t = tour ?: return
        val o = s.own
        if (s.fsHidden || o.away || o.busy || o.dragging || o.rocket != 0 || o.sayTo != null || o.held.isNotEmpty() ||
            o.sayBubble != null || o.deliverPending || !o.onGround()) {
            t.rest = now() + (if (t.now != null || t.ok.size + t.bad.size + t.waits.size > 0) 2000 else 0)
            return
        }
        t.now?.let { t.ok.add(it); t.now = null; t.rest = now() + 2000 }       // gidemese tourFailed denirdi: vardı ve döndü
        if (now() < t.rest) return
        val name = t.todo.removeFirstOrNull() ?: return endTour(t)
        for (f in t.files) if (f !in o.files && f.first.exists()) o.files.add(f)
        if (t.text.isEmpty() && o.files.isEmpty()) { t.bad.add(name to "dosya artık yok"); return }
        val err = s.sendMessage(name, t.text)
        if (err != null) { t.bad.add(name to err); return }
        t.now = name
        s.toast("$name kişisine gidiyorum" + if (t.todo.isEmpty()) "" else ", sonra ${t.todo.size} kişi daha")
    }

    private fun endTour(t: Tour) {
        val o = s.own
        tour = null
        if (t.bad.isEmpty()) { o.files.removeAll(t.files); FileUtil.deleteAll(t.files) }
        else {                                                 // dosyalar ağzında, yazı kutuda kalsın: yeniden denenebilsin
            for (f in t.files) if (f !in o.files && f.first.exists()) o.files.add(f)
            if (t.text.isNotEmpty() && AppState.bouncedDraft == null) AppState.bouncedDraft = t.bad[0].first to t.text
        }
        s.toast(((if (t.ok.isEmpty()) emptyList() else listOf(t.ok.joinToString(", ") + ": gitti ✓")) +
            (if (t.waits.isEmpty()) emptyList() else listOf(t.waits.joinToString(", ") + ": açılınca iletilecek")) +
            t.bad.map { "${it.first}: ${it.second} ✗" }).joinToString("  ·  "))
    }

    // ---- hızlı mesaj (Y-03)
    private val quick = Runnable { openQuick() }

    /** Tek dokunma. İkincisi ayarları açtığı için o gelmeyecek kadar beklenir. */
    fun tapped(m: Mascot) {
        s.main.removeCallbacks(quick)
        if (!m.isOwn) openReact(m)
        else if (cfg.flags["quick_msg"] == true) s.main.postDelayed(quick, 380)
    }

    fun untap() = s.main.removeCallbacks(quick)

    private fun openQuick() {
        val o = s.own
        if (o.away || o.dragging || o.sayTo != null || s.fsHidden || s.cfg.contacts.isEmpty() || AppState.ui != null) return
        s.startActivity(Intent(s, QuickActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    // ---- son gelenler (Y-09): kaydedilen her dosya listeye yazılır (her iş parçacığından çağrılabilir)
    fun saved(path: String, name: String, uri: String, size: Long, dir: Boolean) {
        val who = cfg.inbox.whoSent(path)
        s.main.post { cfg.inbox.add(s.cfg, who, name, uri, size, dir) }
    }

    // ---- rahatsız etme (Y-05): gelen misafir kapıda durdurulur, getirdiği saklanır, kendisi hemen evine yollanır
    private class Held(val who: String, val mname: String, val text: String, val files: List<Pair<File, String>>, val t: Long)

    private var showing = 0                                    // baloncukta gösterilmekte olan saklı mesaj sayısı (baştan)
    private val held = cfg.quietHeld.map {
        Held(it.optString("who"), it.optString("mname"), it.optString("text"), emptyList(), it.optLong("t"))
    }.toMutableList()

    /** Üst sınır: saat geri alınırsa sessizlik günlerce sürmesin. */
    fun timed(): Boolean {
        if (cfg.quietUntil == 0.0) return false
        val left = cfg.quietUntil - System.currentTimeMillis() / 1000.0
        return left > 0 && left < QUIET_MAX
    }

    /** Gelenler bekletilsin mi: süreli sessizlik ya da maskot gizli. */
    fun quiet() = hidden || timed()

    // ---- gizleme (Y-11): bildirimdeki düğmeden ya da ayarlardan; servis yeniden açılınca görünür
    var hidden = false
        private set

    fun hide(on: Boolean) {
        if (on == hidden) return
        hidden = on
        s.updateHidden()
        changed()
    }

    private fun changed() {
        s.startAsForeground()                                  // bildirimdeki düğmelerin yazısı değişir
        AppState.ui?.extrasChanged()
    }

    fun actions() = listOf((if (hidden) "Göster" else "Gizle") to ACT_HIDE, if (timed()) "Sessizliği bitir" to ACT_QUIET_END else "1 saat sessiz" to ACT_QUIET)

    fun onAction(a: String?) {
        when (a) {
            ACT_HIDE -> hide(!hidden)
            ACT_QUIET -> if (!timed()) quietFor(60)
            ACT_QUIET_END -> if (timed()) quietEnd() else changed()
        }
    }

    fun quietFor(minutes: Int) {
        cfg.quietUntil = System.currentTimeMillis() / 1000.0 + minutes * 60
        s.cfg.save()
        changed()
        s.toast("Saat ${quietText()} olana kadar sessizim; gelenleri sonra gösteririm")
        s.wake()
    }

    fun quietText(): String = java.text.SimpleDateFormat("HH:mm", java.util.Locale.ROOT)
        .format(java.util.Date((cfg.quietUntil * 1000).toLong()))

    fun quietEnd() {
        cfg.quietUntil = 0.0
        s.cfg.save()
        changed()
        if (held.isNotEmpty()) s.toast("Sessizken gelenler var: " + held.map { it.who }.distinct().joinToString(", "))
        s.wake()
    }

    private fun saveHeld() {
        cfg.quietHeld.clear()
        held.filter { it.text.isNotEmpty() }.forEach {
            cfg.quietHeld.add(JSONObject().put("who", it.who).put("mname", it.mname).put("text", it.text).put("t", it.t))
        }
        s.cfg.save()
    }

    fun holdFiles(who: String, files: List<Pair<File, String>>): Boolean {
        if (!quiet() || files.isEmpty()) return false
        held.add(Held(who, "", "", files, System.currentTimeMillis() / 1000))
        return true
    }

    /** Yeni gelen maskot (daha görünmedi). Sessizse yükü saklanır; misafirse true döner ve hiç görünmez.
     *  Dosyalar got_* klasöründe bekler: servis kapanırsa sonraki açılışta İndirilenler'e konur. */
    fun hold(m: Mascot, who: String, files: List<Pair<File, String>>): Boolean {
        if (!quiet()) return false
        val t = System.currentTimeMillis() / 1000
        if (holdFiles(who, files)) m.files.removeAll(files)    // yoldayken yedirilen kendi dosyası ağzında kalır
        if (m.isOwn) return false                              // kendi maskotum evine sessizce girer
        m.sayText?.let { held.add(Held(who, m.mname, it, emptyList(), t)); m.sayText = null; saveHeld() }
        m.away = true
        m.sentBack = true
        s.main.postDelayed({ s.returnHome(m) }, 3000)          // gönderen önce "vardı" onayını alsın
        return true
    }

    /** Eve dönen misafirin sahibine götürdüğü isteğe bağlı bilgiler (eski sürümler yok sayar). */
    fun homeExtra(m: Mascot, msg: JSONObject) {
        if (m.sentBack) msg.put("quiet", true)
        if (m.react.isNotEmpty()) msg.put("react", m.react)
    }

    /** Kapıdan döndürülen misafir evine ulaşamadı: sessizlik sürerken görünmeden bekler. */
    fun retryHome(m: Mascot): Boolean {
        if (!m.sentBack || !quiet()) { m.sentBack = false; return false }   // artık görünüyor: "rahatsız" haberi gitmesin
        s.main.postDelayed({ s.returnHome(m) }, RETRY_HOME_AFTER_MS)
        return true
    }

    /** Maskotum eve döndü: karşıdan getirdiği isteğe bağlı haberler. */
    fun cameHome(msg: JSONObject, who: String) {
        reacted(msg, who)
        if (msg.opt("quiet") == true) s.main.postDelayed({
            s.toast("$who şu an rahatsız edilmek istemiyor; götürdüklerimi sonra görecek") }, 1500)
    }

    /** Sessizlik bitti: önce dosyalar (hepsi birden), sonra mesajlar (kişi kişi) kendi maskotumla gösterilir. */
    private fun showHeld() {
        val o = s.own
        if (quiet() || QuickActivity.open || s.hidden || o.away || o.busy || o.dragging || o.rocket != 0 || o.sayTo != null || o.sayText != null ||
            o.deliverPending || o.held.isNotEmpty() || !o.onGround()) return
        if (showing > 0) {                                     // baloncuk kapandı: gösterilenler artık saklanmaz
            held.subList(0, minOf(showing, held.size)).clear()
            showing = 0
            saveHeld()
            return
        }
        val files = held.flatMap { it.files }
        if (files.isNotEmpty()) {
            held.removeAll { it.files.isNotEmpty() }
            o.busy = true
            o.walkDir = 0
            o.held.addAll(files)
            s.toFolder(o) { o.busy = false }
            return
        }
        val first = held[0]
        var text = first.text                                  // aynı kişinin arka arkaya kısa mesajları tek baloncukta
        showing = 1
        while (showing < minOf(HELD_LINES, held.size) && held[showing].who == first.who &&
            text.length + held[showing].text.length <= HELD_CHARS) text += "\n" + held[showing++].text
        o.sayFrom = first.who
        o.sayMname = first.mname
        o.sayText = text
    }
}

/** Ayarlardaki "Ekstra" kartı. Seçenekler Kaydet'le, sessizlik hemen uygulanır. */
class ExtraCard(private val a: MainActivity, private val cfg: Config, private val pickedHat: () -> String) {
    private val work = LinkedHashMap(cfg.extra.flags)
    private lateinit var quietRow: LinearLayout
    private lateinit var hideRow: LinearLayout
    private lateinit var dressRow: LinearLayout
    private var month = 0                                      // doğum günü seçimi; 0: seçilmedi
    private var day = 0
    private lateinit var birthHint: android.widget.TextView

    /** Kaydedilmemiş değişiklik denetimi ve ekran yeniden kurulunca saklanan taslak. */
    fun draft(): String = JSONObject(work as Map<*, *>).put("month", month).put("day", day).toString()

    init { readBirthday() }

    private fun readBirthday() {
        val b = cfg.extra.birthday
        month = if (b.isEmpty()) 0 else b.substring(0, 2).toInt()
        day = if (b.isEmpty()) 0 else b.substring(3).toInt()
    }

    /** Biri seçilmemiş ya da öyle bir gün yoksa boş. */
    private fun birthday() = String.format(java.util.Locale.ROOT, "%02d-%02d", month, day).takeIf { validBirthday(it) } ?: ""

    private fun spin(values: List<String>, at: Int, pick: (Int) -> Unit) = android.widget.Spinner(a).apply {
        adapter = android.widget.ArrayAdapter(a, android.R.layout.simple_spinner_dropdown_item, values)
        setSelection(at)
        onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
            override fun onItemSelected(p: android.widget.AdapterView<*>?, v: View?, i: Int, id: Long) {
                pick(i)
                birthHint.text = if (birthday().isNotEmpty() || (day == 0 && month == 0)) ""
                    else if (day == 0 || month == 0) "Gün ve ayı birlikte seç" else "Böyle bir gün yok"
                a.changed()
            }
            override fun onNothingSelected(p: android.widget.AdapterView<*>?) {}
        }
    }

    fun restore(text: String) {
        val o = try { JSONObject(text) } catch (_: Exception) { return }
        for (k in work.keys) work[k] = o.optBoolean(k, work.getValue(k))
        month = o.optInt("month", month).coerceIn(0, 12)
        day = o.optInt("day", day).coerceIn(0, 31)
    }

    fun reset() { work.putAll(cfg.extra.flags); readBirthday() }

    /** newHat: seçilen aksesuar (cfg.hat daha eskisi). Özel günde başkası seçildiyse dönem bitene dek o takılı kalır. */
    fun save(newHat: String, oldHat: String) {
        val x = cfg.extra
        val today = java.time.LocalDate.now()
        if (work["season_hats"] == true && x.flags["season_hats"] == false) x.seasonSkip = ""
        else if (newHat != oldHat && x.flags["season_hats"] == true && seasonHat(today, x.birthday) != null) x.seasonSkip = today.toString()
        x.flags.putAll(work)
        x.birthday = birthday()
    }

    private fun hint(text: String) = a.tv(text, 12f).apply { setTextColor(0xFF8A8178.toInt()); setPadding(0, 0, 0, 0) }

    private fun check(c: LinearLayout, key: String, label: String, sub: String? = null) {
        c.addView(CheckBox(a).apply {
            text = label
            isChecked = work[key] == true
            setOnCheckedChangeListener { _, v -> work[key] = v; a.changed() }
        })
        if (sub != null) c.addView(hint(sub))
    }

    fun build(): View {
        val c = a.card("Ekstra")
        check(c, "quick_msg", "Maskota dokununca mesaj kutusu açılsın", "Çift dokunma yine ayarları açar.")
        check(c, "sleep", "Uzun süre dokunmayınca uyusun", "Gece uyku tulumuna girer; dokununca ya da biri gelince uyanır.")
        check(c, "season_hats", "Özel günlerde kendiliğinden aksesuar taksın",
            "Yılbaşında şapka, 21 Mart'ta çiçek tacı, doğum gününde pasta. Sonra kendi seçtiğine döner.")
        dressRow = LinearLayout(a)
        c.addView(dressRow)
        birthHint = hint("")
        c.addView(LinearLayout(a).apply {
            gravity = android.view.Gravity.CENTER_VERTICAL
            addView(a.tv("Doğum günün", 14f))
            addView(spin(listOf("–") + (1..31).map { "$it" }, day) { day = it })
            addView(spin(listOf("–") + MONTHS, month) { month = it })
        })
        c.addView(birthHint)
        c.addView(a.tv("Rahatsız etme", 14f, true))
        c.addView(hint("Gelen dosya ve mesajlar sessizce bekler, süre bitince gösterilir. Hemen başlar, Kaydet gerekmez."))
        quietRow = LinearLayout(a)
        c.addView(quietRow)
        hideRow = LinearLayout(a)
        c.addView(hideRow)
        refresh()
        return c
    }

    fun refresh() {
        if (!::quietRow.isInitialized) return
        quietRow.removeAllViews()
        hideRow.removeAllViews()
        dressRow.removeAllViews()
        val x = AppState.service?.takeIf { it.isNetReady() }?.extras
        if (x?.todaysHat() != null) dressRow.addView(a.btn("Bugünkünü çıkar") { x.undress(pickedHat()); refresh() })
        if (x != null) {
            hideRow.gravity = android.view.Gravity.CENTER_VERTICAL
            hideRow.addView(a.grow(hint(if (x.hidden) "Maskot gizli; gelenler sessizce bekliyor." else "Bildirimden de gizleyip sessize alabilirsin.")))
            hideRow.addView(a.btn(if (x.hidden) "Maskotu göster" else "Maskotu gizle") { x.hide(!x.hidden) })
        }
        when {
            x == null -> quietRow.addView(hint("Maskot çalışmıyor."))
            x.timed() -> {
                quietRow.addView(a.grow(a.tv("Saat ${x.quietText()} olana kadar sessiz", 14f).apply {
                    setTextColor(0xFFB85C3E.toInt()); setTypeface(typeface, Typeface.BOLD) }))
                quietRow.addView(a.btn("Şimdi bitir") { x.quietEnd() })
            }
            else -> for ((min, label) in QUIET_CHOICES) quietRow.addView(a.grow(a.btn(label) { x.quietFor(min) }))
        }
    }
}
