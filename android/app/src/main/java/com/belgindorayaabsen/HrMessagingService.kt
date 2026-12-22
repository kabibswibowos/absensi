package com.belgindorayaabsen

import android.app.Service
import android.content.Intent
import android.os.IBinder

/**
 * Placeholder — FCM Firebase dihapus saat migrasi Appwrite.
 * Notifikasi Mandor/HR dapat ditambahkan kembali lewat FCM terpisah atau push Appwrite.
 * Kelas ini tidak lagi terdaftar di AndroidManifest.
 */
class HrMessagingService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null
}
