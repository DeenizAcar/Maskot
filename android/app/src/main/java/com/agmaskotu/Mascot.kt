package com.agmaskotu

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.os.SystemClock
import android.view.MotionEvent
import android.view.VelocityTracker
import android.view.View
import java.io.File
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.random.Random

fun now() = SystemClock.uptimeMillis()

/** Piksel resmi çizen basit görünüm (klasör, uçan dosya). */
class SpriteView(ctx: Context, private val rows: List<String>, private val colors: Map<Char, Int>,
                 private val scale: Int) : View(ctx) {
    private val p = Paint()
    override fun onDraw(c: Canvas) {
        for ((r, line) in rows.withIndex()) for ((col, ch) in line.withIndex()) {
            p.color = colors[ch] ?: continue
            c.drawRect(col * scale.toFloat(), r * scale.toFloat(), (col + 1f) * scale, (r + 1f) * scale, p)
        }
    }
}

@SuppressLint("ViewConstructor")
class MascotView(ctx: Context, private val m: Mascot) : View(ctx) {
    private val p = Paint()
    var topOff = 0
    var airPad = 0                     // havadayken çevresine eklenen görünmez yakalama payı

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(e: MotionEvent) = m.onTouch(e)
    override fun onDraw(c: Canvas) {
        c.save()
        c.translate(airPad.toFloat(), airPad.toFloat())
        m.draw(c, p, topOff)
        c.restore()
    }
}

/** Ekrandaki bir maskot: benimki ya da arkadaştan gelen misafir. */
class Mascot(private val s: MascotService, val owner: String, val isOwn: Boolean) {
    var color = DEFAULT_COLOR
    var home: Pair<String, Int>? = null      // misafirse: dönüş adresi
    var homeCloud: String? = null            // misafir internetten eşleştiğimiz biriyse: kimliği
    var cameFrom = "right"                    // misafirse: hangi kenardan geldi

    var x = 0f; var y = 0f; var vx = 0f; var vy = 0f
    var dragging = false
    var away = false
    var walkDir = 0
    private var frame = 0
    var blinkUntil = 0L
    private var nextIdle = now() + 2000
    var chute = false
    private var chuteT = 0

    val files = mutableListOf<Pair<File, String>>()   // yuttuğu dosyalar (yanakları şişer)
    val held = mutableListOf<Pair<File, String>>()    // başının üstünde taşıdığı dosyalar
    var mouthOpen = false
    var busy = false                                  // sahne oynuyor: dokunma ve boşta gezme kapalı
    var targetX: Float? = null
    private var onArrive: (() -> Unit)? = null
    var exitingSide: String? = null
    var deliverPending = false
    var rocket = 0                                    // roket yönü: 0 yok, 1 sağa, -1 sola (eve dönüş)
    var rocketLit = false                             // motor ateşlendi mi
    var lastTouch = now()                             // misafir: son ilgilenilme (10 sn boşta kalırsa eve uçar)
    var hat = DEFAULT_HAT                             // aksesuar (misafirse sahibininki)
    var mname = ""                                    // maskotun adı
    var sayTo: SayTo? = null                          // mesaj götürüyor
    var sayText: String? = null                       // misafir: söyleyeceği mesaj
    var sayFrom = ""
    var sayId = ""                                    // misafir: mesajın gönderendeki kimliği (dönerken bildirilir)
    var saySeen = false                               // misafir: mesaja dokunuldu mu
    var sayBubble: SayBubble? = null
    private var drawnLook: List<Any>? = null          // boştayken son çizilen görünüm
    private var squash = 0f                           // + basık (yere çarpınca), − uzamış (zıplarken)
    private val dust = mutableListOf<FloatArray>()    // [x, y (gövde altına göre), vx, vy, ömür]
    private var glanceDir = 0; private var glanceUntil = 0L

    val view = MascotView(s, this)
    private val lp = s.overlayParams(s.winW, s.spriteH, touchable = true)
    private var attached = false

    private var offX = 0f; private var offY = 0f
    private var downX = 0f; private var downY = 0f
    private var vt: VelocityTracker? = null
    private var lastTap = 0L

    init {
        x = (s.L + s.R) / 2f - s.spriteW / 2f + Random.nextInt(-200, 200) * s.k / 2
        y = (s.B - s.spriteH).toFloat()
    }

    // ---------------------------------------------------- pencere
    fun attach() {
        if (attached) return
        try { s.wm.addView(view, lp); attached = true } catch (_: Exception) {}
    }

