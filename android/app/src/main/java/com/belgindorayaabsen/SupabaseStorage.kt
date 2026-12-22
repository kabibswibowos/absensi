package com.belgindorayaabsen

import android.graphics.Bitmap
import android.util.Base64
import java.io.ByteArrayOutputStream

/**
 * Kompresi lokal. Upload file lewat Function Appwrite (bukan Supabase).
 * Nama object dipertahankan agar import di MainActivity/Register tidak pecah sekaligus.
 */
object SupabaseStorage {
    fun toJpeg(bmp: Bitmap, maxSide: Int = 720, quality: Int = 70): ByteArray {
        val scale = maxSide.toFloat() / maxOf(bmp.width, bmp.height).coerceAtLeast(1)
        val b = if (scale < 1f) {
            Bitmap.createScaledBitmap(
                bmp,
                (bmp.width * scale).toInt().coerceAtLeast(1),
                (bmp.height * scale).toInt().coerceAtLeast(1),
                true,
            )
        } else bmp
        return ByteArrayOutputStream().also {
            b.compress(Bitmap.CompressFormat.JPEG, quality, it)
        }.toByteArray()
    }

    fun toBase64(bmp: Bitmap, maxSide: Int = 720, quality: Int = 70): String =
        Base64.encodeToString(toJpeg(bmp, maxSide, quality), Base64.NO_WRAP)

    /** Tidak lagi mengunggah langsung; data dikirim lewat Repo/Function. */
    suspend fun upload(path: String, jpeg: ByteArray) {
        // no-op: path lama diabaikan; caller harus kirim base64 ke Function
    }

    suspend fun uploadDocument(path: String, bytes: ByteArray, contentType: String) {
        // no-op
    }
}
