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
import android.content.BroadcastReceiver
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.PixelFormat
import android.graphics.drawable.Icon
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.webkit.MimeTypeMap
import android.os.Build
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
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
    lateinit var extras: Extras
    private val cloudAddedAt = HashMap<String, Long>()   // bu oturumda eklenen internet kişileri → zaman
    lateinit var own: Mascot
    val main = Handler(Looper.getMainLooper())
    val mascots = mutableListOf<Mascot>()

    private var sizeName = DEFAULT_SIZE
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
    private var screenOn = true
    /** Kimse görmüyor (ekran kapalı ya da tam ekran uygulama): maskotlar boşuna gezinmez. */
    val hidden get() = fsHidden || !screenOn
    private var fsProbe: View? = null

    private val edges = HashMap<String, Pair<View, WindowManager.LayoutParams>>()
    private val edgeColor = HashMap<String, Int>()
    private val flying = mutableSetOf<View>()            // uçan dosya simgeleri
    private var folderView: View? = null
    private var folderLp: WindowManager.LayoutParams? = null
    private var folderToken = 0
    private var running = false
    private var looping = false                          // sıradaki ekran karesi istendi mi
    private var lastNs = 0L
    private var acc = 0.0

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        super.onCreate()
        startAsForeground()
        if (!Settings.canDrawOverlays(this)) { stopSelf(); return }
        wm = getSystemService(WINDOW_SERVICE) as WindowManager
        cfg = AppState.config(this)
        extras = Extras(this)
        startAsForeground()                                   // ayarlar okundu: düğmeleriyle yenile
        density = resources.displayMetrics.density
        k = max(5, (3.06f * density).roundToInt()) / 5f   // fizik hızı: boyut ayarından bağımsız
        sizeName = cfg.size
        S = pixelFor(sizeName)
        computeBounds()
        cleanCache()
        screenOn = getSystemService(PowerManager::class.java).isInteractive
        net = Net(cfg.port, cacheDir, main, ::acceptFrom, ::receive, { toast(it) }, ::updateEdges)
        net.setPaused(!screenOn)
        net.start()
        cloud = Cloud(cfg, deviceName(), { "${localIp()}:${cfg.port}" }, cacheDir, main, ::onCloudEvent, ::onCloudMascot)
        cloud.start()
        createEdges()
        createFullscreenProbe()
        own = Mascot(this, cfg.id, isOwn = true).also { it.color = cfg.color; mascots.add(it); it.attach() }
        applyConfig()
        AppState.service = this
        running = true
        registerReceiver(screenWatch, IntentFilter(Intent.ACTION_SCREEN_ON).apply { addAction(Intent.ACTION_SCREEN_OFF) })
        try { getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(netWatch) } catch (_: Exception) {}
        wake()
        AppState.ui?.extrasChanged()                          // ayarlar açıkken başladı: "çalışmıyor" yazısı kalmasın
        main.postDelayed(updateCheck, 5000)
    }

    /** Ekran kapanınca döngü (sahne yoksa) ve arkadaş yoklaması durur, açılınca sürer. */
    private val screenWatch = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            screenOn = i.action == Intent.ACTION_SCREEN_ON
            if (cfg.unsaved) cfg.save()                  // yer açıldıysa yazılamayan ayar yazılsın
            net.setPaused(!screenOn)
            wake()
        }
    }

    /** İnternet geri gelince ya da ağ değişince (Wi-Fi ↔ mobil) sunucuya beklemeden yeniden bağlan. */
    private val netWatch = object : ConnectivityManager.NetworkCallback() {
        private var last: Network? = null
        override fun onAvailable(network: Network) {
            val before = last
            last = network
            if (before != network) cloud.networkChanged(reconnect = before != null)
        }
    }

    /** Önceki çalışmadan kalanlar: tam gelmiş ama kaydedilmemiş dosyalar İndirilenler'e konur, yarım kalanlar
     *  ve maskotun yutup götüremediği kopyalar silinir. */
    private fun cleanCache() {
        val started = System.currentTimeMillis() - (SystemClock.elapsedRealtime() - Process.getStartElapsedRealtime())
        for (d in cacheDir.listFiles { f -> f.isDirectory }.orEmpty()) {
            if (d.name.startsWith("in_") || d.name.startsWith("out_") && d.lastModified() < started) d.deleteRecursively()
        }
        rescueReceived()
    }

    /** Gönderene "aldım" dediğimiz ama sahnesi bitmediği için kaydedilmemiş dosyalar (got_*) kaybolmasın. */
    private fun rescueReceived() {
        val dirs = cacheDir.listFiles { f -> f.isDirectory && f.name.startsWith(Net.GOT) }.orEmpty()
        if (dirs.isEmpty()) return
        thread {
            val n = dirs.sumOf { d -> d.listFiles().orEmpty().count { saveToDownloads(it, it.name) != null } }
            dirs.forEach { if (it.list()?.isEmpty() == true) it.delete() }
            if (n > 0) Handler(Looper.getMainLooper()).post { toast("Yarım kalan $n dosya → İndirilenler") }
        }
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
        mascots.any { it.busy || it.deliverPending || it.sayText != null } -> "Maskot şu an meşgul, birazdan tekrar dene"
        FileUtil.lostNames(own.files).isNotEmpty() ->
            "Maskotun ağzında gönderilmemiş dosya var (${FileUtil.lostNames(own.files)}); önce gönder ya da geri al"
        else -> null
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (running) extras.onAction(intent?.action)          // bildirimdeki düğmeler
        return START_STICKY
    }

    override fun onDestroy() {
        val was = running
        running = false
        main.removeCallbacksAndMessages(null)      // bekleyen sahne adımları kapandıktan sonra pencere açmasın
        if (AppState.service === this) AppState.service = null
        if (was) {
            if (cfg.unsaved) cfg.save()
            try { unregisterReceiver(screenWatch) } catch (_: Exception) {}
            try { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(netWatch) } catch (_: Exception) {}
        }
        if (::net.isInitialized) net.stop()
        if (::cloud.isInitialized) cloud.stop()
        if (::extras.isInitialized) extras.closeBar()
        mascots.toList().forEach { it.sayBubble?.close(); it.detach() }
        // yuttuklarının kopyaları silinir; arkadaşın getirdiği (alındı denmiş) dosyalar ise kaydedilir
        mascots.forEach { m -> FileUtil.deleteAll((m.files + m.held).filter { !Net.isReceived(it.first) }) }
        if (was) rescueReceived()
        edges.values.forEach { (v, _) -> try { wm.removeView(v) } catch (_: Exception) {} }
        fsProbe?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        hideFolder()
        super.onDestroy()
    }

    fun startAsForeground() {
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
            .apply { if (this@MascotService::extras.isInitialized) this@MascotService.extras.actions().forEach { (label, action) ->
                addAction(Notification.Action.Builder(null as Icon?, label, PendingIntent.getService(this@MascotService, 0,
                    Intent(this@MascotService, MascotService::class.java).setAction(action), PendingIntent.FLAG_IMMUTABLE)).build()) } }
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
        val floor = B
        computeBounds()
        density = resources.displayMetrics.density        // ekran ölçeği ayarı da değişmiş olabilir
        k = max(5, (3.06f * density).roundToInt()) / 5f
        applySize(sizeName)
        layoutEdges()
        for (m in mascots) {
            m.x = m.x.coerceIn(L.toFloat(), (R - spriteW).toFloat())
            m.y = minOf(m.y, (B - spriteH).toFloat())
            // sahnedeki hedef yeni ekranın dışında kalırsa oraya hiç varamaz, maskot sonsuza dek kilitli kalırdı
            m.targetX = m.targetX?.coerceIn(L.toFloat(), (R - spriteW).toFloat())
        }
        folderLp?.let { lp ->
            lp.x = lp.x.coerceIn(L, max(L, R - lp.width)); lp.y += B - floor
            folderView?.let { v -> try { wm.updateViewLayout(v, lp) } catch (_: Exception) {} }
        }
        wake()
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
            val v = View(this).apply {
                setBackgroundColor(0xFF333333.toInt()); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            }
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
        val v = View(this).apply { importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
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

    private var fullscreen = false

    private fun setFullscreen(on: Boolean) { fullscreen = on; updateHidden() }

    fun updateHidden() {
        val fs = fullscreen || extras.hidden
        if (fs == fsHidden) return
        fsHidden = fs
        val vis = if (fs) View.INVISIBLE else View.VISIBLE
        edges.values.forEach { (v, _) -> v.visibility = vis }
        flying.forEach { it.visibility = vis }
        if (fs) hideFolder()
        mascots.toList().forEach { it.render() }      // tam ekranda pencereler kaldırılır, sonra geri gelir
        wake()
    }

    /** Kenar renkleri: bir arkadaş çevrimiçi oldu/koptu ya da ayar değişti (ana iş parçacığında). */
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
    /*
     * Pil: bir şey hareket ederken her ekran karesinde çalışır. Maskotlar yerinde dururken saniyede 10 kez
     * (nefes, göz kırpma, "yürüsem mi"), ekran kapalı / tam ekran / maskot evde değilken hiç çalışmaz.
     * Duran bir maskotu harekete geçiren her kod wake() çağırmalı.
     */
    fun wake() {
        if (!running || looping) return
        looping = true
        main.removeCallbacks(calmTick)
        lastNs = 0L; acc = 0.0
        Choreographer.getInstance().postFrameCallback(frame)
    }

    private val frame = object : Choreographer.FrameCallback {
        override fun doFrame(ns: Long) {
            looping = false
            if (!running) return
            if (lastNs == 0L) lastNs = ns - 17_000_000
            acc = minOf(acc + (ns - lastNs) / 1e9, 0.25)
            lastNs = ns
            var stepped = false
            while (acc >= 1 / 60.0 - 0.001) {   // ekran 90/120 Hz olsa da fizik 60 Hz (pay: 60 Hz'de adım atlamasın)
                acc -= 1 / 60.0
                tick()
                stepped = true
            }
            if (stepped) render()
            if (anyMoving()) {
                looping = true
                Choreographer.getInstance().postFrameCallback(this)
            } else rest()
        }
    }

    private val calmTick = object : Runnable {
        override fun run() {
            if (!running || looping) return
            tick()
            each { it.skipFrames(CALM_FRAMES - 1) }
            render()
            if (anyMoving()) wake() else rest()
        }
    }

    private fun rest() {
        val wait = when {
            !hidden && mascots.any { !it.away } -> CALM_FRAMES * 1000L / 60
            mascots.any { !it.away && !it.isOwn } -> 500L   // görünmüyor ama misafir var: süresi dolunca evine gitsin
            else -> return
        }
        main.removeCallbacks(calmTick)
        main.postDelayed(calmTick, wait)
    }

    /** Kare başına nesne üretmeden dolaşır (döngü sırasında liste değişmez: ekleme/çıkarma hep sıradaki işte). */
    private inline fun each(f: (Mascot) -> Unit) { var i = 0; while (i < mascots.size) f(mascots[i++]) }

    private fun anyMoving(): Boolean { each { if (!it.calm()) return true }; return false }

    private fun render() { if (screenOn) each { it.render() } }

    private fun tick() {
        extras.step()
        each { m ->
            m.step()
            m.animate()
            m.sayBubble?.place()
            if (m.deliverPending && !m.away && m.onGround() && !m.dragging && !m.busy) {
                m.deliverPending = false
                startDelivery(m)
            } else if (m.sayText != null && mascots.none { it.sayBubble != null } && !fsHidden && !m.away && m.onGround() && !m.dragging &&
                       !m.busy && !m.deliverPending && !(m.isOwn && extras.quiet())) {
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
        updateEdges()
        wake()
    }

    fun isNetReady() = ::net.isInitialized && ::own.isInitialized && ::cloud.isInitialized

    fun sideOnline(side: String): Boolean {
        val cid = cfg.cloudFor(side) ?: return net.isOnline(side)
        return cloud.online[cid] == true
    }

    /** Doğrudan gelen bağlantı tanıdık birinden mi? IP'li kişiler, sonra aynı ağdaki internet arkadaşları. */
    private fun acceptFrom(ip: String, port: Int?): String? {
        cfg.contactFor(ip, port)?.let { return it }
        return cfg.contacts.firstOrNull { c -> c.cloud != null && cloud.lan[c.cloud]?.first == ip }?.name ?: cfg.contactByHost(ip)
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
        cfg.unpairTodo.remove(id)
        cfg.contactByCloud(id)?.let {                // zaten kayıtlı; ayarlarda silinip kaydedilmeden yeniden eşleşildiyse geri gelsin
            AppState.ui?.cloudAdded(it.copy(), if (cfg.right == it.name) "right" else if (cfg.left == it.name) "left" else null)
            return it.name
        }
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
            "denied" -> if (cfg.cloudId == cfg.id && cfg.contacts.none { it.cloud != null }) {
                cfg.cloudId = UUID.randomUUID().toString().replace("-", "")     // kimliğimi başkası almış, eşleşmem de yok: yenisiyle bağlan
                cfg.save()
            }
            "held_done" -> {                      // bırakılmış mesaj alındı ya da 24 saatte alınmadı
                val e = cfg.msgLog.firstOrNull { it.optString("held") == ev.optString("msgId") }
                if (e == null) heldEarly = ev.optString("msgId") to ev.optBoolean("ok")      // sonuç, bırakıldığı bilgisinden önce geldiyse
                else if (e.isNull("ok")) {
                    val ok = ev.optBoolean("ok")
                    setMessageOk(e.optString("id"), ok)
                    toast(if (ok) "${e.optString("who")} mesajını aldı ✓" else "Mesajın ${e.optString("who")} kişisine ulaşmadı")
                }
            }
            "friends" -> {                        // bağlanınca: kapalıyken olanları eşitle
                val server = ev.optJSONObject("friends") ?: return      // bozuk yanıt "hiç arkadaşın yok" sayılmasın
                val at = ev.optLong("at")
                for (c in cfg.contacts.toList()) {
                    val id = c.cloud ?: continue
                    if (!server.has(id) && (cloudAddedAt[id] ?: 0L) < at) removeCloudContact(id)
                }
                for (id in server.keys()) {
                    if (id !in cfg.unpairTodo && cfg.contactByCloud(id) == null) addCloudContact(id, server.optNullString(id))
                }
                if (cfg.unpairTodo.isNotEmpty()) unpair(emptyList())
            }
        }
        updateEdges()
        AppState.ui?.cloudChanged()
    }

    private fun onCloudMascot(ev: JSONObject, files: List<File>) {
        val held = ev.optJSONObject("msg")?.let { it.has("held") && it.optString("owner") != cfg.id } == true
        if (held && running && mascots.any { it.sayHeld && (it.sayText != null || it.sayBubble != null) }) {      // posta kutusunda bekleyenler sırayla gelsin
            main.postDelayed({ onCloudMascot(ev, files) }, 1500)
            return
        }
        val msgId = ev.optString("msgId")
        val c = cfg.contactByCloud(ev.optString("from"))
        if (c == null) {                          // kişilerimden silinmiş: kabul etme
            FileUtil.deleteAll(files.map { it to it.name })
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
        sizeName = size
        val s = pixelFor(size)
        if (s == S) return
        val (w, h) = spriteW to spriteH
        S = s
        for (m in mascots) { m.x += (w - spriteW) / 2f; m.y += h - spriteH }
        wake()
    }

    fun previewLook(c: String, hat: String) { if (::own.isInitialized) { own.color = c; own.hat = hat; wake() } }

    fun openSettings(replyTo: String? = null, sendFiles: Boolean = false) {
        val i = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (sendFiles) i.putExtra("send_files", true)
        if (replyTo != null) i.putExtra("reply_to", replyTo)
        startActivity(i)
    }

    fun sound(name: String) { if (cfg.sounds && !fsHidden && !extras.quiet()) Sounds.play(name) }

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
        wake()
        flyDoc((L + R) / 2f to T + 60f * density, m.mouthPos(), 18, 0f) {
            m.files.addAll(items)
            sound("yut")
            m.mouthOpen = false
            m.blinkUntil = now() + 300
            m.vy = -6f * k
            val total = items.sumOf { it.first.length() }
            val name = if (items.size == 1) items[0].second else "${items.size} dosya"
            val others = cfg.contacts.any { it.name != cfg.right && it.name != cfg.left }
            toast("Yuttum: $name (${humanSize(total)})" + if (others) "\nBaşka birine göndermek için basılı tut" else "")
        }
    }

    /** Yalnız kullanıcının yedirdikleri: arkadaşın getirdiği dosyalar teslim edilecek. Olmuyorsa nedeni döner. */
    fun giveBack(): String? {
        if (own.away || own.busy) return "Maskot şu an yolda ya da meşgul, birazdan tekrar dene"
        val mine = own.mine()
        FileUtil.deleteAll(mine)
        own.files.removeAll(mine)
        own.render()
        return null
    }

    // ---------------------------------------------------- gönderme / alma
    private fun yRatio(m: Mascot) = ((m.y - T) / max(1, B - T - spriteH)).coerceIn(0f, 1f)

    private val receivedSids = ArrayDeque<String>()
    private var awaySince = 0L
    private var seenOn = 0L

    /** Maskotum arkadaştayken onun programı kapanırsa (ya da çok uzarsa) eve döner; PC'deki watch_away ile aynı. */
    private val awayWatch = object : Runnable {
        override fun run() {
            if (!running || !own.away) return
            val t = now()
            val c = cfg.contacts.firstOrNull { it.name == own.trip }
            val side = if (own.trip == cfg.right) "right" else if (own.trip == cfg.left) "left" else null
            val on = c == null || if (c.cloud != null) cloud.online[c.cloud] != false
                                  else side == null || net.online[side] != false
            if (on || own.flight.isNotEmpty() || !screenOn) seenOn = t      // ekran kapalıyken yoklama durur: bilinmiyor
            val gone = t - seenOn >= AWAY_OFFLINE
            if (own.flight.isEmpty() && (gone || t - awaySince >= AWAY_MAX)) {
                own.arrive(cfg.sideOf(own.trip), 0.2f, 8f * k, 0f)
                toast(if (gone) "${own.trip} kapandı, maskotun eve döndü" else "Maskotun çok gezdi, eve döndü")
            } else main.postDelayed(this, AWAY_CHECK)
        }
    }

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
                       vy: Float, returning: Boolean, say: SayTo? = null, to: String? = null) {
        m.hide()
        val gifts = m.gifts() + m.held                   // daha teslim edilmemiş hediyeler burada kalsın
        if (gifts.isNotEmpty()) {
            m.files.removeAll(gifts); m.held.clear(); m.deliverPending = false
            saveQuietly(gifts.map { it.first })
        }
        m.sent = m.files.toList()
        // eski alanlar aynen (0.2 bunları bekliyor); yeniler isteğe bağlı. Hızlar PC ölçeğinde.
        val msg = JSONObject().put("type", "mascot").put("owner", m.owner).put("port", cfg.port)
            .put("y", yr.toDouble()).put("vx", (vx / k).toDouble()).put("vy", (vy / k).toDouble())
            .put("v", Ver.PROTOCOL).put("app", Ver.APP).put("color", m.color)
            .put("hat", m.hat).put("mname", m.mname)   // 0.8: aksesuar ve ad
        val sid = UUID.randomUUID().toString().replace("-", "")
        msg.put("sid", sid)                        // 0.8.9: bu gidişin kimliği (iki kez gelirse karşısı anlasın)
        if (cloudId != null) msg.put("cloud", cfg.cloudId)       // internet kişisine: aynı ağdan doğrudan giderse dönüş adresim
        if (say != null && say.text.isNotEmpty()) msg.put("say", say.text).put("say_id", say.mid)
        if (returning && m.sayId.isNotEmpty()) msg.put("said", m.sayId).put("seen", m.saySeen)   // 0.8.7: görüldü mü
        if (returning) extras.homeExtra(m, msg)
        val who = say?.name ?: to ?: (if (cloudId != null) cfg.contactByCloud(cloudId)?.name else cfg.contactBySide(side)?.name) ?: "Arkadaşın"
        m.flight = sid
        m.trip = who
        if (m.isOwn) { awaySince = now(); seenOn = awaySince; main.removeCallbacks(awayWatch); main.postDelayed(awayWatch, AWAY_CHECK) }
        val what = m.files.singleOrNull()?.second ?: "${m.files.size} dosya"
        val progress = m.files.sumOf { it.first.length() }.takeIf { it > 0 }?.let { SendProgress(this, who, what, it) }
        sending = progress ?: sending
        // arkadaş çevrimdışıysa mesaj (ya da "görüldü" bilgisi) sunucudaki posta kutusunda bekler
        val onHeld: ((String) -> Unit)? = if (m.files.isNotEmpty() || (say == null && !(returning && m.sayHeld && m.sayId.isNotEmpty() && m.saySeen))) null
            else held@{ mid ->
                if (m.flight != sid) return@held
                m.flight = ""
                if (!m.isOwn) { m.detach(); mascots.remove(m); return@held }     // misafirin işi bitti
                m.sayTo = null
                if (say != null) setHeld(say.mid, mid)
                m.arrive(side, 0.3f, 10f * k, -4f * k)
                if (say == null || !extras.tourLeftNote(say.name)) toast("${m.trip} çevrimdışı. Mesajını posta kutusuna bıraktım, 24 saat bekler")
            }
        val done: (Boolean) -> Unit = done@{ ok ->
            progress?.close()
            if (sending === progress) sending = null
            if (ok && progress?.stopped == true) toast("Geç kaldın, dosya karşıya ulaştı")
            if (m.flight != sid) return@done             // onay yolda kayboldu ama maskot çoktan geri döndü
            m.flight = ""
            val lost = m.sent.firstOrNull { !it.first.exists() }     // önbelleği telefon temizlemiş olabilir
            val why = if (progress?.stopped == true) Cloud.STOP_WHY else if (!ok && lost != null) "${lost.second} artık yok"
                      else if (cloudId != null) cloud.lastError else ""
            val st = m.sayTo
            if (st != null) {                           // mesaj götürüyordu
                m.sayTo = null
                setMessageOk(st.mid, ok)
            }
            if (ok) {
                if (m.isOwn) awaySince = now()       // büyük dosya uzun sürer: gezme süresi varınca başlar
                dropSent(m)                          // bizim kopyalarımızdı, karşıya ulaştı
                if (!m.isOwn) { m.detach(); mascots.remove(m) }   // misafir gitti
                return@done
            }
            m.files.removeAll { !it.first.exists() }     // gidemeyecek dosya her denemeyi boşa çıkarmasın
            if (st != null) {
                m.arrive(side, yr, vx, vy)           // mesaj gitmedi: geri seker
                if (extras.tourFailed(st.name, why.ifEmpty { "ulaşamadım" })) return@done
                toast("${st.name}: ${why.ifEmpty { "ulaşamadım" }}, mesaj gitmedi")
                AppState.bouncedDraft = st.name to st.text; AppState.ui?.messageBounced(st.name, st.text)
            } else if (returning && m.sayHeld && m.files.isEmpty()) {    // sahibi mesajı bırakıp kapatmıştı: ekranda beklemesin
                m.detach(); mascots.remove(m)
            } else if (!returning || !extras.retryHome(m)) {
                m.arrive(side, yr, vx, vy)           // ulaşılamadı: geri sek, dosyalar ağzında kalır
                if (returning) m.lastTouch = now() + RETRY_HOME_AFTER_MS   // sonra tekrar dener
                toast(if (returning) "Evime dönemedim, burada bekliyorum"
                      else if (why == Cloud.STOP_WHY) "Göndermekten vazgeçtin, dosyalar bende"
                      else if (why.isNotEmpty()) "Gidemedim: $why"
                      else "Karşı taraf beni almadı (kişilerinde ekli mi?)")
            }
        }
        when {
            cloudId != null -> cloud.send(cloudId, msg, m.sent, progress, onHeld, done)
            addr != null -> net.send(addr, msg, m.sent, progress?.let { it::add }, done)
            else -> done(false)
        }
    }

    /** Giden dosyaların bizdeki kopyaları silinir; bu arada yedirilen dosya ağzında kalır. */
    private fun dropSent(m: Mascot) {
        FileUtil.deleteAll(m.sent.filterNot { extras.tourKeeps(it) })     // birkaç kişiye gidiyorsa tur bitince silinir
        m.files.removeAll(m.sent)
        m.sent = emptyList()
    }

    /** Sahnesiz, doğrudan İndirilenler'e. */
    private fun saveQuietly(files: List<File>) {
        thread {
            val n = files.count { saveToDownloads(it, it.name) != null }
            main.post { toast(if (n == files.size) "$n dosya → İndirilenler" else "Bazı dosyalar kaydedilemedi") }
        }
    }

    /** Bildirimdeki "Vazgeç": süren gönderimi durdurur (onay ayarlar ekranında alınır). */
    var sending: SendProgress? = null
        private set

    fun stopSending(p: SendProgress) {
        if (sending === p) cloud.stop(p) { late -> toast(if (late) "Geç kaldın, dosya karşıya ulaştı" else "Şu an durdurulamadı, gönderim sürüyor") }
    }

    private fun receive(msg: JSONObject, ip: String, sender: String, files: List<File>) {
        if (!running) { rescueReceived(); return }                // tam o sırada kapatıldı: dosyalar yine kaydedilsin
        fun num(key: String, d: Double): Double = msg.optDouble(key, d).let { if (it.isNaN()) d else it }
            .coerceIn(-SPEED_MAX, SPEED_MAX)                      // bozuk/dev hız: maskot sonsuza dek sekip durmasın
        // onayı yolda kaybolan maskot ikinci kez (öbür yoldan ya da yeniden bağlanınca) gelebilir: ikizi olmasın
        val sid = msg.optString("sid")
        if (sid.isNotEmpty()) {
            if (sid in receivedSids) { FileUtil.deleteAll(files.map { it to it.name }); return }
            receivedSids.addLast(sid)
            if (receivedSids.size > 200) receivedSids.removeFirst()
        }
        cfg.extra.inbox.came(files.map { it.path }, sender)
        val side = cfg.sideOf(sender)
        val owner = msg.optString("owner").ifEmpty { UUID.randomUUID().toString() }  // çok eski sürüm
        if (owner == cfg.id) { messageSaid(msg); extras.cameHome(msg, sender) }
        val said = msg.optString("said")
        // bıraktığım mesajı söyleyen kopya: maskotum onunla gitmemişti
        val copy = owner == cfg.id && (msg.has("held") || said.isNotEmpty() && cfg.msgLog.any { it.optString("id") == said && it.has("held") })
        if (copy && files.isEmpty()) return
        wake()
        if (!copy && owner == cfg.id && own.away && own.flight.isNotEmpty() && own.trip == sender) {
            own.flight = ""                          // döndüğüne göre varmıştı; onayı yolda kaybolmuş
            own.sayTo?.let { setMessageOk(it.mid, true) }
            own.sayTo = null
            dropSent(own)
        } else if (owner == cfg.id && (copy || !own.away || own.flight.isNotEmpty())) {
            // maskotum zaten evde (ya da başka yolda): dönen, ikizi olmasın; getirdiği doğrudan kaydedilir
            if (files.isNotEmpty() && !extras.holdFiles(sender, files.map { it to it.name })) saveQuietly(files)
            sound("geldi")
            return
        }
        val m = if (owner == cfg.id) own else
            Mascot(this, owner, isOwn = false).also {
                val c = msg.optString("color")
                it.color = if (validColor(c)) c else DEFAULT_COLOR        // 0.2 renk göndermez
                it.hat = msg.optString("hat").let { h -> if (h in HATS) h else DEFAULT_HAT }
                it.ownHat = OwnHat.parse(msg.optJSONObject("own_hat"))    // arkadaşın kendi çizimi (isteğe bağlı)
                it.mname = msg.optString("mname").trim().take(NAME_MAX)
                val say = msg.optString("say").trim()
                if (say.isNotEmpty()) {
                    it.sayText = say.take(MSG_MAX)
                    it.sayFrom = sender
                    it.sayId = msg.optString("say_id").take(40)
                    it.sayHeld = msg.has("held")
                    logMessage("in", sender, it.sayText!!, true, msg.optLong("held") / 1000)
                }
                mascots.add(it)
            }
        val viaCloud = msg.optString("_home").ifEmpty { null }
        m.homeCloud = viaCloud ?: cfg.contactByCloud(msg.optString("cloud"))?.cloud   // internet kişisi
        m.home = if (m.homeCloud != null) null
                 else ip to msg.optInt("port", Ver.DEFAULT_PORT).let { if (it in 1..65535) it else Ver.DEFAULT_PORT }
        m.cameFrom = side
        val got = files.map { it to it.name }
        m.files.addAll(got)                                      // ağzında kullanıcının verdiği dosya da olabilir: silinmez
        if (extras.hold(m, sender, got)) return
        m.arrive(side, num("y", 0.5).toFloat().coerceIn(0f, 1f), num("vx", 8.0).toFloat() * k,
                 num("vy", 0.0).toFloat() * k)
        if (got.any { it in m.files }) m.deliverPending = true      // sessizlikte saklandıysa ağzında değil
        sound("geldi")
    }

    // ---------------------------------------------------- teslimat sahnesi
    private fun startDelivery(c: Mascot) {
        if (c.gifts().isEmpty()) return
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

    /** Yalnız gelen dosyalar teslim edilir; kullanıcının ağzına verdikleri yerinde kalır. */
    private fun handOver(from: Mascot, to: Mascot) {
        val g = from.gifts()
        from.files.removeAll(g)
        to.held.addAll(g)
    }

    private fun spit(c: Mascot, host: Mascot) {
        c.mouthOpen = true
        host.blinkUntil = now() + 300
        main.postDelayed({
            flyDoc(c.mouthPos(), host.headPos(), 28, 70 * k) {
                handOver(c, host)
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
            handOver(c, c)
            c.mouthOpen = false
            toFolder(c) { afterDelivery(c) }
        }, 400)
    }

    private fun afterDelivery(c: Mascot) {
        if (c.isOwn || c.sayText != null) { c.busy = false; return }   // mesajı varsa önce onu söyler
        flyHome(c)
    }

    // ---------------------------------------------------- mesajlar
    fun logMessage(dir: String, who: String, text: String, ok: Boolean?, t: Long = 0): String {
        val id = UUID.randomUUID().toString().take(12)
        cfg.msgLog.add(JSONObject().put("id", id).put("dir", dir).put("who", who).put("text", text)
            .put("t", if (t > 0) t else System.currentTimeMillis() / 1000).put("ok", ok ?: JSONObject.NULL))
        cfg.save()
        AppState.ui?.messagesChanged()
        return id
    }

    /** Maskotum mesajdan döndü: mesaj iletilmiştir; arkadaşım baloncuğa dokunduysa "görüldü" de olur. */
    private fun messageSaid(msg: JSONObject) {
        val id = msg.optString("said")
        if (id.isEmpty()) return
        val e = cfg.msgLog.firstOrNull { it.optString("id") == id && it.optString("dir") == "out" } ?: return
        val seen = msg.optBoolean("seen")
        e.put("ok", true)                                // söyleyip döndüyse gitmiştir ("gitmedi" denmiş olsa da)
        if (seen) e.put("seen", true)
        cfg.save()
        AppState.ui?.messagesChanged()
        if (!seen) return
        main.postDelayed({ toast("${e.optString("who")} mesajını gördü ✓✓") }, 1500)
    }

    private var heldEarly: Pair<String, Boolean>? = null

    /** Mesaj sunucudaki posta kutusuna bırakıldı (msgId: oradaki kimliği). */
    private fun setHeld(id: String, msgId: String) {
        val e = cfg.msgLog.firstOrNull { it.optString("id") == id }?.put("held", msgId)
        heldEarly?.let { if (it.first == msgId) e?.put("ok", it.second) }
        cfg.save()
        AppState.ui?.messagesChanged()
    }

    private fun setMessageOk(id: String, ok: Boolean) {
        cfg.msgLog.firstOrNull { it.optString("id") == id }?.put("ok", ok)
        cfg.save()
        AppState.ui?.messagesChanged()
    }

    /** Aynı ağdaki ama hiçbir tarafa atanmamış kişide bilinmez (null: dener). */
    fun contactOnline(c: Contact): Boolean? {
        c.cloud?.let { return cloud.online[it] == true }
        for (side in listOf("left", "right")) if ((if (side == "right") cfg.right else cfg.left) == c.name) return net.isOnline(side)
        return null
    }

    /** Ayarlardan: maskot zarfı alır, roketle arkadaşına uçar, orada söyler, döner. Olmazsa hata metni. */
    fun sendMessage(name: String, text: String): String? {
        blocker(name)?.let { return it }
        val to = target(name)
        val mid = if (text.isEmpty()) "" else logMessage("out", name, text, null)      // yalnız dosya götürüyor (birkaç kişiye)
        own.sayTo = SayTo(to.cloudId, to.addr, to.side, name, text, mid)
        setOff(to.side)
        return null
    }

    /** Maskotum bu kişiye yola çıkamıyorsa nedeni. */
    private fun blocker(name: String): String? {
        val c = cfg.contactByName(name) ?: return "Bu kişi kayıtlı değil (önce Kaydet'e bas)"
        val m = own
        return when {
            m.away -> "Maskotun şu an başka yerde; dönünce tekrar dene"
            m.busy || m.dragging || m.rocket != 0 || m.sayTo != null || m.sendTo != null ||
                m.deliverPending || m.held.isNotEmpty() -> "Maskot şu an meşgul, birazdan tekrar dene"
            c.cloud == null && parseAddr(c.addr) == null -> "Kişinin adresi geçersiz"
            else -> null
        }
    }

    private fun target(name: String) = cfg.contactByName(name)!!.let {
        SendTo(it.cloud, if (it.cloud == null) parseAddr(it.addr) else null, cfg.sideOf(name), name)
    }

    private fun setOff(side: String) {
        own.walkDir = 0; own.targetX = null
        rocketOff(own, side)
        wake()
    }

    /** Ağzındaki dosyaları listeden seçilen kişiye götürür (sağa/sola atanmamış olabilir). Olmazsa hata metni. */
    fun sendFiles(name: String): String? {
        if (own.files.isEmpty()) return "Maskotun ağzında dosya yok"
        blocker(name)?.let { return it }
        own.sendTo = target(name)
        setOff(own.sendTo!!.side)
        return null
    }

    /** Dosya götüren maskot ekrandan çıktı. */
    fun filesOut(m: Mascot) {
        val to = m.sendTo ?: return
        m.sendTo = null
        val c = cfg.contactByName(to.name)
        if (c == null || contactOnline(c) == false) {           // çevrimdışı: dosyalar ağzında, geri seker
            m.hide()
            main.postDelayed({
                m.arrive(to.side, 0.3f, 10f * k, -4f * k)
                toast("${to.name} ${if (c == null) "artık kişilerinde yok" else "çevrimdışı"}, gidemedim. Dosyalar ağzımda duruyor")
            }, 900)
            return
        }
        launch(m, to.addr, to.cloudId, to.side, 0.3f, 12f * k, 0f, returning = false, to = to.name)
    }

    private fun rocketOff(m: Mascot, side: String) {
        m.busy = true
        m.vy = -9 * k
        main.postDelayed({
            m.chute = false                          // havadayken yollandıysa roketle paraşüt birlikte çizilmesin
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
        val hold = c?.cloud != null && cloud.connected && m.files.isEmpty()     // çevrimdışıysa sunucuda bekletilir
        if (c == null || (contactOnline(c) == false && !hold)) {           // çevrimdışı: gidemez, geri seker
            m.hide()
            main.postDelayed({
                m.sayTo = null
                setMessageOk(st.mid, false)
                m.arrive(st.side, 0.3f, 10f * k, -4f * k)
                if (extras.tourFailed(st.name, "çevrimdışı")) return@postDelayed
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
        wake()
        main.postDelayed({                                    // yere inince rokete biner
            c.chute = false
            c.exitingSide = c.cameFrom
            c.rocket = if (c.cameFrom == "right") 1 else -1
            c.vx = 0f; c.vy = 0f
            c.y -= ROCKET_EXTRA_ROWS * S                      // roket gezinme çubuğuna gömülmesin
            c.blinkUntil = now() + 300
            main.postDelayed({ c.rocketLit = true; c.vy = -2 * k }, 600)   // ateşle, kalk
        }, 800)
    }

    fun toFolder(m: Mascot, after: () -> Unit) {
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
                        val links = if (cfg.openLinks && !quiet) files.mapNotNull { (f, _) -> urlOf(f)?.also {
                            extras.saved(f.path, it.substringAfter("://"), it, 0, false); FileUtil.deleteAll(listOf(f to "")) } } else emptyList()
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
            f.readLines().map { it.trim().removePrefix("\uFEFF") }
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
    private fun saveToDownloads(f: File, name: String): Uri? = synchronized(SAVE_LOCK) {
        if (!f.exists()) return null                          // kapanırken başka iş parçacığı kaydetmiş olabilir
        val folder = name.removeSuffix(".zip").ifEmpty { "klasor" }
        val opened = if (AppState.folderZips.remove(f.path)) saveFolderZip(f, folder) else null
        val uri = opened ?: insertDownload(name, Environment.DIRECTORY_DOWNLOADS) { out -> f.inputStream().use { it.copyTo(out) } }
        if (uri != null) extras.saved(f.path, if (opened != null) folder else name, uri.toString(), f.length(), opened != null)
        if (uri != null) FileUtil.deleteAll(listOf(f to name))
        uri
    }

    /** Yazarken hata olursa (disk doldu vb.) İndirilenler'de yarım kayıt bırakmaz, null döner. */
    private fun insertDownload(name: String, dir: String, write: (java.io.OutputStream) -> Unit): Uri? {
        var uri: Uri? = null
        return try {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, name)
                put(MediaStore.Downloads.RELATIVE_PATH, dir)
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
            contentResolver.openOutputStream(uri)!!.use(write)
            values.clear()
            values.put(MediaStore.Downloads.IS_PENDING, 0)
            contentResolver.update(uri, values, null, null)
            uri
        } catch (_: Exception) {
            uri?.let { try { contentResolver.delete(it, null, null) } catch (_: Exception) {} }
            null
        }
    }

    /** Klasör olarak gelen zip'i İndirilenler/<ad>/ altına açar. İlk dosyanın adresini döner; açılamazsa
     *  (bozuk, boş, aşırı büyük) açtıklarını siler ve null döner: o zaman zip'in kendisi kaydedilir. */
    private fun saveFolderZip(f: File, folder: String): Uri? {
        val base = Environment.DIRECTORY_DOWNLOADS + "/" + safeName(folder)
        val made = mutableListOf<Uri>()
        // zip bombası: küçücük zip diski doldurmasın
        var room = minOf(cacheDir.usableSpace - DISK_SPARE, max(2L shl 30, f.length() * 50))
        try {
            java.util.zip.ZipInputStream(f.inputStream().buffered()).use { zin ->
                val buf = ByteArray(65536)
                while (true) {
                    val e = zin.nextEntry ?: break
                    if (e.isDirectory) continue
                    // "../" ve mutlak yollar dışarı çıkmasın
                    val parts = e.name.replace('\\', '/').split('/').filter { it.isNotEmpty() && it != "." && it != ".." }
                    if (parts.isEmpty()) continue
                    val sub = parts.dropLast(1).joinToString("/") { safeName(it) }
                    made.add(insertDownload(safeName(parts.last()), if (sub.isEmpty()) base else "$base/$sub") { out ->
                        while (true) {
                            val n = zin.read(buf)
                            if (n < 0) break
                            room -= n
                            if (room < 0) throw java.io.IOException("zip çok büyük")
                            out.write(buf, 0, n)
                        }
                    } ?: throw java.io.IOException("yazılamadı"))
                }
            }
            return made.firstOrNull()
        } catch (_: Exception) {
            made.forEach { try { contentResolver.delete(it, null, null) } catch (_: Exception) {} }
            return null
        }
    }

    // ---------------------------------------------------- küçük görseller
    private fun showFolder(x: Int, y: Int) {
        hideFolder()
        if (fsHidden) return                                  // tam ekran varken klasör de çıkmaz
        val v = SpriteView(this, runsOf(FOLDER, FOLDER_COLORS), S).apply {
            setOnClickListener { openDownloads() }
            contentDescription = "Gelen dosyalar: İndirilenler'i aç"
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        }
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
        val v = SpriteView(this, DOC_RUNS, ds)
        if (fsHidden) v.visibility = View.INVISIBLE            // tam ekranda uçan dosya da görünmez, sahne sürer
        val lp = overlayParams(w, h, touchable = false)
        fun place(t: Float) {
            lp.x = (start.first + (end.first - start.first) * t - w / 2f).toInt()
            lp.y = (start.second + (end.second - start.second) * t - arc * 4 * t * (1 - t) - h / 2f).toInt()
        }
        place(0f)
        try { wm.addView(v, lp) } catch (_: Exception) { then(); return }
        flying.add(v)
        ValueAnimator.ofFloat(0f, 1f).apply {
            duration = frames * 16L
            interpolator = LinearInterpolator()
            addUpdateListener {
                place(it.animatedValue as Float)
                try { wm.updateViewLayout(v, lp) } catch (_: Exception) {}
            }
            addListener(object : AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: Animator) {
                    flying.remove(v)
                    try { wm.removeView(v) } catch (_: Exception) {}
                    if (running) then()                     // uçarken kapatıldıysa sahne sürmesin
                }
            })
            start()
        }
    }

    private companion object {
        const val CALM_FRAMES = 6                // yerinde dururken bir adım kaç kareye bedel (60/6 = saniyede 10)
        const val SPEED_MAX = 120.0              // ağdan gelen hız sınırı (elle en hızlı fırlatma 60)
        const val AWAY_CHECK = 15_000L
        const val AWAY_OFFLINE = 120_000L        // arkadaş bu kadar süre kapalıysa maskot eve döner (PC ile aynı)
        const val AWAY_MAX = 45 * 60_000L
        const val DISK_SPARE = 200L shl 20       // telefonda hep boş kalsın
        val SAVE_LOCK = Any()
    }
}
