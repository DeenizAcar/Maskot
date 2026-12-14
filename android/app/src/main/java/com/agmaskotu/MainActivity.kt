package com.agmaskotu

import android.Manifest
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
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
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

    private lateinit var permBox: LinearLayout
    private lateinit var addrText: TextView
    private lateinit var cloudText: TextView
    private lateinit var contactsBox: LinearLayout
    private lateinit var leftSpin: Spinner
    private lateinit var rightSpin: Spinner
    private lateinit var filesText: TextView
    private lateinit var giveBackBtn: Button
    private lateinit var saveBtn: Button
    private var askedNotif = false
    private val dp get() = resources.displayMetrics.density

    companion object {
        const val NOBODY = "(kimse)"
        const val REQ_PICK = 7
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        cfg = AppState.config(this)
        loadWorking()
        setContentView(buildUi())
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
                exitFlow()
            }
        }
        if (intent?.getBooleanExtra("ask_exit", false) == true) exitFlow()
        else if (intent?.getBooleanExtra("check_update", false) == true) checkUpdate(manual = true)
    }

    @Deprecated("Android 12 ve öncesi için")
    override fun onBackPressed() = exitFlow()

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.getBooleanExtra("ask_exit", false)) exitFlow()
        else if (intent.getBooleanExtra("check_update", false)) checkUpdate(manual = true)
    }

    // ---------------------------------------------------- güncelleme
    private fun checkUpdate(manual: Boolean) {
        Updater.cancelNotification(this)
        if (manual) Toast.makeText(this, "Güncellemeler denetleniyor…", Toast.LENGTH_SHORT).show()
        Updater.check(this) { info, err ->
            if (isFinishing || isDestroyed) return@check
            when {
                err != null -> if (manual) Toast.makeText(this, "GitHub'a ulaşılamadı: $err", Toast.LENGTH_LONG).show()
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
        Updater.downloadAndInstall(this, info) { err ->
            Toast.makeText(this, "Güncellenemedi: $err", Toast.LENGTH_LONG).show()
        }
    }

    override fun onResume() {
        super.onResume()
        AppState.ui = this
        syncCloudContacts()
        refreshPermission()
        ensureRunning()
        refreshAddr()
        renderContacts()
        refreshFiles()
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
        savedContacts = savedContacts + c.copy()
        if (side == "right") { if (right == null) right = c.name; savedRight = c.name }
        if (side == "left") { if (left == null) left = c.name; savedLeft = c.name }
        refreshSpinners(); renderContacts(); changed()
    }

    override fun cloudRemoved(id: String) {
        val gone = contacts.filter { it.cloud == id }.map { it.name } + savedContacts.filter { it.cloud == id }.map { it.name }
        contacts.removeAll { it.cloud == id }
        savedContacts = savedContacts.filter { it.cloud != id }
        if (right in gone) right = null
        if (left in gone) left = null
        if (savedRight in gone) savedRight = null
        if (savedLeft in gone) savedLeft = null
        refreshSpinners(); renderContacts(); changed()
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
            if (isFinishing) return@async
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
            hint = "ör. mavi-kedi-42"; setSingleLine()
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
            .setCancelable(false)
            .create()
        val cancel = {
            if (e.text.toString().isNotBlank()) confirm("Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç") { d.dismiss() }
            else d.dismiss()
        }
        d.setOnShowListener {
            d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val code = e.text.toString().trim()
                if (code.isEmpty()) { e.error = "Kodu yaz"; return@setOnClickListener }
                it.isEnabled = false
                svc.cloud.async("POST", "/pair/join", JSONObject().put("code", code).put("name", svc.deviceName())) { r ->
                    it.isEnabled = true
                    if (!r.ok) { e.error = r.error; return@async }
                    d.dismiss()
                    val name = svc.addCloudContact(r.json.optString("id"), r.json.optString("name"))
                    Toast.makeText(this, "\"$name\" kişilerine eklendi", Toast.LENGTH_LONG).show()
                }
            }
            d.getButton(AlertDialog.BUTTON_NEGATIVE).setOnClickListener { cancel() }
            if (Build.VERSION.SDK_INT >= 33) {
                d.onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { cancel() }
            }
        }
        d.setOnKeyListener { _, code, ev ->
            if (code == KeyEvent.KEYCODE_BACK) { if (ev.action == KeyEvent.ACTION_UP) cancel(); true } else false
        }
        d.show()
    }

    // ---------------------------------------------------- çalışma kopyası
    private fun loadWorking() {
        contacts = cfg.contacts.map { it.copy() }.toMutableList()
        right = cfg.right
        left = cfg.left
        color = cfg.color
        openLinks = cfg.openLinks
        markSaved()
    }

    private fun markSaved() {
        savedContacts = contacts.map { it.copy() }
        savedRight = right; savedLeft = left; savedColor = color; savedOpenLinks = openLinks
    }

    private fun snapshotOf(cs: List<Contact>, r: String?, l: String?, col: String, links: Boolean): String = JSONArray()
        .put(JSONArray().apply { cs.forEach { put(it.name + "\u0000" + it.addr + "\u0000" + (it.cloud ?: "")) } })
        .put(r ?: "").put(l ?: "").put(col).put(links).toString()

    private fun dirty() = snapshotOf(contacts, right, left, color, openLinks) != snapshotOf(savedContacts, savedRight, savedLeft, savedColor, savedOpenLinks)

    private fun changed() {
        if (::saveBtn.isInitialized) saveBtn.isEnabled = dirty()
    }

    // ---------------------------------------------------- arayüz
    private fun tv(text: String, size: Float = 15f, bold: Boolean = false) = TextView(this).apply {
        this.text = text
        textSize = size
        if (bold) setTypeface(typeface, Typeface.BOLD)
        setPadding(0, (8 * dp).toInt(), 0, (2 * dp).toInt())
    }

    private fun btn(text: String, onClick: () -> Unit) = Button(this).apply {
        this.text = text
        isAllCaps = false
        setOnClickListener { onClick() }
    }

    private fun row(vararg views: View) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        views.forEach { addView(it) }
    }

    private fun grow(v: View) = v.apply {
        layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
    }

    private fun buildUi(): View {
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = (16 * dp).toInt()
            setPadding(p, p, p, p)
        }
        col.addView(tv("Ağ Maskotu", 22f, true))
        col.addView(tv("sürüm ${Ver.APP} · çift dokun: ayarlar · Paylaş > \"Maskota yedir\": dosya ver", 12f))
        col.addView(btn("Güncellemeleri denetle") { checkUpdate(manual = true) })

        permBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(permBox)

        col.addView(tv("Benim adresim", 16f, true))
        addrText = tv("")
        col.addView(row(grow(addrText), btn("Kopyala") { copyAddr() }))
        col.addView(tv("(aynı ağdakiler için; farklı ağdan eşleşmek için aşağıdaki kodu kullan)", 12f))

        col.addView(tv("İnternetten eşleş", 16f, true))
        cloudText = tv("", 12f)
        col.addView(cloudText)
        col.addView(row(btn("Kod oluştur") { createCode() }, btn("Kod gir") { enterCode() }))

        col.addView(tv("Kişiler", 16f, true))
        contactsBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(contactsBox)
        col.addView(btn("Kişi ekle") { contactForm(null) })

        leftSpin = Spinner(this)
        rightSpin = Spinner(this)
        col.addView(row(tv("◀ Sola atınca:   "), grow(leftSpin)))
        col.addView(row(tv("Sağa atınca ▶:   "), grow(rightSpin)))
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

        col.addView(tv("Maskot rengi", 16f, true))
        val rg = RadioGroup(this)
        PALETTES.forEach { (key, pal) ->
            val rb = RadioButton(this).apply {
                id = View.generateViewId()
                tag = key
                text = "  ${pal.label}  "
                val sw = GradientDrawable().apply {
                    setColor(pal.body); setStroke(1, 0xFF888888.toInt())
                    setSize((22 * dp).toInt(), (22 * dp).toInt())
                }
                setCompoundDrawablesRelativeWithIntrinsicBounds(null, null, sw, null)
            }
            rg.addView(rb)
            if (key == color) rb.isChecked = true
        }
        rg.setOnCheckedChangeListener { g, id ->
            val key = g.findViewById<RadioButton>(id)?.tag as? String ?: return@setOnCheckedChangeListener
            color = key
            AppState.service?.previewColor(key)      // hemen görünür; İptal edersen geri döner
            changed()
        }
        col.addView(rg)
        col.addView(android.widget.CheckBox(this).apply {
            text = "Gelen bağlantıları tarayıcıda hemen aç"
            isChecked = openLinks
            setOnCheckedChangeListener { _, v -> openLinks = v; changed() }
        })

        col.addView(tv("Dosya", 16f, true))
        filesText = tv("", 14f)
        col.addView(filesText)
        giveBackBtn = btn("Geri ver") { AppState.service?.giveBack(); refreshFiles() }
        col.addView(row(btn("Dosya ver…") { pickFiles() }, giveBackBtn))

        saveBtn = btn("Kaydet") { save() }
        val closeBtn = btn("Maskotu kapat") { exitFlow() }.apply { setTextColor(0xFFB00020.toInt()) }
        col.addView(Space(this).apply { minimumHeight = (16 * dp).toInt() })
        col.addView(row(closeBtn, grow(Space(this)), btn("İptal") { cancel() }, saveBtn))

        refreshSpinners()
        changed()
        return ScrollView(this).apply { addView(col) }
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
        if (::cloudText.isInitialized) cloudText.text =
            if (cloud?.connected == true) "(sunucuya bağlı)" else "(sunucuya bağlanılıyor…)"
        for (c in contacts) {
            if (c.cloud != null) {
                val where = if (cloud?.online?.get(c.cloud) == true)
                    "çevrimiçi" + (if (cloud.lan[c.cloud] != null) ", aynı ağda" else "") else "çevrimdışı"
                val t = tv("${c.name} — internet ($where)", 14f)
                contactsBox.addView(row(grow(t), btn("Düzenle") { contactForm(c) }, btn("Sil") { deleteContact(c) }))
                continue
            }
            val ver = parseAddr(c.addr)?.let { net?.peerVersion?.get(it) }
            val t = tv("${c.name} — ${c.addr}" + (ver?.let { "  (sürüm $it)" } ?: ""), 14f)
            contactsBox.addView(row(grow(t), btn("Düzenle") { contactForm(c) }, btn("Sil") { deleteContact(c) }))
        }
    }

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
    }

    // ---------------------------------------------------- kişiler
    private fun confirm(msg: String, yes: String, no: String, onYes: () -> Unit) {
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
            .setCancelable(false)
            .create()
        val cancel = {
            val changed = ne.text.toString().trim() != name0 || (!isCloud && ae.text.toString().trim() != addr0)
            if (changed) confirm("Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç") { d.dismiss() }
            else d.dismiss()
        }
        d.setOnShowListener {
            d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val n = ne.text.toString().trim()
                val a = ae.text.toString().trim()
                if (n.isEmpty()) { ne.error = "Ad boş olamaz"; return@setOnClickListener }
                if (!isCloud && parseAddr(a) == null) { ae.error = "Adres geçersiz"; return@setOnClickListener }
                if (n != name0 && contacts.any { it.name == n }) { ne.error = "Bu adla bir kişi var"; return@setOnClickListener }
                if (c == null) contacts.add(Contact(n, a)) else {
                    if (left == c.name) left = n              // ad değiştiyse sağ/sol seçimini taşı
                    if (right == c.name) right = n
                    c.name = n
                    if (!isCloud) c.addr = a
                }
                d.dismiss()
                refreshSpinners(); renderContacts(); changed()
            }
            d.getButton(AlertDialog.BUTTON_NEGATIVE).setOnClickListener { cancel() }
            if (Build.VERSION.SDK_INT >= 33) {
                d.onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { cancel() }
            }
        }
        d.setOnKeyListener { _, code, ev ->
            if (code == KeyEvent.KEYCODE_BACK) {
                if (ev.action == KeyEvent.ACTION_UP) cancel()
                true
            } else false
        }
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
        cfg.openLinks = openLinks
        cfg.save()
        AppState.service?.applyConfig()
        if (removed.isNotEmpty()) {
            val svc = service()
            if (svc != null) svc.unpair(removed)
            else { cfg.unpairTodo.addAll(removed.filter { it !in cfg.unpairTodo }); cfg.save() }   // açılınca bildirilir
        }
        markSaved()
        changed()
        Toast.makeText(this, "Kaydedildi", Toast.LENGTH_SHORT).show()
        finish()
    }

    private fun discard() {
        AppState.service?.previewColor(cfg.color)     // renk önizlemesini geri al
        loadWorking()
        setContentView(buildUi())                     // ekran da kaydedilmiş hâline dönsün
        refreshPermission(); refreshAddr(); renderContacts(); refreshFiles()
    }

    private fun cancel() {
        if (dirty()) confirm("Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç") { discard(); finish() }
        else finish()
    }

    /** Geri tuşu, "Maskotu kapat" ve bildirimdeki "Kapat": önce kaydedilmemiş değişiklik, sonra çıkış onayı. */
    private fun exitFlow() {
        if (dirty()) confirm("Kaydetmeden çıkılsın mı?", "Kaydetmeden çık", "Vazgeç") { discard(); askExit() }
        else askExit()
    }

    private fun askExit() {
        AlertDialog.Builder(this)
            .setTitle("Çıkış")
            .setMessage("Programdan çıkmak istiyor musunuz?\n\nÇıkarsan maskot kapanır; arkadaşlarından maskot ve dosya gelmez.")
            .setPositiveButton("Çık") { _, _ ->
                stopService(Intent(this, MascotService::class.java))
                finishAndRemoveTask()
            }
            .setNegativeButton("Vazgeç", null)
            .setNeutralButton("Arka planda çalışsın") { _, _ -> finish() }
            .show()
    }
}
