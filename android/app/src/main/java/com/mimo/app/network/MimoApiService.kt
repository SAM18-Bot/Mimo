package com.mimo.app.network

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.PATCH
import retrofit2.http.Path
import retrofit2.http.Query

interface FocusApi {
    @GET("/focus/timer")
    suspend fun focusTimer(): TimerSnapshot

    @POST("/focus/timer")
    suspend fun changeFocusTimer(@Body command: TimerCommand): TimerSnapshot

    @GET("/focus/policy")
    suspend fun focusPolicy(): GuardSnapshot

}

interface MimoApiService {
    @POST("/auth/login")
    suspend fun login(@Body body: LoginRequest): AuthResponse

    @POST("/auth/logout")
    suspend fun logout(@Header("Authorization") authorization: String): Map<String, Any>

    @POST("/auth/register")
    suspend fun register(@Body body: RegisterRequest): AuthResponse

    @POST("/onboarding/complete")
    suspend fun completeOnboarding(@Body body: OnboardingRequest): OnboardingResponse

    @POST("/parent/invites")
    suspend fun createParentInvite(): ParentInvite

    @GET("/reports/stats")
    suspend fun getStats(@Query("target_date") targetDate: String? = null): DailyStats

    @GET("/reports/history")
    suspend fun getHistory(@Query("days") days: Int = 7): List<DailyHistoryItem>

    @GET("/assignments/")
    suspend fun getAssignments(@Query("status") status: String? = null): List<Assignment>

    @POST("/assignments/")
    suspend fun createAssignment(@Body assignment: AssignmentCreate): Assignment

    @POST("/assignments/{id}/done")
    suspend fun markAssignmentDone(@Path("id") id: Int): Map<String, Any>

    @GET("/schedule/today")
    suspend fun getSchedule(): List<ScheduleBlock>

    @GET("/schedule/today")
    suspend fun getScheduleToday(): List<ScheduleBlock>

    @GET("/screen/breakdown")
    suspend fun getScreenBreakdown(@Query("target_date") targetDate: String? = null): ScreenBreakdown

    @POST("/screen/mock")
    suspend fun syncMockScreen(
        @Body body: MockWindowEvent,
        @Header("Authorization") authorization: String? = null,
    ): Map<String, Any>

    @POST("/sync/push")
    suspend fun pushSync(@Body payload: SyncPayload, @Header("Authorization") authorization: String): Map<String, Any>

    @GET("/sync/pull")
    suspend fun pullSync(@Header("Authorization") authorization: String): SyncPayload

    @GET("/todos")
    suspend fun getTodos(): List<Todo>

    @POST("/todos")
    suspend fun createTodo(@Body payload: TodoCreate): Todo

    @PATCH("/todos/{id}")
    suspend fun markTodoDone(@Path("id") id: Int, @Body payload: TodoUpdate): Todo

    @POST("/voice/command")
    suspend fun sendVoiceCommand(@Body body: VoiceCommandRequest): Map<String, Any>

    @GET("/voice/history")
    suspend fun getChatHistory(@Query("limit") limit: Int = 10): ChatHistoryResponse
}

data class VoiceCommandRequest(
    val text: String,
    val speak_response: Boolean = false
)


data class TimerCommand(val action: String, val revision: Int, val minutes: Int)
data class TimerSnapshot(val revision: Int, val server_now: Long, val timer: TimerReading?)
data class TimerReading(val since: Long?, val remaining: Int, val elapsed: Int, val strict_until: Long,
                        val mode: String, val phase: String, val minutes: Int, val tag: String)
data class GuardSnapshot(val policy: GuardPolicy, val server_now: Long, val focus_until: Long)
data class GuardPolicy(val apps: List<GuardApp>, val blocked_sites: List<String>, val study_sites: List<String>,
    val study_channels: List<String>, val browser_study: Boolean, val youtube_study: Boolean,
    val short_feeds: Boolean, val adult_filter: Boolean, val multiwindow: Boolean)
data class GuardApp(val app: String, val minutes: Int, val during_focus: Boolean)
