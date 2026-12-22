package com.belgindorayaabsen

import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.ZonedDateTime

/** Pengaturan kantor (dok/office di Appwrite). */
data class OfficeConfig(
    val lat: Double = -7.050674,
    val lng: Double = 110.632633,
    val radiusM: Double = 100.0,
    val maxAccuracyM: Double = 50.0,
    val faceThreshold: Double = 0.65,
    val spoofThreshold: Double = 1.00,
    val hrContact: String = "kabib.belgindo@gmail.com",
) {
    companion object {
        fun from(map: Map<String, Any?>?): OfficeConfig {
            if (map.isNullOrEmpty()) return OfficeConfig()
            val def = OfficeConfig()
            fun d(key: String, fallback: Double) =
                (map[key] as? Number)?.toDouble() ?: fallback
            return OfficeConfig(
                lat = d("lat", def.lat),
                lng = d("lng", def.lng),
                radiusM = d("radiusM", def.radiusM),
                maxAccuracyM = d("maxAccuracyM", def.maxAccuracyM),
                faceThreshold = d("faceThreshold", def.faceThreshold),
                spoofThreshold = d("spoofThreshold", def.spoofThreshold),
                hrContact = map["hrContact"]?.toString() ?: def.hrContact,
            )
        }

        fun fromJson(o: JSONObject?): OfficeConfig {
            if (o == null) return OfficeConfig()
            val map = o.keys().asSequence().associateWith { key ->
                val v = o.get(key)
                if (v == JSONObject.NULL) null else v
            }
            return from(map)
        }
    }
}

data class Employee(
    val uid: String,
    val name: String,
    val email: String,
    val phone: String,
    val position: String,
    val status: String,
    val workStart: String,
    val workEnd: String,
    val workDays: List<Int> = emptyList(),
    val shiftLabel: String = "normal",
    val deviceId: String,
    val employeeId: String,
    val masterPhoto: String,
    val interviewAt: Instant?,
    val interviewNote: String,
    val interviewResponse: String,
    val faceEnrollmentUntil: Instant?,
    val face: List<FloatArray>,
    val isCoordinator: Boolean = false,
    val division: String = "",
) {
    val active get() = status == "active" && position.isNotBlank()

    companion object {
        const val DIM = 192

        fun fromMap(uid: String, m: Map<String, Any?>): Employee {
            val flat = when (val emb = m["faceEmbedding"]) {
                is List<*> -> emb.mapNotNull { (it as? Number)?.toFloat() }
                is String -> {
                    try {
                        val arr = JSONArray(emb)
                        (0 until arr.length()).map { arr.getDouble(it).toFloat() }
                    } catch (_: Exception) {
                        emptyList()
                    }
                }
                else -> emptyList()
            }
            val templates = flat.chunked(DIM).filter { it.size == DIM }.map { it.toFloatArray() }
            return Employee(
                uid = uid,
                name = m["name"]?.toString().orEmpty(),
                email = when (val e = m["email"]) {
                    is List<*> -> e.firstOrNull()?.toString().orEmpty()
                    else -> e?.toString().orEmpty()
                },
                phone = m["phone"]?.toString().orEmpty(),
                position = m["position"]?.toString().orEmpty(),
                status = m["status"]?.toString().orEmpty().ifBlank { "pending" },
                workStart = m["workStart"]?.toString()?.ifBlank { null } ?: "08:00",
                workEnd = m["workEnd"]?.toString()?.ifBlank { null } ?: "16:00",
                workDays = emptyList(),
                shiftLabel = WorkSchedule.normalizeLabel(
                    m["jadwal"]?.toString() ?: m["shiftLabel"]?.toString() ?: m["shift"]?.toString()
                ),
                deviceId = m["deviceId"]?.toString().orEmpty(),
                employeeId = m["employeeId"]?.toString().orEmpty(),
                masterPhoto = m["masterPhoto"]?.toString().orEmpty(),
                interviewAt = parseInstant(m["interviewAt"]),
                interviewNote = m["interviewNote"]?.toString().orEmpty(),
                interviewResponse = m["interviewResponse"]?.toString() ?: "pending",
                faceEnrollmentUntil = parseInstant(m["faceEnrollmentUntil"]),
                face = templates,
                isCoordinator = m["isCoordinator"] == true || m["isCoordinator"]?.toString() == "true",
                division = m["division"]?.toString().orEmpty(),
            )
        }

        fun fromJson(uid: String, o: JSONObject): Employee {
            val map = mutableMapOf<String, Any?>()
            o.keys().forEach { key ->
                val v = o.get(key)
                map[key] = if (v == JSONObject.NULL) null else v
            }
            return fromMap(uid, map)
        }

        private fun parseInstant(v: Any?): Instant? {
            if (v == null) return null
            val s = v.toString().ifBlank { return null }
            return try {
                Instant.parse(s)
            } catch (_: Exception) {
                try {
                    ZonedDateTime.parse(s).toInstant()
                } catch (_: Exception) {
                    null
                }
            }
        }
    }
}

