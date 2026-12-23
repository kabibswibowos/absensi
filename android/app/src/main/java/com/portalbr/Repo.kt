package com.portalbr

import android.util.Base64
import io.appwrite.enums.OAuthProvider
import io.appwrite.exceptions.AppwriteException
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate
import java.time.LocalTime
import java.util.UUID
import java.time.format.DateTimeFormatter

object Repo {
    class AppUser(val uid: String, val email: String?, val displayName: String?)
    @Volatile var user: AppUser? = null
        private set

    suspend fun loadUser(): AppUser? = try {
        val u = Api.account.get()
        AppUser(u.id, u.email, u.name).also { user = it }
    } catch (e: AppwriteException) {
        if (e.code == 401) user = null
        user
    }

    suspend fun googleSignIn(activity: androidx.activity.ComponentActivity) {
        Api.account.createOAuth2Session(activity, OAuthProvider.GOOGLE)
        loadUser()
    }

    suspend fun signOut() { try { Api.account.deleteSession("current") } finally { user = null } }

    private fun pending(): Nothing = throw IllegalStateException("Fitur ini sedang dipindahkan ke Appwrite (tahap berikutnya).")

    private suspend fun rows(aksi: String): List<Map<String, Any?>> {
        val arr = Api.call(aksi).optJSONArray("rows") ?: return emptyList()
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            o.keys().asSequence().associateWith { k -> o.optString(k) as Any? }
        }
    }

    suspend fun holidays(year: Int): List<Map<String, Any?>> {
        val arr = Api.call("list_holidays", JSONObject().put("year", year)).optJSONArray("holidays") ?: return emptyList()
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            mapOf("date" to o.optString("tanggal"), "name" to o.optString("name"),
                "type" to if (o.optString("jenis") in listOf("nasional", "national")) "national" else "joint_leave")
        }
    }

    suspend fun notifications(): List<Map<String, Any?>> = rows("notifications")
    suspend fun office(): OfficeConfig {
        val payload = Api.call("office_config").optJSONObject("office")
            ?: throw ApiError("Konfigurasi kantor tidak diterima dari server.")
        return OfficeConfig.fromJson(payload)
    }

    suspend fun employee(uid: String): Employee? {
        val p = Api.call("profile").optJSONObject("profil") ?: return null
        @Suppress("UNCHECKED_CAST")
        return Employee.from(Doc(uid, jsonToAny(p) as Map<String, Any?>))
    }

    suspend fun registrationRejection(uid: String): RegistrationRejection? = null

    suspend fun respondToInterview(response: String) {
        require(response == "attending" || response == "cannot_attend")
        Api.call("konfirmasi", JSONObject().put("jawaban", response))
    }

    suspend fun createEmployee(uid: String, data: Map<String, Any?>) { Api.call("daftar", JSONObject(data)) }

    suspend fun registerFace(uid: String, embedding: List<Float>, masterPhoto: String, spoofScore: Double) {
        require(embedding.size == Employee.DIM * 3) { "Templat wajah tidak lengkap." }
        Api.call("wajah", JSONObject().put("embedding", JSONArray(embedding.map { Math.round(it * 100000.0) / 100000.0 }))
            .put("path", masterPhoto).put("spoofScore", spoofScore).put("consentVersion", Consent.VERSION))
    }

    suspend fun myMasterPhotoUrl(): String? = Api.call("fotoSaya").optString("url").ifBlank { null }

    suspend fun cleanupUnreferencedPhoto(path: String) { Api.call("bersihkan", JSONObject().put("path", path)) }

    fun todayId(uid: String) = "${uid}_${LocalDate.now(Config.ZONE).toString().replace("-", "")}"
    @Volatile var lastLateLevel: String = "normal"
        private set

    @Suppress("UNCHECKED_CAST")
    private fun dayDoc(id: String, o: JSONObject?): Doc = if (o == null) Doc(id) else Doc(id, jsonToAny(o) as Map<String, Any?>)

    suspend fun today(uid: String): DocumentSnapshot = dayDoc(todayId(uid), Api.call("hariIni").optJSONObject("doc"))
    suspend fun todayServer(uid: String): DocumentSnapshot = today(uid)

    // ---- Tahap berikutnya: absensi, izin, lembur, koordinator ----
    suspend fun submitAttendance(
        type: String, emp: Employee, lat: Double, lng: Double, accuracy: Double, locationAgeMs: Long,
        locationTimeMillis: Long, faceScore: Double, spoofScore: Double, startSimilarity: Double,
        deviceId: String, photoJpeg: ByteArray
    ): Timestamp {
        require(type == "checkIn" || type == "checkOut") { "Jenis absensi tidak valid." }
        require(photoJpeg.isNotEmpty() && photoJpeg.size <= 2 * 1024 * 1024) { "Ukuran foto absensi tidak valid atau terlalu besar." }
        val body = JSONObject().put("type", type).put("lat", lat).put("lng", lng).put("accuracy", accuracy)
            .put("locationAgeMs", locationAgeMs).put("locationTimeMillis", locationTimeMillis)
            .put("requestId", UUID.nameUUIDFromBytes("${emp.uid}|${type}|${LocalDate.now(Config.ZONE)}".toByteArray()).toString())
            .put("faceScore", faceScore).put("spoofScore", spoofScore).put("startSimilarity", startSimilarity)
            .put("deviceId", deviceId).put("clientTime", System.currentTimeMillis())
            .put("photoBase64", Base64.encodeToString(photoJpeg, Base64.NO_WRAP))
        val res = Api.call("absen", body)
        lastLateLevel = res.optString("lateLevel", "normal")
        return Timestamp(res.getLong("timestampMillis"))
    }
    suspend fun submitAbsence(uid: String, emp: Employee, startDate: String, endDate: String, reason: String, category: String, photoPath: String?) { pending() }
    suspend fun submitLatePermission(uid: String, emp: Employee, date: String, reason: String, requestedTime: String, photoPath: String? = null) { pending() }
    suspend fun approvedLatePermission(uid: String, date: String): DocumentSnapshot? = null
    suspend fun activeOvertime(uid: String): DocumentSnapshot? = null
    suspend fun startOvertime(emp: Employee, reason: String, endTime: String): String = pending()
    suspend fun registerMandorNotificationToken() { }
    suspend fun mandorOvertimes(): List<Map<String, Any?>> = emptyList()
    suspend fun reviewMandorOvertime(id: String, decision: String) { pending() }
    suspend fun overtimeHistory(uid: String): List<OvertimeRecord> = emptyList()
    suspend fun absenceHistory(uid: String): List<AbsenceRecord> = emptyList()
    suspend fun permissionHistory(uid: String): List<PermissionRecord> = emptyList()
    suspend fun history(uid: String, emp: Employee): List<DayRecord> {
        val arr = Api.call("riwayat").optJSONArray("riwayat") ?: return emptyList()
        return (0 until arr.length()).map { i ->
            val d = dayDoc(arr.getJSONObject(i).optString("date"), arr.getJSONObject(i))
            val inTs = d.getTimestamp("checkIn.ts")
            val outTs = d.getTimestamp("checkOut.ts")
            DayRecord(d.getString("date") ?: "", inTs?.let { fmt(it) }, outTs?.let { fmt(it) },
                inTs?.let { lateMinutes(it, d.getString("schedule.startTime") ?: emp.workStart) } ?: 0)
        }
    }

        private val tf = DateTimeFormatter.ofPattern("HH:mm")
    fun fmt(t: Timestamp): String = t.toDate().toInstant().atZone(Config.ZONE).toLocalTime().format(tf)

    /** Terlambat bila menit masuk lebih besar dari jam mulai (08:00 pas = tepat waktu). */
    fun lateMinutes(t: Timestamp, workStart: String): Int {
        val start = LocalTime.parse(workStart)
        val at = t.toDate().toInstant().atZone(Config.ZONE).toLocalTime().withSecond(0).withNano(0)
        val diff = java.time.Duration.between(start, at).toMinutes().toInt()
        return if (diff > 0) diff else 0
    }
}
