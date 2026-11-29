package com.mimo.app.ui.tabs

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import android.os.SystemClock
import androidx.compose.runtime.saveable.rememberSaveable
import com.mimo.app.network.FocusApi
import com.mimo.app.network.ApiClient
import com.mimo.app.network.TimerSnapshot
import com.mimo.app.network.TimerCommand
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import com.mimo.app.ui.DashboardViewModel
import com.mimo.app.ui.components.FocusScoreGauge
import com.mimo.app.ui.components.ScreenTimeBar
import com.mimo.app.ui.components.StatsRow

@Composable
fun HomeScreen(viewModel: DashboardViewModel, modifier: Modifier = Modifier) {
    val cached by viewModel.stats.collectAsState()
    val live by viewModel.liveStats.collectAsState()
    val stats = live?.takeIf { it.date == cached.date } ?: cached
    val screenBreakdown by viewModel.screenBreakdown.collectAsState()

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(24.dp)
    ) {
        FocusScoreGauge(
            score = stats.focus_score,
            letterGrade = stats.letter_grade
        )

        StatsRow(stats = stats)

        ScreenTimeBar(breakdown = screenBreakdown)

        LiveActivity(viewModel, screenBreakdown, stats)

        // Pomodoro Timer
        PomodoroTimer()
    }
}

@Composable
fun PomodoroTimer() {
    val api = remember { ApiClient.createService(FocusApi::class.java) }
    val scope = rememberCoroutineScope()
    var snapshot by remember { mutableStateOf<TimerSnapshot?>(null) }
    var received by remember { mutableLongStateOf(0L) }
    var now by remember { mutableLongStateOf(SystemClock.elapsedRealtime()) }
    var minutes by rememberSaveable { mutableIntStateOf(25) }
    var legacy by rememberSaveable { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    fun accept(next: TimerSnapshot) {
        val current = snapshot
        if (current == null || next.revision > current.revision ||
            (next.revision == current.revision && next.server_now >= current.server_now)) {
            snapshot = next
            received = SystemClock.elapsedRealtime()
            now = received
            next.timer?.let { minutes = it.minutes }
        }
    }
    LaunchedEffect(api, legacy) {
        while (!legacy) {
            try {
                accept(api.focusTimer())
                error = ""
            } catch (e: retrofit2.HttpException) {
                if (e.code() == 404 && snapshot == null) legacy = true
                else error = "Could not sync this timer."
            } catch (e: java.io.IOException) {
                error = "Waiting for your Mimo server."
            }
            delay(5000)
        }
    }
    if (legacy) {
        LocalPomodoroTimer { legacy = false; error = "" }
        return
    }
    LaunchedEffect(Unit) {
        while (true) { now = SystemClock.elapsedRealtime(); delay(250) }
    }
    val timer = snapshot?.timer
    val delta = ((now - received).coerceAtLeast(0L) / 1000).toInt()
    val tick = if (timer?.since != null) delta else 0
    val display = when {
        timer == null -> minutes * 60
        timer.mode == "stopwatch" -> timer.elapsed + tick
        else -> (timer.remaining - tick).coerceAtLeast(0)
    }
    val locked = timer != null && timer.strict_until > (snapshot?.server_now ?: 0L) + delta
    fun action(verb: String) {
        val revision = snapshot?.revision ?: return
        if (busy) return
        busy = true
        scope.launch {
            try {
                accept(api.changeFocusTimer(TimerCommand(verb, revision, minutes)))
                error = ""
            } catch (e: retrofit2.HttpException) {
                error = if (e.code() == 423) "This strict session is locked." else "The timer changed. Refreshing."
                runCatching { accept(api.focusTimer()) }
            } catch (e: java.io.IOException) { error = "Reconnect to change your shared timer." }
            finally { busy = false }
        }
    }
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Focus timer", style = MaterialTheme.typography.titleMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(25, 50).forEach { value ->
                    FilterChip(value == minutes, { minutes = value }, enabled = timer == null && !busy,
                        label = { Text("${value}m") })
                }
            }
            Text("%02d:%02d".format(display / 60, display % 60), style = MaterialTheme.typography.displayLarge)
            timer?.let { Text(it.tag + " · " + it.phase) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { action(if (timer == null) "start" else if (timer.since == null) "resume" else "pause") },
                    enabled = snapshot != null && !busy && !locked) {
                    Text(if (timer == null) "Start" else if (timer.since == null) "Resume" else "Pause")
                }
                OutlinedButton(onClick = { action("finish") }, enabled = timer != null && !busy && !locked) { Text("Reset") }
            }
            if (error.isNotEmpty()) {
                Text(error)
                if (snapshot == null) TextButton(onClick = { legacy = true }) { Text("Use a timer on this device") }
            }
        }
    }
}

@Composable
private fun LocalPomodoroTimer(onReconnect: () -> Unit) {
    var minutes by androidx.compose.runtime.saveable.rememberSaveable { mutableIntStateOf(25) }
    var remaining by androidx.compose.runtime.saveable.rememberSaveable { mutableIntStateOf(minutes * 60) }
    var deadline by androidx.compose.runtime.saveable.rememberSaveable { mutableLongStateOf(0L) }
    LaunchedEffect(deadline) {
        while (deadline != 0L) {
            remaining = ((deadline - android.os.SystemClock.elapsedRealtime() + 999) / 1000).toInt().coerceAtLeast(0)
            if (remaining == 0) deadline = 0L else kotlinx.coroutines.delay(250)
        }
    }
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Focus timer · this device", style = MaterialTheme.typography.titleMedium)
            TextButton(onClick = onReconnect, enabled = deadline == 0L) { Text("Reconnect shared timer") }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(25, 50).forEach { value -> FilterChip(value == minutes, {
                    deadline = 0L; minutes = value; remaining = value * 60
                }, label = { Text("${value}m") }) }
            }
            Text("%02d:%02d".format(remaining / 60, remaining % 60), style = MaterialTheme.typography.displayLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = {
                    if (deadline == 0L) {
                        if (remaining == 0) remaining = minutes * 60
                        deadline = android.os.SystemClock.elapsedRealtime() + remaining * 1000L
                    } else deadline = 0L
                }) { Text(if (deadline == 0L) "Start" else "Pause") }
                OutlinedButton(onClick = { deadline = 0L; remaining = minutes * 60 }) { Text("Reset") }
            }
        }
    }
}
