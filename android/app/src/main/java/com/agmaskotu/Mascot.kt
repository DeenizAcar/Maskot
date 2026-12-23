package com.agmaskotu

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.os.SystemClock
import android.view.MotionEvent
import android.view.VelocityTracker
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.accessibility.AccessibilityNodeInfo
import java.io.File
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.random.Random

fun now() = SystemClock.uptimeMillis()

/** Hazır parçaları (runsOf) çizer: sol üst köşesi x0,y0, bir piksel ds. */
fun drawRuns(c: Canvas, p: Paint, runs: IntArray, x0: Float, y0: Float, ds: Float) {
    var i = 0
    while (i < runs.size) {
        val x = x0 + runs[i + 1] * ds
        val y = y0 + runs[i] * ds
        p.color = runs[i + 3]
        c.drawRect(x, y, x + runs[i + 2] * ds, y + ds, p)
        i += 4
    }
}

/** Piksel resmi çizen basit görünüm (klasör, uçan dosya). */
@SuppressLint("ViewConstructor")
class SpriteView(ctx: Context, private val runs: IntArray, private val scale: Int) : View(ctx) {
    private val p = Paint()
    init { importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO }      // süs; klasör kendi adını verir
    override fun onDraw(c: Canvas) = drawRuns(c, p, runs, 0f, 0f, scale.toFloat())
}

@SuppressLint("ViewConstructor")
class MascotView(ctx: Context, private val m: Mascot) : View(ctx) {
    private val p = Paint()
    var topOff = 0
    var airPad = 0                     // havadayken çevresine eklenen görünmez yakalama payı

    init { importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_YES }     // tıklama dinleyicisi yok: kendiliğinden atlanabilirdi

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(e: MotionEvent) = m.onTouch(e)

    // TalkBack: fırlatmak ve çift dokunmak zor; çift dokunuş ayarları, uzun basış "kime göndereyim" listesini açar
    override fun onInitializeAccessibilityNodeInfo(info: AccessibilityNodeInfo) {
        super.onInitializeAccessibilityNodeInfo(info)
        info.contentDescription = m.spoken()
        info.isClickable = true
        info.addAction(AccessibilityNodeInfo.AccessibilityAction(AccessibilityNodeInfo.ACTION_CLICK, "ayarları aç"))
        if (m.canSend()) {
            info.isLongClickable = true
            info.addAction(AccessibilityNodeInfo.AccessibilityAction(AccessibilityNodeInfo.ACTION_LONG_CLICK, "dosyayı birine gönder"))
        }
    }

    override fun performAccessibilityAction(action: Int, arguments: android.os.Bundle?): Boolean = when {
        action == AccessibilityNodeInfo.ACTION_CLICK -> { m.openSettings(); true }
        action == AccessibilityNodeInfo.ACTION_LONG_CLICK && m.canSend() -> { m.openSettings(send = true); true }
        else -> super.performAccessibilityAction(action, arguments)
    }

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
        set(v) { field = v; pal = paletteOf(v) }
    private var pal = paletteOf(DEFAULT_COLOR)
    var home: Pair<String, Int>? = null      // misafirse: dönüş adresi
    var homeCloud: String? = null            // misafir internetten eşleştiğimiz biriyse: kimliği
    var cameFrom = "right"                    // misafirse: hangi kenardan geldi

    var x = 0f; var y = 0f; var vx = 0f; var vy = 0f
    var dragging = false
    var away = false
    var flight = ""                               // yoldaysa bu gidişin kimliği (sid); sonuç gelince boşalır
    var trip = ""                                 // gezmedeyse hangi arkadaşta (kişi adı)
    var walkDir = 0
    private var frame = 0
    var blinkUntil = 0L
    var nextIdle = now() + 2000
    var chute = false
    private var chuteT = 0

