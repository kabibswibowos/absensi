package com.belgindorayaabsen

import android.graphics.Bitmap
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import kotlinx.coroutines.withTimeout

/**
 * Repositori aplikasi — semua I/O ke Appwrite Function `api` + sesi Account.
 * Tanda tangan publik diselaraskan dengan pemakaian di MainActivity agar patch UI minimal.
 */
object Repo {
    /** User id Appwrite saat ini, atau null. */
    suspend fun userId(): String? = AppwriteApi.uid()

    /** Kompatibilitas: objek tipis mirip FirebaseUser. */
    data class SessionUser(val uid: String, val email: String?, val displayName: String?)

    suspend fun user(): SessionUser? {
        val u = AppwriteApi.currentUser() ?: return null
        return SessionUser(u.id, u.email, u.name)
    }


    suspend fun holidays(year: Int): List<Map<String, Any?>> {
        // Function belum punya aksi list_holidays khusus; baca lewat office/profile path di tahap lanjut.
        // Sementara: kosong (HR mengisi tabel holidays; aksi list ditambahkan di function berikutnya).
        return try {
            val res = AppwriteApi.call("list_holidays", mapOf("year" to year))
            val arr = res.optJSONArray("holidays") ?: return emptyList()
            (0 until arr.length()).mapNotNull { i ->
                val o = arr.optJSONObject(i) ?: return@mapNotNull null
                o.keys().asSequence().associateWith { k ->
                    val v = o.get(k); if (v == JSONObject.NULL) null else v
                } + mapOf("_id" to o.optString("\$id", o.optString("tanggal")))
            }.filter { it["tanggal"]?.toString()?.startsWith("$year") == true || it["date"]?.toString()?.startsWith("$year") == true }
                .sortedBy { it["tanggal"]?.toString() ?: it["date"]?.toString().orEmpty() }
        } catch (_: Exception) {
            emptyList()
        }
    }

    suspend fun office(): OfficeConfig = try {
        val res = AppwriteApi.call("office_config")
        OfficeConfig.fromJson(res.optJSONObject("office"))
    } catch (_: Exception) {
        OfficeConfig()
    }

    suspend fun employee(uid: String): Employee? {
        val res = AppwriteApi.call("profile")
        val profil = res.optJSONObject("profil") ?: return null
        val id = profil.optString("\$id", uid)
        return Employee.fromJson(id, profil)
    }

    suspend fun registrationRejection(uid: String): RegistrationRejection? {
        // Penolakan tidak otomatis di Appwrite (HR hapus manual). Selalu null.
        return null
    }

    suspend fun respondToInterview(response: String) {
        require(response == "attending" || response == "cannot_attend")
        AppwriteApi.call("respond_interview", mapOf("response" to response))
    }

    /** Pendaftaran awal lewat Function (status pending). */
    suspend fun createEmployee(uid: String, data: Map<String, Any?>) {
        val payload = data.toMutableMap()
        // foto KTP: kirim base64 jika ada di data["ktpPhotoBase64"]
        AppwriteApi.call("register", payload)
    }

    suspend fun registerFace(
        uid: String,
        embedding: List<Float>,
        masterPhotoBase64: String,
        spoofScore: Double,
    ) {
        require(embedding.size == Employee.DIM * 3) { "Templat wajah tidak lengkap." }
        AppwriteApi.call(
            "register_face",
            mapOf(
                "embedding" to embedding,
                "masterPhoto" to masterPhotoBase64,
                "spoofScore" to spoofScore,
                "consentVersion" to Consent.VERSION,
            ),
        )
    }

    suspend fun myMasterPhotoUrl(): String? {
        val emp = userId()?.let { employee(it) } ?: return null
        if (emp.masterPhoto.isBlank()) return null
        return AppwriteApi.fileViewUrl(emp.masterPhoto)
    }

    suspend fun cleanupUnreferencedPhoto(path: String) {
        // No-op di Appwrite tahap ini (file dihapus lewat HR Desktop).
    }

    // ---- Absensi ----

