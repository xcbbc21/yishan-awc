package com.yishan.awc.data.local

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.yishan.awc.data.model.ThemeMode
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

private val Context.dataStore by preferencesDataStore(name = "yishan_awc_prefs")

data class StoredSettings(
    val serverUrl: String = "",
    val username: String = "admin",
    val token: String = "",
    val themeMode: ThemeMode = ThemeMode.SYSTEM,
    val autoRefresh: Boolean = true,
    val latestFirst: Boolean = false
)

class AppPreferences(private val context: Context) {
    private object Keys {
        val SERVER_URL = stringPreferencesKey("server_url")
        val USERNAME = stringPreferencesKey("username")
        val ENCRYPTED_TOKEN = stringPreferencesKey("encrypted_token")
        val THEME_MODE = stringPreferencesKey("theme_mode")
        val AUTO_REFRESH = booleanPreferencesKey("auto_refresh")
        val LATEST_FIRST = booleanPreferencesKey("latest_first")
    }

    val settingsFlow: Flow<StoredSettings> = context.dataStore.data.map { prefs ->
        StoredSettings(
            serverUrl = prefs[Keys.SERVER_URL].orEmpty(),
            username = prefs[Keys.USERNAME]?.takeIf { it.isNotBlank() } ?: "admin",
            token = decryptToken(prefs[Keys.ENCRYPTED_TOKEN].orEmpty()),
            themeMode = ThemeMode.fromStorage(prefs[Keys.THEME_MODE]),
            autoRefresh = prefs[Keys.AUTO_REFRESH] ?: true,
            latestFirst = prefs[Keys.LATEST_FIRST] ?: false
        )
    }

    suspend fun readSnapshot(): StoredSettings = settingsFlow.first()

    suspend fun saveConnection(serverUrl: String, username: String, token: String) {
        val enc = encryptToken(token)
        context.dataStore.edit { prefs ->
            prefs[Keys.SERVER_URL] = serverUrl
            prefs[Keys.USERNAME] = username.ifBlank { "admin" }
            prefs[Keys.ENCRYPTED_TOKEN] = enc
        }
    }

    suspend fun saveServerUrl(serverUrl: String) {
        context.dataStore.edit { prefs ->
            prefs[Keys.SERVER_URL] = serverUrl
        }
    }

    suspend fun clearToken() {
        context.dataStore.edit { prefs ->
            prefs[Keys.ENCRYPTED_TOKEN] = ""
        }
    }

    suspend fun setThemeMode(mode: ThemeMode) {
        context.dataStore.edit { prefs ->
            prefs[Keys.THEME_MODE] = mode.storageValue
        }
    }

    suspend fun setAutoRefresh(enabled: Boolean) {
        context.dataStore.edit { prefs ->
            prefs[Keys.AUTO_REFRESH] = enabled
        }
    }

    suspend fun setLatestFirst(enabled: Boolean) {
        context.dataStore.edit { prefs ->
            prefs[Keys.LATEST_FIRST] = enabled
        }
    }

    private fun getOrCreateKey(): SecretKey {
        val ks = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        val existing = ks.getKey(KEY_ALIAS, null) as? SecretKey
        if (existing != null) return existing
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER)
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .build()
        gen.init(spec)
        return gen.generateKey()
    }

    private fun encryptToken(plain: String): String {
        if (plain.isEmpty()) return ""
        return runCatching {
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
            val iv = cipher.iv
            val ciphertext = cipher.doFinal(plain.toByteArray(StandardCharsets.UTF_8))
            val ivB64 = Base64.encodeToString(iv, Base64.NO_WRAP)
            val ctB64 = Base64.encodeToString(ciphertext, Base64.NO_WRAP)
            "v1:$ivB64:$ctB64"
        }.getOrDefault("")
    }

    private fun decryptToken(stored: String): String {
        if (stored.isBlank() || !stored.startsWith("v1:")) return ""
        return runCatching {
            val parts = stored.split(":")
            if (parts.size != 3) return@runCatching ""
            val iv = Base64.decode(parts[1], Base64.NO_WRAP)
            val ct = Base64.decode(parts[2], Base64.NO_WRAP)
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(ct), StandardCharsets.UTF_8)
        }.getOrDefault("")
    }

    companion object {
        private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        private const val KEY_ALIAS = "yishan_awc_token_key"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
    }
}