    val files = mutableListOf<Pair<File, String>>()   // yuttuğu dosyalar (yanakları şişer)
    val held = mutableListOf<Pair<File, String>>()    // başının üstünde taşıdığı dosyalar
    var sent = listOf<Pair<File, String>>()           // yoldaysa bu gidişte götürdükleri
    /** Arkadaşın getirdiği, daha İndirilenler'e konmamış dosyalar / kullanıcının yedirdikleri. */
    fun gifts() = files.filter { Net.isReceived(it.first) }
    fun mine() = files.filter { !Net.isReceived(it.first) }
    var mouthOpen = false
    var busy = false                                  // sahne oynuyor: dokunma ve boşta gezme kapalı
    var targetX: Float? = null
    private var onArrive: (() -> Unit)? = null
    private var walkUntil = 0L                        // yürüyüş bu ana dek varamazsa varmış sayılır
    var exitingSide: String? = null
    var deliverPending = false
    var rocket = 0                                    // roket yönü: 0 yok, 1 sağa, -1 sola (eve dönüş)
    var rocketLit = false                             // motor ateşlendi mi
    var lastTouch = now()                             // misafir: son ilgilenilme (10 sn boşta kalırsa eve uçar)
    var hat = DEFAULT_HAT                             // aksesuar (misafirse sahibininki)
    var ownHat: OwnHat? = null                        // misafir: sahibinin kendi çizdiği aksesuar (hat yerine)
        set(v) { field = v; hatOpen = v?.bitmap(pal.body, pal.eye); hatBlink = v?.bitmap(pal.body, pal.body) }
    private var hatOpen: Bitmap? = null; private var hatBlink: Bitmap? = null
    var mname = ""                                    // maskotun adı
    var sayTo: SayTo? = null                          // mesaj götürüyor
    var sendTo: SendTo? = null                        // listeden seçilen kişiye dosya götürüyor
    var sayText: String? = null                       // misafir: söyleyeceği mesaj
    var sayFrom = ""
    var sayMname = ""                                 // kendi maskotum sessizken gelen mesajı söylerken: getirenin adı
    var react = ""                                    // misafire verilen (ya da maskotumun getirdiği) tepki
    var reactUntil = 0L
    var sentBack = false                              // misafir: sessizlikte kapıdan döndürüldü (hiç görünmedi)
    var sayId = ""                                    // misafir: mesajın gönderendeki kimliği (dönerken bildirilir)
    var saySeen = false                               // misafir: mesaja dokunuldu mu
    var sayHeld = false                               // misafir: mesajı posta kutusunda beklemişti (sahibi çevrimdışı olabilir)
    var sayBubble: SayBubble? = null
    private var drawnLook = 0L                        // son çizilen görünümün özeti (değişmediyse çizilmez)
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

    /** Ağzında dosyayla basılı tutulunca: "kime göndereyim?" (sürüklemeye başlarsa iptal). */
    private val hold = Runnable {
        if (dragging && canSend()) {
            dragging = false
            vt?.recycle(); vt = null
            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            openSettings(send = true)
        }
    }

    /** Arkadaştan gelip daha teslim edilmemiş dosya varken olmaz: hediye başkasına giderdi. */
    fun canSend() = isOwn && files.isNotEmpty() && !busy && !away && !deliverPending && held.isEmpty()
    fun openSettings(send: Boolean = false) = s.openSettings(sendFiles = send)

