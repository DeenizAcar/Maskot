package com.agmaskotu

import android.annotation.SuppressLint
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.text.TextUtils
import android.text.method.LinkMovementMethod
import android.view.Gravity
import android.view.View
import android.view.accessibility.AccessibilityManager
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import kotlin.concurrent.thread
import kotlin.math.PI
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.sign
import kotlin.math.sin

/** Mesaj götüren maskotun yükü. */
class SayTo(val cloudId: String?, val addr: Pair<String, Int>?, val side: String, val name: String,
            val text: String, val mid: String)

/** Listeden seçilen kişiye (sağa/sola atanmamış da olabilir) dosya götüren maskotun hedefi. */
class SendTo(val cloudId: String?, val addr: Pair<String, Int>?, val side: String, val name: String)

/** Küçük 8-bit sesler (PC ile aynı), program içinde üretilir; kısık çalar. */
object Sounds {
    private val defs = mapOf(
        "yut" to listOf(Triple(520.0, 170.0, 150)),
        "firlat" to listOf(Triple(260.0, 950.0, 200)),
        "geldi" to listOf(Triple(660.0, 660.0, 80), Triple(990.0, 990.0, 150)),
        "mesaj" to listOf(Triple(880.0, 880.0, 100), Triple(1320.0, 1320.0, 200)),
        "zipla" to listOf(Triple(240.0, 720.0, 130)),
    )
    private const val RATE = 22050
    private val cache = HashMap<String, ShortArray>()

    private fun pcm(name: String): ShortArray? = synchronized(cache) {
        cache[name] ?: run {
            val notes = defs[name] ?: return null
            val out = ArrayList<Short>()
            var phase = 0.0
            for ((f0, f1, ms) in notes) {
                val n = RATE * ms / 1000
                for (i in 0 until n) {
                    val t = i.toDouble() / n
                    phase += 2 * PI * (f0 + (f1 - f0) * t) / RATE
                    val env = minOf(1.0, i / (RATE * 0.004)) * (1 - t).pow(1.4)
                    val s = (sin(phase) + 0.35 * sign(sin(phase))) / 1.35
                    out.add((0.22 * env * s * 32767).toInt().toShort())
                }
            }
            out.toShortArray().also { cache[name] = it }
        }
    }

    fun play(name: String) {
        thread {
            try {
                val data = pcm(name) ?: return@thread
                val track = AudioTrack.Builder()
                    .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                    .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(RATE).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                    .setBufferSizeInBytes(data.size * 2).setTransferMode(AudioTrack.MODE_STATIC).build()
                track.write(data, 0, data.size)
                track.play()
                Thread.sleep(data.size * 1000L / RATE + 100)
                track.release()
            } catch (_: Exception) {
            }
        }
    }
}

/** Uzun süren gönderimin yüzdesi: bildirim olarak (1 saniyeden kısa sürende hiç çıkmaz). */
class SendProgress(private val s: MascotService, val who: String, val what: String, private val total: Long) : Track {
    private val start = now()
    private var sent = 0L
    private var lastShown = 0L
    private var closed = false
    private var got = 0                             // karşının indirdiği, %
    @Volatile override var stopped = false
    private val nm = s.getSystemService(android.app.NotificationManager::class.java)

    @Synchronized override fun add(n: Long) {      // ağ iş parçacığından gelir
        if (stopped) throw java.io.IOException(Cloud.STOP_WHY)
        sent += n
        val t = now()
        if (closed || t - start < 1000 || (t - lastShown < 500 && sent < total)) return
        lastShown = t
        show()
    }

    @Synchronized override fun got(done: Long, total: Long) {
        if (closed || total <= 0) return
        got = (done * 100 / total).toInt()
        show()
    }