    data class TodayAttendance(
        val checkIn: AttendanceEntry? = null,
        val checkOut: AttendanceEntry? = null,
        val sessionId: String? = null,
    )

    suspend fun todayServer(uid: String): TodayAttendance = today(uid)

    suspend fun today(uid: String): TodayAttendance {
        val res = AppwriteApi.call("riwayat_absen", mapOf("limit" to 10))
        val arr = res.optJSONArray("riwayat") ?: JSONArray()
        val today = LocalDate.now(Config.ZONE).toString()
        var masuk: AttendanceEntry? = null
        var pulang: AttendanceEntry? = null
        for (i in 0 until arr.length()) {
            val e = AttendanceEntry.fromJson(arr.getJSONObject(i))
            if (e.uid != uid && e.uid.isNotBlank()) continue
            if (e.tanggal != today && e.jenis == "masuk") {
                // sesi lintas hari: masuk kemarin tanpa pulang
                if (pulang == null && masuk == null && e.jenis == "masuk") {
                    // cek apakah ada pulang dengan session sama di list
                    val hasOut = (0 until arr.length()).any { j ->
                        val x = AttendanceEntry.fromJson(arr.getJSONObject(j))
                        x.jenis == "pulang" && x.sessionId == e.sessionId
                    }
                    if (!hasOut) masuk = e
                }
            }
            if (e.tanggal == today) {
                if (e.jenis == "masuk" && masuk == null) masuk = e
                if (e.jenis == "pulang" && pulang == null) pulang = e
            }
        }
        // sesi terbuka lintas hari
        if (masuk == null) {
            for (i in 0 until arr.length()) {
                val e = AttendanceEntry.fromJson(arr.getJSONObject(i))
                if (e.jenis != "masuk") continue
                val hasOut = (0 until arr.length()).any { j ->
                    val x = AttendanceEntry.fromJson(arr.getJSONObject(j))
                    x.jenis == "pulang" && x.sessionId.isNotBlank() && x.sessionId == e.sessionId
                }
                if (!hasOut) {
                    masuk = e
                    break
                }
            }
        }
        return TodayAttendance(masuk, pulang, masuk?.sessionId)
    }

    /**
     * Absen masuk/pulang. [selfieJpeg] sudah dikompresi di klien (~25–50 KB ideal).
     */
    suspend fun checkIn(
        jenis: String, // "masuk" | "pulang"
        selfieJpeg: ByteArray,
        lat: Double?,
        lng: Double?,
        accuracy: Double?,
        mockLocation: Boolean,
        clientTime: Long,
        note: String = "",
        earlyLeave: Boolean = false,
    ): JSONObject {
        val b64 = Base64.encodeToString(selfieJpeg, Base64.NO_WRAP)
        val action = if (jenis == "pulang") "absen_pulang" else "absen_masuk"
        val payload = mutableMapOf<String, Any?>(
            "foto" to b64,
            "lat" to lat,
            "lng" to lng,
            "accuracy" to accuracy,
            "mockLocation" to mockLocation,
            "clientTime" to clientTime,
            "note" to note,
        )
        if (earlyLeave) payload["earlyLeave"] = true
        return withTimeout(60_000) { AppwriteApi.call(action, payload) }
    }

    // ---- Izin / terlambat (stub Function — status menunggu HR) ----

    suspend fun submitAbsence(
        uid: String,
        emp: Employee,
        startDate: String,
        endDate: String,
        reason: String,
        category: String,
        photoPath: String?,
    ) {
        AppwriteApi.call(
            "ajukan_izin",
            mapOf(
                "startDate" to startDate,
                "endDate" to endDate,
                "reason" to reason,
                "category" to category,
                "photo" to (photoPath ?: ""),
            ),
        )
    }

    suspend fun submitLatePermission(
        uid: String,
        emp: Employee,
        date: String,
        reason: String,
        requestedTime: String,
        photoPath: String?,
    ) {
        AppwriteApi.call(
            "ajukan_terlambat",
            mapOf(
                "date" to date,
                "reason" to reason,
                "requestedTime" to requestedTime,
                "photo" to (photoPath ?: ""),
            ),
        )
    }