    /** TalkBack'in okuyacağı kısa tanım. */
    fun spoken(): String = (if (isOwn) "Maskotun" else "Misafir maskot") + (if (mname.isNotEmpty()) " $mname" else "") +
        if (files.isNotEmpty()) ", ağzında ${files.size} dosya var" else ""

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
        if (dragging) { dragging = false; vt?.recycle(); vt = null }   // pencere giderse "parmak kalktı" gelmez: havada asılı kalmasın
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
        s.wake()
    }

    fun render() {
        if (away) return
        if (s.fsHidden) { detach(); return }          // tam ekran uygulama var: görünme, dokunuşu da tutma
        if (!attached) attach()
        if (!attached) return
        // paraşüt, başta dosya, ünlem, zarf ya da şapka: pencere yukarı uzar
        val top = chute || held.isNotEmpty() || files.isNotEmpty() || sayTo != null || (HATS[hat]?.row ?: 0) < 0 ||
            ownHat?.above == true || s.extras.tall(this)
        // Havada uçarken parmakla yakalamak zor: pencere her yandan görünmez bir payla büyür
        // (pencerenin saydam kısmı da dokunuşu alır). Yerdeyken alttaki uygulamalara engel olmasın diye yok.
        val air = if (!dragging && !busy && rocket == 0 && !onGround()) (s.spriteW * 0.6f).toInt() else 0
        val nx = x.toInt() - s.pad - air
        val ny = (if (top) y - s.canopyH else y).toInt() - air
        val nw = s.winW + 2 * air
        val nh = (if (top) s.winH else s.spriteH) + (if (rocket != 0) ROCKET_EXTRA_ROWS * s.S else 0) + 2 * air
        view.topOff = if (top) s.canopyH else 0
        view.airPad = air
        // pil: pencere yerindeyse sistemi yorma, görünüm değişmediyse çizme (yürürken bile kareler çoğunlukla aynı)
        if (nx != lp.x || ny != lp.y || nw != lp.width || nh != lp.height) {
            lp.x = nx; lp.y = ny; lp.width = nw; lp.height = nh
            try { s.wm.updateViewLayout(view, lp) } catch (_: Exception) {}
        }
        val look = lookKey()
        if (look != drawnLook || dust.isNotEmpty()) { drawnLook = look; view.invalidate() }
    }

    /** Boştayken nefes alma payı da içinde: + basık, − uzamış. */
    private fun squashNow() = if (onGround() && !dragging && walkDir == 0 && !busy && rocket == 0)
        squash + 0.035f * sin(frame * 0.07f) else squash

    /** Çizimi etkileyen her şeyin özeti. draw() yeni bir şeye bakarsa buraya da eklenmeli. */
    private fun lookKey(): Long {
        var h = color.hashCode().toLong()
        h = h * 31 + hat.hashCode()
        h = h * 31 + (ownHat?.hashCode() ?: 0)
        h = h * 31 + s.S
        h = h * 31 + view.topOff
        h = h * 31 + view.airPad
        h = h * 31 + (squashNow() * s.spriteH).roundToInt()                 // gövdenin tepesi bir piksel oynadıysa
        h = h * 31 + (if (now() < blinkUntil) 1 else 0)
        h = h * 31 + lookDir()
        h = h * 31 + (if (walkDir != 0) 1 + (frame / 8) % 2 else 0)          // adım
        h = h * 31 + (if (onGround() && !dragging) 1 else 0)
        h = h * 31 + (if (mouthOpen) 1 else 0) + (if (files.isNotEmpty()) 2 else 0) + (if (held.isNotEmpty()) 4 else 0) +
            (if (sayTo != null) 8 else 0)
        h = h * 31 + (if (files.isNotEmpty() || held.isNotEmpty() || sayTo != null) (frame / 10) % 2 else 0)
        h = h * 31 + (if (rocket != 0) rocket * 8 + (if (rocketLit) 4 else 0) + (frame / 3) % 2 else 0)
        h = h * 31 + (if (chute) 1 + minOf(chuteT, 8) else 0)
        h = h * 31 + s.extras.look(this)
        return h * 31 + dust.size
    }

    /** Yerinde duruyor, sahne yok: her ekran karesinde uğraşmaya gerek yok (servis döngüsü yavaşlar). */
    fun calm() = away || (onGround() && vy == 0f && abs(vx) < 0.05f && walkDir == 0 && (!busy || sayBubble != null) &&
        !dragging && rocket == 0 && targetX == null && !mouthOpen && dust.isEmpty() && abs(squash) < 0.01f)

    /** Yavaş döngüde bir adım birden çok karenin yerine geçer: nefes ve ünlem aynı hızda kalsın. */
    fun skipFrames(n: Int) { frame += n }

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
        walkUntil = now() + 4000 + (abs(tx - x) / s.k * 5).toLong()        // yol kapalıysa sahne sonsuza dek kilitlenmesin (PC ile aynı)
    }

    // ---------------------------------------------------- dokunma
    fun onTouch(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (busy) { s.extras.openReact(this); return true }
                lastTouch = now()
                s.extras.untap()                          // dokunup hemen fırlatınca mesaj kutusu açılmasın
                dragging = true; walkDir = 0; chute = false
                offX = e.rawX - x; offY = e.rawY - y
                downX = e.rawX; downY = e.rawY
                s.wake()
                vt?.recycle()
                vt = VelocityTracker.obtain().also { track(it, e) }
                if (canSend()) s.main.postDelayed(hold, HOLD_MS)
            }
            MotionEvent.ACTION_MOVE -> if (dragging) {
                x = e.rawX - offX; y = e.rawY - offY
                vt?.let { track(it, e) }
                if (abs(e.rawX - downX) + abs(e.rawY - downY) >= 12 * s.density) s.main.removeCallbacks(hold)
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> if (dragging) {
                s.main.removeCallbacks(hold)
                dragging = false
                val moved = abs(e.rawX - downX) + abs(e.rawY - downY)
                if (moved < 12 * s.density) {
                    val t = now()
                    if (t - lastTap < 350) {              // çift dokunma: ayarlar
                        lastTap = 0
                        s.extras.untap()
                        s.openSettings()
                    } else {                              // tek dokunma: zıpla
                        lastTap = t
                        vy = -12f * s.k
                        blinkUntil = t + 300
                        s.extras.tapped(this)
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
                if (out) { if (sayTo != null) s.messageOut(this) else if (sendTo != null) s.filesOut(this) else s.returnHome(this) }
            }
            return
        }

        targetX?.let { tx ->                        // sahne yürüyüşü
            val late = onArrive != null && now() > walkUntil
            if (onGround || late) {
                val d = tx - x
                if (abs(d) <= 3f * k || late) {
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

        if (x < s.L && edge("left", x < s.L - s.spriteW)) return
        if (x > s.R - s.spriteW && edge("right", x > s.R)) return

        frame++
        val t = now()
        if (onGround && !busy && !chute && t > nextIdle) {   // boşta: göz kırp, yürü, dur
            nextIdle = t + Random.nextLong(1500, 4000)
            if (s.hidden) { walkDir = 0; return }            // kimse görmüyor: gezinme (pil)
            walkDir = when (Random.nextInt(4)) { 0 -> -1; 1 -> 1; else -> 0 }
            if (Random.nextBoolean()) blinkUntil = t + 150
            if (walkDir == 0 && Random.nextFloat() < 0.45f) {          // durunca etrafa bakınır
                glanceDir = if (Random.nextBoolean()) 1 else -1
                glanceUntil = t + Random.nextLong(600, 1600)
            } else if (walkDir == 0 && Random.nextFloat() < 0.12f) vy = -7f * k   // keyfinden zıplar
        }
    }

    /** Ekranın kenarına geldi: gider ya da seker. Ekrandan ayrıldıysa true. */
    private fun edge(side: String, fullyOut: Boolean): Boolean {
        if (side == exitingSide) {                 // eve dönüş yürüyüşü
            if (fullyOut) s.returnHome(this)
            return fullyOut
        }
        if (s.sideOnline(side) && walkDir == 0 && !busy) {
            if (fullyOut) s.sendAway(this, side)
            return fullyOut
        }
        if (side == "left") { x = s.L.toFloat(); vx = abs(vx) * 0.45f }
        else { x = (s.R - s.spriteW).toFloat(); vx = -abs(vx) * 0.45f }
        if (walkDir != 0 && !busy) walkDir = -walkDir
        return false
    }

    /** Her karede: zıplarken uzar, yere çarpınca basıklaşır; toz dağılır. */
    fun animate() {
        if (onGround() || rocket != 0 || chute || dragging) squash *= 0.78f
        else squash += ((vy / s.k / 50f).coerceIn(-0.18f, 0f) - squash) * 0.35f
        if (dust.isEmpty()) return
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
    // Çizim her karede olabilir: burada nesne (liste, çift, dizi) üretme. Ölçüler bu yüzden alanlarda.
    private var dcx = 0f; private var dcw = 0f; private var dch = 0f; private var dbottom = 0f; private var dbob = 0f

    /** Gövde ızgarasında yan yana n piksel. */
    private fun px(c: Canvas, p: Paint, row: Int, col: Int, n: Int, color: Int) {
        p.color = color
        val x0 = dcx + (col - 6) * dcw
        val y0 = dbottom - (BODY_ROWS - row) * dch - (if (row < SPRITE_BODY.size) dbob else 0f)
        c.drawRect(x0, y0, x0 + n * dcw + 0.5f, y0 + dch + 0.5f, p)
    }

    /** Hazır parçalar gövde ızgarasında; renk 0 olanlar `color` ile (o da 0 ise çizilmez). */
    fun pxRuns(c: Canvas, p: Paint, runs: IntArray, row: Int, col: Int, color: Int) {
        var i = 0
        while (i < runs.size) {
            val v = if (runs[i + 3] != 0) runs[i + 3] else color
            if (v != 0) px(c, p, row + runs[i], col + runs[i + 1], runs[i + 2], v)
            i += 4
        }
    }

    fun draw(c: Canvas, p: Paint, top: Int) {
        val S = s.S
        val pal = this.pal
        val sq = squashNow()
        dcw = S * (1 + sq * 0.6f); dch = S * (1 - sq)                 // basıkken yayvan, uzarken ince
        dcx = s.pad + s.spriteW / 2f
        dbottom = top + BODY_ROWS * S.toFloat()
        dbob = if (walkDir != 0 && onGround() && !dragging && (frame / 8) % 2 == 1) S * 0.4f else 0f   // yürürken iner kalkar
        pxRuns(c, p, BODY_RUNS, 0, 0, pal.body)
        if (rocket == 0)                                     // rokete oturduysa bacaklar roketin içinde
            pxRuns(c, p, if ((frame / 8) % 2 == 0 || walkDir == 0) LEGS_A_RUNS else LEGS_B_RUNS, SPRITE_BODY.size, 0, pal.body)
        if (now() >= blinkUntil) {
            val look = lookDir()
            var i = 0
            while (i < EYE_RUNS.size) {
                if (!(chute && EYE_RUNS[i] == 2)) px(c, p, EYE_RUNS[i], EYE_RUNS[i + 1] + look, EYE_RUNS[i + 2], pal.eye)   // paraşütte kısık
                i += 4
            }
        }
        val h = HATS[hat]
        val own = ownHat
        if (own != null) drawOwnHat(c, p, own, (if (now() < blinkUntil) hatBlink else hatOpen)!!)
        else if (h != null) pxRuns(c, p, h.runs, h.row, 0, 0)
        if (dust.isNotEmpty()) {
            p.color = DUST_COLOR
            for (d in dust) {
                val sz = (2f + d[4] / 5f) * s.density
                c.drawRect(d[0] - sz / 2, dbottom + d[1] - sz / 2, d[0] + sz / 2, dbottom + d[1] + sz / 2, p)
            }
        }
        if (files.isNotEmpty()) for (r in CHEEK_ROWS) { px(c, p, r, -1, 1, pal.body); px(c, p, r, 12, 1, pal.body) }
        if (mouthOpen) pxRuns(c, p, MOUTH_RUNS, 0, 0, pal.mouth)
        if (rocket != 0)                                     // sola giderken aynalı; alev titrer
            pxRuns(c, p, if (rocket < 0) ROCKET_LEFT_RUNS else ROCKET_RIGHT_RUNS, ROCKET_ROW, -2,
                if (rocketLit) FLAME_COLORS[(frame / 3) % 2] else 0)
        s.extras.draw(this, c, p, top)
        if (chute) drawChute(c, p)
        else if (held.isNotEmpty()) drawDoc(c, p, top)
        else if (files.isNotEmpty() || sayTo != null) {
            // ağzında dosya: ünlem; mesaj götürüyor: zarf. Şapka varsa ünlem yana, zarf yukarı kayar.
            val hatted = own?.above ?: (h != null && h.row < 0 && h.lines.isNotEmpty())
            val ds = maxOf(2, (s.S * 0.8f).roundToInt())
            val bob = if ((frame / 10) % 2 == 1) -2 * s.density else 0f
            if (sayTo != null) {
                val y0 = if (hatted) 2f * s.density else top - ENVELOPE.size * ds - s.S * 0.6f
                drawRuns(c, p, ENVELOPE_RUNS, s.winW / 2f - ENVELOPE[0].length * ds / 2f, y0 + bob, ds.toFloat())
            }
            if (files.isNotEmpty()) {
                val w = EXCL[0].length * ds
                val x0 = if (hatted || sayTo != null) s.winW - w - s.density else s.winW / 2f - w / 2f
                drawRuns(c, p, EXCL_RUNS, x0, top - EXCL.size * ds - s.S * 0.6f + bob, ds.toFloat())
            }
        }
    }

    private val hatFrom = Rect(); private val hatTo = RectF()

    /** Gövde ızgarasına oturur; bacak satırları yürürken inip kalkmadığı için ayrı çizilir. */
    private fun drawOwnHat(c: Canvas, p: Paint, h: OwnHat, b: Bitmap) {
        val cols = h.width / h.k
        val x0 = dcx - cols / 2f * dcw
        val split = OwnHat.OWN_ROWS_ABOVE + SPRITE_BODY.size
        p.color = 0xFF000000.toInt()
        p.isFilterBitmap = false                             // pikseller keskin kalsın
        for (part in 0..1) {
            val from = if (part == 0) 0 else split
            val to = if (part == 0) split else OwnHat.OWN_ROWS
            val y0 = dbottom - (BODY_ROWS + OwnHat.OWN_ROWS_ABOVE) * dch - (if (part == 0) dbob else 0f)
            hatFrom.set(0, from * h.k, h.width, to * h.k)
            hatTo.set(x0, y0 + from * dch, x0 + cols * dcw, y0 + to * dch)
            c.drawBitmap(b, hatFrom, hatTo, p)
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
        val y1 = s.canopyH.toFloat()
        c.drawLine(left + cw / 2, bottom, s.pad + S.toFloat(), y1, p)
        c.drawLine(cx, bottom, cx, y1, p)
        c.drawLine(left + (cols - 0.5f) * cw, bottom, s.pad + s.spriteW - S.toFloat(), y1, p)
        var i = 0
        while (i < CANOPY_RUNS.size) {
            val y0 = CANOPY_RUNS[i] * S.toFloat()
            val x0 = left + CANOPY_RUNS[i + 1] * cw
            p.color = CANOPY_RUNS[i + 3]
            c.drawRect(x0, y0, x0 + CANOPY_RUNS[i + 2] * cw + 0.5f, y0 + S, p)
            i += 4
        }
    }

    private fun drawDoc(c: Canvas, p: Paint, top: Int) {
        val ds = maxOf(2, (s.S * 0.8f).roundToInt())
        val bob = if ((frame / 10) % 2 == 1) 2 * s.density else 0f
        drawRuns(c, p, DOC_RUNS, s.winW / 2f - DOC[0].length * ds / 2f, top - DOC.size * ds - s.S * 0.4f + bob, ds.toFloat())
    }

    private companion object {
        val BODY_ROWS = SPRITE_BODY.size + 2                 // gövde + bacaklar
        const val HOLD_MS = 800L                             // tutup biraz bekleyerek fırlatan listeyi açmasın diye uzunca
    }
}
