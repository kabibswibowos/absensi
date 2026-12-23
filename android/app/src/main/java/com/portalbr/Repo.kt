package com.portalbr

import android.util.Base64
import io.appwrite.enums.OAuthProvider
import io.appwrite.exceptions.AppwriteException
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter
import java.util.UUID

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

    private fun parseTs(v: Any?): Timestamp? = when (v) {
        is Number -> Timestamp(v.toLong())
        is String -> runCatching { Timestamp(OffsetDateTime.parse(v).toInstant().toEpochMilli()) }.getOrNull()
        else -> null
    }

    private fun jsonMap(o: JSONObject): Map<String, Any?> = jsonToAny(o) as? Map<String, Any?> ?: emptyMap()
    suspend fun holidays(year: Int): List<Map<String, Any?>> {
        val arr = Api.call("list_holidays", JSONObject().put("year", year)).optJSONArray("holidays") ?: return emptyList()
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            mapOf("date" to o.optString("tanggal"), "name" to o.optString("name"),
                "type" to if (o.optString("jenis") in listOf("nasional", "national")) "national" else "joint_leave")
        }
    }

    suspend fun notifications(): List<Map<String, Any?>> {
        val arr = Api.call("notifications").optJSONArray("rows") ?: return emptyList()
        return (0 until arr.length()).map { jsonMap(arr.getJSONObject(it)) }
    }

    suspend fun office(): OfficeConfig {
        val payload = Api.call("office_config").optJSONObject("office")
            ?: throw ApiError("Konfigurasi kantor tidak diterima dari server.")
        return OfficeConfig.fromJson(payload)
    }

    suspend fun employee(uid: String): Employee? {
        val p = Api.call("profile").optJSONObject("profil") ?: return null
        return Employee.from(Doc(uid, jsonMap(p)))
    }

    suspend fun registrationRejection(uid: String): RegistrationRejection? = null

    suspend fun respondToInterview(response: String) {
        require(response == "attending" || response == "cannot_attend")
        Api.call("respond_interview", JSONObject().put("response", response))
    }

    suspend fun createEmployee(uid: String, data: Map<String, Any?>) {
        val payload = JSONObject(data)
        if (payload.has("ktpBase64")) {
            payload.put("ktpPhoto", payload.optString("ktpBase64"))
            payload.remove("ktpBase64")
        }
        Api.call("register", payload)
    }

    /** masterPhoto adalah Base64 JPEG; file disimpan oleh Function Appwrite, bukan Supabase. */
    suspend fun registerFace(uid: String, embedding: List<Float>, masterPhoto: String, spoofScore: Double) {
        require(embedding.size == Employee.DIM * 3) { "Templat wajah tidak lengkap." }
        Api.call("register_face", JSONObject()
            .put("embedding", JSONArray(embedding.map { (it * 100000f).toInt() / 100000f }))
            .put("masterPhoto", masterPhoto)
            .put("spoofScore", spoofScore)
            .put("consentVersion", Consent.VERSION))
    }

    suspend fun myMasterPhotoUrl(): String? = null // Foto privat tidak diekspos sebagai URL publik.
    suspend fun cleanupUnreferencedPhoto(path: String) {
        if (path.isNotBlank()) Api.call("hapus_lampiran", JSONObject().put("fileId", path))
    }

    fun todayId(uid: String) = "${uid}_${LocalDate.now(Config.ZONE).toString().replace("-", "") }"
    @Volatile var lastLateLevel: String = "normal"
        private set

    private fun dayDoc(id: String, o: JSONObject?): Doc = if (o == null) Doc(id) else Doc(id, jsonMap(o))

    suspend fun today(uid: String): DocumentSnapshot = dayDoc(todayId(uid), Api.call("today").optJSONObject("doc"))
    suspend fun todayServer(uid: String): DocumentSnapshot = today(uid)

    suspend fun submitAttendance(
        type: String, emp: Employee, lat: Double, lng: Double, accuracy: Double, locationAgeMs: Long,
        locationTimeMillis: Long, faceScore: Double, spoofScore: Double, startSimilarity: Double,
        deviceId: String, photoJpeg: ByteArray
    ): Timestamp {
        require(type == "checkIn" || type == "checkOut") { "Jenis absensi tidak valid." }
        require(photoJpeg.isNotEmpty() && photoJpeg.size <= 2 * 1024 * 1024) { "Ukuran foto absensi tidak valid atau terlalu besar." }
        val action = if (type == "checkIn") "absen_masuk" else "absen_pulang"
        val body = JSONObject().put("lat", lat).put("lng", lng).put("accuracy", accuracy)
            .put("locationAgeMs", locationAgeMs).put("locationTimeMillis", locationTimeMillis)
            .put("requestId", UUID.nameUUIDFromBytes("${emp.uid}|${type}|${LocalDate.now(Config.ZONE)}".toByteArray()).toString())
            .put("faceScore", faceScore).put("spoofScore", spoofScore).put("startSimilarity", startSimilarity)
            .put("deviceId", deviceId).put("clientTime", System.currentTimeMillis())
            .put("foto", Base64.encodeToString(photoJpeg, Base64.NO_WRAP))
        val res = Api.call(action, body)
        val raw = res.optString("waktu")
        val ts = parseTs(raw) ?: throw ApiError("Server menyimpan absensi tetapi tidak mengembalikan waktu yang valid.")
        lastLateLevel = when (res.optString("statusKeterlambatan")) {
            "light" -> "ringan"
            "heavy" -> "berat"
            "menunggu_hr" -> "berat_menunggu_hr"
            else -> "normal"
        }
        return ts
    }

    suspend fun submitAbsence(uid: String, emp: Employee, startDate: String, endDate: String, reason: String, category: String, photoPath: String?) {
        Api.call("ajukan_izin", JSONObject().put("startDate", startDate).put("endDate", endDate)
            .put("reason", reason).put("category", category).put("attachment", photoPath ?: ""))
    }

    suspend fun submitLatePermission(uid: String, emp: Employee, date: String, reason: String, requestedTime: String, photoPath: String?) {
        Api.call("ajukan_terlambat", JSONObject().put("date", date).put("reason", reason)
            .put("requestedTime", requestedTime).put("attachment", photoPath ?: ""))
    }

    suspend fun approvedLatePermission(uid: String, date: String): DocumentSnapshot? {
        val o = Api.call("cek_izin_terlambat", JSONObject().put("date", date))
        return if (o.optBoolean("approved")) Doc(date, jsonMap(o)) else null
    }

    suspend fun activeOvertime(uid: String): DocumentSnapshot? {
        val o = Api.call("lembur_aktif").optJSONObject("lembur") ?: return null
        return Doc(o.optString("$" + "id"), jsonMap(o))
    }

    suspend fun startOvertime(emp: Employee, reason: String, endTime: String): String {
        val start = LocalTime.now(Config.ZONE).format(DateTimeFormatter.ofPattern("HH:mm"))
        val o = Api.call("ajukan_lembur", JSONObject().put("start", start).put("end", endTime).put("note", reason))
        return if (o.optBoolean("isMandiri")) "hr_pending" else "coord_pending"
    }

    suspend fun registerMandorNotificationToken() { /* FCM token didaftarkan oleh modul notifikasi saat token tersedia. */ }

    suspend fun mandorOvertimes(): List<Map<String, Any?>> {
        val arr = Api.call("list_lembur_koordinator").optJSONArray("rows") ?: return emptyList()
        return (0 until arr.length()).map { jsonMap(arr.getJSONObject(it)) }
    }

    suspend fun reviewMandorOvertime(id: String, decision: String) {
        require(decision == "confirm" || decision == "reject")
        Api.call("konfirmasi_lembur", JSONObject().put("lemburId", id).put("keputusan", decision))
    }

    suspend fun overtimeHistory(uid: String): List<OvertimeRecord> {
        val arr = Api.call("riwayat_lembur").optJSONArray("rows") ?: return emptyList()
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            val start = o.optString("start").ifBlank { null }
            val end = o.optString("end").ifBlank { null }
            val duration = runCatching { java.time.Duration.between(LocalTime.parse(start ?: "00:00"), LocalTime.parse(end ?: "00:00")).toMinutes().toInt().let { if (it < 0) it + 1440 else it } }.getOrDefault(0)
            OvertimeRecord(o.optString("$" + "id"), o.optString("tanggal"), start, end, o.optString("note"), o.optString("status"), duration)
        }
    }

    suspend fun absenceHistory(uid: String): List<AbsenceRecord> {
        val arr = Api.call("riwayat_izin").optJSONArray("rows") ?: return emptyList()
        return (0 until arr.length()).map { i -> val o = arr.getJSONObject(i); AbsenceRecord(o.optString("startDate"), o.optString("reason"), o.optString("status", "pending"), o.optString("endDate")) }
    }

    suspend fun permissionHistory(uid: String): List<PermissionRecord> {
        val arr = Api.call("riwayat_izin").optJSONArray("rows") ?: return emptyList()
        return (0 until arr.length()).map { i -> val o = arr.getJSONObject(i); PermissionRecord(o.optString("startDate"), o.optString("endDate"), o.optString("category"), o.optString("reason"), o.optString("status", "pending"), o.optString("requestedTime").ifBlank { null }) }
    }

    suspend fun history(uid: String, emp: Employee): List<DayRecord> {
        val arr = Api.call("riwayat_absen").optJSONArray("riwayat") ?: return emptyList()
        val grouped = linkedMapOf<String, Pair<Timestamp?, Timestamp?>>()
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val date = o.optString("tanggal")
            val old = grouped[date] ?: (null to null)
            val ts = parseTs(o.optString("waktu"))
            grouped[date] = if (o.optString("jenis") == "masuk") old.copy(first = ts ?: old.first) else old.copy(second = ts ?: old.second)
        }
        return grouped.entries.map { entry ->
            val date: String = entry.key
            val pair: Pair<Timestamp?, Timestamp?> = entry.value
            DayRecord(date, pair.first?.let { fmt(it) }, pair.second?.let { fmt(it) }, pair.first?.let { lateMinutes(it, emp.workStart) } ?: 0)
        }
    }

    private val tf = DateTimeFormatter.ofPattern("HH:mm")
    fun fmt(t: Timestamp): String = t.toDate().toInstant().atZone(Config.ZONE).toLocalTime().format(tf)

    fun lateMinutes(t: Timestamp, workStart: String): Int {
        val start = LocalTime.parse(workStart)
        val at = t.toDate().toInstant().atZone(Config.ZONE).toLocalTime().withSecond(0).withNano(0)
        val diff = java.time.Duration.between(start, at).toMinutes().toInt()
        return if (diff > 0) diff else 0
    }
}
