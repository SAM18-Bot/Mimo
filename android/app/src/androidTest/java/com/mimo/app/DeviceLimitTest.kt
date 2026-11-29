package com.mimo.app

import android.app.UiAutomation
import android.content.Intent
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.provider.Settings
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.mimo.app.data.TokenManager
import com.mimo.app.network.ApiClient
import com.mimo.app.network.RegisterRequest
import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.util.UUID

@RunWith(AndroidJUnit4::class)
class DeviceLimitTest {
    @Test
    fun selectedAppsReturnHomeAndAllowedAppsStayOpen() {
        val origin = InstrumentationRegistry.getArguments().getString("mimoTestOrigin")
        assumeTrue(origin == "https://localhost:18443/")
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val automation = instrumentation.getUiAutomation(UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
        fun shell(command: String): String = ParcelFileDescriptor.AutoCloseInputStream(
            automation.executeShellCommand(command)
        ).bufferedReader().use { it.readText().trim() }
        assumeTrue(shell("getprop ro.kernel.qemu") == "1" || shell("getprop ro.boot.qemu") == "1")

        val fixture = instrumentation.context.packageName
        val service = "com.mimo.app/com.mimo.app.focus.FocusGuardService"
        val servicesKey = Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
        val activeKey = Settings.Secure.ACCESSIBILITY_ENABLED
        val oldServices = Settings.Secure.getString(context.contentResolver, servicesKey)
        val oldActive = Settings.Secure.getString(context.contentResolver, activeKey)
        val oldToken = TokenManager.getToken(context)
        fun set(key: String,value: String?) {
            if (value.isNullOrEmpty()) shell("settings delete secure $key")
            else {
                require(value.matches(Regex("[a-zA-Z0-9_./:$-]+")))
                shell("settings put secure $key $value")
            }
        }
        val launcher = context.packageManager.resolveActivity(Intent(Intent.ACTION_MAIN)
            .addCategory(Intent.CATEGORY_HOME),android.content.pm.PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName
        require(!launcher.isNullOrBlank())
        fun foreground() = automation.rootInActiveWindow?.packageName?.toString()
        fun awaitPackage(expected: String) {
            val start = SystemClock.elapsedRealtime()
            while (SystemClock.elapsedRealtime() - start < 30000 && foreground() != expected) SystemClock.sleep(180)
            assertEquals(expected, foreground())
        }
        val component = "$fixture/com.mimo.app.FocusLimitFixture"
        try {
            ApiClient.updateBaseUrl(requireNotNull(origin))
            val token = runBlocking {
                ApiClient.api.register(RegisterRequest("limits-${UUID.randomUUID()}@example.org",UUID.randomUUID().toString())).access_token
            }
            TokenManager.saveToken(context, token)
            val http=OkHttpClient()
            fun allowance(revision:Int, minutes:Int) {
                val body="""{"revision":$revision,"apps":[{"app":"$fixture","minutes":$minutes}]}"""
                val req=Request.Builder().url(origin+"focus/policy").header("Authorization","Bearer $token")
                    .put(body.toRequestBody("application/json".toMediaType())).build()
                http.newCall(req).execute().use { assertTrue("Policy update returned "+it.code,it.isSuccessful) }
            }
            allowance(0,0)
            shell("am start -W -n $component")
            awaitPackage(fixture)
            set(servicesKey, (oldServices.orEmpty().split(':').filter(String::isNotBlank)+service).distinct().joinToString(":"))
            set(activeKey,"1")
            awaitPackage(launcher)
            allowance(1,30)
            SystemClock.sleep(12000) // Allow the service to fetch the relaxed rule.
            shell("am start -W -n $component")
            awaitPackage(fixture)
            SystemClock.sleep(1500)
            assertEquals(fixture,foreground())
        } finally {
            set(servicesKey,oldServices)
            set(activeKey,oldActive)
            if (oldToken==null) TokenManager.clearToken(context) else TokenManager.saveToken(context,oldToken)
            shell("input keyevent KEYCODE_HOME")
        }
    }
}