/** Satu baris absensi (masuk/pulang) dari tabel absensi. */
data class AttendanceEntry(
    val id: String = "",
    val uid: String = "",
    val tanggal: String = "",
    val jenis: String = "",
    val waktu: Instant? = null,
    val foto: String = "",
    val statusKeterlambatan: String = "",
    val sessionId: String = "",
    val outsideRadius: Boolean = false,
    val distanceM: Double? = null,
    val jadwalLabel: String = "",
    val jamMulai: String = "",
    val jamPulang: String = "",
) {
    companion object {
        fun fromMap(m: Map<String, Any?>): AttendanceEntry = AttendanceEntry(
            id = m["\$id"]?.toString() ?: m["_id"]?.toString().orEmpty(),
            uid = m["uid"]?.toString().orEmpty(),
            tanggal = m["tanggal"]?.toString().orEmpty(),
            jenis = m["jenis"]?.toString().orEmpty(),
            waktu = Employee.Companion.run {
                // reuse parse via reflection-free helper
                try {
                    Instant.parse(m["waktu"].toString())
                } catch (_: Exception) {
                    try {
                        ZonedDateTime.parse(m["waktu"].toString()).toInstant()
                    } catch (_: Exception) {
                        null
                    }
                }
            },
            foto = m["foto"]?.toString().orEmpty(),
            statusKeterlambatan = m["statusKeterlambatan"]?.toString().orEmpty(),
            sessionId = m["sessionId"]?.toString().orEmpty(),
            outsideRadius = m["outsideRadius"] == true || m["outsideRadius"]?.toString() == "true",
            distanceM = (m["distanceM"] as? Number)?.toDouble(),
            jadwalLabel = m["jadwalLabel"]?.toString().orEmpty(),
            jamMulai = m["jamMulai"]?.toString().orEmpty(),
            jamPulang = m["jamPulang"]?.toString().orEmpty(),
        )

        fun fromJson(o: JSONObject): AttendanceEntry {
            val map = mutableMapOf<String, Any?>()
            o.keys().forEach { k ->
                val v = o.get(k)
                map[k] = if (v == JSONObject.NULL) null else v
            }
            return fromMap(map)
        }
    }
}

/** Ringkasan hari (untuk riwayat UI). */
data class DayRecord(
    val date: String,
    val inTime: String?,
    val outTime: String?,
    val lateMinutes: Int,
    val statusKeterlambatan: String = "",
    val sessionId: String = "",
)

data class AbsenceRecord(val date: String, val reason: String, val status: String, val endDate: String = "")

data class PermissionRecord(
    val date: String,
    val endDate: String,
    val category: String,
    val reason: String,
    val status: String,
    val requestedTime: String?,
)

data class OvertimeRecord(
    val id: String,
    val date: String,
    val startTime: String?,
    val endTime: String?,
    val reason: String,
    val status: String,
    val durationMinutes: Int,
)

data class RegistrationRejection(
    val status: String,
    val rejectedAt: Instant?,
    val expiresAt: Instant?,
)

object NameFmt {
    fun title(s: String): String {
        val sb = StringBuilder(s.length)
        var cap = true
        for (c in s) {
            if (c.isLetter()) {
                sb.append(if (cap) c.uppercaseChar() else c.lowercaseChar())
                cap = false
            } else {
                sb.append(c)
                cap = (c == ' ' || c == '-' || c == '.' || c == '\'')
            }
        }
        return sb.toString()
    }
}
