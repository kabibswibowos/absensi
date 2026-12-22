package com.belgindorayaabsen

import java.time.OffsetDateTime
import java.util.Date
import org.json.JSONArray
import org.json.JSONObject

/** Tipe kecil dengan nama method yang sama seperti versi lama, supaya tampilan tidak berubah. */
class Timestamp(private val date: Date) { fun toDate(): Date = date }

class Doc(val id: String, private val data: Map<String, Any?>) {
    fun exists() = data.isNotEmpty()
    fun get(path: String): Any? = path.split('.').fold(data as Any?) { v, k -> (v as? Map<*, *>)?.get(k) }
    fun getString(path: String) = get(path) as? String
    fun getDouble(path: String) = (get(path) as? Number)?.toDouble()
    fun getBoolean(path: String) = get(path) as? Boolean
    fun getTimestamp(path: String): Timestamp? = getString(path)?.let {
        runCatching { Timestamp(Date.from(OffsetDateTime.parse(it).toInstant())) }.getOrNull()
    }
}

class ServerError(val code: Int, message: String) : Exception(message)

data class User(val uid: String, val email: String, val displayName: String)

fun JSONObject.toMap(): Map<String, Any?> = keys().asSequence().associateWith { plain(get(it)) }
private fun plain(v: Any?): Any? = when (v) {
    JSONObject.NULL -> null
    is JSONObject -> v.toMap()
    is JSONArray -> (0 until v.length()).map { plain(v.get(it)) }
    else -> v
}

@Suppress("UNCHECKED_CAST")
fun Map<String, Any?>.maps(key: String): List<Map<String, Any?>> =
    (get(key) as? List<*>)?.map { it as Map<String, Any?> } ?: emptyList()

@Suppress("UNCHECKED_CAST")
fun Map<String, Any?>.map(key: String): Map<String, Any?>? = get(key) as? Map<String, Any?>
