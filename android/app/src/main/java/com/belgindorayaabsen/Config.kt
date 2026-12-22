package com.belgindorayaabsen

import java.time.DayOfWeek
import java.time.ZoneId

object Config {
    const val APPWRITE_ENDPOINT = "https://sgp.cloud.appwrite.io/v1"
    const val APPWRITE_PROJECT = "6b28d1ee00115d5b8027"

    val ZONE: ZoneId = ZoneId.of("Asia/Jakarta")

    /** Hari kerja untuk pengingat harian. Ubah sesuai kebijakan perusahaan. */
    val WORK_DAYS = setOf(
        DayOfWeek.MONDAY, DayOfWeek.TUESDAY, DayOfWeek.WEDNESDAY,
        DayOfWeek.THURSDAY, DayOfWeek.FRIDAY, DayOfWeek.SATURDAY
    )
}
