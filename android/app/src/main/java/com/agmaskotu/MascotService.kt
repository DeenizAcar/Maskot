package com.agmaskotu

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ValueAnimator
import android.app.DownloadManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ContentValues
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.PixelFormat
import android.graphics.drawable.Icon
import android.net.Uri
import android.webkit.MimeTypeMap
import android.os.Build
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.provider.Settings
import android.view.Choreographer
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.view.animation.LinearInterpolator
import android.widget.Toast
import org.json.JSONObject
import java.io.File
import java.util.UUID
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

/** Maskotları ekranda tutan, ağı dinleyen ön plan servisi. */
class MascotService : Service() {
    lateinit var wm: WindowManager
    lateinit var cfg: Config
    lateinit var net: Net
    lateinit var cloud: Cloud
    private val cloudAddedAt = HashMap<String, Long>()   // bu oturumda eklenen internet kişileri → zaman
    lateinit var own: Mascot
    val main = Handler(Looper.getMainLooper())
    val mascots = mutableListOf<Mascot>()

    var S = 10              // bir sprite pikseli kaç ekran pikseli
    var k = 2f              // PC'ye göre ölçek (PC'de S=5)
    var density = 1f
    val spriteW get() = 12 * S
    val spriteH get() = 9 * S
    val pad get() = 2 * S
    val canopyH get() = 9 * S
    val winW get() = 16 * S
    val winH get() = canopyH + spriteH
    var L = 0; var T = 0; var R = 0; var B = 0

    /** Önde tam ekran bir uygulama var (durum çubuğu gizli): maskotlar, şeritler, klasör görünmez. */
    var fsHidden = false
        private set
    private var fsProbe: View? = null

