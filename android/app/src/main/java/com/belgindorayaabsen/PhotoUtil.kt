package com.belgindorayaabsen

import android.graphics.Bitmap
import java.io.ByteArrayOutputStream

/** Kompresi JPEG lokal (target ~25–50 KB untuk storage Appwrite 2 GB). */
object PhotoUtil {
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
}
