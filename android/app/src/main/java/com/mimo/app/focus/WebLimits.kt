package com.mimo.app.focus

import com.mimo.app.network.GuardPolicy
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

internal data class WebDecision(val block: Boolean = false, val video: String? = null, val publicHost: String? = null)

internal object WebLimits {
    private fun domain(host: String, rule: String) = host == rule || host.endsWith(".$rule")
    private val videoId = Regex("[A-Za-z0-9_-]{11}")
    fun channelMatches(id: String, rules: List<String>) = id.isNotBlank() && rules.any { it.equals(id, ignoreCase = id.startsWith("@")) }
    fun channel(parts: List<String>): String = when {
        parts.firstOrNull()?.startsWith("@") == true -> parts.first()
        parts.firstOrNull() == "channel" -> parts.getOrNull(1).orEmpty()
        else -> ""
    }
    fun check(address: String, p: GuardPolicy, focus: Boolean, origin: String): WebDecision {
        val raw = address.trim()
        if (raw.isEmpty() || raw.any(Char::isWhitespace)) return WebDecision()
        val url = (if ("://" in raw) raw else "https://$raw").toHttpUrlOrNull() ?: return WebDecision()
        val server = origin.toHttpUrlOrNull()
        if (url.host == server?.host && url.port == server.port && url.scheme == server.scheme) return WebDecision()
        val host = url.host.trimEnd('.')
        val parts = url.pathSegments
        val first = parts.firstOrNull()?.lowercase().orEmpty()
        val youtube = listOf("youtube.com", "youtube-nocookie.com", "youtu.be").any { domain(host,it) }
        if (p.blocked_sites.any { domain(host,it) }) return WebDecision(block=true)
        val short = when {
            youtube -> first == "shorts"
            domain(host,"instagram.com") -> first in setOf("reel","reels")
            domain(host,"facebook.com") -> first in setOf("reel","reels") || (first == "watch" && parts.getOrNull(1) in setOf("reel","reels"))
            domain(host,"snapchat.com") -> first == "spotlight"
            else -> false
        }
        if (short && (p.short_feeds || (youtube && p.youtube_study && focus))) return WebDecision(block=true)
        if (focus && p.browser_study && !(youtube && p.youtube_study) && p.study_sites.none { domain(host,it) }) return WebDecision(block=true)
        var video: String? = null
        if (focus && youtube && p.youtube_study) {
            video = when {
                host == "youtu.be" -> parts.firstOrNull()
                first == "watch" -> url.queryParameter("v")
                first == "embed" || first == "live" -> parts.getOrNull(1)
                else -> null
            }?.takeIf { videoId.matches(it) }
            if (video == null && !channelMatches(channel(parts), p.study_channels)) return WebDecision(block=true)
        }
        val publicHost = host.takeIf {
            p.adult_filter && Regex("(?:[a-z0-9-]+\\.)+[a-z]{2,63}").matches(host) &&
                listOf("local","localhost","internal","lan","test","invalid","example","home.arpa","onion").none { domain(host,it) }
        }
        return WebDecision(video=video, publicHost=publicHost)
    }
}
