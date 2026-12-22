package com.belgindorayaabsen

import android.app.Activity
import android.content.Context
import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Klien Appwrite berbasis REST (OkHttp).
 * Tidak menyimpan API key admin — hanya cookie/JWT sesi pengguna.
 */
object AppwriteApi {
    private val jsonType = "application/json; charset=utf-8".toMediaType()
    private val http = OkHttpClient.Builder()
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .build()

    @Volatile private var appContext: Context? = null
    /** Session secret dari Appwrite (disimpan di SharedPreferences). */
    @Volatile private var sessionSecret: String? = null
    @Volatile private var cachedUserId: String? = null
    @Volatile private var cachedEmail: String? = null
    @Volatile private var cachedName: String? = null

    private const val PREF = "appwrite_session"
    private const val KEY_SECRET = "secret"
    private const val KEY_UID = "uid"
    private const val KEY_EMAIL = "email"
    private const val KEY_NAME = "name"

    fun init(ctx: Context) {
        appContext = ctx.applicationContext
        val p = ctx.applicationContext.getSharedPreferences(PREF, Context.MODE_PRIVATE)
        sessionSecret = p.getString(KEY_SECRET, null)
        cachedUserId = p.getString(KEY_UID, null)
        cachedEmail = p.getString(KEY_EMAIL, null)
        cachedName = p.getString(KEY_NAME, null)
    }

    private fun prefs() =
        appContext?.getSharedPreferences(PREF, Context.MODE_PRIVATE)
            ?: error("AppwriteApi.init(context) belum dipanggil")

    private fun saveSession(secret: String, uid: String, email: String?, name: String?) {
        sessionSecret = secret
        cachedUserId = uid
        cachedEmail = email
        cachedName = name
        prefs().edit()
            .putString(KEY_SECRET, secret)
            .putString(KEY_UID, uid)
            .putString(KEY_EMAIL, email)
            .putString(KEY_NAME, name)
            .apply()
    }

    private fun clearSession() {
        sessionSecret = null
        cachedUserId = null
        cachedEmail = null
        cachedName = null
        prefs().edit().clear().apply()
    }

    data class UserInfo(val id: String, val email: String?, val name: String?)

