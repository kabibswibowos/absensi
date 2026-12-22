package com.belgindorayaabsen

import android.content.Context
import android.util.Base64
import androidx.activity.ComponentActivity
import io.appwrite.Client
import io.appwrite.enums.OAuthProvider
import io.appwrite.exceptions.AppwriteException
import io.appwrite.services.Account
import io.appwrite.services.Functions
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.Date
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.withTimeout
import okhttp3.OkHttpClient
import org.json.JSONObject

object Repo {
    private lateinit var account: Account
    private lateinit var functions: Functions
    private lateinit var appContext: Context
    var user: User? = null
        private set
    private var officeCache = OfficeConfig()
    private var home: Map<String, Any?> = emptyMap()
    private var homeAt = 0L

    fun init(context: Context) {
        if (::account.isInitialized) return
        appContext = context.applicationContext
        val client = Client(appContext).setEndpoint(Config.APPWRITE_ENDPOINT).setProject(Config.APPWRITE_PROJECT)
        // Unggah foto ke server Singapura bisa lebih lama dari batas bawaan 10 detik.
        runCatching {
            val field = Client::class.java.getDeclaredField("http").apply { isAccessible = true }
            field.set(client, (field.get(client) as OkHttpClient).newBuilder()
                .readTimeout(75, TimeUnit.SECONDS).writeTimeout(75, TimeUnit.SECONDS).build())
        }
        account = Account(client)
        functions = Functions(client)
    }

    private fun prefs() = appContext.getSharedPreferences("akun", Context.MODE_PRIVATE)

    /** Sesi tersimpan. Gangguan jaringan tidak dianggap keluar akun. */
    suspend fun restore(): User? {
        user = try {
            val a = account.get()
            prefs().edit().putString("uid", a.id).putString("email", a.email).putString("name", a.name).apply()
            User(a.id, a.email, a.name)
        } catch (e: AppwriteException) {
            if (e.code == 401) null
            else prefs().getString("uid", null)?.let { User(it, prefs().getString("email", "")!!, prefs().getString("name", "")!!) } ?: throw e
        }
        return user
    }

    suspend fun signIn(activity: ComponentActivity) {
        account.createOAuth2Session(activity, OAuthProvider.GOOGLE)
    }

    suspend fun signOut() {
        runCatching { account.deleteSession("current") }
        prefs().edit().clear().apply()
        user = null; home = emptyMap(); homeAt = 0
    }

    suspend fun call(action: String, data: Map<String, Any?> = emptyMap()): Map<String, Any?> = withTimeout(90_000) {
        val body = JSONObject(data + ("aksi" to action)).toString()
        val run = functions.createExecution("api", body)
        val json = runCatching { JSONObject(run.responseBody).toMap() }.getOrDefault(emptyMap())
        val code = run.responseStatusCode.toInt()
        if (code !in 200..299) throw ServerError(code, json["error"]?.toString() ?: "Server tidak memberi keterangan.")
        json
    }

    // ---------- profil ----------
    suspend fun office(): OfficeConfig = officeCache

    suspend fun employee(uid: String): Employee? {
        val res = call("saya")
        res.map("kantor")?.let { officeCache = OfficeConfig.from(Doc("office", it)) }
        return res.map("profil")?.let { Employee.from(Doc(uid, it)) }
    }

    suspend fun respondToInterview(response: String) { call("konfirmasi", mapOf("jawaban" to response)) }

    suspend fun createEmployee(uid: String, data: Map<String, Any?>) { call("daftar", data) }

    suspend fun registerFace(uid: String, embedding: List<Float>, masterPhoto: String, spoofScore: Double) {
        require(embedding.size == Employee.DIM * 3) { "Templat wajah tidak lengkap." }
        call("daftarWajah", mapOf("embedding" to embedding.map { it.toDouble() }, "masterPhoto" to masterPhoto, "spoofScore" to spoofScore))
    }

    suspend fun myMasterPhotoUrl(): ByteArray? =
        call("fotoMaster")["foto"]?.let { Base64.decode(it.toString(), Base64.DEFAULT) }

    suspend fun cleanupUnreferencedPhoto(path: String) { call("hapusFile", mapOf("path" to path)) }

    suspend fun holidays(year: Int): List<Map<String, Any?>> = call("libur").maps("rows")
        .filter { it["date"].toString().startsWith("$year-") }.sortedBy { it["date"].toString() }

    // ---------- absensi ----------
    private suspend fun home(force: Boolean = false): Map<String, Any?> {
        if (force || System.currentTimeMillis() - homeAt > 10_000) {
            home = call("beranda"); homeAt = System.currentTimeMillis()
        }
        return home
    }

    suspend fun today(uid: String): Doc? = home(true).map("hariIni")?.let { Doc(uid, it) }
    suspend fun todayServer(uid: String): Doc? = today(uid)

