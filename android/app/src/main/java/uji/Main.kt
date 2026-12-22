package uji

import android.content.ContentValues
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Bundle
import android.provider.MediaStore
import android.util.Base64
import androidx.activity.result.contract.ActivityResultContracts
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.lifecycle.lifecycleScope
import io.appwrite.Client
import io.appwrite.enums.ExecutionMethod
import io.appwrite.enums.OAuthProvider
import io.appwrite.services.Account
import io.appwrite.services.Functions
import kotlinx.coroutines.launch

class Main : ComponentActivity() {
    private var uri: Uri? = null
    private var ktp: String? = null
    private var jenisAbsen: String? = null
    private lateinit var fn: Functions
    private lateinit var hasilTv: TextView
    private fun ambilFoto() {
        val u = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, ContentValues()) ?: return
        uri = u
        kamera.launch(u)
    }
    private lateinit var fotoInfo: TextView
    private val kamera = registerForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        val u = uri ?: return@registerForActivityResult
        if (ok) {
            val b = ImageDecoder.decodeBitmap(ImageDecoder.createSource(contentResolver, u)) { d, info, _ ->
                d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                val skala = minOf(1f, 1280f / maxOf(info.size.width, info.size.height))
                d.setTargetSize((info.size.width * skala).toInt(), (info.size.height * skala).toInt())
            }
            val out = ByteArrayOutputStream()
            b.compress(Bitmap.CompressFormat.JPEG, 75, out)
            ktp = Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
            val j = jenisAbsen
            if (j != null) {
                jenisAbsen = null
                val foto = ktp; ktp = null
                lifecycleScope.launch {
                    hasilTv.text = "Mengirim absen..."
                    try {
                        val body = JSONObject().put("aksi", "absen").put("jenis", j).put("fotoBase64", foto).toString()
                        val r = fn.createExecution("api", body, method = ExecutionMethod.POST)
                        hasilTv.text = "Kode ${r.responseStatusCode}\n${r.responseBody}"
                    } catch (e: Exception) { hasilTv.text = "Gagal: ${e.message}" }
                }
            } else fotoInfo.text = "Foto KTP siap"
        }
        contentResolver.delete(u, null, null)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val client = Client(applicationContext)
            .setEndpoint("https://sgp.cloud.appwrite.io/v1")
            .setProject("6b28d1ee00115d5b8027")
        // Batas waktu bawaan SDK 10 detik, terlalu pendek untuk kirim foto
        Client::class.java.getDeclaredField("http").apply {
            isAccessible = true
            set(client, (get(client) as okhttp3.OkHttpClient).newBuilder()
                .readTimeout(60, java.util.concurrent.TimeUnit.SECONDS)
                .writeTimeout(60, java.util.concurrent.TimeUnit.SECONDS).build())
        }
        val account = Account(client)
        fn = Functions(client)
        val hasil = TextView(this).apply { textSize = 16f; setTextIsSelectable(true) }
        hasilTv = hasil
        val layar = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(48, 120, 48, 48) }
        fun tombol(teks: String, aksi: suspend () -> Unit) = layar.addView(Button(this).apply {
            text = teks
            setOnClickListener {
                lifecycleScope.launch {
                    hasil.text = "Memproses..."
                    try { aksi() } catch (e: Exception) { hasil.text = "Gagal: ${e.message}" }
                }
            }
        })
        tombol("1. Masuk dengan Google") {
            account.createOAuth2Session(this@Main, OAuthProvider.GOOGLE)
            hasil.text = "Masuk sebagai ${account.get().email}"
        }
        tombol("2. Tes server") {
            val r = Functions(client).createExecution("api", "{\"aksi\":\"saya\"}", method = ExecutionMethod.POST)
            hasil.text = "Kode ${r.responseStatusCode}\n${r.responseBody}"
        }
        fun jawab(j: String) = suspend {
            val r = Functions(client).createExecution("api", "{\"aksi\":\"konfirmasi\",\"jawaban\":\"$j\"}", method = ExecutionMethod.POST)
            hasil.text = "Kode ${r.responseStatusCode}\n${r.responseBody}"
        }
        tombol("Konfirmasi HADIR interview", jawab("attending"))
        tombol("Tidak bisa hadir interview", jawab("cannot_attend"))
        tombol("Absen MASUK (selfie)") { jenisAbsen = "masuk"; ambilFoto() }
        tombol("Absen PULANG (selfie)") { jenisAbsen = "pulang"; ambilFoto() }
        tombol("Riwayat absen") {
            val r = fn.createExecution("api", "{\"aksi\":\"riwayat\"}", method = ExecutionMethod.POST)
            hasil.text = "Kode ${r.responseStatusCode}\n${r.responseBody}"
        }
        tombol("Keluar") {
            account.deleteSession("current")
            hasil.text = "Sudah keluar"
        }
        fun isian(label: String) = EditText(this).apply { hint = label; layar.addView(this) }
        layar.addView(TextView(this).apply { text = "Pendaftaran"; textSize = 20f })
        val kolom = listOf("name" to "Nama lengkap", "nik" to "NIK (16 digit)", "phone" to "No. HP",
            "address" to "Alamat", "birthPlace" to "Tempat lahir", "birthDate" to "Tanggal lahir (DD-MM-YYYY)",
            "gender" to "Jenis kelamin", "religion" to "Agama").map { it.first to isian(it.second) }
        val sekolah = listOf("level" to "Pendidikan terakhir", "schoolName" to "Nama sekolah",
            "schoolCity" to "Kota sekolah", "graduationYear" to "Tahun lulus").map { it.first to isian(it.second) }
        fotoInfo = TextView(this)
        layar.addView(Button(this).apply {
            text = "Foto KTP"
            setOnClickListener {
                val u = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, ContentValues()) ?: return@setOnClickListener
                uri = u
                kamera.launch(u)
            }
        })
        layar.addView(fotoInfo)
        val setuju = CheckBox(this).apply { text = "Saya setuju data dan foto KTP saya disimpan untuk keperluan kepegawaian" }
        layar.addView(setuju)
        tombol("Kirim pendaftaran") {
            val data = JSONObject().put("aksi", "daftar").put("registrationConsent", setuju.isChecked)
                .put("workHistory", JSONArray()).put("ktpBase64", ktp ?: error("Foto KTP belum ada"))
            kolom.forEach { data.put(it.first, it.second.text.toString().trim()) }
            val edu = JSONObject()
            sekolah.forEach { edu.put(it.first, it.second.text.toString().trim()) }
            data.put("education", edu)
            val r = Functions(client).createExecution("api", data.toString(), method = ExecutionMethod.POST)
            hasil.text = "Kode ${r.responseStatusCode}\n${r.responseBody}"
        }
        layar.addView(hasil, 3)
        setContentView(ScrollView(this).apply { addView(layar) })
    }
}
