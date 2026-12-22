package com.belgindorayaabsen

import java.time.DayOfWeek
import java.time.ZoneId

object Config {
    /** Web client ID Google (OAuth) — sama dengan yang diisi di Appwrite Auth > Google. */
    const val WEB_CLIENT_ID =
        "892028468317-4dkuld9k0fihr3e4t865r9imobqv4ao6.apps.googleusercontent.com"

    /** Appwrite Cloud (Singapura). */
    const val APPWRITE_ENDPOINT = "https://sgp.cloud.appwrite.io/v1"
    const val APPWRITE_PROJECT = "6b28d1ee00115d5b8027"
    const val APPWRITE_FUNCTION_ID = "api"
    const val APPWRITE_DATABASE = "belgindo"
    const val APPWRITE_BUCKET = "berkas"

    /** Deep-link callback OAuth Appwrite (harus sama dengan scheme di AndroidManifest). */
    const val OAUTH_SUCCESS = "appwrite-callback-6b28d1ee00115d5b8027://auth"
    const val OAUTH_FAILURE = "appwrite-callback-6b28d1ee00115d5b8027://auth"

    val ZONE: ZoneId = ZoneId.of("Asia/Jakarta")

    val WORK_DAYS = setOf(
        DayOfWeek.MONDAY, DayOfWeek.TUESDAY, DayOfWeek.WEDNESDAY,
        DayOfWeek.THURSDAY, DayOfWeek.FRIDAY, DayOfWeek.SATURDAY
    )
}