    suspend fun submitAttendance(
        type: String, emp: Employee, lat: Double, lng: Double, accuracy: Double, locationAgeMs: Long,
        locationTimeMillis: Long, faceScore: Double, spoofScore: Double, startSimilarity: Double,
        deviceId: String, photoJpeg: ByteArray
    ): Timestamp {
        val res = call("absen", mapOf(
            "jenis" to if (type == "checkIn") "masuk" else "pulang",
            "lat" to lat, "lng" to lng, "akurasi" to accuracy, "locationAgeMs" to locationAgeMs,
            "faceScore" to faceScore, "spoofScore" to spoofScore, "deviceId" to deviceId,
            "fotoBase64" to Base64.encodeToString(photoJpeg, Base64.NO_WRAP)
        ))
        homeAt = 0
        return Timestamp(Date((res["timestampMillis"] as Number).toLong()))
    }

    // ---------- izin ----------
    suspend fun submitAbsence(uid: String, emp: Employee, startDate: String, endDate: String, reason: String, category: String, photoPath: String?) {
        call("izin", mapOf("type" to "absence", "date" to startDate, "endDate" to endDate,
            "reason" to reason.trim(), "category" to category, "certificate" to (photoPath ?: "")))
        homeAt = 0
    }

    suspend fun submitLatePermission(uid: String, emp: Employee, date: String, reason: String, requestedTime: String, photoPath: String? = null) {
        LocalTime.parse(requestedTime)
        call("izin", mapOf("type" to "late", "date" to date, "reason" to reason.trim(),
            "requestedTime" to requestedTime, "photo" to (photoPath ?: "")))
        homeAt = 0
    }

    suspend fun permissionHistory(uid: String): List<PermissionRecord> {
        val h = home()
        fun s(m: Map<String, Any?>, k: String) = m[k]?.toString().orEmpty()
        val absences = h.maps("izin").map {
            PermissionRecord(s(it, "startDate"), s(it, "endDate"), s(it, "category").ifBlank { "Tidak Masuk" }, s(it, "reason"), s(it, "status"), null)
        }
        val late = h.maps("terlambat").map {
            PermissionRecord(s(it, "date"), s(it, "date"), "Datang Terlambat", s(it, "reason"), s(it, "status"), s(it, "requestedTime"))
        }
        return (absences + late).sortedByDescending { it.date }.take(50)
    }

    // ---------- lembur ----------
    suspend fun activeOvertime(uid: String): Doc? = home().map("lemburHariIni")?.let { Doc(it["kunci"].toString(), it) }

    suspend fun startOvertime(emp: Employee, reason: String, endTime: String): String {
        val status = call("lembur", mapOf("reason" to reason.trim(), "endTime" to endTime))["status"].toString()
        homeAt = 0
        return status
    }

    /** Notifikasi push belum tersedia; koordinator melihat daftar saat membuka menu. */
    suspend fun registerMandorNotificationToken() {}
    suspend fun mandorOvertimes(): List<Map<String, Any?>> = call("lemburTim").maps("rows").sortedBy { it["date"].toString() }
    suspend fun reviewMandorOvertime(id: String, decision: String) { call("putusLembur", mapOf("id" to id, "decision" to decision)) }

    suspend fun overtimeHistory(uid: String): List<OvertimeRecord> = home().maps("lembur").map {
        val d = Doc(it["kunci"].toString(), it)
        val start = d.getTimestamp("startAt")
        val end = d.getTimestamp("endAt")
        val minutes = if (start != null && end != null) ((end.toDate().time - start.toDate().time) / 60_000L).toInt().coerceAtLeast(0) else 0
        OvertimeRecord(d.id, d.getString("date") ?: "", start?.let { t -> fmt(t) }, end?.let { t -> fmt(t) },
            d.getString("reason") ?: "", d.getString("status") ?: "pending", minutes)
    }.sortedByDescending { it.date }.take(31)

    suspend fun history(uid: String, emp: Employee): List<DayRecord> = home().maps("riwayat").take(31).map {
        val d = Doc(uid, it)
        val inTs = d.getTimestamp("checkIn.ts")
        val outTs = d.getTimestamp("checkOut.ts")
        val start = d.getString("checkIn.scheduleStart") ?: WorkSchedule.startTime(LocalDate.parse(d.getString("date")), emp.workStart, emp.shiftLabel)
        DayRecord(d.getString("date") ?: "", inTs?.let { t -> fmt(t) }, outTs?.let { t -> fmt(t) }, inTs?.let { t -> lateMinutes(t, start) } ?: 0)
    }

    private val tf = DateTimeFormatter.ofPattern("HH:mm")
    fun fmt(t: Timestamp): String = t.toDate().toInstant().atZone(Config.ZONE).toLocalTime().format(tf)

    fun lateMinutes(t: Timestamp, workStart: String): Int {
        val at = t.toDate().toInstant().atZone(Config.ZONE).toLocalTime().withSecond(0).withNano(0)
        return java.time.Duration.between(LocalTime.parse(workStart), at).toMinutes().toInt().coerceAtLeast(0)
    }
}
