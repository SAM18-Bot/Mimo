package com.mimo.app.ui.tabs

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.webkit.*
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import com.mimo.app.data.TokenManager
import com.mimo.app.network.ApiClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

@SuppressLint("SetJavaScriptEnabled")
@Composable
fun FocusScreen(modifier: Modifier, focusOnly: Boolean, onFocusOnly: (Boolean) -> Unit) {
    val context = LocalContext.current
    val origin = ApiClient.baseUrl
    val token = TokenManager.getToken(context) ?: return
    val page = origin + "focus"
    val scope = rememberCoroutineScope()
    var web by remember { mutableStateOf<WebView?>(null) }
    var disclosure by remember { mutableStateOf(false) }
    fun trusted(view: WebView?) = view != null && web === view && view.url?.substringBefore('#') == page &&
        ApiClient.baseUrl == origin && TokenManager.getToken(context) == token
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri?.scheme != "content") return@rememberLauncherForActivityResult
        scope.launch(Dispatchers.Main.immediate) {
            val content = withContext(Dispatchers.IO) {
                runCatching {
                    context.contentResolver.openInputStream(uri)?.use { stream ->
                        val buffer = ByteArray(262145)
                        var count = 0
                        while (count < buffer.size) {
                            val n = stream.read(buffer, count, buffer.size - count)
                            if (n < 1) break
                            count += n
                        }
                        require(count in 1..262144)
                        String(buffer, 0, count, Charsets.UTF_8)
                    }
                }.getOrNull()
            }
            if (trusted(web)) {
                val value = content?.let(JSONObject::quote) ?: "null"
                web?.evaluateJavascript("window.mimoCalendarPicked($value)", null)
            }
        }
    }
    val requestAlerts = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    androidx.activity.compose.BackHandler(enabled = focusOnly) {
        onFocusOnly(false)
        web?.evaluateJavascript("window.mimoShowControls()", null)
    }
    Column(modifier.fillMaxSize()) {
        if (!focusOnly) TextButton(onClick = { disclosure = true }, modifier = Modifier.fillMaxWidth()) {
            Text("Device distraction controls")
        }
        AndroidView(modifier = Modifier.fillMaxSize(), factory = {
            WebView(context).apply {
                web = this
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = true
                settings.allowFileAccess = false
                settings.allowContentAccess = false
                settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                settings.userAgentString += " MimoFocusAndroid/1"
                webChromeClient = object : WebChromeClient() {
                    override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                        callback.onReceiveValue(null)
                        if (trusted(view)) picker.launch(arrayOf("text/calendar", "application/ics", "text/plain", "application/octet-stream"))
                        return true
                    }
                }
                webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                        if (trusted(view) && request.isForMainFrame && request.url.scheme == "mimo-focus") {
                            when (request.url.host) {
                                "immersive" -> onFocusOnly(true)
                                "controls" -> onFocusOnly(false)
                                "alerts" -> {
                                    val manager = context.getSystemService(android.app.NotificationManager::class.java)
                                    manager.createNotificationChannel(android.app.NotificationChannel("mimo_focus","Study timer",android.app.NotificationManager.IMPORTANCE_DEFAULT))
                                    if (android.os.Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                                        requestAlerts.launch(android.Manifest.permission.POST_NOTIFICATIONS)
                                    } else context.startActivity(Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                                        .putExtra(Settings.EXTRA_APP_PACKAGE,context.packageName).putExtra(Settings.EXTRA_CHANNEL_ID,"mimo_focus"))
                                }
                            }
                        }
                        return true
                    }
                    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                        val uri = request.url
                        val server = Uri.parse(origin)
                        val path = uri.encodedPath.orEmpty()
                        if (uri.scheme == "https" && uri.encodedAuthority == server.encodedAuthority &&
                            ApiClient.baseUrl == origin && TokenManager.getToken(context) == token) {
                            val asset = when (path) {
                                "/focus" -> "index.html" to "text/html"
                                "/static/focus/clock.js" -> "clock.js" to "application/javascript"
                                "/static/focus/focus.js" -> "focus.js" to "application/javascript"
                                "/static/focus/focus.css" -> "focus.css" to "text/css"
                                else -> null
                            }
                            if (asset != null && request.method == "GET") {
                                return WebResourceResponse(asset.second, "UTF-8", context.assets.open("focus/" + asset.first))
                            }
                            if (!request.isForMainFrame && (path.startsWith("/focus/") || path == "/assignments" || path == "/schedule/weekly")) return null
                        }
                        return WebResourceResponse("text/plain", "UTF-8", 403, "Forbidden", emptyMap(), null)
                    }
                    override fun onPageFinished(view: WebView, url: String) {
                        if (!trusted(view)) return
                        scope.launch(Dispatchers.Main.immediate) {
                            val choices = withContext(Dispatchers.IO) {
                                val apps = context.packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
                                    .distinctBy { it.activityInfo.packageName }.sortedBy { it.loadLabel(context.packageManager).toString() }
                                org.json.JSONArray().apply {
                                    apps.forEach { app ->
                                        put(org.json.JSONArray().put(app.activityInfo.packageName).put(app.loadLabel(context.packageManager).toString()))
                                    }
                                }
                            }
                            if (trusted(view)) view.evaluateJavascript("window.mimoMobileStart(" + JSONObject.quote(token) + "," + choices.toString() + ")", null)
                        }
                    }
                }
                loadUrl(page)
            }
        })
    }
    DisposableEffect(origin, token) {
        onDispose {
            web?.stopLoading()
            web?.destroy()
            web = null
        }
    }
    if (disclosure) AlertDialog(onDismissRequest = { disclosure = false },
        title = { Text("Enable the Mimo focus guard") },
        text = { Text("With your permission, Mimo checks the foreground app, supported video controls and browser address bar to enforce the limits you choose. It can return you to Home. Adult filtering sends public domains to Cloudflare. YouTube study mode can check a video’s channel with YouTube. You can turn the service off in Android Accessibility at any time.") },
        confirmButton = { TextButton(onClick = { disclosure = false; context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }) { Text("Open Accessibility") } },
        dismissButton = { TextButton(onClick = { disclosure = false }) { Text("Cancel") } })
}