    private fun show() {
        val pct = minOf(100, sent * 100 / total).toInt()
        nm.notify(ID, android.app.Notification.Builder(s, "maskot")
            .setSmallIcon(com.agmaskotu.R.drawable.ic_stat)
            .setContentTitle("$who: " + if (pct < 100) "gönderiliyor %$pct" else if (got > 0) "indiriyor %$got" else "teslim alınıyor…")
            .addAction(android.app.Notification.Action.Builder(null as android.graphics.drawable.Icon?, "Vazgeç",
                android.app.PendingIntent.getActivity(s, 2, android.content.Intent(s, MainActivity::class.java).putExtra("ask_stop", true)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP),
                    android.app.PendingIntent.FLAG_IMMUTABLE or android.app.PendingIntent.FLAG_UPDATE_CURRENT)).build())
            .setContentText(humanSize(total)).setProgress(100, if (pct < 100) pct else got, pct >= 100 && got == 0).setOngoing(true).setOnlyAlertOnce(true).build())
    }

    @Synchronized fun close() { closed = true; nm.cancel(ID) }

    companion object { const val ID = 4 }
}

/** Misafirin başının üstünde, getirdiği mesajı gösteren baloncuk. Dokununca kapanır; "cevap yaz" ayarlara gider. */
@SuppressLint("ClickableViewAccessibility", "SetTextI18n")
class SayBubble(private val s: MascotService, private val m: Mascot, sender: String, text: String,
                ms: Long, private val onDone: () -> Unit) {
    private val d = s.density
    private val w = (260 * d).toInt()
    private var linkHit = false
    private val view = LinearLayout(s).apply {
        orientation = LinearLayout.VERTICAL
        val p = (12 * d).toInt()
        setPadding(p, (10 * d).toInt(), p, (10 * d).toInt())
        background = GradientDrawable().apply {
            setColor(0xFFFFFDF8.toInt()); cornerRadius = 16 * d; setStroke((2 * d).toInt(), 0xFF2B2B2B.toInt())
        }
        addView(TextView(s).apply {
            this.text = sender + (if (m.isOwn) m.sayMname else m.mname).let { if (it.isNotEmpty()) "  ·  $it" else "" }
            setTextColor(0xFFA0522D.toInt()); textSize = 12f; setTypeface(typeface, Typeface.BOLD)
            maxLines = 1; ellipsize = TextUtils.TruncateAt.END
        })
        val body = TextView(s).apply {
            // bağlantılar tıklanabilir (tarayıcıda açılır; baloncuk açık kalır), yazının geri kalanı kapatır
            this.text = linkify(text) { linkHit = true; m.saySeen = true; s.openLink(it) }; setTextColor(0xFF1F1F1F.toInt()); textSize = 15f
            setPadding(0, (2 * d).toInt(), 0, (4 * d).toInt())
            movementMethod = LinkMovementMethod.getInstance(); highlightColor = Color.TRANSPARENT
            // bağlantı dokunuşu önce işlenir (tıklama sonradan kuyruktan gelir): bağlantıysa kapatma
            setOnClickListener { if (!linkHit) tapped(); linkHit = false }
        }
        // uzun mesaj kesilmez: 8 satırdan sonrası parmakla kaydırılır
        addView(object : ScrollView(s) {
            override fun onMeasure(w: Int, h: Int) =
                super.onMeasure(w, MeasureSpec.makeMeasureSpec(body.lineHeight * 8 + body.paddingTop + body.paddingBottom, MeasureSpec.AT_MOST))
        }.apply { isScrollbarFadingEnabled = false; addView(body) })
        addView(LinearLayout(s).apply {
            orientation = LinearLayout.HORIZONTAL
            addView(TextView(s).apply {
                this.text = "↩ cevap yaz"; setTextColor(0xFF3D7FD9.toInt()); textSize = 13f
                setPadding(0, (4 * d).toInt(), (16 * d).toInt(), (2 * d).toInt())
                setOnClickListener { s.openSettings(replyTo = sender); tapped() }
            })
            gravity = Gravity.CENTER_VERTICAL
            addView(View(s), LinearLayout.LayoutParams(0, 1, 1f))
            if (!m.isOwn) addView(reactRow(s, (2.4f * d).toInt(), 10) { s.extras.react(m, it); tapped() })
            addView(View(s), LinearLayout.LayoutParams(0, 1, 1f))
            addView(TextView(s).apply {
                this.text = "kapat ✕"; setTextColor(Color.GRAY); textSize = 13f; gravity = Gravity.END
                setPadding((16 * d).toInt(), (4 * d).toInt(), 0, (2 * d).toInt())
                setOnClickListener { tapped() }
            })
        })
        setOnClickListener { tapped() }
        accessibilityPaneTitle = "$sender kişisinden mesaj"          // TalkBack baloncuk çıkınca söyler
    }
    private val lp = s.overlayParams(w, LinearLayout.LayoutParams.WRAP_CONTENT, touchable = true)
    private var shown = false
    private var closed = false

    // görünür kalacağı süre (tam ekranda durur); erişilebilirlik ayarında "işlem süresi" uzatıldıysa daha uzun
    private var left = s.getSystemService(AccessibilityManager::class.java).getRecommendedTimeoutMillis(
        ms.toInt(), AccessibilityManager.FLAG_CONTENT_TEXT or AccessibilityManager.FLAG_CONTENT_CONTROLS).toLong()
    private var last = now()

    init { place() }

    /** Kullanıcı kapattı ya da cevap yazdı: mesaj görülmüş demektir. */
    private fun tapped() { m.saySeen = true; close() }

    fun place() {
        if (closed) return
        val t = now()
        val dt = minOf(t - last, 1000L)               // ekran kapalıyken geçen süre sayılmaz
        last = t
        if (m.away || s.fsHidden) {
            if (shown) { try { s.wm.removeView(view) } catch (_: Exception) {}; shown = false }
            return
        }
        left -= dt
        if (left <= 0) { close(); return }
        val h = if (view.height > 0) view.height else (110 * d).toInt()
        val x = (m.x + s.spriteW / 2f - w / 2f).toInt().coerceIn(s.L, max(s.L, s.R - w))
        val y = max(s.T, (m.y - s.canopyH * 0.6f - h).toInt())
        val moved = x != lp.x || y != lp.y
        lp.x = x; lp.y = y
        try {
            if (!shown) { s.wm.addView(view, lp); shown = true } else if (moved) s.wm.updateViewLayout(view, lp)
        } catch (_: Exception) {}
    }

    fun close() {
        if (closed) return
        closed = true
        if (shown) try { s.wm.removeView(view) } catch (_: Exception) {}
        onDone()
    }
}