    fun detach() {
        if (!attached) return
        try { s.wm.removeView(view) } catch (_: Exception) {}
        attached = false
    }

    fun hide() {
        away = true
        detach()
    }

    fun arrive(side: String, yRatio: Float, speed: Float, vyIn: Float) {
        away = false
        y = s.T + yRatio * (s.B - s.T - s.spriteH)
        val sp = maxOf(abs(speed), 8f * s.k)
        if (side == "right") { x = s.R.toFloat(); vx = -sp } else { x = (s.L - s.spriteW).toFloat(); vx = sp }
        vy = vyIn
        walkDir = 0; chute = false; busy = false
        targetX = null; onArrive = null; exitingSide = null
        rocket = 0; rocketLit = false
        lastTouch = now()
        if (!s.fsHidden) attach()
        render()
    }

    fun render() {
        if (away) return
        if (s.fsHidden) { detach(); return }          // tam ekran uygulama var: görünme, dokunuşu da tutma
        if (!attached) attach()
        if (!attached) return
        // paraşüt, başta dosya, ünlem, zarf ya da şapka: pencere yukarı uzar
        val top = chute || held.isNotEmpty() || files.isNotEmpty() || sayTo != null || (HATS[hat]?.row ?: 0) < 0
        // Havada uçarken parmakla yakalamak zor: pencere her yandan görünmez bir payla büyür
        // (pencerenin saydam kısmı da dokunuşu alır). Yerdeyken alttaki uygulamalara engel olmasın diye yok.
        val air = if (!dragging && !busy && rocket == 0 && !onGround()) (s.spriteW * 0.6f).toInt() else 0
        val old = intArrayOf(lp.x, lp.y, lp.width, lp.height)
        lp.x = x.toInt() - s.pad - air
        lp.y = (if (top) y - s.canopyH else y).toInt() - air
        lp.width = s.winW + 2 * air
        lp.height = (if (top) s.winH else s.spriteH) + (if (rocket != 0) ROCKET_EXTRA_ROWS * s.S else 0) + 2 * air
        view.topOff = if (top) s.canopyH else 0
        view.airPad = air
        // pil: pencere yerindeyse sistemi yorma; yerde boş dururken 60 yerine 20 kare/sn çiz
        val moved = !old.contentEquals(intArrayOf(lp.x, lp.y, lp.width, lp.height))
        if (moved) try { s.wm.updateViewLayout(view, lp) } catch (_: Exception) {}
        val calm = !moved && onGround() && walkDir == 0 && !busy && !dragging && !mouthOpen && dust.isEmpty() &&
            abs(squash) < 0.01f
        val look = listOf(color, hat, files.size, held.size, now() < blinkUntil, lookDir())
        if (!calm || look != drawnLook || frame % 3 == 0) view.invalidate()
        drawnLook = if (calm) look else null
    }

    fun mouthPos() = (x + s.spriteW / 2f) to (y + 4.5f * s.S)
    fun headPos() = (x + s.spriteW / 2f) to (y - 4f * s.S)
    fun onGround() = y >= s.B - s.spriteH - 0.5f && abs(vy) < s.k && !chute

    /** Misafir IDLE_RETURN_MS boyunca kendi hâlinde mi (dokunan yok, sahne yok)? */
    fun idleGuest() = !isOwn && (home != null || homeCloud != null) && !away && !busy && !dragging && !deliverPending &&
        rocket == 0 && exitingSide == null && targetX == null && onGround() && sayText == null && sayBubble == null &&
        now() - lastTouch > IDLE_RETURN_MS

    fun walkTo(tx: Float, then: (() -> Unit)? = null) {
        targetX = if (exitingSide == null) tx.coerceIn(s.L.toFloat(), (s.R - s.spriteW).toFloat()) else tx
        onArrive = then
    }

