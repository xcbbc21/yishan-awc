package com.yishan.awc

import android.app.Application
import com.yishan.awc.data.local.AppPreferences
import com.yishan.awc.data.remote.YishanApiClient
import com.yishan.awc.data.repository.YishanRepository

class YishanAwcApplication : Application() {
    val repository: YishanRepository by lazy {
        YishanRepository(
            api = YishanApiClient(),
            prefs = AppPreferences(applicationContext)
        )
    }
}