    suspend fun approvedLatePermission(uid: String, date: String): Boolean {
        return try {
            val res = AppwriteApi.call("cek_izin_terlambat", mapOf("date" to date))
            res.optBoolean("approved", false)
        } catch (_: Exception) {
            false
        }
    }

    // ---- Lembur ----

    suspend fun activeOvertime(uid: String): Map<String, Any?>? {
        return try {
            val res = AppwriteApi.call("lembur_aktif")
            val o = res.optJSONObject("lembur") ?: return null
            val map = mutableMapOf<String, Any?>()
            o.keys().forEach { k ->
                val v = o.get(k)
                map[k] = if (v == JSONObject.NULL) null else v
            }
            if (map["endTime"] == null) map["endTime"] = map["end"]
            if (map["startTime"] == null) map["startTime"] = map["start"]
            if (map["reason"] == null) map["reason"] = map["note"]
            if (map["id"] == null) map["id"] = o.optString("\$id").ifBlank { null }
            map
        } catch (_: Exception) {
            null
        }
    }

    suspend fun startOvertime(emp: Employee, reason: String, endTime: String): String {
        require(reason.trim().isNotEmpty()) { "Pekerjaan wajib diisi." }
        require(endTime.matches(Regex("(?:[01]\\d|2[0-3]):[0-5]\\d"))) { "Jam selesai lembur harus HH:mm." }
        val res = AppwriteApi.call(
            "ajukan_lembur",
            mapOf(
                "start" to LocalTime.now(Config.ZONE).format(DateTimeFormatter.ofPattern("HH:mm")),
                "end" to endTime,
                "note" to reason.trim(),
            ),
        )
        val status = res.optJSONObject("lembur")?.optString("status")
            ?: if (res.optBoolean("isMandiri")) "submitted_hr" else "pending_coord"
        return when (status) {
            "submitted_hr" -> "hr_pending"
            "pending_coord" -> "pending"
            else -> status
        }
    }

    suspend fun registerMandorNotificationToken() {
        // FCM tetap opsional; token disimpan lewat aksi Function jika tersedia.
        try {
            AppwriteApi.call("register_fcm_token", mapOf("token" to ""))
        } catch (_: Exception) {
        }
    }

    suspend fun mandorOvertimes(): List<Map<String, Any?>> {
        return try {
            val res = AppwriteApi.call("list_lembur_koordinator")
            val arr = res.optJSONArray("rows") ?: return emptyList()
            (0 until arr.length()).mapNotNull { i ->
                val o = arr.optJSONObject(i) ?: return@mapNotNull null
                o.keys().asSequence().associateWith { k ->
                    val v = o.get(k); if (v == JSONObject.NULL) null else v
                }
            }
        } catch (_: Exception) {
            emptyList()
        }
    }

    suspend fun reviewMandorOvertime(id: String, decision: String) {
        require(id.isNotBlank() && decision in listOf("approved", "rejected", "confirm", "reject"))
        val keputusan = when (decision) {
            "approved", "confirm" -> "confirm"
            else -> "reject"
        }
        AppwriteApi.call("konfirmasi_lembur", mapOf("lemburId" to id, "keputusan" to keputusan))
    }

    suspend fun overtimeHistory(uid: String): List<OvertimeRecord> {
        return try {
            val res = AppwriteApi.call("riwayat_lembur", mapOf("limit" to 50))
            val arr = res.optJSONArray("rows") ?: return emptyList()
            (0 until arr.length()).mapNotNull { i ->
                val o = arr.optJSONObject(i) ?: return@mapNotNull null
                OvertimeRecord(
                    id = o.optString("\$id"),
                    date = o.optString("tanggal"),
                    startTime = o.optString("start").ifBlank { null },
                    endTime = o.optString("end").ifBlank { null },
                    reason = o.optString("note"),
                    status = o.optString("status"),
                    durationMinutes = 0,
                )
            }
        } catch (_: Exception) {
            emptyList()
        }
    }