/** Ayarlarda maskotun küçük resmi (renk, aksesuar, ad). */
class SpritePreview(ctx: android.content.Context) : View(ctx) {
    private var color = DEFAULT_COLOR
    private var hat = DEFAULT_HAT
    private var label: String? = null
    private val p = android.graphics.Paint()

    fun set(color: String, hat: String, label: String?) {
        this.color = color; this.hat = hat; this.label = label
        invalidate()
    }

    override fun onDraw(c: android.graphics.Canvas) {
        val pal = paletteOf(color)
        val h = HATS[hat]
        val top = minOf(0, h?.takeIf { it.lines.isNotEmpty() }?.row ?: 0)
        val rows = SPRITE_BODY.size + LEGS_A.size - top
        val labelH = if (label != null) 18 * resources.displayMetrics.density else 0f
        val s = minOf(width / 13f, (height - labelH) / rows).coerceAtLeast(1f)
        val x0 = (width - 12 * s) / 2
        val y0 = (height - labelH - rows * s) / 2 - top * s
        fun runs(rs: IntArray, row: Int, own: Int) {
            for (i in rs.indices step 4) {
                p.color = if (rs[i + 3] != 0) rs[i + 3] else own
                val x = x0 + rs[i + 1] * s; val y = y0 + (row + rs[i]) * s
                c.drawRect(x, y, x + rs[i + 2] * s + 0.5f, y + s + 0.5f, p)
            }
        }
        p.isAntiAlias = false                              // yazıdan kalan yumuşatma pikseller arasında çizgi bırakıyordu
        runs(BODY_RUNS, 0, pal.body); runs(LEGS_A_RUNS, SPRITE_BODY.size, pal.body); runs(EYE_RUNS, 0, pal.eye)
        h?.let { runs(it.runs, it.row, 0) }
        label?.let {
            p.color = 0xFF2B2B2B.toInt(); p.textSize = 14 * resources.displayMetrics.density
            p.textAlign = android.graphics.Paint.Align.CENTER; p.isAntiAlias = true
            c.drawText(it, width / 2f, height - 4 * resources.displayMetrics.density, p)
        }
    }
}
