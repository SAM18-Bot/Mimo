package com.mimo.app.focus

import android.accessibilityservice.AccessibilityService
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import android.widget.Toast
import com.mimo.app.data.MimoDatabase
import com.mimo.app.data.TokenManager
import com.mimo.app.network.FocusApi
import com.mimo.app.network.ApiClient
import com.mimo.app.network.GuardPolicy
import com.mimo.app.network.GuardSnapshot
import kotlinx.coroutines.*
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.time.LocalDate
import java.util.concurrent.TimeUnit

class FocusGuardService : AccessibilityService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val http = OkHttpClient.Builder().followRedirects(false).callTimeout(5, TimeUnit.SECONDS).build()
    private val browserBars = mapOf("com.android.chrome" to "url_bar", "com.chrome.beta" to "url_bar",
        "com.brave.browser" to "url_bar", "com.microsoft.emmx" to "url_bar", "org.mozilla.firefox" to "mozac_browser_toolbar_url_view")
    private val feeds = mapOf(
        "com.google.android.youtube" to listOf("reel_recycler", "reel_watch_fragment_container"),
        "com.instagram.android" to listOf("clips_viewer_view_pager", "clips_viewer_root"),
        "com.facebook.katana" to listOf("reels_viewer", "reels_video_player"),
        "com.snapchat.android" to listOf("spotlight_view_pager","spotlight_video_player"))
    private var token: String? = null
    private var origin = ""
    private var snapshot: GuardSnapshot? = null
    private var received = 0L
    private var prefs: SharedPreferences? = null
    private var lastApp = ""
    private var counted = 0L
    private var lastAction = 0L
    private var lastInspect = 0L
    private var permittedSystem = emptySet<String>()
    private var resolver: Job? = null
    private var checking: WebDecision? = null
    private val cache = mutableMapOf<String, Pair<Long,String>>()

    override fun onServiceConnected() {
        super.onServiceConnected()
        val homes = packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0)
            .map { it.activityInfo.packageName }
        permittedSystem = (homes + listOf(packageName, "android","com.android.systemui","com.android.settings",
            "com.android.phone","com.android.dialer","com.google.android.dialer","com.android.emergency",
            "com.android.permissioncontroller","com.google.android.permissioncontroller",
            "com.google.android.packageinstaller","com.android.packageinstaller")).toSet()
        scope.launch {
            while (isActive) {
                val bound = TokenManager.getToken(this@FocusGuardService)
                val server = ApiClient.baseUrl
                if (bound != token || server != origin) {
                    snapshot = null; token = bound; origin = server; lastApp = ""; counted = 0
                    resolver?.cancel(); checking = null; cache.clear()
                    val account = MimoDatabase.accountNamespace(bound, server)
                    prefs = if (account == "signed_out") null else getSharedPreferences("focus_usage_$account", Context.MODE_PRIVATE)
                }
                if (bound != null && TokenManager.isStudent(this@FocusGuardService)) {
                    try {
                        val latest = ApiClient.createService(FocusApi::class.java).focusPolicy()
                        if (bound == TokenManager.getToken(this@FocusGuardService) && server == ApiClient.baseUrl) {
                            snapshot = latest; received = SystemClock.elapsedRealtime(); inspect()
                        }
                    } catch (e: java.io.IOException) { /* Keep the last known settings for this session. */ }
                    catch (e: retrofit2.HttpException) { if (e.code() in listOf(401,403,404)) snapshot = null }
                }
                delay(10000)
            }
        }
    }
    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val now = SystemClock.elapsedRealtime()
        if (now - lastInspect >= 250 || event?.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            lastInspect = now
            inspect()
        }
    }
    private fun protected(app: String): Boolean = app in permittedSystem ||
        app == Settings.Secure.getString(contentResolver,Settings.Secure.DEFAULT_INPUT_METHOD)?.substringBefore('/') ||
        app == (getSystemService(TELECOM_SERVICE) as? android.telecom.TelecomManager)?.defaultDialerPackage

    private fun updateUsage(app: String, now: Long, policy: GuardPolicy): Long {
        val saved = prefs ?: return 0
        val today = LocalDate.now().toString()
        if (saved.getString("date","") != today) {
            saved.edit().clear().putString("date",today).apply()
            counted=now
        }
        if (lastApp.isNotBlank() && counted > 0 && policy.apps.any { it.app == lastApp }) {
            val delta=(now-counted).coerceIn(0,15000)
            val total=saved.getLong(lastApp,0L)+delta
            saved.edit().putLong(lastApp,total).apply()
        }
        lastApp=app; counted=now
        return saved.getLong(app,0L)
    }
    private fun inspect() {
        val data=snapshot ?: return
        if(token == null || token!=TokenManager.getToken(this) || origin!=ApiClient.baseUrl)return
        if(!(getSystemService(POWER_SERVICE) as PowerManager).isInteractive ||
            (getSystemService(KEYGUARD_SERVICE) as android.app.KeyguardManager).isKeyguardLocked) { lastApp=""; counted=0; return }
        val root=rootInActiveWindow ?: return
        val app=root.packageName?.toString() ?: return
        val now=SystemClock.elapsedRealtime()
        val p=data.policy
        val focus=data.focus_until > data.server_now + (now-received)/1000
        val used=updateUsage(app,now,p)
        if (protected(app)) return
        val rule=p.apps.firstOrNull { it.app.equals(app,true) }
        if (rule!=null && (used >= rule.minutes*60000L || (focus && rule.during_focus))) { leave(app); return }
        if (p.multiwindow && focus) {
            for (window in windows.orEmpty()) {
                if (window.type != AccessibilityWindowInfo.TYPE_APPLICATION || window.isFocused) continue
                val other=window.root ?: continue
                val otherApp=other.packageName?.toString() ?: continue
                val limit=p.apps.firstOrNull { it.app==otherApp } ?: continue
                if (!protected(otherApp) && (limit.during_focus || (prefs?.getLong(otherApp,0L) ?: 0) >= limit.minutes*60000L)) {
                    if (other.isDismissable) other.performAction(AccessibilityNodeInfo.ACTION_DISMISS)
                }
            }
        }
        fun nodes(id:String) = root.findAccessibilityNodeInfosByViewId("$app:id/$id").orEmpty().filter { it.isVisibleToUser }
        if ((p.short_feeds || (focus && p.youtube_study && app=="com.google.android.youtube")) &&
            feeds[app].orEmpty().any { nodes(it).isNotEmpty() }) { leave(app); return }
        if (focus && p.youtube_study && app=="com.google.android.youtube" &&
            listOf("player_view","watch_player","player_fragment_container").any { nodes(it).isNotEmpty() }) {
            val channel = listOf("channel_handle","channel_name","owner_name").flatMap { nodes(it) }
                .filterNot { it.isPassword }.mapNotNull { it.text?.toString()?.trim() }
            if(channel.none { WebLimits.channelMatches(it,p.study_channels) }) leave(app)
            return
        }
        val addressId=browserBars[app] ?: return
        val bar=nodes(addressId).firstOrNull { !it.isPassword && !(it.isEditable && it.isFocused) } ?: return
        val address=bar.text?.toString() ?: return
        val decision=WebLimits.check(address,p,focus,origin)
        if(decision.block){ leave(app); return }
        if(decision.video==null && decision.publicHost==null) return
        val video=decision.video?.let { cached("v:$it") }
        val family=decision.publicHost?.let { cached("d:$it") }
        if ((video!=null && video.split("\n").none { WebLimits.channelMatches(it,p.study_channels) }) || family=="blocked") { leave(app); return }
        if((decision.video==null || video!=null) && (decision.publicHost==null || family!=null))return
        if(checking==decision && resolver?.isActive==true)return
        resolver?.cancel(); checking=decision
        resolver=scope.launch {
            val answers=withContext(Dispatchers.IO) {
                val result=mutableMapOf<String,String>()
                decision.video?.takeIf { video==null }?.let { id ->
                    val url="https://www.youtube.com/oembed".toHttpUrl().newBuilder().addQueryParameter("format","json")
                        .addQueryParameter("url","https://www.youtube.com/watch?v=$id").build()
                    val author=runCatching { fetch(url.toString()).optString("author_url").toHttpUrlOrNull() }.getOrNull()
                    val channel=if(author?.host=="www.youtube.com" && author.isHttps) WebLimits.channel(author.pathSegments) else ""
                    val lookup=p.study_channels.any { it.startsWith("UC") } && channel.startsWith("@") && channel.length <= 61
                    val canonical=if(lookup) runCatching { channelId(channel) }.getOrDefault("") else ""
                    result["v:$id"]=listOf(channel,canonical).joinToString("\n")
                }
                decision.publicHost?.takeIf { family==null }?.let { host ->
                    val answer=runCatching { fetch("https://family.cloudflare-dns.com/dns-query?type=A&name=$host") }.getOrNull()
                    val list=answer?.optJSONArray("Answer")
                    val blocked=(0 until (list?.length() ?: 0)).any { list?.optJSONObject(it)?.optString("data") in setOf("0.0.0.0","::") }
                    result["d:$host"]=if(blocked)"blocked" else "allow"
                }
                result
            }
            if(cache.size>500)cache.clear()
            answers.forEach { (k,v)-> cache[k]=SystemClock.elapsedRealtime()+300000 to v }
            checking=null
            inspect() // Re-read the foreground and current policy before taking any action.
        }
    }
    private fun channelId(handle:String):String {
        val url="https://www.youtube.com".toHttpUrl().newBuilder().addPathSegment(handle).build()
        http.newCall(Request.Builder().url(url).build()).execute().use { response ->
            if (!response.isSuccessful) return ""
            val body = response.peekBody(524288).string()
            return Regex(""""externalId"\s*:\s*"(UC[\w-]{22})"""").find(body)?.groupValues?.get(1)
                ?: Regex("""itemprop=["']channelId["'][^>]*content=["'](UC[\w-]{22})["']""").find(body)?.groupValues?.get(1).orEmpty()
        }
    }
    private fun fetch(url:String): JSONObject {
        val request=Request.Builder().url(url).header("Accept",if(url.contains("/dns-query"))"application/dns-json" else "application/json").build()
        http.newCall(request).execute().use { response ->
            check(response.isSuccessful)
            return JSONObject(response.peekBody(65536).string())
        }
    }
    private fun cached(key:String):String?=cache[key]?.takeIf { it.first>SystemClock.elapsedRealtime() }?.second
    private fun leave(app:String) {
        val now=SystemClock.elapsedRealtime()
        if(now-lastAction<1500 || rootInActiveWindow?.packageName?.toString()!=app)return
        lastAction=now
        if(performGlobalAction(GLOBAL_ACTION_HOME)) Toast.makeText(this,"Mimo focus limit reached",Toast.LENGTH_SHORT).show()
    }
    override fun onInterrupt() {}
    override fun onDestroy() { scope.cancel(); super.onDestroy() }
}
