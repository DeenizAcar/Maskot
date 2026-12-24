package com.agmaskotu

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.text.method.LinkMovementMethod
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.Space
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import android.window.OnBackInvokedDispatcher
import org.json.JSONArray
import org.json.JSONObject
import java.net.Inet4Address
import java.net.NetworkInterface
import kotlin.concurrent.thread

/** Ayarlar ekranı: PC'deki ayarlar penceresinin aynısı. */
class MainActivity : Activity(), AppState.CloudListener {
    private lateinit var cfg: Config
    private var contacts = mutableListOf<Contact>()
    private var right: String? = null
    private var left: String? = null
    private var color = DEFAULT_COLOR
    // kaydedilmiş hâl (değişiklik var mı diye karşılaştırmak için)
    private var savedContacts = listOf<Contact>()
    private var savedRight: String? = null
    private var savedLeft: String? = null
    private var savedColor = DEFAULT_COLOR
    private var openLinks = true
    private var savedOpenLinks = true
    private var hat = DEFAULT_HAT
    private var mname = ""
    private var size = DEFAULT_SIZE
    private val sizeBtns = LinkedHashMap<String, Button>()
    private var sounds = true
    private var autostart = true
    private var saved = ""                       // kaydedilmiş hâlin özeti
    private var replyTo: String? = null          // baloncuktaki "cevap yaz": Kime bu kişi olsun

    private lateinit var headPreview: SpritePreview
    private lateinit var preview: SpritePreview
    private val swatches = LinkedHashMap<String, TextView>()
    private var colors = listOf<String>()        // kaydedilmiş özel renkler (çalışma kopyası)
    private val customSwatches = LinkedHashMap<String, TextView>()
    private lateinit var customBox: LinearLayout
    private val hatBtns = LinkedHashMap<String, Button>()
    private lateinit var nameEdit: EditText
    private lateinit var msgCard: LinearLayout
    private lateinit var toSpin: Spinner
    private lateinit var msgEdit: EditText
    private lateinit var msgStatus: TextView
    private lateinit var msgLogBox: LinearLayout
    private lateinit var scroller: ScrollView

    private lateinit var permBox: LinearLayout
    private lateinit var addrText: TextView
    private lateinit var cloudText: TextView
    private lateinit var contactsBox: LinearLayout
    private lateinit var leftSpin: Spinner
    private lateinit var rightSpin: Spinner
    private lateinit var filesText: TextView
    private lateinit var giveBackBtn: Button
    private lateinit var sendBtn: Button
    private lateinit var saveBtn: Button
    private lateinit var extraCard: ExtraCard
    private val inboxCard by lazy { InboxCard(this, cfg) }
    private var askedNotif = false
    private val dp get() = resources.displayMetrics.density

    companion object {
        const val NOBODY = "(kimse)"
        const val REQ_PICK = 7
        val PAGE = 0xFFFAF8F5.toInt()                          // sayfa zemini
        private val AS_BUTTON = object : View.AccessibilityDelegate() {
            override fun onInitializeAccessibilityNodeInfo(host: View, info: AccessibilityNodeInfo) {
                super.onInitializeAccessibilityNodeInfo(host, info)
                info.className = Button::class.java.name
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        edgeToEdge()
        cfg = AppState.config(this)
        replyTo = intent?.getStringExtra("reply_to")
        loadWorking()
        val draft = savedInstanceState?.getString("taslak")?.let { try { JSONObject(it) } catch (_: Exception) { null } }
        if (draft != null) restoreDraft(draft)
        setContentView(buildUi())
        if (draft != null) msgEdit.setText(draft.optString("msg"))
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
                exitFlow()
            }
        }
        handleExtras()
    }

    /** Android 15'ten beri ekran durum/gezinme çubuğunun altına da uzanır: her sürümde aynı davran, boşlukları
     *  buildUi'deki kaydırma alanı bırakır. Zemin açık renk olduğundan çubuk simgeleri koyu olmalı. */
    @Suppress("DEPRECATION")
    private fun edgeToEdge() {
        window.setDecorFitsSystemWindows(false)
        window.statusBarColor = PAGE; window.navigationBarColor = PAGE     // Android 14 ve öncesi
        val light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
        window.decorView.windowInsetsController?.setSystemBarsAppearance(light, light)
    }

    /** Bildirimden gelen istek bir kez işlenir (ekran yeniden kurulunca çıkış sorusu tekrar açılmasın). */
    private fun handleExtras() {
        val i = intent ?: return
        val exit = i.getBooleanExtra("ask_exit", false)
        val update = i.getBooleanExtra("check_update", false)
        val send = i.getBooleanExtra("send_files", false)
        val stop = i.getBooleanExtra("ask_stop", false)
        i.removeExtra("ask_exit"); i.removeExtra("check_update"); i.removeExtra("send_files"); i.removeExtra("ask_stop")
        if (exit) exitFlow() else if (stop) askStop() else if (update) checkUpdate(manual = true) else if (send) chooseReceiver()
    }

    /** Süren gönderimden vazgeçme onayı. */
    private fun askStop() {
        val p = service()?.sending ?: run { Toast.makeText(this, "Süren gönderim yok", Toast.LENGTH_SHORT).show(); return }
        AlertDialog.Builder(this).setTitle("Göndermeyi durdur")
            .setMessage("${p.who} kişisine giden ${p.what} gönderilmesin mi?\nMaskotun dosyalarla geri gelir.")
            .setPositiveButton("Göndermeyi durdur") { _, _ -> service()?.stopSending(p) }
            .setNegativeButton("Devam et", null).show()
    }

    override fun onDestroy() {
        super.onDestroy()
        if (isChangingConfigurations) return                   // kaydedilmeden kapandı (son uygulamalardan atıldı): önizleme maskotta kalmasın
        AppState.service?.takeIf { it.isNetReady() }?.let { it.applySize(cfg.size); it.previewLook(cfg.color, cfg.hat) }
    }