    suspend fun currentUser(): UserInfo? = withContext(Dispatchers.IO) {
        val secret = sessionSecret ?: return@withContext null
        try {
            val req = Request.Builder()
                .url("${Config.APPWRITE_ENDPOINT}/account")
                .header("X-Appwrite-Project", Config.APPWRITE_PROJECT)
                .header("X-Appwrite-Session", secret)
                .get()
                .build()
            http.newCall(req).execute().use { resp ->
                val body = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) {
                    if (resp.code == 401) clearSession()
                    return@withContext null
                }
                val o = JSONObject(body)
                val uid = o.optString("\$id").ifBlank { o.optString("id") }
                val email = o.optString("email").ifBlank { null }
                val name = o.optString("name").ifBlank { null }
                cachedUserId = uid
                cachedEmail = email
                cachedName = name
                UserInfo(uid, email, name)
            }
        } catch (_: Exception) {
            null
        }
    }

    suspend fun uid(): String? = currentUser()?.id ?: cachedUserId

    /**
     * Login Google lewat OAuth2 browser.
     * Setelah redirect, Appwrite menyetel cookie; kita ambil sesi lewat createSession dari deep link.
     * Alur: buka URL OAuth → user pilih Google → callback app → tukar userId+secret.
     */
    suspend fun signInWithGoogle(activity: Activity) = withContext(Dispatchers.Main) {
        // URL OAuth Appwrite (success/failure = deep link Manifest)
        val success = Uri.encode(Config.OAUTH_SUCCESS)
        val failure = Uri.encode(Config.OAUTH_FAILURE)
        val url =
            "${Config.APPWRITE_ENDPOINT}/account/sessions/oauth2/google" +
                "?project=${Config.APPWRITE_PROJECT}&success=$success&failure=$failure"
        CustomTabsIntent.Builder().build().launchUrl(activity, Uri.parse(url))
    }

    /** Dipanggil dari MainActivity saat deep link OAuth kembali (userId & secret). */
    suspend fun completeOAuthSession(userId: String, secret: String) = withContext(Dispatchers.IO) {
        val body = JSONObject()
            .put("userId", userId)
            .put("secret", secret)
            .toString()
            .toRequestBody(jsonType)
        val req = Request.Builder()
            .url("${Config.APPWRITE_ENDPOINT}/account/sessions/token")
            .header("X-Appwrite-Project", Config.APPWRITE_PROJECT)
            .header("Content-Type", "application/json")
            .post(body)
            .build()
        http.newCall(req).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                throw AppwriteApiException(
                    JSONObject(text.ifBlank { "{}" }).optString("message", "OAuth gagal (${resp.code})"),
                    resp.code,
                )
            }
            val o = JSONObject(text)
            val sessionSecret = o.optString("secret").ifBlank {
                o.optString("\$id") // fallback
            }
            // Ambil profil
            val session = o.optString("secret").ifBlank { secret }
            saveSession(session, userId, null, null)
            // refresh account
            currentUser()
            Unit
        }
    }

    /** Jika deep link hanya mengembalikan sesi lewat cookie tidak tersedia di mobile —
     *  fallback: buat anonymous tidak dipakai; user harus login ulang.
     *  Untuk Appwrite Android resmi, session secret ada di query callback. */
    fun handleOAuthRedirect(uri: Uri): Boolean {
        val userId = uri.getQueryParameter("userId") ?: uri.getQueryParameter("user")
        val secret = uri.getQueryParameter("secret")
        if (userId.isNullOrBlank() || secret.isNullOrBlank()) return false
        // simpan dulu; complete di coroutine
        saveSession(secret, userId, null, null)
        return true
    }

    suspend fun signOut() = withContext(Dispatchers.IO) {
        val secret = sessionSecret
        if (secret != null) {
            try {
                val req = Request.Builder()
                    .url("${Config.APPWRITE_ENDPOINT}/account/sessions/current")
                    .header("X-Appwrite-Project", Config.APPWRITE_PROJECT)
                    .header("X-Appwrite-Session", secret)
                    .delete()
                    .build()
                http.newCall(req).execute().close()
            } catch (_: Exception) {
            }
        }
        clearSession()
    }

    suspend fun call(action: String, payload: Map<String, Any?> = emptyMap()): JSONObject =
        withContext(Dispatchers.IO) {
            val secret = sessionSecret
                ?: throw AppwriteApiException("Belum login", 401)
            val bodyJson = JSONObject()
            bodyJson.put("action", action)
            payload.forEach { (k, v) ->
                when (v) {
                    null -> bodyJson.put(k, JSONObject.NULL)
                    is Number -> bodyJson.put(k, v)
                    is Boolean -> bodyJson.put(k, v)
                    is String -> bodyJson.put(k, v)
                    is Map<*, *> -> bodyJson.put(k, JSONObject(v as Map<*, *>))
                    is List<*> -> bodyJson.put(k, JSONArray(v))
                    else -> bodyJson.put(k, v.toString())
                }
            }
            // Execution via REST
            val execBody = JSONObject()
                .put("body", bodyJson.toString())
                .put("async", false)
                .put("method", "POST")
                .put("headers", JSONObject().put("content-type", "application/json"))
                .toString()
                .toRequestBody(jsonType)
            val req = Request.Builder()
                .url("${Config.APPWRITE_ENDPOINT}/functions/${Config.APPWRITE_FUNCTION_ID}/executions")
                .header("X-Appwrite-Project", Config.APPWRITE_PROJECT)
                .header("X-Appwrite-Session", secret)
                .header("Content-Type", "application/json")
                .post(execBody)
                .build()
            http.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) {
                    val msg = try {
                        JSONObject(text).optString("message", text)
                    } catch (_: Exception) {
                        text.ifBlank { "HTTP ${resp.code}" }
                    }
                    throw AppwriteApiException(msg, resp.code)
                }
                val exec = JSONObject(text.ifBlank { "{}" })
                val statusCode = exec.optInt("statusCode", exec.optInt("responseStatusCode", resp.code))
                val raw = exec.optString("responseBody", exec.optString("response", "{}"))
                val json = try {
                    JSONObject(raw.ifBlank { "{}" })
                } catch (_: Exception) {
                    JSONObject().put("raw", raw)
                }
                if (statusCode >= 400 || json.has("error")) {
                    val msg = json.optString("error", json.optString("message", "Gagal ($statusCode)"))
                    throw AppwriteApiException(msg, json.optInt("code", statusCode), json)
                }
                json
            }
        }

    fun fileViewUrl(fileId: String): String =
        "${Config.APPWRITE_ENDPOINT}/storage/buckets/${Config.APPWRITE_BUCKET}/files/$fileId/view?project=${Config.APPWRITE_PROJECT}"
}

class AppwriteApiException(
    message: String,
    val code: Int = 400,
    val body: JSONObject? = null,
) : Exception(message)