    private val edges = HashMap<String, Pair<View, WindowManager.LayoutParams>>()
    private val edgeColor = HashMap<String, Int>()
    private var folderView: View? = null
    private var folderLp: WindowManager.LayoutParams? = null
    private var folderToken = 0
    private var running = false
    private var lastNs = 0L
    private var acc = 0.0

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        super.onCreate()
        startAsForeground()
        if (!Settings.canDrawOverlays(this)) { stopSelf(); return }
        wm = getSystemService(WINDOW_SERVICE) as WindowManager
        cfg = AppState.config(this)
        density = resources.displayMetrics.density
        k = max(5, (3.06f * density).roundToInt()) / 5f   // fizik hızı: boyut ayarından bağımsız
        S = pixelFor(cfg.size)
        computeBounds()
        // önceki çalışmadan yarım kalmış gelen dosyalar (servis yeni açılıyor, kullanan yok)
        cacheDir.listFiles { f -> f.isDirectory && f.name.startsWith("in_") }?.forEach { it.deleteRecursively() }
        net = Net(cfg.port, cacheDir, main, ::acceptFrom, ::receive, { toast(it) })
        net.start()
        cloud = Cloud(cfg, deviceName(), { "${localIp()}:${cfg.port}" }, cacheDir, main, ::onCloudEvent, ::onCloudMascot)
        cloud.start()
        createEdges()
        createFullscreenProbe()
        own = Mascot(this, cfg.id, isOwn = true).also { it.color = cfg.color; mascots.add(it); it.attach() }
        applyConfig()
        AppState.service = this
        running = true
        Choreographer.getInstance().postFrameCallback(frame)
        main.postDelayed(updateCheck, 5000)
    }

    /** GitHub'da yeni sürüm var mı: açılışta ve 6 saatte bir. Varsa bildirim çıkar. */
    private val updateCheck = object : Runnable {
        override fun run() {
            if (!running) return
            Updater.check(this@MascotService) { info, _ -> if (info != null && running) Updater.notify(this@MascotService, info) }
            main.postDelayed(this, 6 * 3600 * 1000L)
        }
    }

    /** Güncelleme kurulurken servis yeniden başlar: maskot evde, sahne yokken kurulmalı. */
    fun updateBlocker(): String? = when {
        own.away -> "Maskotun şu an arkadaşında; dönünce tekrar dene"
        mascots.any { it.busy || it.deliverPending } -> "Maskot şu an meşgul, birazdan tekrar dene"
        else -> null
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int) = START_STICKY

    override fun onDestroy() {
        running = false
        main.removeCallbacks(updateCheck)
        if (AppState.service === this) AppState.service = null
        if (::net.isInitialized) net.stop()
        if (::cloud.isInitialized) cloud.stop()
        mascots.toList().forEach { it.sayBubble?.close(); it.detach(); FileUtil.deleteAll(it.files + it.held) }
        edges.values.forEach { (v, _) -> try { wm.removeView(v) } catch (_: Exception) {} }
        fsProbe?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        hideFolder()
        super.onDestroy()
    }

    private fun startAsForeground() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("maskot", "Maskot", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        val exit = PendingIntent.getActivity(this, 1,
            Intent(this, MainActivity::class.java).putExtra("ask_exit", true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = Notification.Builder(this, "maskot")
            .setSmallIcon(com.agmaskotu.R.drawable.ic_stat)   // tam ad: "R" burada sağ kenar değişkeni
            .setContentTitle("Ağ Maskotu çalışıyor")
            .setContentText("Ayarlar için dokun")
            .setContentIntent(open)
            .addAction(Notification.Action.Builder(null as Icon?, "Kapat", exit).build())
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        else startForeground(1, n)
    }

    // ---------------------------------------------------- ekran
    private fun computeBounds() {
        val m = wm.currentWindowMetrics
        val ins = m.windowInsets.getInsetsIgnoringVisibility(
            WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
        L = ins.left; T = ins.top
        R = m.bounds.width() - ins.right
        B = m.bounds.height() - ins.bottom          // gezinme çubuğunun üstü = "görev çubuğu"
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (!running) return
        computeBounds()
        layoutEdges()
        for (m in mascots) {
            m.x = m.x.coerceIn(L.toFloat(), (R - spriteW).toFloat())
            m.y = minOf(m.y, (B - spriteH).toFloat())
        }
    }

    fun overlayParams(w: Int, h: Int, touchable: Boolean) = WindowManager.LayoutParams(
        w, h, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
            WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
            (if (touchable) 0 else WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE),
        PixelFormat.TRANSLUCENT,
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        // Android 12+: dokunulamayan katman 0.8'den opaksa alttaki uygulamaya dokunuşu engeller
        if (!touchable) alpha = 0.8f
    }

    /** Kenar şeritleri: dokunulmaz (telefonda kenarlar geri hareketi için kullanılıyor). */
    private fun createEdges() {
        for (side in listOf("left", "right")) {
            val v = View(this).apply { setBackgroundColor(0xFF333333.toInt()) }
            val lp = overlayParams(1, 1, touchable = false).apply { alpha = 0.75f }
            try { wm.addView(v, lp); edges[side] = v to lp } catch (_: Exception) {}
        }
        layoutEdges()
    }

    private fun layoutEdges() {
        val w = max(3, (3 * density).roundToInt())
        for ((side, pair) in edges) {
            val (v, lp) = pair
            lp.width = w; lp.height = B - T
            lp.x = if (side == "right") R - w else L
            lp.y = T
            try { wm.updateViewLayout(v, lp) } catch (_: Exception) {}
        }
    }

    /**
     * Görünmez, dokunulmaz, ekran boyu bir katman: önde tam ekran (video, oyun) bir uygulama
     * durum çubuğunu gizleyince bu katmana gelen boşluk bilgisi (insets) değişir.
     */
    private fun createFullscreenProbe() {
        val v = View(this)
        val lp = WindowManager.LayoutParams(
            1, WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT,
        ).apply { gravity = Gravity.TOP or Gravity.START; alpha = 0f }
        v.setOnApplyWindowInsetsListener { _, insets ->
            setFullscreen(!insets.isVisible(WindowInsets.Type.statusBars()))
            insets
        }
        try { wm.addView(v, lp); fsProbe = v } catch (_: Exception) {}
    }

    private fun setFullscreen(fs: Boolean) {
        if (fs == fsHidden) return
        fsHidden = fs
        val vis = if (fs) View.INVISIBLE else View.VISIBLE
        edges.values.forEach { (v, _) -> v.visibility = vis }
        if (fs) hideFolder()
        mascots.toList().forEach { it.render() }      // tam ekranda pencereler kaldırılır, sonra geri gelir
    }

    private fun updateEdges() {
        for ((side, pair) in edges) {
            val c = when {
                net.peers[side] == null && cfg.cloudFor(side) == null -> 0xFF333333.toInt()   // kimse seçilmemiş
                sideOnline(side) -> 0xFF3DDC84.toInt()             // bağlı
                else -> 0xFF666666.toInt()                         // ulaşılamıyor
            }
            if (edgeColor[side] != c) { edgeColor[side] = c; pair.first.setBackgroundColor(c) }
        }
    }

    // ---------------------------------------------------- döngü
    private val frame = object : Choreographer.FrameCallback {
        override fun doFrame(ns: Long) {
            if (!running) return
            if (lastNs == 0L) lastNs = ns
            acc = minOf(acc + (ns - lastNs) / 1e9, 0.25)
            lastNs = ns
            var steps = 0
            while (acc >= 1 / 60.0) {           // ekran 90/120 Hz olsa da fizik 60 Hz
                acc -= 1 / 60.0
                tick()
                steps++
            }
            if (steps > 0) mascots.toList().forEach { it.render() }
            updateEdges()
            Choreographer.getInstance().postFrameCallback(this)
        }
    }

    private fun tick() {
        for (m in mascots.toList()) {
            m.step()
            m.animate()
            m.sayBubble?.place()
            if (m.deliverPending && !m.away && m.onGround() && !m.dragging) {
                m.deliverPending = false
                startDelivery(m)
            } else if (m.sayText != null && m.sayBubble == null && !fsHidden && !m.away && m.onGround() && !m.dragging &&
                       !m.busy && !m.deliverPending) {
                startSay(m)
            } else if (m.idleGuest()) {
                flyHome(m)                                   // misafirle kimse ilgilenmedi: evine uçar
            }
        }
    }

    // ---------------------------------------------------- ayarlar
    fun applyConfig() {
        for (side in listOf("left", "right")) net.setPeer(side, cfg.peerFor(side))
        own.color = cfg.color
        own.hat = cfg.hat
        applySize(cfg.size)
        own.mname = cfg.name
    }

    fun isNetReady() = ::net.isInitialized && ::own.isInitialized && ::cloud.isInitialized

    fun sideOnline(side: String): Boolean {
        val cid = cfg.cloudFor(side) ?: return net.isOnline(side)
        return cloud.online[cid] == true
    }

    /** Doğrudan gelen bağlantı tanıdık birinden mi? IP'li kişiler, sonra aynı ağdaki internet arkadaşları. */
    private fun acceptFrom(ip: String, port: Int?): String? {
        cfg.contactFor(ip, port)?.let { return it }
        return cfg.contacts.firstOrNull { c -> c.cloud != null && cloud.lan[c.cloud]?.first == ip }?.name
    }

    fun deviceName(): String =
        (Settings.Global.getString(contentResolver, Settings.Global.DEVICE_NAME) ?: Build.MODEL ?: "Telefon").take(40)

    private fun localIp(): String = try {
        java.net.NetworkInterface.getNetworkInterfaces()?.toList().orEmpty()
            .filter { it.isUp && !it.isLoopback }
            .sortedBy { if (it.name.startsWith("wlan")) 0 else 1 }
            .flatMap { ni -> ni.inetAddresses.toList().filterIsInstance<java.net.Inet4Address>() }
            .firstOrNull()?.hostAddress ?: ""
    } catch (_: Exception) { "" }

    // ---------------------------------------------------- internetten eşleşme
    /** Eşleşme olunca kişi hemen kaydedilir (sunucuda zaten oldu). Boş kenar varsa oraya konur. */
    fun addCloudContact(id: String, name: String?): String {
        cfg.contactByCloud(id)?.let { return it.name }
        cfg.unpairTodo.remove(id)
        val c = Contact(cfg.uniqueName(name), "", id)
        cloudAddedAt[id] = System.currentTimeMillis()
        cfg.contacts = cfg.contacts + c
        val side = listOf("right", "left").firstOrNull { (if (it == "right") cfg.right else cfg.left) == null }
        if (side == "right") cfg.right = c.name else if (side == "left") cfg.left = c.name
        cfg.save()
        applyConfig()
        AppState.ui?.cloudAdded(c.copy(), side)
        return c.name
    }

    private fun removeCloudContact(id: String): String? {
        val c = cfg.contactByCloud(id) ?: return null
        cloud.online.remove(id); cloud.lan.remove(id)
        cfg.contacts = cfg.contacts - c
        if (cfg.right == c.name) cfg.right = null
        if (cfg.left == c.name) cfg.left = null
        cfg.save()
        applyConfig()
        AppState.ui?.cloudRemoved(id)
        return c.name
    }

    /** Silinen internet kişilerini sunucuya bildir; ulaşılamazsa sonra (bağlanınca) tekrar dene. */
    fun unpair(ids: List<String>) {
        ids.forEach { if (it !in cfg.unpairTodo) cfg.unpairTodo.add(it) }
        cfg.save()
        for (id in cfg.unpairTodo.toList()) {
            cloud.async("POST", "/unpair", JSONObject().put("id", id)) { r ->
                if (r.ok && cfg.unpairTodo.remove(id)) cfg.save()
            }
        }
    }

    private fun onCloudEvent(ev: JSONObject) {
        when (ev.optString("type")) {
            "paired" -> toast("${addCloudContact(ev.optString("id"), ev.optString("name"))} ile eşleştik!")
            "unpaired" -> removeCloudContact(ev.optString("id"))?.let { toast("$it eşleşmeyi kaldırdı") }
            "friends" -> {                        // bağlanınca: kapalıyken olanları eşitle
                val server = ev.optJSONObject("friends") ?: JSONObject()
                val at = ev.optLong("at")
                for (c in cfg.contacts.toList()) {
                    val id = c.cloud ?: continue
                    if (!server.has(id) && (cloudAddedAt[id] ?: 0L) < at) removeCloudContact(id)
                }
                for (id in server.keys()) {
                    if (id !in cfg.unpairTodo && cfg.contactByCloud(id) == null) addCloudContact(id, server.optString(id))
                }
                if (cfg.unpairTodo.isNotEmpty()) unpair(emptyList())
            }
        }
        AppState.ui?.cloudChanged()
    }

    private fun onCloudMascot(ev: JSONObject, files: List<File>) {
        val msgId = ev.optString("msgId")
        val c = cfg.contactByCloud(ev.optString("from"))
        if (c == null) {                          // kişilerimden silinmiş: kabul etme
            files.forEach { it.delete() }
            cloud.ack(msgId, false)
            return
        }
        val msg = ev.optJSONObject("msg") ?: JSONObject()
        msg.put("_home", c.cloud)
        receive(msg, "", c.name, files)
        cloud.ack(msgId, true)
    }

    private fun pixelFor(size: String) = max(3, (5 * k * (SIZES[size]?.second ?: 1f)).roundToInt())

    /** Boyutu hemen uygular: maskotlar ayakları yerinde kalarak büyür/küçülür. */
    fun applySize(size: String) {
        val s = pixelFor(size)
        if (s == S) return
        val (w, h) = spriteW to spriteH
        S = s
        for (m in mascots) { m.x += (w - spriteW) / 2f; m.y += h - spriteH }
    }

    fun previewLook(c: String, hat: String) { if (::own.isInitialized) { own.color = c; own.hat = hat } }

    fun openSettings(replyTo: String? = null) {
        val i = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (replyTo != null) i.putExtra("reply_to", replyTo)
        startActivity(i)
    }

    fun sound(name: String) { if (cfg.sounds && !fsHidden) Sounds.play(name) }

    fun toast(t: String) {
        if (!fsHidden) Toast.makeText(this, t, Toast.LENGTH_SHORT).show()   // tam ekranda yazı da çıkmaz
    }

    // ---------------------------------------------------- dosya yedirme
    fun feed(items: List<Pair<File, String>>) {
        if (items.isEmpty()) { toast("Dosya okunamadı"); return }
        val m = own
        if (m.away) { toast("Maskotun şu an arkadaşında; dönünce tekrar dene"); FileUtil.deleteAll(items); return }
        if (m.busy) { toast("Maskot şu an meşgul, birazdan tekrar dene"); FileUtil.deleteAll(items); return }
        m.mouthOpen = true
        flyDoc((L + R) / 2f to T + 60f * density, m.mouthPos(), 18, 0f) {
            m.files.addAll(items)
            sound("yut")
            m.mouthOpen = false
            m.blinkUntil = now() + 300
            m.vy = -6f * k
            val total = items.sumOf { it.first.length() }
            val name = if (items.size == 1) items[0].second else "${items.size} dosya"
            toast("Yuttum: $name (${humanSize(total)})")
        }
    }

    fun giveBack() {
        FileUtil.deleteAll(own.files)
        own.files.clear()
    }

    // ---------------------------------------------------- gönderme / alma
    private fun yRatio(m: Mascot) = ((m.y - T) / max(1, B - T - spriteH)).coerceIn(0f, 1f)

    fun sendAway(m: Mascot, side: String) {
        val cid = cfg.cloudFor(side)
        val addr = if (cid == null) net.peers[side] ?: return else null
        sound("firlat")
        launch(m, addr, cid, side, yRatio(m), abs(m.vx), m.vy, returning = false)
    }

    /** Misafir roketle ekrandan çıktı: evine gönder. Evde yukarıdan girer, paraşütle iner. */
    fun returnHome(m: Mascot) {
        val side = m.exitingSide ?: m.cameFrom
        val h = m.home
        val hc = m.homeCloud
        if (h == null && hc == null) { m.arrive(side, 0.15f, 10f * k, 0f); return }
        launch(m, h, hc, side, 0.15f, 10f * k, 0f, returning = true)
    }

    /** addr: aynı ağdaki adres (eski yol); cloudId: internetten eşleşmiş kişi (öncelikli). */
    private fun launch(m: Mascot, addr: Pair<String, Int>?, cloudId: String?, side: String, yr: Float, vx: Float,
                       vy: Float, returning: Boolean, say: SayTo? = null) {
        m.hide()
        // eski alanlar aynen (0.2 bunları bekliyor); yeniler isteğe bağlı. Hızlar PC ölçeğinde.
        val msg = JSONObject().put("type", "mascot").put("owner", m.owner).put("port", cfg.port)
            .put("y", yr.toDouble()).put("vx", (vx / k).toDouble()).put("vy", (vy / k).toDouble())
            .put("v", Ver.PROTOCOL).put("app", Ver.APP).put("color", m.color)
            .put("cloud", cfg.id)                      // internet kişisiysem dönüş adresim
            .put("hat", m.hat).put("mname", m.mname)   // 0.8: aksesuar ve ad
        if (say != null) msg.put("say", say.text).put("say_id", say.mid)
        if (returning && m.sayId.isNotEmpty()) msg.put("said", m.sayId).put("seen", m.saySeen)   // 0.8.7: görüldü mü
        val who = (if (cloudId != null) cfg.contactByCloud(cloudId)?.name else cfg.contactBySide(side)?.name) ?: "Arkadaşın"
        val progress = m.files.sumOf { it.first.length() }.takeIf { it > 0 }?.let { SendProgress(this, who, it) }
        val done: (Boolean) -> Unit = { ok ->
            progress?.close()
            val why = if (cloudId != null) cloud.lastError else ""
            val st = m.sayTo
            if (st != null) {                           // mesaj götürüyordu
                m.sayTo = null
                setMessageOk(st.mid, ok)
            }
            if (ok) {
                FileUtil.deleteAll(m.files)          // bizim kopyalarımızdı, karşıya ulaştı
                m.files.clear()
                if (!m.isOwn) { m.detach(); mascots.remove(m) }   // misafir gitti
            } else if (st != null) {
                m.arrive(side, yr, vx, vy)           // mesaj gitmedi: geri seker
                toast("${st.name}: ${why.ifEmpty { "ulaşamadım" }}, mesaj gitmedi")
                AppState.bouncedDraft = st.name to st.text; AppState.ui?.messageBounced(st.name, st.text)
            } else {
                m.arrive(side, yr, vx, vy)           // ulaşılamadı: geri sek, dosyalar ağzında kalır
                if (returning) m.lastTouch = now() + RETRY_HOME_AFTER_MS   // sonra tekrar dener
                toast(if (returning) "Evime dönemedim, burada bekliyorum"
                      else if (why.isNotEmpty()) "Gidemedim: $why"
                      else "Karşı taraf beni almadı (kişilerinde ekli mi?)")
            }
        }
        when {
            cloudId != null -> cloud.send(cloudId, msg, m.files.toList(), progress?.let { it::add }, done)
            addr != null -> net.send(addr, msg, m.files.toList(), progress?.let { it::add }, done)
            else -> done(false)
        }
    }

    private fun receive(msg: JSONObject, ip: String, sender: String, files: List<File>) {
        fun num(key: String, d: Double): Double = msg.optDouble(key, d).let { if (it.isNaN()) d else it }
        val side = cfg.sideOf(sender)
        val owner = msg.optString("owner").ifEmpty { UUID.randomUUID().toString() }  // çok eski sürüm
        if (owner == cfg.id) messageSaid(msg)
        if (owner == cfg.id && !own.away) {
            // maskotum dışarıdayken uygulama yeniden başlamış: dönen, kendisinin ikizi olmasın
            own.files.addAll(files.map { it to it.name })
            if (files.isNotEmpty()) own.deliverPending = true
            sound("geldi")
            return
        }
        val m = if (owner == cfg.id) own else
            Mascot(this, owner, isOwn = false).also {
                val c = msg.optString("color")
                it.color = if (validColor(c)) c else DEFAULT_COLOR        // 0.2 renk göndermez
                it.hat = msg.optString("hat").let { h -> if (h in HATS) h else DEFAULT_HAT }
                it.mname = msg.optString("mname").trim().take(NAME_MAX)
                val say = msg.optString("say").trim()
                if (say.isNotEmpty()) {
                    it.sayText = say.take(MSG_MAX)
                    it.sayFrom = sender
                    it.sayId = msg.optString("say_id").take(40)
                    logMessage("in", sender, it.sayText!!, true)
                }
                mascots.add(it)
            }
        val viaCloud = msg.optString("_home").ifEmpty { null }
        m.homeCloud = viaCloud ?: cfg.contactByCloud(msg.optString("cloud"))?.cloud   // internet kişisi
        m.home = if (m.homeCloud != null) null
                 else ip to msg.optInt("port", Ver.DEFAULT_PORT).let { if (it in 1..65535) it else Ver.DEFAULT_PORT }
        m.cameFrom = side
        m.files.clear()
        m.files.addAll(files.map { it to it.name })
        m.arrive(side, num("y", 0.5).toFloat().coerceIn(0f, 1f), num("vx", 8.0).toFloat() * k,
                 num("vy", 0.0).toFloat() * k)
        if (m.files.isNotEmpty()) m.deliverPending = true
        sound("geldi")
    }

    // ---------------------------------------------------- teslimat sahnesi
    private fun startDelivery(c: Mascot) {
        c.busy = true
        val host = own.takeIf { it !== c && !it.away && !it.dragging && !it.busy }
        if (host == null) { spitToSelf(c); return }          // karşılayan yok: kendisi klasöre koyar
        host.busy = true
        host.walkDir = 0
        val dir = if (host.x >= c.x) 1 else -1
        val lo = L + spriteW + 10 * k
        val hi = max(lo, R - 2 * spriteW - 10 * k)
        val meet = ((host.x + c.x) / 2).coerceIn(lo, hi)
        val gap = 12 * k
        val ct = if (dir == 1) meet - spriteW - gap / 2 else meet + gap / 2
        val ht = if (dir == 1) meet + gap / 2 else meet - spriteW - gap / 2
        var arrived = 0
        val one = {
            arrived++
            if (arrived == 2) main.postDelayed({ spit(c, host) }, 250)
        }
        c.walkTo(ct, one)
        host.walkTo(ht, one)
    }

    private fun spit(c: Mascot, host: Mascot) {
        c.mouthOpen = true
        host.blinkUntil = now() + 300
        main.postDelayed({
            flyDoc(c.mouthPos(), host.headPos(), 28, 70 * k) {
                host.held.addAll(c.files)
                c.files.clear()
                host.vy = -7 * k                              // yakalarken zıplar
                main.postDelayed({ c.mouthOpen = false }, 150)
                main.postDelayed({
                    toFolder(host) { host.busy = false; afterDelivery(c) }
                }, 500)
            }
        }, 350)
    }

    private fun spitToSelf(c: Mascot) {
        c.mouthOpen = true
        main.postDelayed({
            c.held.addAll(c.files)
            c.files.clear()
            c.mouthOpen = false
            toFolder(c) { afterDelivery(c) }
        }, 400)
    }

    private fun afterDelivery(c: Mascot) {
        if (c.isOwn || c.sayText != null) { c.busy = false; return }   // mesajı varsa önce onu söyler
        flyHome(c)
    }

    // ---------------------------------------------------- mesajlar
    fun logMessage(dir: String, who: String, text: String, ok: Boolean?): String {
        val id = UUID.randomUUID().toString().take(12)
        cfg.msgLog.add(JSONObject().put("id", id).put("dir", dir).put("who", who).put("text", text)
            .put("t", System.currentTimeMillis() / 1000).put("ok", ok ?: JSONObject.NULL))
        cfg.save()
        AppState.ui?.messagesChanged()
        return id
    }

    /** Maskotum mesajdan döndü: arkadaşım baloncuğa dokunduysa mesaj "görüldü" olur. */
    private fun messageSaid(msg: JSONObject) {
        val id = msg.optString("said")
        if (id.isEmpty() || !msg.optBoolean("seen")) return
        val e = cfg.msgLog.firstOrNull { it.optString("id") == id && it.optString("dir") == "out" } ?: return
        e.put("ok", true).put("seen", true)
        cfg.save()
        AppState.ui?.messagesChanged()
        main.postDelayed({ toast("${e.optString("who")} mesajını gördü ✓✓") }, 1500)
    }

    private fun setMessageOk(id: String, ok: Boolean) {
        cfg.msgLog.firstOrNull { it.optString("id") == id }?.put("ok", ok)
        cfg.save()
        AppState.ui?.messagesChanged()
    }

    /** Aynı ağdaki ama hiçbir tarafa atanmamış kişide bilinmez (null: dener). */
    private fun contactOnline(c: Contact): Boolean? {
        c.cloud?.let { return cloud.online[it] == true }
        for (side in listOf("left", "right")) if ((if (side == "right") cfg.right else cfg.left) == c.name) return net.isOnline(side)
        return null
    }

    /** Ayarlardan: maskot zarfı alır, roketle arkadaşına uçar, orada söyler, döner. Olmazsa hata metni. */
    fun sendMessage(name: String, text: String): String? {
        val c = cfg.contactByName(name) ?: return "Bu kişi kayıtlı değil (önce Kaydet'e bas)"
        val m = own
        if (m.away) return "Maskotun şu an başka yerde; dönünce tekrar dene"
        if (m.busy || m.dragging || m.rocket != 0 || m.sayTo != null) return "Maskot şu an meşgul, birazdan tekrar dene"
        val addr = if (c.cloud == null) parseAddr(c.addr) ?: return "Kişinin adresi geçersiz" else null
        val side = cfg.sideOf(name)
        val mid = logMessage("out", name, text, null)
        m.sayTo = SayTo(c.cloud, addr, side, name, text, mid)
        m.walkDir = 0; m.targetX = null
        rocketOff(m, side)
        return null
    }

    private fun rocketOff(m: Mascot, side: String) {
        m.busy = true
        m.vy = -9 * k
        main.postDelayed({
            m.rocket = if (side == "right") 1 else -1
            m.vx = 0f; m.vy = 0f
            m.y -= ROCKET_EXTRA_ROWS * S
            m.blinkUntil = now() + 300
            main.postDelayed({ m.rocketLit = true; m.vy = -2 * k; sound("firlat") }, 500)
        }, 700)
    }

    /** Mesaj götüren maskot ekrandan çıktı. */
    fun messageOut(m: Mascot) {
        val st = m.sayTo ?: return
        val c = cfg.contactByName(st.name)
        if (c == null || contactOnline(c) == false) {           // çevrimdışı: gidemez, geri seker
            m.hide()
            main.postDelayed({
                m.sayTo = null
                setMessageOk(st.mid, false)
                m.arrive(st.side, 0.3f, 10f * k, -4f * k)
                toast("${st.name} çevrimdışı, mesaj gitmedi")
                AppState.bouncedDraft = st.name to st.text; AppState.ui?.messageBounced(st.name, st.text)
            }, 900)
            return
        }
        launch(m, st.addr, st.cloudId, st.side, 0.3f, 12f * k, 0f, returning = false, say = st)
    }

    private fun startSay(m: Mascot) {
        val text = m.sayText ?: return
        m.busy = true
        m.vy = -6 * k
        sound("mesaj")
        val ms = (minOf(30.0, 7 + text.length / 14.0) * 1000).toLong()
        m.sayBubble = SayBubble(this, m, m.sayFrom, text, ms) {
            m.sayText = null
            m.sayBubble = null
            m.busy = false
            m.lastTouch = now()
            if (!m.isOwn && !m.away) flyHome(m)
        }
    }

    /** Misafir el sallar gibi zıplar, yere inince rokete biner, geldiği tarafa doğru uçar. */
    private fun flyHome(c: Mascot) {
        c.busy = true
        c.vy = -9 * k                                         // el sallar gibi zıplar
        main.postDelayed({                                    // yere inince rokete biner
            c.exitingSide = c.cameFrom
            c.rocket = if (c.cameFrom == "right") 1 else -1
            c.vx = 0f; c.vy = 0f
            c.y -= ROCKET_EXTRA_ROWS * S                      // roket gezinme çubuğuna gömülmesin
            c.blinkUntil = now() + 300
            main.postDelayed({ c.rocketLit = true; c.vy = -2 * k }, 600)   // ateşle, kalk
        }, 800)
    }

    private fun toFolder(m: Mascot, after: () -> Unit) {
        val fw = FOLDER[0].length * S
        val fh = FOLDER.size * S
        val towardCenter = if (m.x < (L + R) / 2f) 1 else -1
        val fx = (m.x + spriteW / 2f + towardCenter * 130 * k - fw / 2f)
            .coerceIn(L + 10 * k, max(L + 10 * k, R - fw - 10 * k))
        val fy = (B - fh).toFloat()
        showFolder(fx.toInt(), fy.toInt())
        val stand = if (towardCenter == 1) fx - spriteW - 6 * k else fx + fw + 6 * k
        m.walkTo(stand) {
            main.postDelayed({
                val files = m.held.toList()
                val head = m.headPos()
                m.held.clear()
                flyDoc(head, fx + fw / 2f to fy + fh / 2f, 22, 50 * k) {
                    folderBump()
                    m.blinkUntil = now() + 300
                    thread {                                   // büyük dosyada ekran donmasın
                        // bağlantılar (.url) kaydedilmez, doğrudan tarayıcıda açılır
                        val quiet = fsHidden                     // tam ekranda araya pencere girmesin, dosya olarak kalsın
                        val links = if (cfg.openLinks && !quiet) files.mapNotNull { (f, _) -> urlOf(f)?.also { f.delete() } } else emptyList()
                        val rest = if (links.isEmpty()) files else files.filter { it.first.exists() }
                        val saved = rest.mapNotNull { (f, n) -> saveToDownloads(f, n)?.let { n to it } }
                        main.post {
                            links.forEachIndexed { i, u -> main.postDelayed({ openLink(u) }, 700L + i * 300) }
                            if (links.isNotEmpty() && saved.isEmpty())
                                toast(if (links.size == 1) "Bağlantı açıldı: " + (Uri.parse(links[0]).host ?: "")
                                      else "${links.size} bağlantı açıldı")
                            when {
                                saved.isNotEmpty() -> {
                                    toast((if (saved.size == 1) saved[0].first else "${saved.size} dosya") +
                                        " → İndirilenler")
                                    if (!quiet) main.postDelayed({ openReceived(saved) }, 900)
                                }
                                rest.isNotEmpty() -> toast("Dosya kaydedilemedi")
                            }
                        }
                    }
                    main.postDelayed(after, 300)
                }
            }, 200)
        }
    }

    /** .url kısayolundaki http(s) adresi; değilse null. Sadece web adresleri açılır. */
    private fun urlOf(f: File): String? {
        if (!f.name.lowercase().endsWith(".url") || f.length() > 64 * 1024) return null
        return try {
            f.readLines().map { it.trim().removePrefix("﻿") }
                .firstOrNull { it.lowercase().startsWith("url=") }?.substring(4)?.trim()
                ?.takeIf { Regex("^https?://[^\\s\"']+$", RegexOption.IGNORE_CASE).matches(it) }
        } catch (_: Exception) { null }
    }

    fun openLink(url: String) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Exception) {
            toast("Bağlantıyı açacak uygulama yok")
        }
    }

    /** Teslimat bitince: tek resimse resim görüntüleyicide, değilse İndirilenler'de açılır. */
    private fun openReceived(saved: List<Pair<String, Uri>>) {
        val (name, uri) = saved[0]
        val ext = name.substringAfterLast('.', "").lowercase()
        try {
            if (saved.size == 1 && ext in IMAGE_EXT) {
                val mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext) ?: "image/*"
                startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION))
            } else {
                openDownloads()
            }
        } catch (_: Exception) {
            openDownloads()                                // resim açacak uygulama yoksa
        }
    }

    /** İndirilenler'e kaydeder. Aynı ad varsa Android "ad (1).uzantı" yapar; üzerine yazılmaz. */
    private fun saveToDownloads(f: File, name: String): Uri? {
        if (AppState.folderZips.remove(f.path)) return saveFolderZip(f, name.removeSuffix(".zip").ifEmpty { "klasor" })
        return try {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, name)
                put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
            contentResolver.openOutputStream(uri)!!.use { out -> f.inputStream().use { it.copyTo(out) } }
            values.clear()
            values.put(MediaStore.Downloads.IS_PENDING, 0)
            contentResolver.update(uri, values, null, null)
            FileUtil.deleteAll(listOf(f to name))
            uri
        } catch (_: Exception) {
            null
        }
    }

    /** Klasör olarak gelen zip'i İndirilenler/<ad>/ altına açar. İlk dosyanın adresini döner. */
    private fun saveFolderZip(f: File, folder: String): Uri? {
        val base = Environment.DIRECTORY_DOWNLOADS + "/" + safeName(folder)
        var first: Uri? = null
        try {
            java.util.zip.ZipInputStream(f.inputStream().buffered()).use { zin ->
                while (true) {
                    val e = zin.nextEntry ?: break
                    if (e.isDirectory) continue
                    // "../" ve mutlak yollar dışarı çıkmasın
                    val parts = e.name.replace('\\', '/').split('/').filter { it.isNotEmpty() && it != "." && it != ".." }
                    if (parts.isEmpty()) continue
                    val sub = parts.dropLast(1).joinToString("/") { safeName(it) }
                    val values = ContentValues().apply {
                        put(MediaStore.Downloads.DISPLAY_NAME, safeName(parts.last()))
                        put(MediaStore.Downloads.RELATIVE_PATH, if (sub.isEmpty()) base else "$base/$sub")
                        put(MediaStore.Downloads.IS_PENDING, 1)
                    }
                    val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: continue
                    contentResolver.openOutputStream(uri)!!.use { out -> zin.copyTo(out) }
                    values.clear()
                    values.put(MediaStore.Downloads.IS_PENDING, 0)
                    contentResolver.update(uri, values, null, null)
                    if (first == null) first = uri
                }
            }
            f.delete()
            f.parentFile?.let { if (it.list()?.isEmpty() == true) it.delete() }
        } catch (_: Exception) {
        }
        return first
    }

    // ---------------------------------------------------- küçük görseller
    private fun showFolder(x: Int, y: Int) {
        hideFolder()
        if (fsHidden) return                                  // tam ekran varken klasör de çıkmaz
        val v = SpriteView(this, FOLDER, FOLDER_COLORS, S).apply { setOnClickListener { openDownloads() } }
        val lp = overlayParams(FOLDER[0].length * S, FOLDER.size * S, touchable = true).apply {
            this.x = x; this.y = y
        }
        try { wm.addView(v, lp) } catch (_: Exception) { return }
        folderView = v
        folderLp = lp
        val token = ++folderToken
        main.postDelayed({ if (folderToken == token) hideFolder() }, 15000)
    }

    private fun hideFolder() {
        folderView?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        folderView = null
    }

    private fun folderBump() {
        val v = folderView ?: return
        val lp = folderLp ?: return
        val y0 = lp.y
        listOf(-6, -10, -6, -2, 0).forEachIndexed { i, dy ->
            main.postDelayed({
                if (folderView === v) {
                    lp.y = y0 + (dy * k).toInt()
                    try { wm.updateViewLayout(v, lp) } catch (_: Exception) {}
                }
            }, i * 40L)
        }
    }

    private fun openDownloads() {
        try {
            startActivity(Intent(DownloadManager.ACTION_VIEW_DOWNLOADS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Exception) {
            toast("İndirilenler açılamadı")
        }
    }

    /** Bir dosya simgesini start'tan end'e kavis çizerek uçurur (merkez koordinatları). */
    fun flyDoc(start: Pair<Float, Float>, end: Pair<Float, Float>, frames: Int, arc: Float, then: () -> Unit) {
        val ds = max(2, (S * 0.8f).roundToInt())
        val w = DOC[0].length * ds
        val h = DOC.size * ds
        val v = SpriteView(this, DOC, DOC_COLORS, ds)
        val lp = overlayParams(w, h, touchable = false)
        fun place(t: Float) {
            lp.x = (start.first + (end.first - start.first) * t - w / 2f).toInt()
            lp.y = (start.second + (end.second - start.second) * t - arc * 4 * t * (1 - t) - h / 2f).toInt()
        }
        place(0f)
        try { wm.addView(v, lp) } catch (_: Exception) { then(); return }
        ValueAnimator.ofFloat(0f, 1f).apply {
            duration = frames * 16L
            interpolator = LinearInterpolator()
            addUpdateListener {
                place(it.animatedValue as Float)
                try { wm.updateViewLayout(v, lp) } catch (_: Exception) {}
            }
            addListener(object : AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: Animator) {
                    try { wm.removeView(v) } catch (_: Exception) {}
                    then()
                }
            })
            start()
        }
    }
}
