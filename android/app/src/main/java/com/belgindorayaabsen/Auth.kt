package com.belgindorayaabsen

import android.app.Activity
import android.content.Context
import android.net.Uri

object Auth {
    fun init(context: Context) {
        AppwriteApi.init(context)
    }

    suspend fun signInWithGoogle(activity: Activity) {
        AppwriteApi.signInWithGoogle(activity)
    }

    fun parseRedirect(uri: Uri?): AppwriteApi.OAuthCallback? =
        AppwriteApi.parseOAuthRedirect(uri)

    /** True jika URI callback OAuth berisi userId+secret dan sesi disimpan. */
    fun handleRedirect(uri: Uri?): Boolean {
        if (uri == null) return false
        return AppwriteApi.handleOAuthRedirect(uri)
    }

    suspend fun completeOAuth(userId: String, secret: String): Boolean =
        AppwriteApi.completeOAuthSession(userId, secret)

    suspend fun signOut(context: Context? = null) {
        AppwriteApi.signOut()
    }

    suspend fun isLoggedIn(): Boolean = AppwriteApi.uid() != null

    suspend fun requireUid(): String =
        AppwriteApi.uid() ?: error("Belum login")
}
