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

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(e: MotionEvent) = m.onTouch(e)
    override fun onDraw(c: Canvas) = m.draw(c, p, topOff)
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
        val top = chute || held.isNotEmpty() || files.isNotEmpty()   // paraşüt, başta dosya ya da ünlem: pencere yukarı uzar
        lp.x = x.toInt() - s.pad
        lp.y = (if (top) y - s.canopyH else y).toInt()
        lp.width = s.winW
        lp.height = (if (top) s.winH else s.spriteH) + if (rocket != 0) ROCKET_EXTRA_ROWS * s.S else 0
        view.topOff = if (top) s.canopyH else 0
        try { s.wm.updateViewLayout(view, lp) } catch (_: Exception) {}
        view.invalidate()
    }

    fun mouthPos() = (x + s.spriteW / 2f) to (y + 4.5f * s.S)
    fun headPos() = (x + s.spriteW / 2f) to (y - 4f * s.S)
    fun onGround() = y >= s.B - s.spriteH - 0.5f && abs(vy) < s.k && !chute

    /** Misafir IDLE_RETURN_MS boyunca kendi hâlinde mi (dokunan yok, sahne yok)? */
    fun idleGuest() = !isOwn && (home != null || homeCloud != null) && !away && !busy && !dragging && !deliverPending &&
        rocket == 0 && exitingSide == null && targetX == null && onGround() &&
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
                if (out) s.returnHome(this)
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
            val sp = if (exitingSide != null) 3.5f else if (busy) 1.8f else 1f   // eve dönerken koşar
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
        }
    }

    // ---------------------------------------------------- çizim
    fun draw(c: Canvas, p: Paint, top: Int) {
        val S = s.S
        val pal = PALETTES[color] ?: PALETTES.getValue(DEFAULT_COLOR)
        fun px(row: Int, col: Int, color: Int) {
            p.color = color
            val x0 = s.pad + col * S.toFloat()
            val y0 = top + row * S.toFloat()
            c.drawRect(x0, y0, x0 + S, y0 + S, p)
        }
        val blinking = now() < blinkUntil
        val legs = when {
            rocket != 0 -> emptyList()                   // rokete oturdu: bacaklar roketin içinde
            (frame / 8) % 2 == 0 || walkDir == 0 -> LEGS_A
            else -> LEGS_B
        }
        (SPRITE_BODY + legs).forEachIndexed { row, line ->
            line.forEachIndexed { col, ch ->
                if (ch != '.') {
                    val eye = ch == 'E' && !blinking && !(chute && row == 2)   // paraşütte kısık gözler
                    px(row, col, if (eye) pal.eye else pal.body)
                }
            }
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
        else if (files.isNotEmpty()) drawExcl(c, p, top)   // ağzında dosya var: başında ünlem
    }

    private fun drawExcl(c: Canvas, p: Paint, top: Int) {
        val ds = maxOf(2, (s.S * 0.8f).roundToInt())
        val bob = if ((frame / 10) % 2 == 1) -2 * s.density else 0f
        val x0 = s.winW / 2f - EXCL[0].length * ds / 2f
        val y0 = top - EXCL.size * ds - s.S * 0.6f + bob
        for ((r, line) in EXCL.withIndex()) for ((col, ch) in line.withIndex()) {
            p.color = EXCL_COLORS[ch] ?: continue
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
