package com.agmaskotu

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipboardManager
import android.os.Build
import android.os.Bundle
import android.text.InputFilter
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import android.window.OnBackInvokedDispatcher
import android.graphics.drawable.GradientDrawable
import kotlin.concurrent.thread

/** Maskota tek dokununca açılan küçük mesaj kutusu (Y-03): klavyenin hemen üstünde durur, arkası görünür. */
class QuickActivity : Activity() {
    private lateinit var cfg: Config
    private lateinit var to: Spinner
    private lateinit var edit: EditText
    private lateinit var status: TextView
    private lateinit var several: TextView
    private var many = listOf<String>()                          // birkaç kişi seçildiyse adları (Y-08)
    private val dp get() = resources.displayMetrics.density

    companion object {
        /** Kutu ekranda: maskot o sırada kendiliğinden söz almasın. */
        var open = false
            private set
        private const val NOBODY = "(kişi seç)"

        /** Kutu açıkken başka uygulamaya geçildi: yazılanlar (kime, yazı) kaybolmasın, sonraki açılışlarda sırayla geri gelsin. */
        val left = mutableListOf<Pair<String, String>>()

        /** Aynı kişiye olanlar birleşir; başkasına yazılan ayrı durur, yoksa yanlış kişiye giderdi. */
        fun keep(who: String, text: String) {
            val i = left.indexOfFirst { it.first == who }
            if (i < 0) left.add(0, who to text) else left[i] = who to left[i].second + "\n" + text
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        cfg = AppState.config(this)
        if (AppState.service == null || cfg.contacts.isEmpty()) { finish(); return }
        AppState.service?.takeIf { it.isNetReady() }?.extras?.tour?.let { tour ->        // turdayken dokunuldu
            AlertDialog.Builder(this).setMessage("Maskotun sırayla uğruyor. Kalanlar: ${tour.left()}.\n\nOnlara gitmesin mi?")
                .setPositiveButton("Turu bitir") { _, _ -> AppState.service?.extras?.stopTour() }
                .setNegativeButton("Devam etsin", null).setOnDismissListener { finish() }.show()
            return
        }
        window.setDecorFitsSystemWindows(false)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE)
        setContentView(buildUi())
        if (Build.VERSION.SDK_INT >= 33)
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { close() }
        if (savedInstanceState != null) {
            edit.setText(savedInstanceState.getString("yazi"))
            pick(savedInstanceState.getString("kime"))
            savedInstanceState.getStringArray("cok")?.takeIf { it.isNotEmpty() }?.let { setMany(it.toList()) }
        } else {
            val bounced = AppState.bouncedDraft
            (bounced ?: left.removeFirstOrNull())?.let { (who, text) ->
                if (bounced != null) { AppState.bouncedDraft = null;      // yarım yazı da varsa bir sonraki açılışa kalır
                    say("Bu mesaj gitmemişti, yeniden gönderebilirsin", true) }
                edit.setText(text)
                pick(who)
            }
        }
        edit.setSelection(edit.text.length)
        edit.requestFocus()
    }