    suspend fun absenceHistory(uid: String): List<AbsenceRecord> = emptyList()

    suspend fun permissionHistory(uid: String): List<PermissionRecord> = emptyList()

    suspend fun history(uid: String, emp: Employee): List<DayRecord> {
        val res = AppwriteApi.call("riwayat_absen", mapOf("limit" to 62))
        val arr = res.optJSONArray("riwayat") ?: return emptyList()
        val byDate = linkedMapOf<String, MutableMap<String, AttendanceEntry>>()
        for (i in 0 until arr.length()) {
            val e = AttendanceEntry.fromJson(arr.getJSONObject(i))
            val slot = byDate.getOrPut(e.tanggal) { mutableMapOf() }
            if (e.jenis == "masuk") slot["masuk"] = e
            if (e.jenis == "pulang") slot["pulang"] = e
        }
        return byDate.entries.sortedByDescending { it.key }.take(31).map { (date, slots) ->
            val masuk = slots["masuk"]
            val pulang = slots["pulang"]
            val inTime = masuk?.waktu?.let { fmt(it) }
            val outTime = pulang?.waktu?.let { fmt(it) }
            val late = masuk?.waktu?.let {
                val start = masuk.jamMulai.ifBlank {
                    runCatching {
                        WorkSchedule.startTime(LocalDate.parse(date), emp.workStart, masuk.jadwalLabel.ifBlank { emp.shiftLabel })
                    }.getOrDefault(emp.workStart)
                }
                lateMinutes(it, start)
            } ?: 0
            DayRecord(date, inTime, outTime, late, masuk?.statusKeterlambatan.orEmpty(), masuk?.sessionId.orEmpty())
        }
    }

    private val tf = DateTimeFormatter.ofPattern("HH:mm")

    fun fmt(t: Instant): String =
        t.atZone(Config.ZONE).toLocalTime().format(tf)

    fun lateMinutes(t: Instant, workStart: String): Int {
        val start = LocalTime.parse(workStart)
        val at = t.atZone(Config.ZONE).toLocalTime().withSecond(0).withNano(0)
        val diff = java.time.Duration.between(start, at).toMinutes().toInt()
        return if (diff > 0) diff else 0
    }

    /** Kompres bitmap ke JPEG base64 (target kecil untuk storage 2 GB). */
    fun jpegBase64(bmp: Bitmap, maxSide: Int = 720, quality: Int = 70): String {
        val bytes = PhotoUtil.toJpeg(bmp, maxSide, quality)
        return Base64.encodeToString(bytes, Base64.NO_WRAP)
    }
    /**
     * Kompatibilitas MainActivity lama: absen masuk/pulang dengan metadata wajah.
     * Validasi GPS/terlambat dilakukan di Function Appwrite.
     */
    suspend fun submitAttendance(
        type: String, // "in" | "out" atau "masuk" | "pulang"
        emp: Employee,
        lat: Double,
        lng: Double,
        accuracy: Double,
        locationAgeMs: Long,
        locationTimeMillis: Long,
        faceScore: Double,
        spoofScore: Double,
        startSimilarity: Double,
        deviceId: String,
        photoJpeg: ByteArray,
    ): java.time.Instant {
        val jenis = when (type.lowercase()) {
            "in", "masuk", "check_in", "checkin" -> "masuk"
            else -> "pulang"
        }
        val res = checkIn(
            jenis = jenis,
            selfieJpeg = photoJpeg,
            lat = lat,
            lng = lng,
            accuracy = accuracy,
            mockLocation = false,
            clientTime = locationTimeMillis,
        )
        val waktu = res.optString("waktu", "")
        return try {
            java.time.Instant.parse(waktu)
        } catch (_: Exception) {
            try {
                java.time.ZonedDateTime.parse(waktu).toInstant()
            } catch (_: Exception) {
                java.time.Instant.now()
            }
        }
    }


}
