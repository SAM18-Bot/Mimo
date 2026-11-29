# Mimo Focus

Open **Focus** in the Windows dashboard sidebar or the Android bottom bar. Use the same student account and server on both devices. The server needs database migration `008` and the `/focus/timer` endpoint. The Windows Start menu also offers **Mimo (local account)** for a separate, single-computer account. Quit an already running instance from the tray before switching servers.

## Study sessions and planning

| Tool | How to use it |
| --- | --- |
| Timer | Start a countdown, a stopwatch or Pomodoro rounds. Set a study tag, work length and break lengths. The fourth completed round gets a long break if another round remains. The quick timers on Home share the same session. The server records worked time once, even when both apps are open. |
| Strict sessions | Select **Strict session** before starting. Pause, finish and limit changes are locked through the commitment. For a stopwatch, focus minutes determine the commitment. **Distraction-free view** hides Mimo navigation. On Android, Back restores the controls. The device owner retains control over system permissions and uninstall. |
| Sound and alerts | Choose rain, waves or soft chords and a theme. Sounds play while the timer page is open. Enable session alerts for phase changes. Android receives background phase alerts through its active Mimo notification service. |
| Study rooms | Choose a nickname, create a private room and share its invite code, or join a listed public room. Select the room on the timer to contribute focus time there. Members see study nicknames and session phases. The global seven-day leaderboard requires a separate opt-in. |
| Progress | View study streaks, recent sessions and this week's time by tag. The existing Insights, coach, activity reports and focus scores remain available. |
| Assignment planner | Set up a weekly schedule and add an assignment with a due date. In Planner, enter the work left and preferred session length. Preview free slots, review any shortfall and save. The next preview credits existing reservations for that assignment. |
| Timetable import | Choose an iCalendar file up to 256 KB. Preview the next 90 days, including supported recurring events, exceptions and local times. Conflicts appear in the preview. Reuse the same calendar name to apply additions, changes or removals. Your assignment and manually scheduled sessions are preserved. |
| Calendar | Schedule a dated focus block or repeat it weekly starting on the chosen date. Browse the week containing any date. |
| Parent sharing | Create an invite in Settings. Open Focus → Sharing to see linked parents, preview the weekly summary and revoke a parent's access. Revoking a link applies to subsequent requests immediately. |

## Connect distraction controls

| Control | Windows | Android |
| --- | --- | --- |
| App limits | Set a process name from Task Manager, such as `game.exe`. With Mimo tracking running, the app minimizes a selected foreground window after its allowance. | Set an Android package name. Enable **Focus → Device distraction controls** in Accessibility. Mimo takes you back to Home when a selected app reaches its allowance. |
| Short feeds | The Chrome and Edge extension checks supported Instagram, YouTube, Facebook and Snapchat web routes. | The guard recognizes known foreground Reels, Shorts and Spotlight views in supported native apps and URLs shown by supported browsers. App updates can change the accessible controls. |
| Study websites and YouTube | The paired extension applies blocked domains, configured study sites and channel rules. Enter a YouTube @handle or channel ID. | Supported browser address bars include Chrome, Edge, Brave and Firefox. The native YouTube player must expose a matching channel identifier. A watch URL in a supported browser also lets Mimo verify the video author. |
| Adult-domain filtering | Opt in to Cloudflare for Families in Limits. | The same option applies in supported browser address bars. |
| Floating and split windows | The optional multi-window rule minimizes visible windows of restricted apps during focus, including side-by-side windows. | The optional multi-window rule checks visible restricted companion apps during focus and dismisses windows where Android exposes a dismiss action. |
| Settings lock | Choose a duration when saving your limits. The same account's clients respect the lock. | The same account's clients respect the lock. |

Each device measures its own daily app allowance. A zero-minute allowance restricts an app immediately. A focus-only rule applies during running work phases and scheduled focus blocks. Starting a timer gives its work, pause and break phases priority. Protected system controls, phone functions and Mimo remain accessible. Services and extensions can only evaluate the activity the operating system or browser makes visible.

**Pair Chrome or Edge on Windows**

1. Open the **Mimo browser extension folder** shortcut in the Start menu. The same files are available in the browser ZIP.
2. Open `chrome://extensions` or `edge://extensions`, enable Developer mode and choose **Load unpacked**. Select the folder containing `manifest.json`.
3. In Mimo, open **Focus → Limits → Generate pairing key**. Open the extension settings, enter the displayed server address and pairing key, then choose **Connect**.
4. Save your chosen rules and visit a configured site to verify them. **Disconnect browser key** revokes the pairing on the server. A new key replaces the existing key.

Mimo sends the browser pairing key only to the chosen Mimo server. It grants read access to website rules and the active focus window. The optional adult filter sends public domain names to Cloudflare for Families. A failed DNS lookup leaves a site available. On Windows, the extension also checks the public author shown on the current YouTube watch page. YouTube study mode can send a video ID and public channel handle to YouTube to verify the author. A video whose author cannot be verified is restricted during study mode. The guard keeps other page paths and screen controls on the device. Private browser windows require the browser's separate extension permission.

## Five-student pilot

Use a test account for each volunteer. Have every participant start on one device and resume on the other, plan an assignment with a tight deadline, import a repeating class, and deliberately open one blocked and one allowed destination. A student with a willing parent can also preview a summary and revoke the link.

Record the OS, app and browser version, which tasks succeeded on the first attempt, any incorrect blocking and the step that failed. Count how many of the five finished each task and whether their planned slots met the deadline. Keep pairing keys, browsing history and calendar files out of the feedback. The pilot requires volunteers. Automated checks cover the repeatable software flows.

Regain's public descriptions informed the feature comparison. Mimo supplies its own implementation, interface and audio. [Regain website](https://regainapp.ai/) · [Google Play listing](https://play.google.com/store/apps/details?id=ai.regainapp)