    private fun buildUi(): View {
        val names = listOf(NOBODY) + cfg.contacts.map { it.name }
        status = TextView(this).apply { textSize = 12f; setTextColor(0xFF8A8178.toInt()) }
        to = Spinner(this).apply { adapter = ArrayAdapter(this@QuickActivity, android.R.layout.simple_spinner_dropdown_item, names) }
        pick(listOf(cfg.extra.quickTo, cfg.right, cfg.left).firstOrNull { it in names } ?: cfg.contacts[0].name)
        edit = EditText(this).apply {
            hint = "Mesajın…"; maxLines = 5
            filters = arrayOf(InputFilter.LengthFilter(MSG_MAX))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }
        several = TextView(this).apply {
            text = "Birkaç kişi…"; textSize = 14f; setTextColor(0xFF3D7FD9.toInt())
            setPadding((8 * dp).toInt(), (10 * dp).toInt(), 0, (10 * dp).toInt())
            visibility = if (cfg.contacts.size > 1) View.VISIBLE else View.GONE
            setOnClickListener { pickMany() }
        }
        val send = Button(this).apply {
            text = "Gönder ➤"; isAllCaps = false; setTextColor(0xFFFFFFFF.toInt())
            background = GradientDrawable().apply { setColor(0xFFD97757.toInt()); cornerRadius = 10 * dp }
            setOnClickListener { send() }
        }
        val feed = TextView(this).apply {
            text = "Panodakini yedir"; textSize = 14f; setTextColor(0xFF3D7FD9.toInt())
            setPadding(0, (10 * dp).toInt(), (10 * dp).toInt(), (10 * dp).toInt())
            setOnClickListener { feedClipboard() }
        }
        val x = TextView(this).apply {
            text = "✕"; textSize = 18f; setPadding((14 * dp).toInt(), (6 * dp).toInt(), (6 * dp).toInt(), (6 * dp).toInt())
            contentDescription = "Kapat"
            setOnClickListener { close() }
        }
        fun row(vararg v: View) = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; v.forEach { addView(it) } }
        fun grow(v: View) = v.apply { layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f) }
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = (14 * dp).toInt()
            setPadding(p, (8 * dp).toInt(), p, (12 * dp).toInt())
            background = GradientDrawable().apply {
                setColor(0xFFFFFDF8.toInt()); cornerRadius = 16 * dp; setStroke((2 * dp).toInt(), 0xFF2B2B2B.toInt())
            }
            isClickable = true                                   // kutunun içine dokunmak kapatmasın
            addView(row(TextView(context).apply { text = "Kime " }, grow(to), several, x))
            addView(edit, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            addView(status)
            addView(row(grow(feed), send))
        }
        return FrameLayout(this).apply {
            setOnClickListener { close() }
            val m = (10 * dp).toInt()
            addView(box, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM).apply { setMargins(m, m, m, m) })
            setOnApplyWindowInsetsListener { v, ins ->
                val b = ins.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                // klavye yokken maskot kutunun altında kalsın, düğmelerin üstüne binmesin
                val room = if (ins.isVisible(WindowInsets.Type.ime())) 0 else AppState.service?.spriteH ?: 0
                v.setPadding(b.left, b.top, b.right, b.bottom + room)
                WindowInsets.CONSUMED
            }
        }
    }

    private fun pickMany() {
        val names = cfg.contacts.map { it.name }
        val on = BooleanArray(names.size) { if (many.isEmpty()) names[it] == to.selectedItem else names[it] in many }
        AlertDialog.Builder(this).setTitle("Kimlere gitsin?")
            .setMultiChoiceItems(names.toTypedArray(), on) { _, i, v -> on[i] = v }
            .setPositiveButton("Tamam") { _, _ -> setMany(names.filterIndexed { i, _ -> on[i] }) }
            .setNegativeButton("Vazgeç", null).show()
    }

    private fun setMany(names: List<String>) {
        many = if (names.size > 1) names else emptyList()
        if (names.size == 1) pick(names[0])
        to.visibility = if (many.isEmpty()) View.VISIBLE else View.INVISIBLE      // tek kişi adı görünüp yanıltmasın
        several.text = if (many.isEmpty()) "Birkaç kişi…" else "${many.size} kişi seçili"
        say(many.joinToString(", "), false)
    }

    private fun pick(name: String?) {
        val i = cfg.contacts.indexOfFirst { it.name == name }
        to.setSelection(i + 1, false)                            // kişi artık yoksa seçtir: başkasına gitmesin
        if (i < 0 && !name.isNullOrEmpty() && name != NOBODY) say("$name artık kişilerinde yok; kime gideceğini seç", true)
    }

    private fun say(t: String, bad: Boolean) {
        status.text = t
        status.setTextColor(if (bad) 0xFFB00020.toInt() else 0xFF8A8178.toInt())
    }

    private fun send() {
        val text = edit.text.toString().trim()
        val name = to.selectedItem as? String
        val svc = AppState.service?.takeIf { it.isNetReady() }
        val people = many.filter { cfg.contactByName(it) != null }
        when {
            svc == null -> say("Maskot çalışmıyor", true)
            people.isNotEmpty() -> {
                val err = svc.extras.startTour(people, text)
                if (err != null) say(err, true) else { edit.setText(""); finish() }
            }
            name == null || cfg.contactByName(name) == null -> say("Kime gideceğini seç", true)
            text.isEmpty() -> say("Önce bir şey yaz", true)
            svc.own.files.isNotEmpty() && !svc.own.away -> ask("Maskotunun ağzında ${svc.own.files.size} dosya var; mesajla " +
                "birlikte onlar da $name kişisine gidecek. Gönderilsin mi?", "Birlikte gönder") { doSend(svc, name, text) }
            else -> doSend(svc, name, text)
        }
    }

    private fun doSend(svc: MascotService, name: String, text: String) {
        svc.sendMessage(name, text)?.let { say(it, true); return }
        cfg.extra.quickTo = name                                 // bir dahaki sefere aynı kişi seçili gelsin
        cfg.save()
        edit.setText("")
        finish()
    }

    /** Panodaki resmi, dosyayı ya da yazıyı maskota yedirir (Y-07). Android panoyu yalnızca öndeki ekrana okutur. */
    private fun feedClipboard() {
        val clip = getSystemService(ClipboardManager::class.java).primaryClip
        val items = (0 until (clip?.itemCount ?: 0)).map { clip!!.getItemAt(it) }
        val uris = items.mapNotNull { it.uri }
        val text = items.firstNotNullOfOrNull { i -> i.text?.toString()?.takeIf { it.isNotBlank() } }
        if (uris.isEmpty() && text == null) { say("Panoda verilecek bir şey yok", true); return }
        say("Hazırlanıyor…", false)
        val app = applicationContext
        thread {                                                 // büyük dosya kopyalanırken ekran donmasın
            val files = if (uris.isNotEmpty()) FileUtil.copyUris(app, uris).onEach { FileUtil.onlyHere.add(it.first.path) } else listOfNotNull(FileUtil.textToFile(app, text!!))
            runOnUiThread {
                val svc = AppState.service
                if (svc == null) { FileUtil.deleteAll(files); say("Maskot çalışmıyor", true); return@runOnUiThread }
                say(if (files.isEmpty()) "Panodaki okunamadı" else "", files.isEmpty())
                if (files.isNotEmpty()) svc.feed(files)          // sonucu maskot kendisi söyler
            }
        }
    }

    private fun ask(msg: String, yes: String, onYes: () -> Unit) {
        AlertDialog.Builder(this).setMessage(msg).setPositiveButton(yes) { _, _ -> onYes() }.setNegativeButton("Vazgeç", null).show()
    }

    /** Geri tuşu, ✕ ve dışarı dokunma: yazılmış mesaj varsa önce sorar. */
    private fun close() {
        if (edit.text.isBlank()) finish()
        else ask("Yazdığın mesaj gönderilmedi. Yine de kapatılsın mı?", "Kapat") { edit.setText(""); finish() }
    }

    @Suppress("OVERRIDE_DEPRECATION")
    @android.annotation.SuppressLint("GestureBackNavigation")     // Android 13+ yukarıdaki geri çağrısını kullanır
    override fun onBackPressed() = close()

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (::edit.isInitialized) { outState.putString("yazi", edit.text.toString()); outState.putString("kime", to.selectedItem as? String)
            outState.putStringArray("cok", many.toTypedArray()) }
    }

    override fun onStart() { super.onStart(); open = true }

    override fun onStop() {
        super.onStop()
        open = false
        if (isChangingConfigurations || isFinishing || !::edit.isInitialized) return
        if (edit.text.isNotBlank()) keep(to.selectedItem as? String ?: "", edit.text.toString())
        finish()                                                 // arkada açık kalmasın
    }
}
