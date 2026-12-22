package com.belgindorayaabsen

import android.content.Context
import io.appwrite.Client
import io.appwrite.enums.OAuthProvider
import io.appwrite.exceptions.AppwriteException
import io.appwrite.services.Account
import io.appwrite.services.Functions
import io.appwrite.services.Storage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/**
 * Lapisan tunggal ke Appwrite: sesi Google, pemanggilan Function `api`, storage.
 * Tidak menyimpan API key admin di APK — hanya JWT sesi pengguna.
 */
object AppwriteApi {
    @Volatile private var client: Client? = null
    @Volatile private var account: Account? = null
    @Volatile private var functions: Functions? = null
    @Volatile private var storage: Storage? = null

    fun init(ctx: Context) {
        if (client != null) return
        val c = Client(ctx.applicationContext)
            .setEndpoint(Config.APPWRITE_ENDPOINT)
            .setProject(Config.APPWRITE_PROJECT)
            .setSelfSigned(false)
        client = c
        account = Account(c)
        functions = Functions(c)
        storage = Storage(c)
    }

    private fun requireClient(): Client =
        client ?: error("AppwriteApi.init(context) belum dipanggil.")

    fun accountService(): Account = account ?: Account(requireClient()).also { account = it }
    fun functionsService(): Functions = functions ?: Functions(requireClient()).also { functions = it }
    fun storageService(): Storage = storage ?: Storage(requireClient()).also { storage = it }

    /** Sesi aktif, atau null. */
    suspend fun currentUser(): io.appwrite.models.User<Map<String, Any>>? = withContext(Dispatchers.IO) {
        try {
            accountService().get()
        } catch (_: AppwriteException) {
            null
        }
    }

    suspend fun uid(): String? = currentUser()?.id

    /**
     * Login Google lewat OAuth Appwrite (browser/Custom Tab).
     * Redirect scheme harus terdaftar di AndroidManifest dan di Console Appwrite (platform Android).
     */
    suspend fun signInWithGoogle(activity: android.app.Activity) = withContext(Dispatchers.Main) {
        accountService().createOAuth2Session(
            activity = activity,
            provider = OAuthProvider.GOOGLE,
            success = Config.OAUTH_SUCCESS,
            failure = Config.OAUTH_FAILURE,
        )
    }

    suspend fun signOut() = withContext(Dispatchers.IO) {
        try {
            accountService().deleteSessions()
        } catch (_: Exception) {
            try {
                accountService().deleteSession("current")
            } catch (_: Exception) {
            }
        }
    }

    /**
     * Panggil Function `api` dengan body JSON { action, ... }.
     * Timeout 60 detik (foto + cold start).
     */
    suspend fun call(action: String, payload: Map<String, Any?> = emptyMap()): JSONObject =
        withContext(Dispatchers.IO) {
            val body = JSONObject()
            body.put("action", action)
            payload.forEach { (k, v) ->
                when (v) {
                    null -> body.put(k, JSONObject.NULL)
                    is Number -> body.put(k, v)
                    is Boolean -> body.put(k, v)
                    is String -> body.put(k, v)
                    is Map<*, *> -> body.put(k, JSONObject(v as Map<*, *>))
                    is List<*> -> body.put(k, JSONArray(v))
                    else -> body.put(k, v.toString())
                }
            }
            val exec = functionsService().createExecution(
                functionId = Config.APPWRITE_FUNCTION_ID,
                body = body.toString(),
                xasync = false,
                method = io.appwrite.enums.ExecutionMethod.POST,
                headers = mapOf("content-type" to "application/json"),
            )
            val statusCode = exec.statusCode
            val raw = exec.responseBody.ifBlank { "{}" }
            val json = try {
                JSONObject(raw)
            } catch (_: Exception) {
                JSONObject().put("error", raw).put("code", statusCode)
            }
            if (statusCode >= 400 && !json.has("error")) {
                json.put("error", json.optString("message", "HTTP $statusCode"))
                json.put("code", statusCode)
            }
            if (json.optInt("code", 0) >= 400 || json.has("error") && statusCode >= 400) {
                val msg = json.optString("error", json.optString("detail", "Gagal ($statusCode)"))
                throw AppwriteApiException(msg, json.optInt("code", statusCode), json)
            }
            json
        }

    /** URL lihat file (butuh sesi login). */
    fun fileViewUrl(fileId: String): String =
        "${Config.APPWRITE_ENDPOINT}/storage/buckets/${Config.APPWRITE_BUCKET}/files/$fileId/view?project=${Config.APPWRITE_PROJECT}"
}

class AppwriteApiException(
    message: String,
    val code: Int = 400,
    val body: JSONObject? = null,
) : Exception(message)
