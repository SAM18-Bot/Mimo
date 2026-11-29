package com.mimo.app.focus

import com.mimo.app.network.GuardPolicy
import org.junit.Assert.*
import org.junit.Test

class WebLimitsTest {
    private val policy = GuardPolicy(emptyList(), listOf("games.example"), listOf("school.example"), listOf("@Math"),
        browser_study = true, youtube_study = true, short_feeds = true, adult_filter = true, multiwindow = false)
    private fun check(raw: String, active: Boolean = true) = WebLimits.check(raw,policy,active,"https://mimo.example/")
    @Test fun websiteRulesRespectHostBoundariesAndFocus() {
        assertTrue(check("a.games.example",false).block)
        assertFalse(check("mimo.example/settings").block)
        assertFalse(check("archive.school.example/path").block)
        assertTrue(check("school.example.outside.org").block)
        assertFalse(check("school.example.outside.org",false).block)
        assertNull(check("192.168.0.3",false).publicHost)
        assertNull(check("my school search",false).publicHost)
        assertEquals("example.org",check("https://example.org/path",false).publicHost)
    }
    @Test fun shortFeedsVideoAndChannelRulesAreScoped() {
        for (url in listOf("m.youtube.com/shorts/testing","instagram.com/reel/post","m.facebook.com/reels/x","snapchat.com/spotlight")) {
            assertTrue(url,check(url,false).block)
        }
        assertFalse(check("instagram.com/direct/inbox",false).block)
        assertFalse(check("youtube.com/@math/videos").block)
        assertTrue(check("youtube.com/@someoneelse/videos").block)
        assertTrue(check("youtube.com/watch?v=short").block)
        assertEquals("abcdefghijk",check("youtu.be/abcdefghijk").video)
        assertEquals("abcdefghijk",check("www.youtube.com/watch?v=abcdefghijk").video)
    }
}
