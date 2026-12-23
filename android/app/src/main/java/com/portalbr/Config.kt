package com.portalbr

import java.time.DayOfWeek
import java.time.ZoneId

object Config {
    const val SUPABASE_URL = "https://hxklalphvqoogynlsgks.supabase.co"
    const val SUPABASE_KEY = "sb_publishable_6TDXmPzXYCdrdoLAqBvStA_n6iVpXjA" // kunci publik (aman di app)
    const val BUCKET = "absensi"

    val ZONE: ZoneId = ZoneId.of("Asia/Jakarta")

    /** Hari kerja untuk pengingat harian. Ubah sesuai kebijakan perusahaan. */
    val WORK_DAYS = setOf(
        DayOfWeek.MONDAY, DayOfWeek.TUESDAY, DayOfWeek.WEDNESDAY,
        DayOfWeek.THURSDAY, DayOfWeek.FRIDAY, DayOfWeek.SATURDAY
    )
}