    // ---------------------------------------------------- dokunma
    fun onTouch(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (busy) return true
                lastTouch = now()
                dragging = true; walkDir = 0; chute = false
                offX = e.rawX - x; offY = e.rawY - y
                downX = e.rawX; downY = e.rawY
                vt?.recycle()
                vt = VelocityTracker.obtain().also { track(it, e) }
            }
            MotionEvent.ACTION_MOVE -> if (dragging) {
                x = e.rawX - offX; y = e.rawY - offY
                vt?.let { track(it, e) }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> if (dragging) {
                dragging = false
                val moved = abs(e.rawX - downX) + abs(e.rawY - downY)
                if (moved < 12 * s.density) {
                    val t = now()
                    if (t - lastTap < 350) {              // çift dokunma: ayarlar
                        lastTap = 0
                        s.openSettings()
                    } else {                              // tek dokunma: zıpla
                        lastTap = t
                        vy = -12f * s.k
                        blinkUntil = t + 300
                    }
                } else {
                    vt?.let {
                        track(it, e)
                        it.computeCurrentVelocity(1000)
                        val lim = 60f * s.k
                        vx = (it.xVelocity / 60f).coerceIn(-lim, lim)    // px/sn → px/kare
                        vy = (it.yVelocity / 60f).coerceIn(-lim, lim)
                    }
                }
                vt?.recycle(); vt = null
            }
        }
        return true
    }

    /** Pencere parmakla birlikte kaydığı için ekran (raw) koordinatıyla hız ölç. */
    private fun track(t: VelocityTracker, e: MotionEvent) {
        val c = MotionEvent.obtain(e)
        c.setLocation(e.rawX, e.rawY)
        t.addMovement(c)
        c.recycle()
    }

    // ---------------------------------------------------- fizik (60 Hz)
    fun step() {
        if (away || dragging) return
        val k = s.k
        val floor = (s.B - s.spriteH).toFloat()
        val onGround = y >= floor - 0.5f && abs(vy) < k

        // roketle eve dönüş: yerçekimi yok, geldiği tarafa doğru çapraz yukarı hızlanır
        if (rocket != 0) {
            if (rocketLit) {
                vx = (vx + rocket * 0.55f * k).coerceIn(-24f * k, 24f * k)
                vy = maxOf(-14f * k, vy - 0.44f * k)
                x += vx; y += vy
                frame++
                val out = x > s.R || x < s.L - s.spriteW || y + s.spriteH + ROCKET_EXTRA_ROWS * s.S < s.T
                if (out) { if (sayTo != null) s.messageOut(this) else s.returnHome(this) }
            }
            return
        }

        targetX?.let { tx ->                        // sahne yürüyüşü
            if (onGround) {
                val d = tx - x
                if (abs(d) <= 3f * k) {
                    walkDir = 0; vx = 0f; targetX = null
                    val cb = onArrive
                    onArrive = null
                    cb?.invoke()
                } else walkDir = if (d > 0) 1 else -1
            }
        }
        if (onGround && walkDir != 0) {
            val sp = if (exitingSide != null) 3.5f else if (busy) 3.6f else 1f   // teslimatta ve eve dönerken koşar
            vx = walkDir * 1.5f * k * sp
        }

        // paraşüt: yüksekten düşerken açılır; yana hızlı uçarken açılmaz (kenara gidebilsin)
        if (!chute && vy > 0 && abs(vx) < 8f * k && floor - y > 120f * k) {
            chute = true; chuteT = 0
            if (!busy) walkDir = 0
        }
        if (chute) {
            chuteT++
            vy += (2.2f * k - vy) * 0.15f
            val sway = 1.3f * k * sin(chuteT * 0.05f)
            vx += (sway - vx) * 0.05f
        } else {
            vy += 0.9f * k
            vx *= 0.995f
        }
        x += vx; y += vy

        if (y > floor) {
            val impact = vy / k
            if (impact > 4f) {                              // yere çarptı: basıklaş, sert indiyse toz kalksın
                squash = minOf(0.32f, impact / 26f)
                if (impact > 9f) kickDust(minOf(10, (impact / 2).toInt()))
            }
            if (chute) {
                chute = false; vy = 0f; vx = 0f
                blinkUntil = now() + 250; nextIdle = now() + 1000
            }
            y = floor
            vy = if (abs(vy) > 3f * k) -vy * 0.45f else 0f
            if (walkDir == 0) vx *= 0.85f
        }
        if (y < s.T) { y = s.T.toFloat(); vy = abs(vy) * 0.45f }

        for (side in arrayOf("left", "right")) {
            val hit = if (side == "left") x < s.L else x > s.R - s.spriteW
            if (!hit) continue
            val fullyOut = if (side == "left") x < s.L - s.spriteW else x > s.R
            if (side == exitingSide) {             // eve dönüş yürüyüşü
                if (fullyOut) { s.returnHome(this); return }
                continue
            }
            val portalOpen = s.sideOnline(side) && walkDir == 0 && !busy
            if (portalOpen) {
                if (fullyOut) { s.sendAway(this, side); return }
            } else {
                if (side == "left") { x = s.L.toFloat(); vx = abs(vx) * 0.45f }
                else { x = (s.R - s.spriteW).toFloat(); vx = -abs(vx) * 0.45f }
                if (walkDir != 0 && !busy) walkDir = -walkDir
            }
        }

        frame++
        val t = now()
        if (onGround && !busy && !chute && t > nextIdle) {   // boşta: göz kırp, yürü, dur
            nextIdle = t + Random.nextLong(1500, 4000)
            walkDir = listOf(-1, 0, 0, 1).random()
            if (Random.nextBoolean()) blinkUntil = t + 150
            if (walkDir == 0 && Random.nextFloat() < 0.45f) {          // durunca etrafa bakınır
                glanceDir = if (Random.nextBoolean()) 1 else -1
                glanceUntil = t + Random.nextLong(600, 1600)
            } else if (walkDir == 0 && Random.nextFloat() < 0.12f) vy = -7f * k   // keyfinden zıplar
        }
    }

    /** Her karede: zıplarken uzar, yere çarpınca basıklaşır; toz dağılır. */
    fun animate() {
        if (onGround() || rocket != 0 || chute || dragging) squash *= 0.78f
        else squash += ((vy / s.k / 50f).coerceIn(-0.18f, 0f) - squash) * 0.35f
        dust.forEach { it[0] += it[2]; it[1] += it[3]; it[3] += 0.04f * s.k; it[4] -= 1f }
        dust.removeAll { it[4] <= 0f }
    }

    private fun kickDust(n: Int) {
        repeat(n) {
            val side = if (Random.nextBoolean()) 1 else -1
            dust.add(floatArrayOf(s.winW / 2f + side * Random.nextFloat() * 20f * s.k + side * 6f * s.k,
                -Random.nextFloat() * 4f * s.k, side * (0.4f + Random.nextFloat()) * s.k,
                -(0.2f + Random.nextFloat() * 0.6f) * s.k, (10 + Random.nextInt(9)).toFloat()))
        }
    }

    private fun lookDir(): Int = when {
        walkDir != 0 -> walkDir
        abs(vx) > 3f * s.k -> if (vx > 0) 1 else -1
        now() < glanceUntil -> glanceDir
        else -> 0
    }

    // ---------------------------------------------------- çizim
    fun draw(c: Canvas, p: Paint, top: Int) {
        val S = s.S
        val pal = paletteOf(color)
        val grounded = onGround() && !dragging
        var sq = squash
        if (grounded && walkDir == 0 && !busy && rocket == 0) sq += 0.035f * sin(frame * 0.07f)   // nefes alır
        val rowsTotal = SPRITE_BODY.size + 2
        val cw = S * (1 + sq * 0.6f); val chh = S * (1 - sq)          // basıkken yayvan, uzarken ince
        val cx = s.pad + s.spriteW / 2f
        val bottom = top + rowsTotal * S.toFloat()
        val bob = if (walkDir != 0 && grounded && (frame / 8) % 2 == 1) S * 0.4f else 0f   // yürürken iner kalkar
        fun px(row: Int, col: Int, color: Int) {
            p.color = color
            val x0 = cx + (col - 6) * cw
            val y0 = bottom - (rowsTotal - row) * chh - (if (row < SPRITE_BODY.size) bob else 0f)
            c.drawRect(x0, y0, x0 + cw + 0.5f, y0 + chh + 0.5f, p)
        }
        val blinking = now() < blinkUntil
        val legs = when {
            rocket != 0 -> emptyList()                   // rokete oturdu: bacaklar roketin içinde
            (frame / 8) % 2 == 0 || walkDir == 0 -> LEGS_A
            else -> LEGS_B
        }
        val look = lookDir()
        val eyes = mutableListOf<Pair<Int, Int>>()
        (SPRITE_BODY + legs).forEachIndexed { row, line ->
            line.forEachIndexed { col, ch ->
                if (ch != '.') {
                    px(row, col, pal.body)
                    if (ch == 'E' && !blinking && !(chute && row == 2)) eyes.add(row to col + look)   // paraşütte kısık
                }
            }
        }
        for ((r, col) in eyes) px(r, col, pal.eye)
        HATS[hat]?.let { h ->
            for ((r, line) in h.lines.withIndex()) for ((col, ch) in line.withIndex()) {
                h.colors[ch]?.let { px(h.row + r, col, it) }
            }
        }
        p.color = DUST_COLOR
        for (d in dust) {
            val sz = (2f + d[4] / 5f) * s.density
            c.drawRect(d[0] - sz / 2, bottom + d[1] - sz / 2, d[0] + sz / 2, bottom + d[1] + sz / 2, p)
        }
        if (files.isNotEmpty()) for (r in CHEEK_ROWS) { px(r, -1, pal.body); px(r, 12, pal.body) }
        if (mouthOpen) for ((r, col) in MOUTH_PIXELS) px(r, col, pal.mouth)
        if (rocket != 0) {
            val flame = FLAME_COLORS[(frame / 3) % 2]
            for ((r, line0) in ROCKET.withIndex()) {
                val line = if (rocket < 0) line0.reversed() else line0     // sola giderken aynala
                for ((col, ch) in line.withIndex()) {
                    when {
                        ch == 'F' -> if (rocketLit) px(ROCKET_ROW + r, col - 2, flame)   // alev titrer
                        ch in ROCKET_COLORS -> px(ROCKET_ROW + r, col - 2, ROCKET_COLORS.getValue(ch))
                    }
                }
            }
        }
        if (chute) drawChute(c, p)
        else if (held.isNotEmpty()) drawDoc(c, p, top)
        else if (files.isNotEmpty() || sayTo != null) {
            // ağzında dosya: ünlem; mesaj götürüyor: zarf. Şapka varsa ünlem yana, zarf yukarı kayar.
            val hatted = (HATS[hat]?.row ?: 0) < 0 && HATS[hat]?.lines?.isNotEmpty() == true
            val ds = maxOf(2, (s.S * 0.8f).roundToInt())
            val bob = if ((frame / 10) % 2 == 1) -2 * s.density else 0f
            if (sayTo != null) {
                val y0 = if (hatted) 2f * s.density else top - ENVELOPE.size * ds - s.S * 0.6f
                drawArt(c, p, ENVELOPE, ENVELOPE_COLORS, s.winW / 2f - ENVELOPE[0].length * ds / 2f, y0 + bob, ds)
            }
            if (files.isNotEmpty()) {
                val w = EXCL[0].length * ds
                val x0 = if (hatted || sayTo != null) s.winW - w - s.density else s.winW / 2f - w / 2f
                drawArt(c, p, EXCL, EXCL_COLORS, x0, top - EXCL.size * ds - s.S * 0.6f + bob, ds)
            }
        }
    }

    private fun drawArt(c: Canvas, p: Paint, art: List<String>, colors: Map<Char, Int>, x0: Float, y0: Float, ds: Int) {
        for ((r, line) in art.withIndex()) for ((col, ch) in line.withIndex()) {
            p.color = colors[ch] ?: continue
            c.drawRect(x0 + col * ds, y0 + r * ds, x0 + (col + 1) * ds, y0 + (r + 1) * ds, p)
        }
    }

    private fun drawChute(c: Canvas, p: Paint) {
        val S = s.S
        val grow = minOf(1f, 0.3f + chuteT / 8f)
        val cols = CANOPY[0].length
        val cx = s.winW / 2f
        val cw = S * grow
        val left = cx - cols * cw / 2
        val bottom = CANOPY.size * S.toFloat()
        p.color = STRING_COLOR
        p.strokeWidth = maxOf(1f, s.density)
        for ((sx, ex) in listOf(left + cw / 2 to s.pad + S.toFloat(), cx to cx,
                                left + (cols - 0.5f) * cw to s.pad + s.spriteW - S.toFloat())) {
            c.drawLine(sx, bottom, ex, s.canopyH.toFloat(), p)
        }
        for ((row, line) in CANOPY.withIndex()) for ((col, ch) in line.withIndex()) {
            if (ch == '.') continue
            p.color = if (ch == 'C') CHUTE_ORANGE else CHUTE_CREAM
            val x0 = left + col * cw
            c.drawRect(x0, row * S.toFloat(), x0 + cw + 0.5f, (row + 1) * S.toFloat(), p)
        }
    }

    private fun drawDoc(c: Canvas, p: Paint, top: Int) {
        val ds = maxOf(2, (s.S * 0.8f).roundToInt())
        val bob = if ((frame / 10) % 2 == 1) 2 * s.density else 0f
        val x0 = s.winW / 2f - DOC[0].length * ds / 2f
        val y0 = top - DOC.size * ds - s.S * 0.4f + bob
        for ((r, line) in DOC.withIndex()) for ((col, ch) in line.withIndex()) {
            p.color = DOC_COLORS[ch] ?: continue
            c.drawRect(x0 + col * ds, y0 + r * ds, x0 + (col + 1) * ds, y0 + (r + 1) * ds, p)
        }
    }
}
