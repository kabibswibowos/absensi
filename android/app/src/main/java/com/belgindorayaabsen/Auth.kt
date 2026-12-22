package com.belgindorayaabsen

import android.app.Activity
import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Auth Google → sesi Appwrite.
 *
 * Di MainActivity:
 *  - ganti FirebaseAuth.signIn... menjadi Auth.signInWithGoogle(activity)
 *  - ganti FirebaseAuth.signOut menjadi Auth.signOut(context)
 *  - ganti Repo.user (FirebaseUser) menjadi Repo.user() (suspend)
 */
object Auth {
    fun init(context: Context) {
        AppwriteApi.init(context)
    }

    suspend fun signInWithGoogle(activity: Activity) {
        AppwriteApi.signInWithGoogle(activity)
    }

    suspend fun signOut(context: Context? = null) {
        AppwriteApi.signOut()
        // Credential Manager clear opsional di MainActivity (ClearCredentialStateRequest)
    }

    suspend fun isLoggedIn(): Boolean = AppwriteApi.uid() != null

    suspend fun requireUid(): String =
        AppwriteApi.uid() ?: error("Belum login")
}