    /** Kaydedilmemiş değişiklikler ve yazılan mesaj ekran yeniden kurulunca (yazı boyutu, dil değişimi) kaybolmasın. */
    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        val cs = JSONArray()
        contacts.forEach { cs.put(JSONObject().put("name", it.name).put("addr", it.addr).put("cloud", it.cloud ?: JSONObject.NULL)) }
        outState.putString("taslak", JSONObject().put("contacts", cs).put("right", right ?: JSONObject.NULL)
            .put("left", left ?: JSONObject.NULL).put("color", color).put("colors", JSONArray(colors)).put("links", openLinks)
            .put("hat", hat).put("name", mname).put("size", size).put("sounds", sounds).put("autostart", autostart)
            .put("msg", msgEdit.text.toString()).put("extra", extraCard.draft()).toString())
    }

    private fun restoreDraft(o: JSONObject) {
        val cs = o.optJSONArray("contacts") ?: return
        contacts = MutableList(cs.length()) { i ->
            cs.getJSONObject(i).let { Contact(it.optString("name"), it.optString("addr"), it.optNullString("cloud")) }
        }
        right = o.optNullString("right"); left = o.optNullString("left")
        color = o.optString("color", color)
        colors = o.optJSONArray("colors")?.let { a -> List(a.length()) { a.optString(it) } } ?: colors
        openLinks = o.optBoolean("links", openLinks); hat = o.optString("hat", hat); mname = o.optString("name", mname)
        size = o.optString("size", size); sounds = o.optBoolean("sounds", sounds); autostart = o.optBoolean("autostart", autostart)
        extraCard.restore(o.optString("extra"))
    }

    @SuppressLint("GestureBackNavigation")                     // Android 13+ yukarıdaki geri çağrısını kullanır
    @Deprecated("Android 12 ve öncesi için")
    override fun onBackPressed() = exitFlow()

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        intent.getStringExtra("reply_to")?.let { replyTo = it; refreshTo(); focusMessage() }
        handleExtras()
    }

    // ---------------------------------------------------- güncelleme
    private fun checkUpdate(manual: Boolean) {
        Updater.cancelNotification(this)
        if (manual) Toast.makeText(this, "Güncellemeler denetleniyor…", Toast.LENGTH_SHORT).show()
        Updater.check(this) { info, err ->
            if (isFinishing || isDestroyed) return@check
            when {
                err != null -> if (manual) Toast.makeText(this, "Denetlenemedi: $err", Toast.LENGTH_LONG).show()
                info == null -> if (manual) Toast.makeText(this, "En güncel sürümü kullanıyorsun (${Ver.APP})", Toast.LENGTH_SHORT).show()
                !manual && info.version in Updater.declined -> {}
                else -> askUpdate(info)
            }
        }
    }

    /** Kurmadan önce özet göster, onay al. */
    private fun askUpdate(info: Updater.Info) {
        val notes = info.notes.take(700) + if (info.notes.length > 700) "…" else ""
        AlertDialog.Builder(this)
            .setTitle("Yeni sürüm: ${info.version}")
            .setMessage("Şu an ${Ver.APP} kullanıyorsun.\n\n" + (if (notes.isNotEmpty()) "$notes\n\n" else "") +
                "Güncellersen ${humanSize(info.size)} indirilir, uygulama yenisiyle değiştirilir ve maskot " +
                "yeniden başlar. Kişilerin, IP'ler ve renk korunur.")
            .setPositiveButton("Güncelle") { _, _ -> startUpdate(info) }
            .setNegativeButton("Sonra") { _, _ -> Updater.declined.add(info.version) }
            .show()
    }

    private fun startUpdate(info: Updater.Info) {
        AppState.service?.takeIf { it.isNetReady() }?.updateBlocker()?.let {
            Toast.makeText(this, it, Toast.LENGTH_LONG).show(); return
        }
        if (!Updater.canInstall(this)) {
            AlertDialog.Builder(this)
                .setMessage("Güncellemeyi kurabilmek için Ağ Maskotu'na \"Bilinmeyen uygulamaları yükle\" izni " +
                    "vermelisin. İzni verip geri dönünce \"Güncellemeleri denetle\"ye tekrar dokun.")
                .setPositiveButton("İzin ver") { _, _ -> startActivity(Updater.installPermissionIntent(this)) }
                .setNegativeButton("Vazgeç", null)
                .show()
            return
        }
        val go = {
            Updater.downloadAndInstall(this, info) { err ->
                Toast.makeText(this, "Güncellenemedi: $err", Toast.LENGTH_LONG).show()
            }
        }
        // kurulunca uygulama yeniden başlar: yazılanlar sorulmadan gitmesin (indirme başarısız olursa yerinde dursun)
        if (dirty() || msgEdit.text.isNotBlank())
            confirm("Kaydetmeden çıkılsın mı?\nUygulama güncellenirken yeniden başlar; kaydetmediğin ayarlar ve yazdığın mesaj gider.",
                "Kaydetmeden güncelle", "Vazgeç") { go() }
        else go()
    }

    override fun onResume() {
        super.onResume()
        AppState.ui = this
        if (dirty()) AppState.service?.takeIf { it.isNetReady() }?.previewLook(color, hat)   // arka plandayken bugünün aksesuarı takılmış olabilir
        syncCloudContacts()
        refreshPermission()
        ensureRunning()
        refreshAddr()
        renderContacts()
        refreshFiles()
        AppState.bouncedDraft?.let { (who, text) -> messageBounced(who, text) }
        refreshTo()
        renderMessages()
        extraCard.refresh()
        if (intent?.getStringExtra("reply_to") != null) { intent.removeExtra("reply_to"); focusMessage() }
    }

    private fun focusMessage() {
        scroller.post { scroller.smoothScrollTo(0, msgCard.top) }
        msgEdit.requestFocus()
    }

    override fun onPause() {
        super.onPause()
        if (AppState.ui === this) AppState.ui = null
    }

    // ---------------------------------------------------- internetten eşleşme olayları (servisten)
    override fun cloudAdded(c: Contact, side: String?) {
        if (contacts.any { it.cloud == c.cloud }) return
        c.name = cfg.uniqueName(c.name, contacts)
        contacts.add(c)
        savedContacts = savedContacts.filter { it.cloud != c.cloud } + c.copy()
        if (side == "right") { if (right == null) right = c.name; savedRight = c.name }
        if (side == "left") { if (left == null) left = c.name; savedLeft = c.name }
        refreshSpinners(); refreshTo(); renderContacts(); changed()
    }

    override fun cloudRemoved(id: String) {
        val gone = contacts.filter { it.cloud == id }.map { it.name } + savedContacts.filter { it.cloud == id }.map { it.name }
        contacts.removeAll { it.cloud == id }
        savedContacts = savedContacts.filter { it.cloud != id }
        if (right in gone) right = null
        if (left in gone) left = null
        if (savedRight in gone) savedRight = null
        if (savedLeft in gone) savedLeft = null
        refreshSpinners(); refreshTo(); renderContacts(); changed()
    }

    override fun cloudChanged() = renderContacts()

    /** Ekran arkadayken olan eşleşme değişikliklerini al (kaydedilmiş hâle göre: kullanıcının
     *  henüz kaydetmediği silmeler geri gelmesin). */
    private fun syncCloudContacts() {
        val now = cfg.contacts.filter { it.cloud != null }
        for (c in savedContacts.filter { it.cloud != null }) {
            if (now.none { it.cloud == c.cloud }) cloudRemoved(c.cloud!!)
        }
        for (c in now) {
            if (savedContacts.none { it.cloud == c.cloud }) {
                val side = when (c.name) { cfg.right -> "right"; cfg.left -> "left"; else -> null }
                cloudAdded(c.copy(), side)
            }
        }
    }

    private fun service() = AppState.service?.takeIf { it.isNetReady() }

    private fun createCode() {
        val svc = service() ?: run { Toast.makeText(this, "Maskot çalışmıyor", Toast.LENGTH_SHORT).show(); return }
        svc.cloud.async("POST", "/pair/create", JSONObject().put("name", svc.deviceName())) { r ->
            if (isFinishing || isDestroyed) return@async
            if (!r.ok) { Toast.makeText(this, "Kod alınamadı: ${r.error}", Toast.LENGTH_LONG).show(); return@async }
            val code = r.json.optString("code")
            getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("kod", code))
            AlertDialog.Builder(this)
                .setTitle("Eşleşme kodu")
                .setMessage("Arkadaşına bu kodu söyle:\n\n      $code\n\n(panoya kopyalandı)\n" +
                    "${r.json.optInt("minutes", 10)} dakika geçerli, tek kullanımlık. Arkadaşın \"Kod gir\" ile yazınca " +
                    "ikiniz de birbirinizin kişilerine eklenirsiniz; aynı ağda olmanıza gerek yok.")
                .setPositiveButton("Tamam", null)
                .show()
        }
    }

    private fun enterCode() {
        val svc = service() ?: run { Toast.makeText(this, "Maskot çalışmıyor", Toast.LENGTH_SHORT).show(); return }
        val e = EditText(this).apply {
            hint = "ör. mavi-kedi-elma-42"; setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        }
        val box = LinearLayout(this).apply {
            val p = (20 * dp).toInt()
            setPadding(p, (8 * dp).toInt(), p, 0)
            addView(e, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        }
        val d = AlertDialog.Builder(this)
            .setTitle("Arkadaşının verdiği kod")
            .setView(box)
            .setPositiveButton("Eşleş", null)
            .setNegativeButton("İptal", null)
            .create()
        guardDialog(d, ok = {
                val code = e.text.toString().trim()
                if (code.isEmpty()) { e.error = "Kodu yaz"; return@guardDialog }
                it.isEnabled = false
                svc.cloud.async("POST", "/pair/join", JSONObject().put("code", code).put("name", svc.deviceName())) { r ->
                    if (isFinishing || isDestroyed || !d.isShowing) {      // ekran bu arada kapandı: eşleşme yine de kaydedilsin
                        if (r.ok) AppState.service?.addCloudContact(r.json.optString("id"), r.json.optString("name"))
                        return@async
                    }
                    it.isEnabled = true
                    if (!r.ok) { e.error = r.error; return@async }
                    d.dismiss()
                    val name = svc.addCloudContact(r.json.optString("id"), r.json.optString("name"))
                    Toast.makeText(this, "\"$name\" kişilerine eklendi", Toast.LENGTH_LONG).show()
                }
        }) { e.text.isNotBlank() }
        d.show()
    }

    // ---------------------------------------------------- çalışma kopyası
    private fun loadWorking() {
        if (::extraCard.isInitialized) extraCard.reset() else extraCard = ExtraCard(this, cfg) { hat }
        contacts = cfg.contacts.map { it.copy() }.toMutableList()
        right = cfg.right
        left = cfg.left
        color = cfg.color
        colors = cfg.colors
        openLinks = cfg.openLinks
        hat = cfg.hat
        mname = cfg.name
        size = cfg.size
        sounds = cfg.sounds
        autostart = cfg.autostart
        markSaved()
    }

    private fun markSaved() {
        savedContacts = contacts.map { it.copy() }
        savedRight = right; savedLeft = left; savedColor = color; savedOpenLinks = openLinks
        saved = extras()
    }

    private fun extras() = JSONArray().put(hat).put(mname).put(sounds).put(autostart).put(JSONArray(colors)).put(size)
        .put(extraCard.draft()).toString()

    private fun snapshotOf(cs: List<Contact>, r: String?, l: String?, col: String, links: Boolean): String = JSONArray()
        .put(JSONArray().apply { cs.forEach { put(it.name + "\u0000" + it.addr + "\u0000" + (it.cloud ?: "")) } })
        .put(r ?: "").put(l ?: "").put(col).put(links).toString()

    private fun dirty() = snapshotOf(contacts, right, left, color, openLinks) != snapshotOf(savedContacts, savedRight, savedLeft, savedColor, savedOpenLinks) ||
        extras() != saved

    fun changed() {
        if (::saveBtn.isInitialized) saveBtn.isEnabled = dirty()
    }

    // ---------------------------------------------------- arayüz
    fun tv(text: String, size: Float = 15f, bold: Boolean = false) = TextView(this).apply {
        this.text = text
        textSize = size
        if (bold) setTypeface(typeface, Typeface.BOLD)
        setPadding(0, (8 * dp).toInt(), 0, (2 * dp).toInt())
    }

    /** Bölüm başlığı: TalkBack başlıktan başlığa atlayabilsin. */
    private fun head(text: String, size: Float = 14f) = tv(text, size, true).apply { isAccessibilityHeading = true }

    /** Yazı bu alanın adıdır: TalkBack alana gelince onu da okur. */
    private fun <T : TextView> T.names(v: View): T {
        if (v.id == View.NO_ID) v.id = View.generateViewId()
        labelFor = v.id
        return this
    }

    /** Seçilen şey yalnızca renkle/kalınlıkla belli: TalkBack'e "seçenek, işaretli" diye bildirilir. */
    private fun asChoice(v: View, name: String, hold: String? = null) {
        v.contentDescription = name
        v.accessibilityDelegate = object : View.AccessibilityDelegate() {
            override fun onInitializeAccessibilityNodeInfo(host: View, info: AccessibilityNodeInfo) {
                super.onInitializeAccessibilityNodeInfo(host, info)
                info.className = RadioButton::class.java.name
                info.isCheckable = true
                info.isChecked = host.isSelected
                info.isSelected = false                        // "seçili" ve "işaretli" iki kez okunmasın
                if (hold != null) info.addAction(
                    AccessibilityNodeInfo.AccessibilityAction(AccessibilityNodeInfo.ACTION_LONG_CLICK, hold))
            }
        }
    }

    fun btn(text: String, onClick: () -> Unit) = Button(this).apply {
        this.text = text
        isAllCaps = false
        setOnClickListener { onClick() }
    }

    private fun row(vararg views: View) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        views.forEach { addView(it) }
    }

    fun grow(v: View) = v.apply {
        layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
    }

    fun card(title: String, sub: String? = null): LinearLayout {
        val c = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = (14 * dp).toInt()
            setPadding(p, (10 * dp).toInt(), p, (12 * dp).toInt())
            background = GradientDrawable().apply {
                setColor(0xFFFFFFFF.toInt()); cornerRadius = 14 * dp; setStroke((1 * dp).toInt(), 0xFFE3DCD3.toInt())
            }
        }
        c.addView(head(title, 17f).apply { setTextColor(0xFF2B2B2B.toInt()) })
        if (sub != null) c.addView(tv(sub, 12f).apply { setTextColor(0xFF8A8178.toInt()); setPadding(0, 0, 0, (4 * dp).toInt()) })
        return c
    }

    private fun addCard(col: LinearLayout, c: View) {
        col.addView(c, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = (12 * dp).toInt() })
    }

    private fun accentBtn(text: String, onClick: () -> Unit) = btn(text, onClick).apply {
        setTextColor(0xFFFFFFFF.toInt())
        background = GradientDrawable().apply { setColor(0xFFD97757.toInt()); cornerRadius = 10 * dp }
        val p = (16 * dp).toInt()
        setPadding(p, 0, p, 0)
    }

    private fun buildUi(): View {
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = (14 * dp).toInt()
            setPadding(p, p, p, (24 * dp).toInt())
            setBackgroundColor(PAGE)
        }
        headPreview = SpritePreview(this).apply { importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
        col.addView(row(headPreview.also { it.layoutParams = LinearLayout.LayoutParams((52 * dp).toInt(), (52 * dp).toInt()) },
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding((10 * dp).toInt(), 0, 0, 0)
                addView(tv("Ağ Maskotu", 22f, true).apply { setPadding(0, 0, 0, 0) })
                addView(tv("sürüm ${Ver.APP} · çift dokun: ayarlar", 12f).apply { setTextColor(0xFF8A8178.toInt()); setPadding(0, 0, 0, 0) })
            }))

        permBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(permBox)

        // --- mesaj
        val mc = card("Mesaj gönder", "Maskotun zarfı alır, roketle arkadaşına uçar, mesajı onun ekranında söyler ve geri gelir.")
        msgCard = mc
        toSpin = Spinner(this)
        mc.addView(row(tv("Kime   ").names(toSpin), grow(toSpin)))
        msgEdit = EditText(this).apply {
            hint = "Mesajın…"; minLines = 2; maxLines = 5
            filters = arrayOf(android.text.InputFilter.LengthFilter(MSG_MAX))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }
        mc.addView(msgEdit)
        msgStatus = tv("", 12f).apply {
            setTextColor(0xFF8A8178.toInt()); accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        mc.addView(row(grow(msgStatus), accentBtn("Gönder ➤") { sendMessage() }))
        mc.addView(row(grow(head("Son mesajlar")), btn("Geçmişi temizle") { clearLog() }.apply {
            setBackgroundColor(0); setTextColor(0xFF3D7FD9.toInt())
        }))
        msgLogBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        mc.addView(msgLogBox)
        addCard(col, mc)

        // --- kişiler
        val kc = card("Kişiler")
        kc.addView(tv("Adresim", 12f).apply { setTextColor(0xFF8A8178.toInt()) })
        addrText = tv("", 16f, true).apply { typeface = Typeface.MONOSPACE }
        kc.addView(row(grow(addrText), btn("Kopyala") { copyAddr() }.apply { contentDescription = "Adresimi kopyala" }))
        kc.addView(tv("Aynı ağdakiler seni bu adresle ekler. Farklı ağdaysanız kodla eşleşin.", 12f).apply {
            setTextColor(0xFF8A8178.toInt()) })
        cloudText = tv("", 12f)
        kc.addView(row(grow(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(tv("İnternetten eşleş", 15f, true)); addView(cloudText)
        }), btn("Kod oluştur") { createCode() }, btn("Kod gir") { enterCode() }))
        contactsBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        kc.addView(contactsBox)
        kc.addView(btn("Kişi ekle") { contactForm(null) })
        leftSpin = Spinner(this)
        rightSpin = Spinner(this)
        kc.addView(row(tv("◀ Sola atınca   ").names(leftSpin), grow(leftSpin)))
        kc.addView(row(tv("Sağa atınca ▶   ").names(rightSpin), grow(rightSpin)))
        val listener = { isLeft: Boolean ->
            object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(p: AdapterView<*>?, v: View?, pos: Int, id: Long) {
                    val n = p?.getItemAtPosition(pos) as? String ?: return
                    val value = if (n == NOBODY) null else n
                    if (isLeft) left = value else right = value
                    changed()
                }
                override fun onNothingSelected(p: AdapterView<*>?) {}
            }
        }
        leftSpin.onItemSelectedListener = listener(true)
        rightSpin.onItemSelectedListener = listener(false)
        addCard(col, kc)

        // --- görünüm
        val gc = card("Görünüm", "Renk, aksesuar ve ad arkadaşının ekranında da görünür.")
        preview = SpritePreview(this)
        gc.addView(preview, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, (110 * dp).toInt()))
        gc.addView(head("Renk"))
        val sw = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        swatches.clear()
        PALETTES.forEach { (key, pal) -> sw.addView(swatch(pal.body, false) { color = key; lookChanged() }.also { swatches[key] = it; asChoice(it, "Renk: ${pal.label}") }) }
        sw.addView(swatch(0xFFFFFFFF.toInt(), true) { customColor() }.also { it.contentDescription = "Yeni özel renk"; it.accessibilityDelegate = AS_BUTTON })
        gc.addView(sw)
        customBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        gc.addView(customBox)
        renderColors()
        gc.addView(head("Boyut (bu telefondaki maskotlar)"))
        sizeBtns.clear()
        gc.addView(LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            SIZES.forEach { (key, v) ->
                addView(btn(v.first) { size = key; lookChanged() }.also { sizeBtns[key] = it; asChoice(it, "Boyut: ${v.first}") },
                    LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            }
        })
        gc.addView(head("Aksesuar"))
        hatBtns.clear()
        HATS.entries.chunked(3).forEach { chunk ->
            val r = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            chunk.forEach { (key, h) ->
                r.addView(btn(h.label) { hat = key; lookChanged() }.also { hatBtns[key] = it; asChoice(it, "Aksesuar: ${h.label}") },
                    LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            }
            repeat(3 - chunk.size) { r.addView(Space(this), LinearLayout.LayoutParams(0, 1, 1f)) }
            gc.addView(r)
        }
        val nameHead = head("Adı")
        gc.addView(nameHead)
        nameEdit = EditText(this).apply {
            hint = "ör. Pıtırcık"; setSingleLine(); setText(mname)
            filters = arrayOf(android.text.InputFilter.LengthFilter(NAME_MAX))
            addTextChangedListener(object : android.text.TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun afterTextChanged(s: android.text.Editable?) { mname = s.toString().trim(); lookChanged() }
            })
        }
        nameHead.names(nameEdit)
        gc.addView(nameEdit)
        addCard(col, gc)

        // --- genel
        val ec = card("Genel")
        ec.addView(android.widget.CheckBox(this).apply {
            text = "Sesler (kısa, kısık)"
            isChecked = sounds
            setOnCheckedChangeListener { _, v -> sounds = v; changed() }
        })
        ec.addView(android.widget.CheckBox(this).apply {
            text = "Telefon açılınca başlat"
            isChecked = autostart
            setOnCheckedChangeListener { _, v -> autostart = v; changed() }
        })
        ec.addView(android.widget.CheckBox(this).apply {
            text = "Gelen bağlantıları tarayıcıda hemen aç"
            isChecked = openLinks
            setOnCheckedChangeListener { _, v -> openLinks = v; changed() }
        })
        ec.addView(head("Dosya"))
        filesText = tv("", 14f)
        ec.addView(filesText)
        giveBackBtn = btn("Geri ver") { giveBack() }
        sendBtn = btn("Gönder…") { chooseReceiver() }
        ec.addView(row(grow(btn("Dosya ver…") { pickFiles() }), grow(sendBtn), grow(giveBackBtn)))
        ec.addView(tv("\"Gönder…\" ya da maskota basılı tutmak: sağa/sola atanmamış arkadaşına da gider.", 12f).apply {
            setTextColor(0xFF8A8178.toInt()) })
        ec.addView(tv("Başka uygulamada Paylaş > \"Maskota yedir\" ile dosya, yazı ya da bağlantı verebilirsin.", 12f).apply {
            setTextColor(0xFF8A8178.toInt()) })
        ec.addView(btn("Güncellemeleri denetle") { checkUpdate(manual = true) })
        addCard(col, ec)
        addCard(col, inboxCard.build())
        addCard(col, extraCard.build())

        saveBtn = accentBtn("Kaydet") { save() }
        val closeBtn = btn("Maskotu kapat") { exitFlow() }.apply { setTextColor(0xFFB00020.toInt()) }
        col.addView(Space(this).apply { minimumHeight = (16 * dp).toInt() })
        col.addView(row(closeBtn, grow(Space(this)), btn("İptal") { cancel() }, saveBtn))

        refreshSpinners()
        lookChanged()
        renderMessages()
        changed()
        return ScrollView(this).apply {
            addView(col); scroller = this; setBackgroundColor(PAGE); clipToPadding = false
            setOnApplyWindowInsetsListener { v, ins ->
                val b = ins.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                v.setPadding(b.left, b.top, b.right, b.bottom)
                // klavye açılınca yazılan kutu altında kalmasın
                if (ins.isVisible(WindowInsets.Type.ime())) v.post {
                    v.findFocus()?.let { f -> f.requestRectangleOnScreen(android.graphics.Rect(0, 0, f.width, f.height)) }
                }
                WindowInsets.CONSUMED
            }
        }
    }

    private fun swatch(fill: Int, plus: Boolean, onClick: () -> Unit) = TextView(this).apply {
        val sz = (38 * dp).toInt()
        layoutParams = LinearLayout.LayoutParams(sz, sz).apply { rightMargin = (8 * dp).toInt(); topMargin = (4 * dp).toInt() }
        gravity = Gravity.CENTER
        text = if (plus) "+" else ""
        textSize = 18f
        setTextColor(0xFF8A8178.toInt())
        background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(fill); setStroke((1 * dp).toInt(), 0xFFE3DCD3.toInt()) }
        setOnClickListener { onClick() }
    }

    /** Renk/aksesuar/ad değişti: maskotta ve önizlemede hemen görünür (İptal edilirse geri döner). */
    private fun lookChanged() {
        AppState.service?.previewLook(color, hat)
        for ((key, v) in swatches + customSwatches) {
            v.isSelected = key == color
            (v.background as GradientDrawable).setStroke(((if (key == color) 3 else 1) * dp).toInt(),
                if (key == color) 0xFF2B2B2B.toInt() else 0xFFE3DCD3.toInt())   // seçili: koyu halka
        }
        AppState.service?.applySize(size)
        for ((b, on) in hatBtns.map { it.value to (it.key == hat) } + sizeBtns.map { it.value to (it.key == size) }) {
            b.isSelected = on
            b.setTypeface(null, if (on) Typeface.BOLD else Typeface.NORMAL)
            b.setTextColor(if (on) 0xFFB85C3E.toInt() else 0xFF2B2B2B.toInt())
        }
        preview.set(color, hat, mname.ifEmpty { "(adsız)" })
        preview.contentDescription = "Maskotun önizlemesi: ${mname.ifEmpty { "adsız" }}, renk " +
            "${PALETTES[color]?.label ?: color}, aksesuar ${HATS[hat]?.label ?: "yok"}"
        headPreview.set(color, hat, null)
        changed()
    }

    /** Kaydedilmiş özel renkler: dokununca seçilir, basılı tutunca (onayla) silinir. */
    private fun renderColors() {
        customBox.removeAllViews()
        customSwatches.clear()
        colors.chunked(6).forEach { chunk ->
            val r = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            chunk.forEach { c ->
                r.addView(swatch(paletteOf(c).body, false) { color = c; lookChanged() }.also {
                    asChoice(it, "Özel renk $c", hold = "sil")
                    it.setOnLongClickListener { deleteColor(c); true }
                    customSwatches[c] = it
                })
            }
            customBox.addView(r)
        }
        if (colors.isNotEmpty()) customBox.addView(tv("Silmek için özel renge basılı tut.", 12f).apply {
            setTextColor(0xFF8A8178.toInt()) })
    }

    private fun addColor(c: String) {
        if (c !in colors) { colors = colors + c; renderColors() }
        color = c
        lookChanged()
    }

    private fun deleteColor(c: String) = confirm("Özel renk $c silinsin mi?", "Sil", "Vazgeç") {
        colors = colors - c
        if (color == c) color = DEFAULT_COLOR
        renderColors()
        lookChanged()
    }

    /** Serbest renk: üç kaydırıcıyla (kırmızı, yeşil, mavi). */
    private fun customColor() {
        if (colors.size >= CUSTOM_COLORS_MAX) {
            Toast.makeText(this, "En çok $CUSTOM_COLORS_MAX özel renk saklanır; birine basılı tutup sil.", Toast.LENGTH_LONG).show()
            return
        }
        val start = paletteOf(color).body
        val vals = intArrayOf((start shr 16) and 255, (start shr 8) and 255, start and 255)
        val pv = SpritePreview(this)
        fun hex() = "#%02x%02x%02x".format(vals[0], vals[1], vals[2])
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = (20 * dp).toInt()
            setPadding(p, (8 * dp).toInt(), p, 0)
            addView(pv, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, (110 * dp).toInt()))
            listOf("Kırmızı", "Yeşil", "Mavi").forEachIndexed { i, label ->
                addView(tv(label, 13f))
                addView(android.widget.SeekBar(this@MainActivity).apply {
                    max = 255; progress = vals[i]; contentDescription = label
                    setOnSeekBarChangeListener(object : android.widget.SeekBar.OnSeekBarChangeListener {
                        override fun onProgressChanged(sb: android.widget.SeekBar?, v: Int, user: Boolean) {
                            vals[i] = v; pv.set(hex(), hat, null)
                        }
                        override fun onStartTrackingTouch(sb: android.widget.SeekBar?) {}
                        override fun onStopTrackingTouch(sb: android.widget.SeekBar?) {}
                    })
                })
            }
        }
        pv.set(hex(), hat, null)
        val hex0 = hex()
        val d = AlertDialog.Builder(this).setTitle("Maskotun rengi").setView(ScrollView(this).apply { addView(box) })
            .setPositiveButton("Seç") { _, _ -> addColor(hex()) }
            .setNegativeButton("Vazgeç", null)
            .create()
        guardDialog(d) { hex() != hex0 }
        d.show()
    }

    /** İptal, geri tuşu ve dışarı dokunma: girilen bir şey varsa önce "Kaydetmeden çıkılsın mı?" sorar.
     *  Tamam düğmesinin işi `ok` ile verilirse pencere kendiliğinden kapanmaz (hatalı girişte açık kalır). */
    @SuppressLint("GestureBackNavigation")                     // KEYCODE_BACK yalnız Android 12 ve öncesinde
    private fun guardDialog(d: AlertDialog, ok: ((View) -> Unit)? = null, changed: () -> Boolean) {
        val cancel = {
            if (changed()) confirm("Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç") { d.dismiss() } else d.dismiss()
        }
        d.setCancelable(false)
        d.setOnShowListener {
            if (ok != null) d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(ok)
            d.getButton(AlertDialog.BUTTON_NEGATIVE).setOnClickListener { cancel() }
            if (Build.VERSION.SDK_INT >= 33) {
                d.onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { cancel() }
            }
        }
        if (Build.VERSION.SDK_INT < 33) d.setOnKeyListener { _, code, ev ->
            if (code == KeyEvent.KEYCODE_BACK) { if (ev.action == KeyEvent.ACTION_UP) cancel(); true } else false
        }
    }

    // ---------------------------------------------------- mesaj
    private fun refreshTo() {
        val names = cfg.contacts.map { it.name }               // mesaj sadece kayıtlı kişilere
        val cur = (toSpin.selectedItem as? String) ?: replyTo ?: cfg.right ?: cfg.left
        toSpin.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item,
            names.ifEmpty { listOf("(önce bir kişi ekle)") })
        val pick = replyTo?.takeIf { it in names } ?: cur
        toSpin.setSelection(maxOf(0, names.indexOf(pick)), false)
        replyTo = null
    }

    private fun sendMessage() {
        val text = msgEdit.text.toString().trim()
        val name = toSpin.selectedItem as? String
        val svc = service()
        when {
            svc == null -> status("Maskot çalışmıyor", true)
            cfg.contactByName(name) == null -> status("Önce bir kişi ekle (ve kaydet).", true)
            text.isEmpty() -> status("Önce bir şey yaz.", true)
            svc.own.mine().isNotEmpty() && !svc.own.away -> confirm(
                "Maskotunun ağzında ${svc.own.mine().size} dosya var; mesajla birlikte onlar da $name kişisine gidecek. " +
                    "Gönderilsin mi?", "Birlikte gönder", "Vazgeç") { doSend(svc, name!!, text) }
            else -> doSend(svc, name!!, text)
        }
    }

    private fun doSend(svc: MascotService, name: String, text: String) {
        val err = svc.sendMessage(name, text)
        if (err != null) { status(err, true); return }
        msgEdit.setText("")
        status("Maskotun mesajı $name kişisine götürüyor…", false)
        finish()                                               // uçuşu görebilsin
    }

    private fun status(t: String, bad: Boolean) {
        msgStatus.text = t
        msgStatus.setTextColor(if (bad) 0xFFB00020.toInt() else 0xFF8A8178.toInt())
    }

    private fun renderMessages() {
        msgLogBox.removeAllViews()
        if (cfg.msgLog.isEmpty()) msgLogBox.addView(tv("Henüz mesaj yok.", 13f).apply { setTextColor(0xFF8A8178.toInt()) })
        val fmt = java.text.SimpleDateFormat("dd.MM HH:mm", java.util.Locale.getDefault())
        for (e in cfg.msgLog.takeLast(15)) {
            val out = e.optString("dir") == "out"
            val okv = if (e.isNull("ok")) null else e.optBoolean("ok")
            val held = e.has("held") && okv == null
            val waits = held && !e.optBoolean("lost") && System.currentTimeMillis() / 1000 - e.optLong("t") < 26 * 3600
            val meta = (if (out) "Sen → ${e.optString("who")}" else e.optString("who")) + "  ·  " +
                fmt.format(java.util.Date(e.optLong("t") * 1000)) +
                (if (out) "  ·  " + (if (e.optBoolean("seen")) "✓✓ görüldü" else if (e.optBoolean("back")) "geri alındı" else when (okv) {
                    true -> "✓ iletildi"; false -> "✗ gitmedi"; else -> if (waits) "⏳ açılınca iletilecek" else if (held) "sonucu bilinmiyor" else "gidiyor…" }) +
                    (REACTIONS[e.optString("react")]?.let { "  " + it.text } ?: "") else "")
            val g = if (out) Gravity.END else Gravity.START
            msgLogBox.addView(tv(meta, 11f).apply { gravity = g; setTextColor(0xFF8A8178.toInt()) },
                LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            msgLogBox.addView(tv("", 14f).apply {
                text = linkify(e.optString("text")) { openUrl(it) }            // bağlantılar tıklanabilir
                movementMethod = LinkMovementMethod.getInstance()
                gravity = g; setTextColor(if (out) 0xFFB85C3E.toInt() else 0xFF2B2B2B.toInt()); setPadding(0, 0, 0, (6 * dp).toInt())
            }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            if (out && waits) msgLogBox.addView(tv("Geri al", 13f).apply {
                gravity = g; setTextColor(0xFFB85C3E.toInt()); paintFlags = paintFlags or android.graphics.Paint.UNDERLINE_TEXT_FLAG
                setPadding(0, (6 * dp).toInt(), 0, (12 * dp).toInt()); setOnClickListener { takeBack(e) }
            }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        }
    }

    /** Arkadaşın posta kutusunda bekleyen mesajı geri al (onayla). */
    private fun takeBack(e: JSONObject) {
        val text = e.optString("text")
        confirm("${e.optString("who")} için bekleyen mesaj silinsin mi?\n\n“${text.take(120)}${if (text.length > 120) "…" else ""}”", "Sil", "Vazgeç") {
            val s = service() ?: run { Toast.makeText(this, "Önce maskotu başlat", Toast.LENGTH_SHORT).show(); return@confirm }
            s.cloud.takeBack(e.optString("held")) { why ->
                if (why == null) e.put("ok", false).put("back", true)
                else if (why.isEmpty()) e.put("lost", true)          // sunucuda yok: alındı mı, süresi mi doldu, bilinmiyor
                cfg.save(); renderMessages()
                Toast.makeText(this, if (why == null) "Mesaj geri alındı" else "Geri alınamadı: ${why.ifEmpty { "mesaj artık beklemiyor" }}", Toast.LENGTH_SHORT).show()
            }
        }
    }

    private fun openUrl(url: String) {
        try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
        catch (_: Exception) { Toast.makeText(this, "Bağlantıyı açacak uygulama yok", Toast.LENGTH_SHORT).show() }
    }

    private fun clearLog() {
        val old = cfg.msgLog.toList()
        if (old.isEmpty()) return
        confirm("${old.size} mesajlık geçmiş silinsin mi?\nBu geri alınamaz.", "Sil", "Vazgeç") {
            cfg.msgLog.removeAll { e -> old.any { it === e } }        // soru açıkken gelen mesaj kalır: silinmesi sorulmadı
            cfg.save(); renderMessages()
        }
    }

    override fun messagesChanged() = renderMessages()
    override fun inboxChanged() = inboxCard.refresh()
    override fun extrasChanged() = extraCard.refresh()

    override fun messageBounced(name: String, text: String) {
        AppState.bouncedDraft = null
        if (msgEdit.text.isNotBlank()) {                        // kutuda başka yazı var: üstüne yazma
            status("$name kişisine mesaj gitmedi; metni aşağıdaki geçmişte.", true)
            return
        }
        msgEdit.setText(text)                                   // mesaj kaybolmasın
        replyTo = name; refreshTo()
        status("Mesaj $name kişisine gitmedi; yazdığın kutuda duruyor.", true)
    }

    private fun refreshSpinners() {
        val names = listOf(NOBODY) + contacts.map { it.name }
        for ((sp, cur) in listOf(leftSpin to left, rightSpin to right)) {
            sp.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, names)
            sp.setSelection(maxOf(0, names.indexOf(cur ?: NOBODY)), false)
        }
    }

    private fun renderContacts() {
        contactsBox.removeAllViews()
        if (contacts.isEmpty()) contactsBox.addView(tv("Henüz kimse yok. Arkadaşını ekle.", 13f))
        val svc = service()
        val net = svc?.net
        val cloud = svc?.cloud
        val state = if (cloud?.connected == true) "(sunucuya bağlı)" else "(sunucuya bağlanılıyor…)"
        if (::cloudText.isInitialized && cloudText.text.toString() != state) cloudText.text = state
        for (c in contacts) {
            if (c.cloud != null) {
                val where = if (cloud?.online?.get(c.cloud) == true)
                    "çevrimiçi" + (if (cloud.lan[c.cloud] != null) ", aynı ağda" else "") else "çevrimdışı"
                val t = tv("${c.name} — internet ($where)", 14f)
                contactsBox.addView(row(grow(t), *contactBtns(c)))
                continue
            }
            val ver = parseAddr(c.addr)?.let { net?.peerVersion?.get(it) }
            val t = tv("${c.name} — ${c.addr}" + (ver?.let { "  (sürüm $it)" } ?: ""), 14f)
            contactsBox.addView(row(grow(t), *contactBtns(c)))
        }
    }

    private fun contactBtns(c: Contact) = arrayOf<View>(
        btn("Düzenle") { contactForm(c) }.apply { contentDescription = "${c.name} kişisini düzenle" },
        btn("Sil") { deleteContact(c) }.apply { contentDescription = "${c.name} kişisini sil" })

    private fun refreshPermission() {
        permBox.removeAllViews()
        if (!Settings.canDrawOverlays(this)) {
            permBox.addView(tv("Maskotun ekranda gezebilmesi için \"Diğer uygulamaların üzerinde göster\" izni gerekli.", 14f))
            permBox.addView(btn("İzin ver") {
                startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
            })
        }
    }

    private fun ensureRunning() {
        if (!Settings.canDrawOverlays(this)) return
        if (Build.VERSION.SDK_INT >= 33 && !askedNotif &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            askedNotif = true
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 3)
        }
        if (AppState.service == null) startForegroundService(Intent(this, MascotService::class.java))
    }

    private fun localIps(): List<String> = try {
        NetworkInterface.getNetworkInterfaces()?.toList().orEmpty()
            .filter { it.isUp && !it.isLoopback }
            .sortedBy { if (it.name.startsWith("wlan")) 0 else 1 }      // önce Wi-Fi
            .flatMap { ni -> ni.inetAddresses.toList().filterIsInstance<Inet4Address>().mapNotNull { it.hostAddress } }
    } catch (_: Exception) {
        emptyList()
    }

    private fun refreshAddr() {
        val ips = localIps()
        addrText.text = if (ips.isEmpty()) "Ağ bağlantısı yok" else ips.joinToString("\n") { "$it:${cfg.port}" }
    }

    private fun copyAddr() {
        val ip = localIps().firstOrNull() ?: return
        getSystemService(ClipboardManager::class.java)
            .setPrimaryClip(ClipData.newPlainText("adres", "$ip:${cfg.port}"))
        Toast.makeText(this, "Kopyalandı: $ip:${cfg.port}", Toast.LENGTH_SHORT).show()
    }

    private fun refreshFiles() {
        val svc = AppState.service
        val files = if (svc != null && svc.isNetReady()) svc.own.files.map { it.second } else emptyList()
        filesText.text = if (files.isEmpty()) "Maskotun ağzında dosya yok."
                         else "Ağzındaki dosyalar: " + files.joinToString(", ")
        giveBackBtn.isEnabled = files.isNotEmpty()
        sendBtn.isEnabled = files.isNotEmpty()
    }

    /** Ağzındaki dosyalar kime gitsin? Sağa/sola atanmamış kişiler de listede. */
    private fun chooseReceiver() {
        val svc = service() ?: run { Toast.makeText(this, "Maskot çalışmıyor", Toast.LENGTH_SHORT).show(); return }
        val list = cfg.contacts.toList()                       // yalnızca kaydedilmiş kişiler
        val n = svc.own.files.size
        if (list.isEmpty() || n == 0) {
            Toast.makeText(this, if (n == 0) "Önce maskota bir dosya ver" else "Önce bir kişi ekle (ve kaydet)", Toast.LENGTH_LONG).show()
            return
        }
        AlertDialog.Builder(this)
            .setTitle(if (n == 1) "Dosyayı kime götüreyim?" else "$n dosyayı kime götüreyim?")
            .setItems(list.map { it.name + if (svc.contactOnline(it) == false) "  (çevrimdışı)" else "" }.toTypedArray()) { _, i ->
                val err = svc.sendFiles(list[i].name)
                if (err != null) Toast.makeText(this, err, Toast.LENGTH_LONG).show()
                else if (!dirty() && msgEdit.text.isBlank()) finish()      // uçuşu görebilsin
                refreshFiles()
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    private fun giveBack() {
        val svc = service() ?: return
        val n = svc.own.mine().size
        val lost = FileUtil.lostNames(svc.own.mine())
        if (n == 0) { Toast.makeText(this, "Arkadaşından gelen dosyalar birazdan teslim edilecek", Toast.LENGTH_SHORT).show(); return }
        confirm("Maskotun ağzındaki $n dosya çıkarılsın mı?\n\n" + (if (lost.isEmpty()) "" else "Yalnızca maskotta durduğu için silinecek: $lost\n") +
            (if (svc.own.mine().all { it.first.path in FileUtil.onlyHere }) "" else "Kendi uygulamasında duran dosyaların yerinde kalır."), if (lost.isEmpty()) "Çıkar" else "Sil", "Vazgeç") {
            svc.giveBack()?.let { why -> Toast.makeText(this, why, Toast.LENGTH_LONG).show() }
            refreshFiles()
        }
    }

    // ---------------------------------------------------- kişiler
    fun confirm(msg: String, yes: String, no: String, onYes: () -> Unit) {
        AlertDialog.Builder(this).setMessage(msg)
            .setPositiveButton(yes) { _, _ -> onYes() }
            .setNegativeButton(no, null)
            .show()
    }

    private fun contactForm(c: Contact?) {
        val name0 = c?.name ?: ""
        val addr0 = c?.addr ?: ""
        val isCloud = c?.cloud != null                 // internet kişisi: sadece adı değişir
        val ne = EditText(this).apply { hint = "Ad"; setText(name0); setSingleLine() }
        val ae = EditText(this).apply {
            hint = "Adres: 192.168.1.20 veya 100.64.0.2:5050"
            setText(addr0); setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        }
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = (20 * dp).toInt()
            setPadding(p, (8 * dp).toInt(), p, 0)
            addView(ne)
            if (isCloud) addView(tv("Bağlantı: internet (kodla eşleşti)", 13f)) else addView(ae)
        }
        val d = AlertDialog.Builder(this)
            .setTitle(if (c == null) "Kişi ekle" else "Kişiyi düzenle")
            .setView(box)
            .setPositiveButton("Tamam", null)
            .setNegativeButton("İptal", null)
            .create()
        guardDialog(d, ok = {
            val n = ne.text.toString().trim()
            val a = ae.text.toString().trim()
            if (n.isEmpty()) { ne.error = "Ad boş olamaz"; return@guardDialog }
            if (n == NOBODY) { ne.error = "Bu ad kullanılamaz"; return@guardDialog }
            if (!isCloud && !validAddr(a)) { ae.error = "Adres geçersiz"; return@guardDialog }
            if (n != name0 && contacts.any { it.name == n }) { ne.error = "Bu adla bir kişi var"; return@guardDialog }
            if (c == null) contacts.add(Contact(n, a)) else {
                if (left == c.name) left = n              // ad değiştiyse sağ/sol seçimini taşı
                if (right == c.name) right = n
                c.name = n
                if (!isCloud) c.addr = a
            }
            d.dismiss()
            refreshSpinners(); renderContacts(); changed()
        }) { ne.text.toString().trim() != name0 || (!isCloud && ae.text.toString().trim() != addr0) }
        d.show()
    }

    private fun deleteContact(c: Contact) {
        val text = if (c.cloud != null)
            "\"${c.name}\" (internet) kişilerden silinsin mi?\nKaydedince eşleşme iki taraftan da kalkar; " +
                "yeniden eklemek için yeni kod gerekir."
        else "\"${c.name}\" (${c.addr}) kişilerden silinsin mi?\nBu kişiden artık maskot ve dosya kabul edilmez."
        confirm(text, "Sil", "Vazgeç") {
            contacts.remove(c)
            if (left == c.name) left = null
            if (right == c.name) right = null
            refreshSpinners(); renderContacts(); changed()
        }
    }

    // ---------------------------------------------------- dosya seçme
    private fun pickFiles() {
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        @Suppress("DEPRECATION")
        startActivityForResult(i, REQ_PICK)
    }

    @Deprecated("startActivityForResult")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQ_PICK || resultCode != RESULT_OK || data == null) return
        val uris = mutableListOf<Uri>()
        data.clipData?.let { c -> for (n in 0 until c.itemCount) c.getItemAt(n).uri?.let { uris.add(it) } }
        if (uris.isEmpty()) data.data?.let { uris.add(it) }
        val app = applicationContext
        thread {
            val files = FileUtil.copyUris(app, uris)
            runOnUiThread {
                Feeder.feed(app, files)
                window.decorView.postDelayed({ refreshFiles() }, 1200)
            }
        }
    }

    // ---------------------------------------------------- kaydet / iptal / çıkış
    private fun save() {
        val kept = contacts.mapNotNull { it.cloud }.toSet()
        val removed = cfg.contacts.mapNotNull { it.cloud }.filter { it !in kept }
        cfg.contacts = contacts.map { it.copy() }
        cfg.right = right
        cfg.left = left
        cfg.color = color
        cfg.colors = colors
        cfg.openLinks = openLinks
        extraCard.save(hat, cfg.hat)
        cfg.hat = hat
        cfg.name = mname
        cfg.size = size
        cfg.sounds = sounds
        cfg.autostart = autostart
        val written = cfg.save()
        AppState.service?.applyConfig()
        if (removed.isNotEmpty()) {
            val svc = service()
            if (svc != null) svc.unpair(removed)
            else { cfg.unpairTodo.addAll(removed.filter { it !in cfg.unpairTodo }); cfg.save() }   // açılınca bildirilir
        }
        markSaved()
        changed()
        Toast.makeText(this, if (written) "Kaydedildi" else "Ayarlar yazılamadı, telefonda yer kalmamış olabilir; yeniden denenecek",
            if (written) Toast.LENGTH_SHORT else Toast.LENGTH_LONG).show()
        finish()
    }

    private fun discard() {
        AppState.service?.applySize(cfg.size)
        AppState.service?.previewLook(cfg.color, cfg.hat)   // renk/aksesuar önizlemesini geri al
        loadWorking()
        setContentView(buildUi())                     // ekran da kaydedilmiş hâline dönsün
        refreshPermission(); refreshAddr(); renderContacts(); refreshFiles(); refreshTo()
    }

    /** Yazılıp gönderilmemiş mesaj varsa önce sor. */
    private fun draftGuard(then: () -> Unit) {
        if (::msgEdit.isInitialized && msgEdit.text.isNotBlank())
            confirm("Yazdığın mesaj gönderilmedi. Yine de kapatılsın mı?", "Kapat", "Vazgeç") { msgEdit.setText(""); then() }
        else then()
    }

    private fun cancel() = draftGuard { cancel0() }

    private fun cancel0() {
        if (dirty()) confirm("Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç") { discard(); finish() }
        else finish()
    }

    /** Geri tuşu, "Maskotu kapat" ve bildirimdeki "Kapat": önce kaydedilmemiş değişiklik, sonra çıkış onayı. */
    private fun exitFlow() = draftGuard { exitFlow0() }

    private fun exitFlow0(tourOk: Boolean = false, leftOk: Boolean = false) {
        val left = QuickActivity.left.joinToString("\n\n") { (who, text) -> "$who: ${text.take(200)}" }
        val tour = AppState.service?.takeIf { it.isNetReady() }?.extras?.tour
        if (tour != null && !tourOk) confirm("Maskotun daha şu kişilere uğramadı: ${tour.left()}.\n\nYine de çıkılsın mı?",
            "Çık", "Vazgeç") { exitFlow0(true, leftOk) }
        else if (left.isNotEmpty() && !leftOk) confirm("Hızlı mesaj kutusunda gönderilmemiş yazın var:\n\n$left\n\nYine de çıkılsın mı?",
            "Çık", "Vazgeç") { exitFlow0(tourOk, true) }
        else if (dirty()) confirm("Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç") { discard(); askExit() }
        else askExit()
    }

    private fun askExit() {
        AlertDialog.Builder(this)
            .setTitle("Çıkış")
            .setMessage("Programdan çıkmak istiyor musunuz?\n\nÇıkarsan maskot kapanır; arkadaşlarından maskot ve dosya gelmez." +
                FileUtil.lostNames(AppState.service?.takeIf { it.isNetReady() }?.own?.mine().orEmpty()).let {
                    if (it.isEmpty()) "" else "\n\nMaskotun ağzında duran, gönderilmemiş dosya silinir: $it" })
            .setPositiveButton("Çık") { _, _ ->
                QuickActivity.left.clear()                     // sorulmuştu; "Vazgeç" denirse yazı yerinde kalır
                stopService(Intent(this, MascotService::class.java))
                finishAndRemoveTask()
            }
            .setNegativeButton("Vazgeç", null)
            .setNeutralButton("Arka planda çalışsın") { _, _ -> finish() }
            .show()
    }
}
