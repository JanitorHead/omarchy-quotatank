# Changelog

All notable changes to this project will be documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases use
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

### Changed

- **A failed read says so and offers Try again,** in Limits and in Costs, instead of asking you to sign in. With no provider on, Limits has a **Choose providers** button.
- **A low balance is what is left everywhere.** The tile, the chip and the meter said `$97.10 used` beside a headline of `$3.40 left`.
- **Costs draws every bar as a share of the total.** Models, projects and agents were drawn against the largest one, so it always looked like all of it.
- **A limit that runs out says how early:** `runs out 17:50 · 53m early`, in place of `pace 58%`.
- **On track, also when a limit is nearly full but lasts.** The headline repeated the percentage its tile and card show; now it says when that limit resets.
- **The runway shows only when an account runs out before the reset.**
- **Less said twice.** An expired sign-in is its title and a **Sign in** button, an OpenRouter spending limit that holds the balance back has one meter, and **Live figure** adds decimals only to a limit that is going up.
- **Settings is calmer.** **Customize** sits under each provider's name, Claude Code's card speaks only while its status line needs setting up, and a computer that doesn't answer is named first. Prepaid providers no longer ask when their subscription ends.
- **Removing a proxy or a T3 server asks first** when its saved key, password or token goes with it. Every **Remove** is red.
- A new custom price is not called a mistake before anything is typed.

### Fixed

- **Secondary text reads on every theme.** It was darkened from the text color, so on light themes it stood out more than the main text, and on several dark ones it was too faint.
- A field you are typing in stays in view when rows appear above it, as when the costs scan brings the models a custom price can use.
- `use 503%/day` no longer shows when a limit resets in less than a day.
- A provider with a setup problem is named in its error; every one said `CLIProxyAPI configuration required`.
- The same reset no longer reads `1h 11m` in one place and `1h 12m` in another.
- A tile draws no meter when nothing says how full it is, as with a prepaid balance: an empty one read as 0%.

## 3.6.0

Accounts on a CLIProxyAPI 8.2 server are read again, more of its providers too, and Kiro works with an AWS Builder ID.

### Changed

- **Providers with a CLIProxyAPI quota plugin are read from the proxy,** OpenCode Go for example, when Quotatank knows the provider. Claude accounts on a proxy are still not read.
- **A Codex account on CLIProxyAPI whose lookup fails shows the limits the proxy last saw,** with the reason and their time, unless Quotatank has a newer reading.

### Fixed

- **Accounts on CLIProxyAPI 8.2.0 and newer are read again.** That release removed the management API Quotatank used; it now uses the v8 one, and the old one on a proxy that does not have it.
- **Kimi accounts signed in at kimi.ai are read from the proxy,** not only those of kimi.com.
- **Kiro reads AWS Builder ID sign-ins,** which have no profile: Quotatank uses the region of the sign-in instead. When Kiro has no usage service in that region, the error names it.

## 3.5.0

omp can be turned off on one computer and left on in another, and the forecast knows when you applied a banked reset.

### Changed

- **omp has a switch on each computer.** **Settings → Sources** shows **Read omp** under this computer and under every other one that has it, with how many accounts it has there and how many are signed out. Turn it off where you don't use omp and the rest stays as it was. It replaces the one switch for all of them under Providers; if you had that one off, omp stays off everywhere.
- **A lost omp sign-in says where.** `Signed out of omp on devbox. Sign in again there.`

### Fixed

- An account that omp is signed out of on one computer no longer carries a notice while another computer reads it.
- With omp turned off, a computer that isn't answering no longer shows the accounts omp last read there.
- **The forecast counts from a banked reset.** After one was applied mid-week, `On track` and the pace still spread the new use over the whole week.
- An account another computer reads for this one keeps its history, so its forecast, trend and `spending now` follow its real use.

## 3.4.0

A new look: one answer first, banked resets as coins, fewer boxes, each fact once, and shorter text everywhere.

### Changed

- **Limits opens with one large answer.** `7h 35m`, and under it `until the weekly limit runs out`; `On track` when nothing is set to run out, `Used up` with when it is back, how much is used while the pace is not known, or the balance of a prepaid provider (what is left, once it is low).
- **Banked resets are coins.** One row per kind, with how many you have (`×2`): a solid coin is a **Full reset**, which refills every weekly limit; a hollow one is narrower (**Fable only**) or, for Codex, does not say what it refills. Bright when you can use it now, dim while it waits, with the days it has left and when it expires, red in its last three. An account row shows a small coin and its count.
- **Limits has fewer boxes.** What you can press is a tinted surface, and only the chosen one is outlined: provider tiles, account rows, and provider cards in Settings. Limits, runway, banked resets, balances and credits are separated by space.
- **The Costs period and breakdown are switches,** so they no longer look like more page tabs. Settings has an icon per section.
- **The views, the gear and refresh share one row.** The "Quotatank" title above them is gone.
- **Each fact shows once.** The line repeating how fast the account drains is gone: every limit already gives its pace. A subscription's near end is on its account row, not in the detail too.
- **Shorter text.** `65% left over · use 27%/day` instead of `65% left over at reset · use 27%/day to spend it`. omp's warnings say what to do: `Work has ended: remove it in omp.`
- **Working is silent.** Settings names a provider's plan without `Connected`, and the last cost scan names a source without `Included`; only a problem gets words.
- **Costs is calmer.** The tabs read Models, Projects and Agents; a model notes its price only when it is custom, missing or reported by the provider; **Show all** ends a provider's isolation. What live omp requests added since the last scan is in the total's tooltip, where a line used to come and go.
- **Settings has fewer explanations and one row per provider under More providers.** What you need while typing a key shows under the key, not in the list.
- **The footer has no draining line.** `Next reading in 14 min` already says it.

### Fixed

- The runway's note about the time with nothing left no longer has its own bar drawn through it.
- **A reset shows sooner.** Limits are read again when a limit's reset time arrives, once when omp makes a request with an account that read as used up, and when the panel opens on a reading over five minutes old, instead of only at the end of the interval.
- A banked reset that expires between two readings is no longer shown as ready, and omp's Codex resets that only wait no longer show a badge.
- The **Rings** meter style says when each limit resets.

### Removed

- **The Coming up list.** Its three dates are where you act on them: a reset on its limit, a banked reset's last day on its coin, and the subscription's end on its account.
- **First-time hints.** The one-line explanations with **Got it**, and their `hintsDismissed` setting.

## 3.3.3

Quotatank 3.3.3 reads an ended OpenCode Go subscription as ended, and its Sign in reaches the OpenCode account.

### Fixed

- **An ended OpenCode Go subscription reads "Subscription ended".** OpenCode refuses the usage read with a 403 once a workspace's Go plan is over; Quotatank took that for a rejected sign-in and asked to sign in again, which cannot fix it. The account now reads as ended, like Kilo Pass, Xiaomi MiMo and Alibaba, unless another saved sign-in still reads a live plan.
- **OpenCode Go's Sign in reaches the right sign-in.** OpenCode 2.5's picker starts on OpenCode Go, which asks for a new API key, and no longer lists "OpenCode Console". Sign in now opens `opencode auth login opencode`, and the message says to choose OpenCode account. When the account sign-in has expired and the saved Go key is rejected too, the message names both: it used to mention only the account, though the key had kept the reading going.

## 3.3.2

Quotatank 3.3.2 ends every animation while the panel is closed, so it no longer keeps the shell awake.

### Fixed

- **Animations end while the panel is closed.** A number that changed in the closed panel started a roll that never finished, and kept the shell waking up until the panel was opened. Qt's Animator types only advance while their window draws, so every animation is now a `NumberAnimation`, which does not depend on it. The Live figure's decimals no longer roll while that option is off.

## 3.3.1

Quotatank 3.3.1 brings the README's images up to 3.3.0; the widget is unchanged from 3.3.0.

### Fixed

- **README images match 3.3.0.** Settings shows Claude Code's card with its status line's last report. Sources shows the accounts read here, on another computer and through CLIProxyAPI as Codex accounts, since the proxy no longer reads Claude. Work's banked resets say to apply them in omp; they showed an Apply button, which 3.3.0 removed for Claude.

## 3.3.0

Quotatank 3.3.0 reads Claude's limits from Claude Code's own status line, and sends Anthropic nothing.

### Changed

- **Claude's limits come from Claude Code's status line.** Claude Code passes its 5-hour and weekly limits to its [status line](https://code.claude.com/docs/en/statusline) after each response; a new hook, `scripts/claude-statusline.py`, records them, and Quotatank reads the record. Quotatank no longer calls Anthropic's usage, profile or reset endpoints, never opens Claude Code's credentials, no longer runs `claude doctor`, and no longer identifies as Claude Code. Add the hook once after updating: **Settings → Providers → Claude Code** shows the setting to paste into `~/.claude/settings.json`, with **Copy**, and a status line you already had keeps running after it. Quotatank never writes Claude Code's files. Until then the card reads `Not in Claude Code's status line`.
- **Claude Code's own word on its sign-in and plan.** Whether Claude Code is signed in comes from `claude auth status`, and the plan, and whether a free plan has ended, from Claude Code's account record.
- **An idle Claude Code's reading shows as saved.** Half an hour after its last report the reading reads `Claude Code idle`, and a limit whose reset time has passed reads as reset.
- **omp's reading of a Claude account replaces the status line's**, so with omp an account keeps its model limits and banked resets.
- **OMP ROUTING says when omp may pick another account.** The next account's tooltip adds that omp ranks again for each request: a model with its own limit or one that needs a higher plan, or a fast tier, can go to another account. omp declined to report one next account per provider (can1357/oh-my-pi#19144), so Quotatank keeps mirroring its ranking.

### Removed

- **Claude's model limits, extra usage and banked resets without omp.** Claude Code's status line reports only the 5-hour and weekly limits.
- **Applying Claude's banked resets from Quotatank.** Apply them in omp (`omp usage reset`) or Claude Code. Codex resets through CLIProxyAPI are unchanged.
- **Claude accounts through CLIProxyAPI.** The proxy's Codex, Kimi and Antigravity accounts are still read.

## 3.2.0

Quotatank 3.2.0 shows which omp account comes next and why, when each subscription ends and what each limit leaves over, and can pool a provider's accounts into one chip.

### Added

- **Quotatank works out which omp account comes next.** In Used together · omp, Quotatank ranks the omp accounts the way oh-my-pi 18.18.8 does and finds the one it would use next. Accounts blocked, spent, or inside their reserve go last. Before the rest come, in this order: a Codex account in its fresh-window boost, an account that is not hot, the higher priority, an account with a reading, and then the one whose headroom drains fastest before its reset (weekly first, then 5-hour). Ties keep the order the accounts are listed in. The reader also passes each omp account's policy through.

- **The chip counts omp's next account while idle.** In Used together · omp, when no account is spending, the menu bar chip counts the account omp would use next instead of the one with the least headroom, and its Limits row says `next` beside its name. Accounts that are not omp's (Omarchy logins, keys, proxies) are never the next account and get no tag.

- **Ended subscriptions.** When Kilo Code, Xiaomi MiMo or Alibaba Coding Plan says an account's subscription is over (a cancelled Kilo Pass, an expired Token Plan, a Coding Plan whose every instance is expired or terminated), its row reads **Subscription ended** in the urgent colour, without meters, at the bottom of the list, and it counts toward nothing: not the account with the least headroom, the runway or limit notices. Money it still holds stays on the chip and the tile, as for a pay-as-you-go account, with its low-balance alerts and **Use**; without any, the chip and the tile read `ended` in the urgent colour and the row offers no **Use**. Its dot is a dashed error ring. One at a time, an ended account in use stays on the chip, its hover card says **Subscription ended: switch account**, and the runway names the account to switch to. `exportJson` marks each provider and account with `subscriptionEnded`. Muse Code and Chutes keep their "no subscription" notice.

- **Subscription end dates.** In Settings → Providers → Customize → Accounts shown, each account can take a **Subscription ends** date (`YYYY-MM-DD`), with or without other accounts. From the day after it, the account is an ended subscription; its row reads `Ends 3 Dec` from 30 days before (urgent within 7 days), and its detail reads `ends 3 Dec`. The year shows only when it is not the current year. The JSON export carries it as `subscriptionEnds`.

- **Custom account names.** In Settings → Providers → Customize → Accounts shown, an omp, proxy or other-computer account, or this computer's own sign-in, can take a name of its own (up to 40 characters). The name replaces its email or `Account N` in rows, the chip hover card, notices, the runway, Settings and the JSON export; hidden emails stay hidden, and Omarchy logins and extra keys keep their own names. The names are kept in the new `accountNames` setting, keyed by provider and account id.

- **Pool total.** In Settings → Providers → Customize, **Menu bar shows** can be set to **Pool** per provider: the chip then shows what is left of the window across the provider's shown accounts whose subscription has not ended, counting only accounts that carry that limit (an Ultra account without a 5-hour limit is left out). A stale reading counts; an account that fails with no reading is left out, and the tooltip says so (**Pool from 2 of 3 accounts**). When every account fails, the chip shows the failure. The runway's pool line shows the same figure (`Pool: 55% left this week · 2 accounts`) in place of omp's capacity figures. The choice is kept in the new `barChipValues` setting.

- **Codex subscription end.** Codex's own account check now says when a Codex subscription ends: a cancelled one ends on its cancellation date, an expired one has ended, and a renewing one has no end date. Codex's date replaces the manual field for that account, and the check runs at most once every six hours per account.

- **Claude's own word on an ended plan.** When Claude's usage check is refused, Quotatank asks Claude's profile whether the free plan has ended, at most every six hours per Claude sign-in. A canceled paid plan is not shown as ended.

- **A banked reset badge on every account row.** An account row with resets it can spend now shows how many: Claude's as `1 Fable` when it clears only the Fable weekly limit, otherwise `1 reset` or `N resets`, and a Codex account's banked resets the same way. The badge dims while the limit it clears still has more than the warning threshold left. Clicking it applies the reset only where Quotatank can apply one today; otherwise its tooltip says where to apply it. Its tooltip and the detail's banked-reset card list every reset, those usable now and those that wait, with the limits each clears and when it expires: `1 reset usable now, for the weekly and Fable weekly limits, expires 10 Dec` and `2 resets later, for the Fable weekly limit, expire 9 Mar`.

- **Leftover on a limit that resets with room to spare.** Its verdict says what it leaves over at reset, with the pace that spends it: `65% left over at reset · use 27%/day to spend it`. Its account row shows it alone, `65% left over`, in place of the plan when no subscription end is near, or joins it to the end when one is: `Ends 1 Jan · 65% left over`. Only limits that reset in a day or more count, and the subscription's end replaces the reset when it comes first; 5-hour limits, balances and credits never show it, and it shows only when the current pace would leave at least 5 points unused.

- **A Coming up list in the account detail.** Under the limits, the account lists its next dates in order: a banked reset that expires, the next reset of a limit of a day or more with what it leaves over, and the subscription's end. 5-hour resets are left out. An ended subscription lists nothing.

- **OMP ROUTING shows omp's next account.** Under the account rows, a block for omp accounts used together names the account the next session starts on and why, and gives the share at which another account takes over when drain decides. It warns about one thing at a time: an omp account whose subscription has ended while omp still signs in with it, or else an account ranked behind the next one that ends with a share left over, with the advice to raise its priority in omp (`auth.accountPolicies`). It mirrors oh-my-pi 18.18.8's ranking until omp reports the next account itself, and shows nothing for a proxy pool or a provider without omp accounts.

### Fixed

- **A cancelled Kilo Pass no longer shows its last month as a live allowance.** Kilo keeps a cancelled pass with that month's figures; only an active, past-due or trialing pass counts now.
- **An expired Alibaba Coding Plan no longer shows its last quota or an unreadable-data error**, and an expired Xiaomi MiMo Token Plan reads as an ended subscription beside its balance instead of a notice.
- **A reading standing in for a failed one no longer keeps the failure's HTTP status**, whether it comes from another computer, a proxy or omp.
- **A limit crossing sends one desktop notification, not one per monitor.** Each bar runs its own panel, and every panel notified for the same crossing; now only the oldest panel still open does. When its monitor goes away the next one takes over, without repeating a crossing already sent or losing one not yet sent. Contributed by @lkshrk in #51.
- **A shell restart no longer checks every provider at once.** The last reading is saved with the time of its check, so a restarted shell, or a panel opened on another screen, shows it right away and waits out the rest of the refresh interval. Changed providers, keys or sources still check at once. Contributed by @lkshrk in #49.
- **The backend contract and the README describe 3.1.3's Claude resets as they work.** The contract still said Claude's banked resets clear the 5-hour and weekly limits, did not list the Fable weekly limit or the reset expiry that omp accounts now carry, and did not say that a signed-out Claude Code reading names no account. The README said every launch reset clears only the Fable weekly limit; the confirmation names what each one clears.

### Changed

- **`./tests/run test_module` runs one Python test module, and CI checks that a release tag matches `manifest.json` and has its CHANGELOG section** (`tests/check-release`). The Python tests print only failures and the summary; `./tests/run -v` names each test.
- **CI runs the QML contracts that need Wayland.** The qml job starts a headless sway (`tests/headless-wayland`), so the contracts that drive the whole panel, its menu bar chips and the live runtime run there too; before, they ran only on a desktop.
- **`./tests/run` runs every phase and lists the ones that failed.** It stopped at the first failing phase, so a Python failure hid the `qmllint` and QML contract results behind it.
- **The remote tests no longer read the developer's own agent history.** The fake `ssh` passed the test runner's environment to the simulated computer, so local XDG folders and agent path overrides (`OPENCODE_DB`, `OMP_SESSIONS_DIR` and the like) made an empty computer look as if it had history, and three `ComputerCheckTests` failed on a developer's machine. The remote command now starts with only `HOME` and `PATH`. Contributed by @cbayschm74 in #50.

## 3.1.4

Quotatank 3.1.4 carries the omp artwork's MIT notice; the widget is unchanged from 3.1.3.

### Fixed

- **`THIRD_PARTY_NOTICES.md` quotes the MIT licence of the omp mark in the marketplace preview** whole, with its copyright lines (Mario Zechner, Can Bölük, Stencil Labs, Inc.), as `can1357/oh-my-pi` publishes it. It named the licence without the notice the licence asks to keep.

## 3.1.3

Quotatank 3.1.3 names what a Fable limit reset clears, shows when an omp account's next banked reset expires, and no longer mistakes a signed-out Claude Code for a rejected sign-in.

### Fixed

- **Signing out of Claude Code no longer reads as a rejected sign-in.** Claude Code empties its sign-in record instead of removing it, and Quotatank sent that empty token to Anthropic at every refresh: the account said "The saved sign-in is no longer accepted", or the usage check came back rate limited. A signed-out record now counts as no sign-in: nothing is sent, and accounts that omp reads show without the notice.
- **Stopping the limits reader no longer waits for the CLIs it runs.** The shell stops the reader with SIGTERM, which should end omp and every other CLI at once. The kernel can hand that signal to any of the reader's threads, but Python handles it in the main thread only, and the main thread was blocked waiting for the readers: the stop then waited until the running CLIs finished or timed out, up to half a minute, with omp still running. The main thread now only waits in short slices, so a stop takes effect within a quarter of a second.
- **A Fable limit reset now says what it clears.** The Fable 5.2 launch resets clear only the Fable weekly limit, but the confirmation said "Clears your current Claude usage limits", and the README and configuration guide described Claude's banked resets as resets of the 5-hour and weekly limits. The confirmation now names the Fable weekly limit, and the docs no longer claim more.
- **Claude accounts read through omp show when their next banked reset expires.** omp reports each reset with its expiry, but only the count reached the card.

### Changed

- **CI also checks the QML against Omarchy v4.5.0.**

## 3.1.2

Quotatank 3.1.2 keeps the last reading on screen through a temporary failure, keeps Costs still while omp spends, and sends the Kimi Code sign-in only over https.

### Added

- **CI runs the QML checks.** They were skipped there because the runner had no Quickshell, `qmllint` or Omarchy shell source. A second job now runs them in an Arch container with Omarchy's Quickshell build and the Omarchy shell at the targeted release, and with `QUOTATANK_REQUIRE_QML=1` a check that cannot run fails instead of being skipped.
- **[CODING_STANDARDS.md](CODING_STANDARDS.md)** lists what a review checks beyond the suite.

### Changed

- **A temporary failure keeps the last reading.** When a provider's usage check is rate limited, times out, can't reach the network, or gets an HTTP 408 or 5xx, its last good reading from the past 24 hours stays on screen, faded as stale, and the row says why and when it was read: "rate limited · last reading 14:02". Accounts come back too when the provider fails before listing them. Limits whose reset passed show as reset. An expired sign-in, missing credentials, or a missing CLI still show as errors, since they need you to act. Stale readings send no threshold notices and add no history. Contributed by @lkshrk in #31, for #30.

### Fixed

- **Costs no longer jumps as omp requests come and go.** The "Live from omp" line appeared with a request and left two minutes later, pushing everything below it down and back up. While Costs follows omp it now keeps its place: the dot fills while requests come in, and the amount since the last scan stays until the next one.
- **The Kimi Code sign-in goes only to an https address.** A `KIMI_CODE_BASE_URL` override was used as given, so an `http://` address received the sign-in token unencrypted. An override that is not https, or that carries a user name, password, query, or fragment, now shows a configuration error and nothing is sent.

## 3.1.1

Quotatank 3.1.1 is for heavy use. Costs now counts every message of a computer that runs agents all day, where it stopped at 50,000 and showed a third of the spend, and opens at once with other computers instead of waiting half a minute on SSH at each period switch. Adding a computer starts from your computers and the users SSH connects as there, and says what Costs will read. Live meters no longer glitch or race, the panel no longer jumps while it reads, and the heatmap's squares are evenly spaced.

### Changed

- **Projection, the default style, no longer seems to jump.** Its sweep lit the forecast as full blocks, so the fill looked as if it leapt to the forecast's end and back every beat. Now the fill only moves with a reading: the block being filled breathes on the beat, and a soft glow travels along the forecast dashes, fading in at the fill's edge and out past the end (red as it lands when the limit runs out first). Account rows and the hover card get the same: a faint forecast stretch with a travelling glow and a breathing edge.
- **Dot matrix moves like the other styles.** Only its edge column moved, so it read as still; a three-column scan now runs through the forecast dots once a beat, rightward under Used and leftward under Remaining.
- **Switching meter style fades.** A style picked while the meter is on screen, as with the Settings preview's arrows, fades in instead of cutting in.
- **Costs open at once with other computers.** Each period switch read every other computer again over SSH, half a minute for a heavy one. One reading now serves 24H, 7D and 30D and is reused for 100 seconds, and while a period loads Costs first shows the other computers' last saved readings, then the fresh ones.
- **Another computer sends its usage summed per five minutes.** A heavy month went over SSH as 160,000 raw records (41 MB); it is now about 13,000 grouped rows (2.3 MB) with the same totals, days, hours and sessions.
- **Adding a computer starts from your computers, not your SSH aliases.** Settings → Sources listed every alias in `~/.ssh/config` and every Tailscale peer as its own suggestion: one machine could appear four times (its name, a root alias, its IP address, its tailnet name), code hosts such as a GitLab server too, and nothing said which user each would connect as. Each computer is now listed once, with a button per user SSH connects as there (**as dev**, **as root**), and code hosts are left out. The Test also says what Costs will read there ("Agent history: Oh My Pi (1,776 transcripts)", or that this user has none), a computer with agent history but no signed-in accounts can be added without "anyway", and when the key is refused or the user has no history, the Test offers the same computer's other users.

### Fixed

- **Costs count all of a heavy user's history.** A scan stopped at 50,000 records and 32 MB of cache, so a computer running agents all day (about 160,000 messages a month) lost whole transcripts and showed partial totals. The ceilings now leave several times that, the scan cache is a quarter of the size and loads three times faster, and a steady read of such a computer dropped from about 50 to 15 seconds on a busy machine.
- **A large first read finishes over several refreshes and says how far it has got** ("Reading this history for the first time: 40% so far"), instead of calling the files it has not reached yet unreadable. A transcript an agent is writing while it is read keeps its last reading instead of marking the totals incomplete, so Costs no longer flips between complete and partial while you work.
- **Another computer's own state reaches Costs.** A computer still on its first read, or with unreadable files, showed as complete; it is now partial, with its message.
- **Live meters no longer glitch once a second.** The forecast is recomputed every second, and the speed of every meter's motion followed its pressure, which drifts a little with each tick; on the absolute clock that small drift threw every animation to a new phase each second. Speeds now follow the pressure in steps of 0.25, which change only when the pace really does.
- **Meters no longer race when an account spends hard.** Under heavy use the beat sped up to two a second and the projection sweep to 40 blocks a second. The beat now stays at 1.2 s or slower, and every style's drift, shine, stripes, and sway are capped to match. The alert colour, not the speed, says the limit is running out.
- **The panel no longer jumps while it reads.** "Loading session history…" in Costs, and "Refreshing…" in Limits with several accounts, appeared on a line under the tabs for the length of a read and pushed everything below it down and back up, as when switching between 24H, 7D and 30D. The footer, which is always there, now says when a read is running.
- **The Costs heatmap's squares are evenly spaced.** Each hour's position was rounded on its own, so the gaps between hours alternated by a pixel and did not match the gaps between days. Hours now step by one whole-pixel pitch.
- A digit removed mid-roll (switching style or provider while a figure rolled) logged a TypeError in the shell log.

## 3.1.0

Quotatank 3.1 makes limit meters move while an account spends, in twenty styles you can preview and step through in Settings. It also bounds what another computer can send over SSH and takes in five contributions: Codex survives a slow rate-limit call, chips can stay on chosen screens, a chip opens the account it shows, Settings no longer go blank after a sign-in, and the live UI checks run again.

### Added

- **Meters move while an account spends.** On a limit card a sweep runs over the forecast dashes, from the fill's edge to where the current pace takes the limit, faster as that pace presses on what is left before the reset; the last block flashes red when the limit runs out first. In an account row a bright tick makes the same run. They stop when the account goes quiet, when the panel closes, and with reduced motion. All meters share one 30-frame clock that runs only while something moves.
- **Meter style** (`meterStyle`, Settings → Display): twenty looks for limit meters, each with its own motion while the account spends — block meters (Projection, the default, Cursor, Flow, Trail, LED), lines (Race, Ruler, Pill, Hairline, Glass, Ticker, Battery), matrices (Dot matrix, Split-flap), charts of the window's history (Waveform, Burn chart), and group cards that show every limit of the account at once (Tanks, Gauges, Rings, Compact). Account rows follow the chosen style, and Settings shows the chosen style live in a preview of a sample account that is spending, with arrows that step through the styles.
- **Live figure** (`liveFigure`, off by default, Settings → Display): limit card figures carry two decimals that climb at the current rate while the account spends; the next reading corrects them.
- **pi's session history as a local cost source.** **Settings → Costs** can read the transcripts pi keeps (`$PI_CODING_AGENT_SESSION_DIR`, else `$PI_CODING_AGENT_DIR/sessions`, with `PI_CODING_AGENT_DIR` defaulting to `~/.pi/agent`; `costLocalProviders` value `pi`); it is off by default. Each message counts under the provider that billed it. `openai-codex` counts as Codex; plain `openai` is not the Codex subscription and is dropped.
- **Chips on chosen screens only.** `barScreens` lists the screens whose bar shows Quotatank, by connector name or model; with several monitors the chips can stay on the main one. Empty, the default, keeps them on every screen.

### Changed

- **Cleaner limit meters.** The pace tick shows only while the pointer is on the meter; the shading of use ahead of pace and the warning and critical lines are gone (the meter turns the alert colour at a threshold). A partly filled block lights up as a whole, dimmer the less full it is, instead of a thin sliver.

### Removed

- The 24-hour sparkline in account rows and the **spending now** caption and trend beside a single account's headline: the meters show spending now. The chip hover card keeps its trend.

### Fixed

- **A long-lived Codex thread was missing from Costs.** One rollout can grow past the 128 MiB per-file ceiling — a thread kept open for weeks does — and the reader skipped the whole file, so its usage was invisible while the source reported *partial* history. A streamed transcript now has no whole-file ceiling. Its first read must fit the 512 MiB scan budget, and later reads cover only the bytes appended since. A transcript over 512 MiB that must be read from the start (a first scan or a scan-cache upgrade; a failed refresh keeps its saved position) is skipped and reported as partial history. Memory stays bounded by the 16 MiB line cap and the record ceilings. The whole-file ceiling stays for the grok CLI's `usage.json`, which is read whole.
- **Another computer could fill this one's memory over SSH.** Quotatank read everything ssh printed before checking its size, so a faulty or compromised computer streaming without end could exhaust memory before the 8 MiB ceiling or the timeout applied. Output is now bounded as it arrives: past the ceiling ssh is stopped at once, and only the end of its error output is kept.
- **Settings went blank after starting a sign-in from them.** Once **Sign in** or **Install** was pressed, the provider's "Finish in the terminal" hint and its row kept resizing each other: the shell logged a polish loop thousands of times and Settings drew nothing until the provider read fine. The hint now takes the width of its own text.
- **A chip opened Limits on another account.** Clicking a chip opened the login in use, or the first account, even when the chip showed a different one: with one chip per account every chip of a provider opened the same account, and with used-up accounts hidden that could be one the bar no longer showed. A chip now opens the account it shows, and with the panel open, the chip of another account of that provider switches to it instead of closing the panel.
- **Codex failed as a whole when its rate-limit call ran long.** `account/rateLimits/read` exceeds the old 6 s slice on a proxied or slow connection (6.5 s measured behind a proxy), and its timeout took the provider down with it even though `account/read` had already answered with the account and plan. Each RPC may now spend the full timeout instead of a 6 s slice, with the three calls sharing two timeouts so the worst case still fits the widget's 35 s process budget. Rate limits are now optional detail: when the call fails or its payload is unexpected, the provider keeps its account and plan and says so in a notice instead of erroring. Reported by @shao-zhijie in #23.

## 3.0.1

### Fixed

- **One oversized OpenCode response could still fill memory.** 2.4.0 bounded how many responses Costs reads from OpenCode's database, not how large one is: a single huge `data` cell went whole into SQLite's JSON functions, and one of 400 MiB took the helper to 829 MiB. A response over 256 KiB, or an id over 1 KiB, is now skipped by its size before anything reads it, and the connection refuses to load any value over 1 MiB; the same database now peaks at 26 MiB. Python 3.10 with SQLite older than 3.43 has neither bound, so there the OpenCode database is not read. Reported by @HANCORE-linux during the marketplace review.

## 3.0.0

Quotatank 3 reads every place your agents run at once: this computer, other computers over SSH and a CLIProxyAPI server, where 2.x read either this computer or a proxy. It is a major release because proxy mode, the omp gateway and stats readers, and the backend's `--source` flags are gone, and the settings that held them move once into `sources`.

### Added

- **Settings → Sources.** One page says where your agents run: this computer, **other computers**, **CLIProxyAPI** servers and **T3 Code** servers, each with its own switch. Every source is read together: an account read in two places is one row, the more reliable reading first (this computer, the other computers, then proxies), and when a reading fails another source's reading of the same account stands in and names where it came from.
- **Other computers over SSH.** Add a computer you reach with an SSH key, typed or picked from your SSH config and Tailscale peers. Its **Test** connects, checks Python, copies Quotatank's readers to `~/.cache/quotatank` there and reads once; a step that fails says why and gives the command that fixes it. Its sign-ins, keys, omp accounts and transcripts then count with this computer's, omp's requests there mark their accounts as spending live, and a computer that stops answering keeps its last readings, marked stale. **Main computer** chooses where **Sign in** and **Install** open their terminal. **Remove** deletes what Quotatank put there.
- **First-run setup.** A fresh install opens a three-step setup, Sources, Providers and Menu bar, with the same Tests as Settings, then lands on Limits. Settings carried over skip it; **Settings → Advanced → Run setup again** starts it over.
- **Hints.** The first time the account list, the forecast dashes, the runway or the Costs heatmap appears, one line explains it; Limits shows one at a time, and **Got it** dismisses it for good (`hintsDismissed`).
- **A single account's trend.** A provider read with one account that has limits shows its 24-hour trend and **spending now** beside the headline.

### Changed

- **No more proxy mode.** A CLIProxyAPI server no longer replaces this computer: its Claude, Codex, Kimi and Antigravity accounts join the providers you monitor, with one **Monitor** switch per provider for every source, and an account this computer already read fine is not asked for again. Its rows say **via proxy**, as another computer's say **on devbox**. Providers the proxy cannot read quotas for are no longer listed as unsupported. A proxy that stops answering keeps its last accounts, marked stale, and banked resets go through the proxy that read the account.
- **omp on another computer is read over SSH.** The `omp stats` dashboard and the omp auth gateway readers are gone: add that computer under **Settings → Sources** instead. After the update, a notice in Limits says so when they were set up.
- **CPA Usage Keeper belongs to its proxy** under **Settings → Sources**, and never feeds Costs. T3 Code servers moved there from **Settings → Costs**.
- **Settings move once.** The first time this version runs, `usageSource`, `cliproxyUrl`, `cliproxyKeyFile`, `costKeeperUrl`, `costKeeperPasswordFile` and `costT3Servers` become entries of `sources`, keeping their saved keys; a proxy set up but not in use stays, switched off, and only the untouched default address is dropped. `ompStatsUrl`, `ompGatewayUrl` and `ompGatewayKeyFile` are dropped. After proxy mode, the providers the proxy read are the ones monitored, so the bar stays as it was and this computer's other providers show under **Found**. Backups made by 2.3 and 2.4 still restore, keys included.
- **The backend's flags.** `usage-fetch.py --proxy ID=URL` and `--proxy-key-file ID=PATH` replace `--source`, `--cliproxy-url` and `--cliproxy-key-file`, and `--computer ID=HOST` reads another computer (also in `cost-fetch.py`). The payload has no `source` key; it lists `computers` and `proxies`. See the [backend contract](docs/backend-contract.md).
- **One history for every source.** A proxy's accounts are recorded in `history.json` with the rest; the `cliproxy-<hash>` history folders in the state folder are no longer read and can be deleted.

## 2.4.0

### Added

- **A model picker for custom prices.** **Settings → Costs → Custom prices** offers the exact model IDs from the costs view above the Model ID field, the ones it has no price for first (marked `· no price`). Picking one fills the field, which stays free for an ID the view has not seen. Contributed by @cbayschm74 in #20.

### Fixed

- **A custom price could not be typed.** Each keystroke in a new price row moved the focus to the field the row still lacked, and a complete row was rebuilt under the cursor as it saved. Contributed by @cbayschm74 in #19.
- **Costs could run out of memory on a large OpenCode database.** The whole session table was loaded to find each response's project, and every message id was kept before other vendors' responses were dropped. Each response now looks its session up by id, text comes back cut to fixed lengths, SQLite gets a 16 MiB page cache and no memory map, and more than 80,000 responses in the retention window skip the database for that scan.
- **Selectors showed the first option for a value they do not list.** A custom price for a model the current costs period has not seen showed another model in its picker; it now says "Pick a model from your costs…".

### Changed

- **When tool-free omp runs count in Costs.** An Oh My Pi run counts when it keeps its session, tool-free runs included; one made with `--no-session` writes no transcript and shows only in that provider's limits. Contributed by @cbayschm74 in #18.

## 2.3.0

### Added

- **Chips without the period tag.** **Settings → Menu bar → Show limit period** (`barShowPeriods`, on by default) can drop the `5h`, `7d` and `30d` tags from the chips, which then take only the room their figures need.
- **Costs counts MiniMax, Xiaomi MiMo and Grok billings.** Those subscriptions keep no transcripts of their own, so every message Oh My Pi or OpenCode billed to one of them was dropped. Each now counts under the provider that billed it, priced from the CLI's own recorded cost or the public table. OpenCode 2's `session_message` table is read beside the older `message` table, and a response both repeat counts once. Contributed by @cbayschm74 in #4.
- **The grok CLI's history as a local cost source.** **Settings → Costs** can read the session totals the grok CLI keeps (`${GROK_HOME:-~/.grok}/sessions/**/usage.json`, `costLocalProviders` value `grok`); it is off by default. Contributed by @cbayschm74 in #4.

### Fixed

- **A settings switch logged a `TypeError`.** A switch row read its parent's width after its row was removed, which logged `Cannot read property 'width' of null` on shell start in CLIProxyAPI mode and when the provider rows were rebuilt.
- **Hide providers that are used up hid every account.** With several accounts, the provider left the bar as soon as the account its figures came from was used up, even with another account still free. Now only used-up accounts leave the bar, the chip shows an account with room, and the provider goes once every account is used up.

## 2.2.0

### Added

- **Claude's banked resets.** When Anthropic grants a Claude account a reset of its 5-hour and weekly limits (the Claude Opus 5.5 launch gave Pro and Max one), a card under the limits counts it and says when it expires, and **Apply…** spends it after the same confirmation Codex resets use, on a Claude Code sign-in or an Omarchy login; in CLIProxyAPI mode a Claude account's row badge does. The confirmation offers the reset Claude spends next; when Claude holds it back (until a limit is reached, during a cooldown, or paused), the card says why and has no button. An uncertain outcome keeps **Retry same reset** with the same request id. Accounts read only through omp show the count and are applied in omp, which holds their sign-in. Claude lists these resets only to Claude Code, so Claude's usage, profile and reset requests now identify as Claude Code, as omp does.
- **Hide an account.** **Settings → Providers → Customize → Accounts shown** lists a provider's accounts, each with where it is read from (`sign-in`, `Omarchy login`, `API key`, `omp`, `CLIProxyAPI`), and a switch that leaves one out of Limits, the menu bar and the notices. The account stays signed in and keeps its key, and one always stays shown.

### Fixed

- **Opening Costs reloaded the whole bar.** Python saved compiled copies of the helper scripts in `scripts/__pycache__`, inside the plugin's folder, the first time a script ran after an update. Omarchy reloads every plugin when a file in a plugin's folder changes, so the bar flashed as if just installed. The helpers no longer write anything beside themselves.
- **An omp API key showed its account twice.** omp names an account by its email, and an API key (OpenCode Go's, for one) has none, so the account omp read with a key sat beside the same account Quotatank reads itself. Such an account is now recognised by its limits: when every one resets at the same second as one of Quotatank's own, and one of those resets is off the hour, it is the same account and shows once.

## 2.1.4

### Fixed

- **One provider's answer could stall the whole desktop.** A limits reply is capped at 2 MiB, but that holds about 5,000 limits, and Claude's structured limits were taken however many there were. The panel built a card for each and every card searched the whole list for its own row, all on the thread that draws the Omarchy shell: against a test reply with 5,000 limits, opening that provider froze the shell for 40 seconds. Every list now has an item ceiling, applied by the helper and again where the shell reads its output: 64 providers, 64 accounts each and 16 limits per account, the reader's main windows first. The same reply now shows 16 cards in under 0.1 seconds, and each card finds its row directly. Reported by @HANCORE-linux during the marketplace review.
- **The same held for the other lists the shell reads.** Costs keeps its 48 costliest models and folds the rest into "Other models" per provider, with exact totals; local and omp stats models could reach 1,024 rows before. Omarchy's login registry is read for at most 64 logins and extra keys for at most 8 per provider, before anything is read; the banked Codex reset confirmation offers the 8 that expire soonest instead of up to 1,024; and a saved provider order keeps at most 64 ids.

## 2.1.3

### Fixed

- **Another account on the computer could catch a secret sent to this computer.** The omp gateway token, the CLIProxyAPI management key (by default `http://127.0.0.1:8317`), the Keeper password and T3 tokens went over plain HTTP to a loopback port without checking whose server listened there, so while that server was stopped any local account could listen on its port and receive the next poll's secret. Antigravity's session token had the same gap on `127.0.0.1`. A loopback connection now carries a secret only when the kernel lists its server end as yours or root's; otherwise the connection is closed before a byte is sent, and the widget says the port belongs to another account. Reproduced with a listener run as `nobody`: it received the gateway token, the management key and the Keeper password before, and nothing after. Reported by @HANCORE-linux during the marketplace review (omp gateway).
- **The CLIProxyAPI key, the Keeper password and T3 tokens could cross a network in the clear.** Their server URLs took plain HTTP to any host and followed environment proxies. They now follow the omp gateway token's rule: HTTPS with a verified certificate, or plain HTTP only to this computer or through Tailscale to the computer the address names; proxies are ignored. Settings refuses other plain-HTTP addresses for these servers.
- **A slow server could hold a check past its timeout.** The timeout applied to each read, so a server that sent a byte at a time kept a request open indefinitely and the whole check then timed out. Every response now also has an overall deadline.
- **Two patterns could run for hours on a hostile answer.** Amp's usage text and TypeSafe's billing page were matched with patterns that backtrack across the text (about an hour for a 2 MiB page). Amp's text is now read as its own short lines and TypeSafe's script tags in one pass; both stay in milliseconds.
- **Limit notifications are capped.** A check sends at most three, the worst first, and one that counts the rest, so a source whose limits swing on every refresh cannot flood the desktop.

## 2.1.2

### Fixed

- **An omp stats server could make the live helper use ever more memory.** The helper that follows omp on another computer counted only the text of an event's `data` lines toward its 64 KiB limit, so a server that sent empty `data:` lines without ever ending the event grew the helper's memory without bound, and the helper's own heartbeats kept the widget from restarting it. Every `data` line now counts its newline too, so such an event is refused and the connection is retried. Reported by @HANCORE-linux during the marketplace review.
- **An omp stats server could flood the shell with activity.** Each event whose `version` grew became one line for the shell to parse, as fast as the server sent them (over 500,000 in 8 seconds against a test server). The growth since the previous 2-second pass is now one line with the newest version; the Costs refresh it triggers was already limited to once a minute.

## 2.1.1

### Fixed

- **OpenCode Go stopped reading after OpenCode 2.** OpenCode 2 keeps its sign-ins in its own database and no longer writes `auth.json`, so a new sign-in never reached Quotatank and an old key stayed in use until it expired. Quotatank now reads OpenCode 2's sign-ins, read-only: the OpenCode Console account first (`opencode auth login`, then OpenCode Console), then the OpenCode Go key, then OpenCode 1's `auth.json`. A rejected sign-in passes to the next one, and a Console reading names its account. An expired Go key now says that signing in again does not renew it and points at the Console sign-in, which is also what the sign-in hint suggests.

### Changed

- Xiaomi MiMo has been checked against a live account: the balance and a Token Plan window read correctly. Thanks again to @cbayschm74.

## 2.1.0

### Added

- **Xiaomi MiMo, 50 providers in all.** The prepaid balance with its paid and granted parts and, on a Token Plan, the month's credits with the plan's name and its period-end reset; an account without a plan reads "Pay as you go", and an expired plan says so instead of showing a stale limit. MiMo has no balance API for keys, so, like TypeSafe, it reads the console with the Cookie header you paste from its balance page; the header is sent only to `platform.xiaomimimo.com`, never follows a redirect, and a signed-out session asks for a fresh paste. Contributed by @cbayschm74 in #1. Ported from CodexBar's reader and tested against its recorded replies, not a live account.

## 2.0.1

### Fixed

- **Closing the account hover card crashed the whole Omarchy shell.** When a chip's hover card finished fading out (the pointer left it, or a click opened the panel), its window closed while a Qt render-thread animator was still finishing, and Quickshell crashed with a segmentation fault in `QQuickAnimatorProxyJob`. The card now fades with ordinary animations. This hit every provider shown with two or more accounts.
- **A Claude Code or Codex account read through omp showed up twice at login.** When the provider's own reading failed (the network not up yet, an app-server that stopped), it named no account, so omp's reading of the same account was listed as a second one: two dots, and a hover card that could crash the shell. A failed reading now names its account from the saved sign-in, and when omp read that account it shows omp's figures, with the failure as a notice, until the provider answers again.

Both bugs were reproduced on Quickshell 0.3.1 with Qt 6.11.2 and checked fixed there: the crash in the test suite, which now hosts the card in a popup window as the panel does, and the duplicate accounts against live Claude Code, Codex and omp sign-ins with the network blocked.

## 2.0.0

Quotatank 2 stands on its own: it no longer carries integrations or names inherited from the project it started from.

### Removed

- **Fusebox support.** The Fusebox (CLIProxyAPI-Rust) proxy is no longer read: no native `/api/accounts` inventory, no live session counts, and no optional `websockets` dependency. The `liveAccountActivity` setting is gone. CLIProxyAPI and CPA Usage Keeper work as before; a Fusebox server now answers as an unreachable CLIProxyAPI.
- **History and Tokens by model** in Limits. Per-model tokens are in Costs (isolate a provider, **Breakdown → Model**, metric **Tokens**). The 24-hour trend behind account sparklines and the chip hover card stays; the backend no longer sends 7-day buckets (`history.d7`).
- The **How the tick and projection work** row under the limit cards: hover a card's status line for the same explanation.

### Changed

- **Private files move to `omarchy/quotatank`.** Keys, tokens, and state lived in `~/.config/omarchy/model-usage` and `~/.local/state/omarchy/model-usage`. The first 2.0 backend run renames both folders (never through a symlink, and only when the new one does not exist yet), and the widget rewrites the key paths saved in its settings once.
- Requests identify as `quotatank/2`, and errors and the bar tooltip say Quotatank. The development test switches are `QUOTATANK_LIVE_TESTS` and `QUOTATANK_TEST_ALL_EDGES`.
- Limits no longer starts a cost scan: transcripts are read only when Costs, or **Settings → Costs**, is on screen, and scans for omp on another computer follow the same rule.
- **Settings → Providers** opens on the providers: the omp section, with its gateway setup, now comes after them.
- The README says Quotatank started as a fork of omarchy-modelusage; the MIT notice for DigitalPals stays.

### Fixed

- Opening the panel straight on Costs (or back on Limits) left the tab underline under the previous tab.

Smoke-tested on live Claude Code, Codex and omp accounts, including the folder move and the settings rewrite of a real 1.9.3 install. CLIProxyAPI, CPA Usage Keeper and the omp gateway were verified with fixtures and contract tests only.

## 1.9.3

### Security

- Over plain HTTP, the omp gateway token now goes only to this computer, named by a loopback address or `localhost`, or to the computer the address names as tailscaled knows it, bound to Tailscale's own interface. 1.9.2 treated an address of its own in `100.64.0.0/10` as proof that Tailscale was connected, but other networks hand out that range as carrier-grade NAT space. Such a network could answer for the gateway's address while Tailscale was off, or for an address of no computer in the tailnet while it was on, and receive the token. Now Quotatank asks tailscaled's LocalAPI, within 2 seconds in all, whether it runs connected with its own TUN interface in this network namespace and which computer has the address (and, for a name, whether it is that computer's MagicDNS name; a computer shared from another tailnet needs its full name). It then binds the connection to that interface, so if Tailscale drops in between the connection fails instead of leaving another way. A name that resolves to loopback is refused, so a DNS server cannot pick a local program to receive the token. This guards the token against the networks the computer joins; SECURITY.md states what it does not cover. Reported in the marketplace review; an independent review found the shared-computer, loopback-name, namespace and TAP cases.

## 1.9.2

### Security

- Text from providers is always drawn as plain text. A markup-shaped string, such as a DeepInfra suspension reason carrying an `<img>` tag, could otherwise render as rich text and make the shell fetch an image of any size. Every text item now uses a local `PlainText` component, as Omarchy's plugin guidelines ask; notification bodies are escaped; provider notices are bounded to 300 characters. Reported in the marketplace review.

## 1.9.1

### Fixed

- The marketplace description fits the listing's 500-character limit, so the 1.9 release can be verified.

## 1.9.0

### Added

- **Several accounts, at a glance.** A provider with two or more accounts (Omarchy logins, extra API keys, omp accounts, Fusebox or CLIProxyAPI accounts) gets one dot per account beside its chip: filled for the account being counted, a ring coloured by each other account's state. When the account in use nears its limit and another has room, the chip says where to go ("→ Personal"); when every account is used up, the dot becomes a clock with the time to the first reset. Hovering the chip opens a card with every account's 5-hour and weekly use and its trend. Menu bar settings can instead give each account its own chip.
- **Accounts in Limits.** One row per account with its state ("spending now", "used up · back 18:02", "switched 16:27"), a 24-hour trend you can read with the pointer, and its 5-hour and weekly meters. Pick a row to see its full detail. **Use** switches the account new sessions start with (`omarchy agent account use`). Accounts used together, by omp or a proxy, sort by headroom and slide into place as that changes. A notice says when Omarchy switched accounts or a limit reset.
- **Runway.** A card shows how long each account lasts until the 5-hour reset: one taking over from another, or all running down together, and the gap with nothing left when they run out first.
- **Forecasts on every limit.** The meter shows where the current pace takes it before the reset, faint marks at your warning and critical levels, and, under the pointer, when it will reach that level or when it passed it.
- **omp as a source.** Quotatank reads the accounts omp (Oh My Pi) is signed in to and follows its sessions live: each request marks its account as spending, and Costs grows as you work. From another computer, it reads an `omp stats` dashboard for costs and live activity, and optionally an omp auth gateway for limits. Settings explains each step, with commands to copy for Tailscale or an SSH tunnel, and a Test that says what it found.
- **Costs.** The total compares with the previous period; the chart keeps each day in place when you change the period; the pointer reads any bar; hovering a provider highlights it and clicking isolates it. Breakdown by model, project, or main sessions and subagents; a 7 × 24 map of when you spend; cache savings.
- **Motion that explains.** Changed digits roll in the direction of the change, a live request sends one ring from its account's dot, and a crossed threshold or a reset flashes once. Routine refreshes only change numbers. Motion follows Hyprland's animation setting, and Display settings can turn it off.

### Changed

- Proxy accounts appear as account rows; their banked resets and session counts stay.
- Each account keeps its own history, so trends and pace work per account.
- When a single sign-in has expired but omp has a working account for the provider, that account leads instead of the error.
- The README, screenshots, and marketplace preview show several accounts, run-out forecasts, omp, and the new Costs tab.

### Security

- omp runs only where omp is already set up, never outlives Quotatank's helper, and the omp gateway token travels over plain HTTP only to this computer or over Tailscale. See SECURITY.md.

## 1.8.1

### Changed

- The marketplace preview leads with Limits: the Claude panel with its menu-bar chips, pace, and run-out forecast, beside cards for several accounts, a balance, and daily costs, next to every provider's mark.

## 1.8.0

### Added

- **Several subscriptions per provider.** Claude Code, Codex, and Grok accounts added with Omarchy (`omarchy agent account add`) are picked up on their own: Limits shows one card per account with the name you gave it, marks the account new sessions start as **in use**, and the chip in the bar follows it. For API-key providers, **Settings → Providers → Add another key…** saves a further key with a name (Work, Personal, a client); each key is read on its own, gets its own card, and stays in its own private file.
- **Back up and restore** under **Settings → Advanced**: one file with every setting and every saved key, token, and password, encrypted with a passphrase of at least 12 characters (gpg, AES-256). Restoring shows what the file holds before anything changes, lets you bring back preferences, keys, or both, and first saves the current settings and keys to a backup with the same passphrase. Sign-ins that belong to each tool (Claude Code, Codex…) are not included. The design follows Raycast's and Bitwarden's passphrase-encrypted exports and the preview-and-safety-copy pattern of Omarchy's backup plugins.

### Changed

- Once a second Omarchy account exists for Claude Code, Codex, or Grok, the first one is read from its default folder (`~/.claude`, `~/.codex`, `~/.grok`), as Omarchy does, even when `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, or `GROK_HOME` point elsewhere.

## 1.7.4

### Added

- **18 more providers, 49 in all.** Sign-ins read on this computer: **Nous Portal** (Hermes Agent) and **Muse Code** (Meta). Coding plans with an API key: **Alibaba Coding Plan**, **Command Code**, **DevPass**, **xKiro**, **IBM Bob**, **Umans**, **Neuralwatt**, **Aixy**, and **ClawRouter**. Prepaid balances: **Atlas Cloud**, **Charm Hyper**, **Sail Research**, **Sofya**, **v0**, **Manus**, and **TypeSafe** (Jev). TypeSafe has no balance API for keys, so it reads the console's billing page with the Cookie header you paste from it; Settings calls that secret a Cookie header and links to the billing page. None of the new providers has been checked against a live account: they follow each provider's documentation and the readers in CodexBar and oh-my-pi, and the ones without public documentation (Alibaba Coding Plan, IBM Bob, ClawRouter, TypeSafe) can break when the provider changes its site.

### Changed

- **Settings → Providers** gives each monitored provider its own card, with the same fill, border, and corners as the cards in Limits, so its switches, key, and Customize read as one block. Every provider shows its mark next to its name, tinted like its tile (brand colour when provider colours are on), in the monitored cards, **Found on this computer**, **Waiting for a sign-in**, and **More providers**, where a hairline now separates the options. The grip, mark, and switches line up with the name even when a status line or a Sign in button follows it.
- The README lists every supported provider near the top, in text and as an image with each provider's mark, grouped by sign-ins, coding plans with a key, prepaid balances, and proxies. The marketplace preview shows every provider's mark under the title.

### Fixed

- Claude no longer asks you to sign in right after turning the computer on. The first check runs while the network is still coming up, so Claude Code could not renew the expired sign-in, and by the time the usage request went out the network was up and rejected the stale token. A rejection of a token Claude Code could not renew now gives Claude Code one more try, and only a sign-in it still cannot renew asks you to sign in.

## 1.7.3

### Changed

- Settings text fields edit natively again: undo and redo, input methods, word movement, and selection work as in any text box. Plain fields use a single-line `TextEdit`, which does not fetch the clipboard on its own, unlike Qt's `TextField` in Qt 6.11 and 6.12.0. Key fields stay masked in a read-only input that the widget types into.

### Fixed

- Pasting can no longer stall the shell. Ctrl+V and Shift+Insert read the clipboard with `wl-paste` in a separate process, limited to 64 KiB and two seconds, and refuse a larger paste. Middle-click and dropped text are not accepted.

## 1.7.2

### Fixed

- Settings text fields no longer read the clipboard on their own, even while shown. An editable Qt text input fetches every text another application copies, so the field's input stays read-only and the widget applies typing, Backspace, Delete, Cut, and Enter itself. The clipboard is read only when you paste with Ctrl+V or Shift+Insert. Undo inside a field is not available.
- Claude no longer asks you to sign in after turning the computer on. The first check of a session runs before the network is up, so Claude Code could not renew the expired sign-in, and the widget treated that as signed out. A token that could not be renewed is now still sent, so offline reads as a connection error and only a rejected sign-in asks you to sign in again.
- When a check finds providers unreachable (network errors or timeouts), the widget tries once more a minute later instead of waiting for the next refresh interval.

## 1.7.1

### Fixed

- Settings text fields exist only while they are on screen. A hidden page, a collapsed section, or the closed panel no longer keeps an editable input alive, so the shell no longer reads clipboard text that other applications offer for fields nobody can see. Typed text is kept, and hiding a field you are editing still finishes the edit.
- Claude Code no longer asks you to sign in again every eight hours on a computer where you rarely open it. When its saved access token has expired, Quotatank runs `claude doctor`, which renews and saves Claude Code's own sign-in without a prompt or a model request, and reads it again. Quotatank still never uses Claude's refresh token: Anthropic rotates it on every use, so a renewal outside Claude Code would sign Claude Code out.

## 1.7.0

### Added

- **Sign in and install from the widget.** A signed-out provider gets a **Sign in** button in Settings → Providers and on its error card in Limits; it opens the provider's own sign-in command in a floating Omarchy terminal. When its CLI is not installed, **Install and sign in** installs it with `mise use -g` first (the packages `omarchy default agent` uses), and tools that are not CLIs get a link to their download page. Starting a sign-in monitors the provider, and the panel refreshes on its own until the sign-in lands.
- The backend reports which provider CLIs are on `PATH` (`installed`).

### Changed

- Gemini CLI's in-memory token refresh reads the sign-in client from the Gemini CLI installed on this computer instead of shipping a copy of it. Without a local Gemini CLI an expired sign-in reads as expired.
- A provider status next to a Sign in button no longer repeats the command (`Sign-in expired` instead of `Sign-in expired — Run gemini…`).

## 1.6.0

### Added

- **25 more providers.** Sign-ins read on this computer: **Antigravity** (natively now, from the running app's or IDE's language server or `agy`'s usage report), **Gemini CLI**, **GitHub Copilot**, **Cursor**, **Grok CLI**, **Kiro**, **JetBrains AI**, **Droid**, **Amp**, **Kilo Code**, **Codebuff**, and **Hugging Face**. API keys: **Z.ai Coding Plan** (and BigModel), **MiniMax Coding Plan**, **Synthetic**, **Chutes**, **Ollama Cloud**, **Warp**, **Cline**, **ZenMux**, **Moonshot**, **Venice**, **DeepInfra**, **Vercel AI Gateway**, and **Poe**. Every provider is read-only and never writes authentication state; Gemini CLI refreshes an expired access token in memory only. Claude Code, Codex, OpenCode Go, OpenRouter, and Copilot are checked against live accounts; the rest are tested against recorded responses.
- **Found on this computer.** Each refresh checks, without network calls, which providers are set up here. Settings → Providers offers the ones not monitored yet with **Monitor** and **Ignore**, and Limits names them in one quiet line that opens that page.
- **Provider status in Settings.** Each monitored provider says what the last check found: connected with its plan, not signed in with the command that fixes it, a rejected key, or the error.
- **Reset to defaults** under Settings → Advanced. It asks once, in place, and says how many settings differ. Preferences go back to their defaults, including provider order, Customize overrides, and ignored providers; the source, server URLs, saved keys and tokens, T3 servers, and custom prices are kept.
- **Chips in the bar** (`barMaxChips`, Menu bar, four by default): past that many, the bar keeps the providers closest to a limit and folds the rest into a `+N` chip, so a long provider list never pushes into the clock.
- `configureProviders` IPC call, which opens Settings → Providers.

### Changed

- **Settings → Providers stays short.** Monitored providers in use come first; monitored sign-ins that are not signed in fold into **Waiting for a sign-in**, and everything else into **More providers**, grouped as sign-ins and API keys, with a filter and a **Get a key ↗** link each. Any provider that takes a key gets the key editor; `<id>KeyFile` holds each saved key, and the backend takes `--key-file <id>=<path>`.
- **Providers reorder by dragging** a six-dot grip at the start of each row, with the open-hand cursor; a focused grip also moves with the arrow keys. The ▲ ▼ buttons are gone.
- **Pacing reworked.** The tick and the ahead/behind badge need only the clock, so they show as soon as a limit has usage, including while a 5-hour limit is still collecting samples or its data is stale. Weekly and monthly limits now project from this window's average (over at least a day) blended evenly with the last 24 hours, instead of a two-hour recent rate: a single busy hour no longer predicts a weekly run-out, a quiet weekend no longer hides a heavy week, and a weekly projection works on the first refresh without history. Limits of a day or less keep following their recent rate, with a half-life of an eighth of the window (about 40 minutes for a 5-hour session) instead of two hours. The tick tooltip names the basis (`At your recent rate` or `At this window's pace`), and the pacing help explains both.
- **Defaults**: every provider with a sign-in of its own is monitored and shows up once it is signed in; API-key providers stay off. Every provider is allowed a menu bar chip, and local OpenCode history joins Claude Code and Codex in Costs.
- With many providers, tiles in Limits get a smaller figure and padding so more fit in a row.
- Low-balance alerts cover every prepaid provider. Balances in points or credits read as such (`1.25M points`), and credit packs beside a plan never raise a low-balance alert.

### Fixed

- A limit whose usage is not reported (`used: null`) showed as 0% used. It now shows no meter and says `Usage not reported`.
- In CLIProxyAPI mode, OpenCode, OpenRouter, and DeepSeek accounts were looked up as Antigravity; they now read as unsupported like other providers without a quota lookup.
- A chip no longer repeats the same limit on both lines when the most constrained limit is also the one picked for the second line.

## 1.5.3

### Changed

- Rewrote the marketplace description: it now covers the Costs tab's token and LLM spend, Antigravity accounts behind CLIProxyAPI, and prepaid credits. No code changes.

## 1.5.2

### Added

- **Reorder providers** with ▲ ▼ under Settings → Providers (`providerOrder`). The order applies everywhere at once: provider tiles, menu bar chips, and `p` / middle-click cycling. Providers added later join the end.

## 1.5.1

### Added

- **Customize under each provider** (Settings → Providers): the one place where a provider overrides the defaults. **Show limits as** reads that provider as used or left while the others follow Display (`providerQuotaModes`); **Limit shown** and **Second limit below** pin its chip's limits while the others follow Menu bar. The header summarizes the overrides (`Left (%) · 5-hour`) and the index counts customized providers. The override follows the provider everywhere: tile, chip, cards, balance, tooltips, and notifications.

### Changed

- The **Per provider** sections under Menu bar and Display moved into Providers → Customize; both pages now point there.

## 1.5.0

### Added

- **OpenRouter** as a provider (off by default; local mode). Save an OpenRouter API key under **Settings → Providers**, or set `OPENROUTER_API_KEY`. Spending limits that reset (the key's daily, weekly, or monthly limit, guardrail and workspace budgets, free-model daily requests) are ordinary limit cards with pace and projection. Money follows **Show limits as**: `$73.42 of $75.00 used` or `$1.58 left`, against whichever of the balance and the limits holds back spending. It leads the tile, the chip (dollars on top, the tightest limit's percentage below), and the headline with how long it lasts at this week's rate. A **Balance** card shows the account balance, purchased, used, and today's, this week's, and this month's spend; if OpenRouter refuses the balance to a key, the card shows what the key limit allows.
- **DeepSeek** as a provider (off by default; local mode). Save a DeepSeek API key under **Settings → Providers**, or set `DEEPSEEK_API_KEY`. The platform balance from `GET /user/balance` leads the tile, chip, headline, and a **Balance** card with the granted and topped-up amounts; a CNY-only account shows yuan. Low-balance alerts apply to it like to OpenRouter.
- **Remove** a saved key or token from settings; the private file is deleted.
- **Hide providers that are used up** (`hideExhaustedProviders`, off by default, under **Menu bar**): a provider's chip leaves the bar while one of its weekly or monthly limits is used up and returns when that limit resets. Limits keeps showing it, with `… is used up · back in 5d 10h`.
- **Low balance alerts** (`creditWarningUsd`, default `5`; `creditCriticalUsd`, default `1`, in the balance's currency) color a money provider's chip, tile, and card and send a desktop notification when crossed.

### Changed

- **Settings are pages that save as you go.** The gear opens an index of six pages (Providers, Menu bar, Alerts, Display, Costs, Advanced); each row shows what the page is set to. There is no Save button: every switch, selector, and valid number applies the moment it changes, so the bar and Limits can be compared without leaving the page, and the form stays where it is. Numbers that are out of range stay in the field with the reason underneath; free text saves when editing finishes; keys and tokens keep an explicit **Save** that writes a private file. The separate Costs settings form is gone: the gear in Costs opens the **Costs** page.
- **Every provider mark is the real brand mark at one size**: Claude, Kimi, OpenCode, OpenRouter, and DeepSeek use their Simple Icons paths in the same 24-unit frame, beside the Codex mark from Omarchy, so chips and tiles line up.
- **Window labels read the same for every provider**: `5-hour limit`, `Weekly limit`, `Monthly limit`, `1-day limit`; Kimi windows with a known period no longer keep Kimi's own wording (`Five-hour window`).
- A sign-in error that already quotes its command is not followed by a second `To fix it, run …` line.
- The calm headline reads `Every limit lasts until it resets` or `No limit is on track to run out`; the empty state reads `Nothing to show yet` with the settings path; Costs section headers are sentence case (`By day`, `By provider`).
- **Clearer card status lines**: the pace share reads `pace 58%` instead of `expected 58%`, and the reasons without a tick are full sentences (`No pace for this limit`, `Pace starts after 2% of the window`, `No usage yet`).
- **Limit cards are ordered shortest window first** for every provider, so a 5-hour limit always sits above weekly and monthly ones.
- **Limits redesigned as a dashboard.** Provider tiles replace the provider tab row: each shows the provider's logo, its most pressing figure, and a mini meter, in the theme's alert color when a refresh failed or a limit is at warning or critical. Under them, a headline answers the main question for the selected provider (`5-hour limit runs out in 1h 9m`, `Every limit lasts until it resets`).
- **Bolder limit cards**: a large figure, a taller meter, and a badge with the points ahead of or behind pace (`14 pts ahead`). Account cards in Fusebox and CLIProxyAPI mode use the same large figure. The `USAGE LIMITS` header is gone; the headline replaces it.
- **Most constrained chips name their limit**: the chip tags the period of the limit it picked (`7d 91%`, `5h 72%`), as pinned limits already did.
- **Chip tooltips name the limits shown** with the provider's own labels (`5-hour limit: 72% used`).
- The pacing help row reads **How the tick and projection work**, opens on a click of the text as well as the ⓘ badge, and its explanation is wrapped to fit the tooltip.
- Error cards put the next step on its own line.
- Opening Costs settings no longer draws a focus ring on the first switch.
- The footer countdown reads `Next refresh in 14 min` instead of `Next refresh 14:44`, which looked like a clock time.
- A projected run-out in the headline uses the alert color only when the limit is at a threshold or would run out within a day; otherwise it adds `at this rate`.
- QML references the palette as `Commons.Color`, as the Omarchy shell guide requires for Qt 6.12, where an unqualified `Color` resolves to Qt's own type.

### Notes

- DeepSeek was verified against the documented `GET /user/balance` shape with fixtures and unit tests only; OpenRouter, Claude Code, Codex, and OpenCode Go were smoke-tested against live accounts.

## 1.4.2

### Fixed

- A chip pinned to a window its provider does not report (for example 5-hour on OpenCode Go, which reports weekly and monthly limits) showed the provider's most constrained limit under the pinned tag, such as `5h 42%` for a monthly figure. The tag now names the period of the limit actually shown (`30d 42%`), or is left out when that period is unknown.

### Changed

- README and marketplace preview redesigned: one framed style for every image, a single menu bar image covering every chip option, accounts and the banked reset confirmation side by side, the full Costs tab with its model breakdown, and theme names on the theme gallery.

## 1.4.1

### Fixed

- Fixed pacing and run-out estimates showing "No recent data" on Quickshell builds where widget data fails `Array.isArray`.

### Changed

- The README shows every feature with a screenshot: two stacked limits per chip, reset times and dates in the menu bar, the menu bar limit choice, used or remaining, one card per account, the banked Codex reset confirmation, the Costs model breakdown, and theme following. The marketplace preview is a new 1920×1080 image.
- Removed the CPA Usage Keeper service and environment templates. The [account activity guide](docs/keeper-deployment.md) now covers only the widget setup and links to Keeper's own deployment guide.

## 1.4.0

### Added

- **Menu bar limits per provider** (`barProviderLimits`, settings): each provider can pin its own top and bottom menu bar limit. A provider without an override keeps the global **Menu bar limit (top)** and **Menu bar limit (bottom)**.
- **Show reset day in menu bar** (`barShowResets`, off by default): appends when each chip's limit resets. Windows of a day or less (5h) show a time; weekly and monthly limits show a date.
- **Pacing row under the limits**: one **Pacing** row below all limit cards explains the tick and projection; its ⓘ badge shows the explanation on hover or click. Each card's status line gives the projection or the reason there is no tick yet (`not reported`, `starts after 2% of the window`, `no usage yet`).
- **Pace tick stands out**: the tick is drawn in full foreground colour, extending above and below the meter, and cuts through filled blocks so it stays visible. Usage past the tick is shaded. Hovering the tick shows used against expected, whether the window is ahead or behind by how many points, and the projection.
- **Failed providers stay in the bar**: a provider whose refresh failed shows a short reason (`rate limited`, `sign in`, `timeout`, `offline`, `bad data`, `error`) in its chip, with the full message and next step on hover, instead of disappearing.
- **Reset time format** (`barResetTimeFormat`, `24h` or `12h`) and **Reset date format** (`barResetDateFormat`, `DD/MM`, `MM/DD` or `D MMM`) choose how reset times and dates are written in the bar. `DD/MM` is the default.
- **Provider colors** (`providerColors`, off by default): each provider's bar chip logo and limit meters use its brand colour instead of the Omarchy theme colour. A warning or critical line keeps its figure in the alert colour; a `rate limited` or other failed chip keeps the brand colour.
- **Current time on the pace tick**: the tick's hover text opens with the time, written in the **Reset time format**.

### Changed

- Limits lists every provider as a visible tab row under the Limits/Costs tabs. This replaces the provider dropdown and the page dots. `p` now selects the next provider instead of opening a menu.
- Limit alerts follow **Show limits as**. Under `Used`, a notification reads "High usage" or "Near the limit" with the figure in % used. Under `Remaining`, it reads "Running low" or "Almost out" with the figure in % left. Alert boundaries are unchanged, and warning and critical thresholds stay stored as % left, so existing settings keep their meaning.
- The Alerts settings show thresholds in the chosen unit. Under `Used`, 25% left appears as 75% used, and entries are converted back to % left on save.
- **Settings regrouped on one vocabulary.** "Show limits as", "Menu bar limit (top)", "Menu bar limit (bottom)", "Menu bar shows", "Most constrained (auto)", and "Monthly" replace the older labels. Display, Providers, and Alerts are collapsible sections; Display and Providers open by default, and **Account activity** sits under **Connection details**. The notification toggle and thresholds sit in **Alerts**, and **Refresh** is its own section. Labels only: no config keys changed, so no migration.
- Stacked chips tag each line with its period (`5h`, `7d`, `30d`) when the limit is pinned; `auto` shows no tag. Tooltips say "% used" or "% left" to match the chip.
- A chip whose longer window is exhausted (0% left) shows only that window, for example `30d 100%`, instead of stacking the shorter window beneath it. The shorter window's remaining allowance cannot be used until the longer one resets.
- The provider selector in the Limits view always shows the full provider name.
- The **Default** choice in per-provider menu bar limits names the global value it inherits (`Global: 5-hour (session)`, or `Global: None (single limit)` for the bottom line).
- **Pacing follows recent use, not the average since the window began.** The projection uses an exponentially weighted rate of the window's own samples (two-hour half-life), so a limit that has been idle for days no longer reports "Runs out". The status line reads `Idle <time>` once nothing has risen for an hour, `No recent data` when the newest sample is over an hour old, and `Collecting data` for the first ten minutes. Idle and stale windows show no projection.
- **Per-window history** (`history.json` schema 2): each limit window keeps its own samples for seven days, so weekly and monthly series never mix. A flat window is re-recorded every 30 minutes. The schema 1 file is discarded on first run, so pacing starts with empty history. Refresh intervals above one hour mark windows as `No recent data`.
- Pace: the tick appears only once the window has usage and its rate is trusted. Stale and collecting windows draw no tick and no Ahead/Behind tooltip; their status line gives the reason. The tick's "expected N%" legend travels with the status line. Exhausted windows show "Limit reached" with no tick.
- **Costs chart colours.** Codex (OpenAI) is now green and OpenCode violet. Both used the theme foreground before, so they could not be told apart. Claude and Kimi keep their colours.

- Limit cards and menu bar chips report **percentage used** by default, matching
  provider dashboards, with one decimal when the provider gives one. The new
  **Show limits as** setting switches them to percentage left. Warning
  and critical thresholds always apply to what is left, and quota-history bars
  still record usage.
- History, Tokens by model, and Credits in the Limits view start collapsed; open each with its disclosure toggle.

### Added

- OpenCode Go quota monitoring: one provider card with the session (5 hour),
  weekly, and monthly plan windows, read from OpenCode's usage endpoint with the
  key the CLI stored (or `OPENCODE_GO_API_KEY` / `OPENCODE_API_KEY`).
- **Bar limit (top)** setting (`barWindow`): pin which reported limit supplies
  each chip's percentage (`auto`, `session`/`5h`, `weekly`/`7d`, `monthly`/`30d`).
  The chosen window also drives the chip's warning colour and tooltip, and a
  provider that does not report it falls back to its most restrictive window.
- **Bar limit (bottom)** setting (`barWindowSecondary`, default `none`): stacks a second
  reported limit under the first in each chip, macOS-style. The top line follows `barWindow`.
  Unlike `barWindow`, the second line has no fallback; it shows `—` when the provider does
  not report that window.
- OpenCode as a local Costs source: token activity per model and per day read
  from the OpenCode usage database, deduplicated by message id and bounded by
  the same retention window as the transcript sources. Each response keeps the
  API estimate OpenCode recorded, so model IDs the public price table cannot
  disambiguate are still priced; a custom price still wins, and a recorded zero
  is treated as unknown rather than as a free model.
- Oh My Pi harness session transcripts (`${OMP_SESSIONS_DIR:-~/.omp/agent/sessions}`)
  are read as their own `omp` source. Each message counts under the provider it
  was billed to: `opencode*` under OpenCode, `openai-codex` under Codex, and
  `anthropic` under Claude (only while Claude is enabled in local cost sources).
  Other providers are skipped. Reasoning is already inside output there, so it
  is never counted twice.
- **Tokens by model** in the Limits view, under the quota history: every model
  the selected provider reported, heaviest first, each row carrying a bar scaled
  to the heaviest model, its token total, and its API estimate. The numbers come
  from the same scan the Costs tab uses, so both views agree, and a row states
  which pricing source produced its estimate.
- Pace on each limit card: a tick on the meter marks the use expected at this point in the window. It appears only once the window has usage, and its status line carries the same figure: "Runs out in 2h 5m · expected 50%" (urgent colour) or "Lasts until reset · expected 50%". An exhausted window reads "Limit reached" with no tick. Pace assumes a steady burn rate, so bursts are not modelled, and no estimate appears in the first 2% of a window.
- Threshold notifications (`notifyLimitThresholds`, default on): a desktop notification through `notify-send` when a window moves into the warning or critical threshold. Only a move to a worse level notifies; the first refresh after startup records levels silently, and recovery re-arms the next notification.
- `exportJson` IPC call prints providers, limit windows, and pace as JSON. Account identities become numbered labels while `hideAccountEmails` is on. The name is `exportJson` because `export` is reserved in QML.

## 1.3.2

- Name the Rust integration Fusebox in settings, quota diagnostics and account notices. Add a keyboard-accessible link to the Fusebox repository in Limits settings.
- Keep saved connection keys and Go CLIProxyAPI support compatible.

## 1.3.1

- Restore quota-only menubar chips. Show Fusebox's session count in the upper-right of account cards, aligned with the subscription title.
- Keep session details accessible by click, hover and keyboard; unknown counts remain explicit during disconnects. Remove obsolete menubar and separate recent-session settings. No server changes required.

## 1.3.0

- Add shared Fusebox live account activity, static bar counts, serving request badges and optional recent sessions. Preserve quota and last-used selection through disconnects; clear live counts to unknown.
- Bound stream parsing, heartbeat expiry and reconnect backoff; keep Go/Keeper polling compatible.

## [1.2.0] - 2026-10-03

### Added

- Detect CLIProxyAPI-Rust automatically with the existing management key. Read
  cached Claude/Codex quota windows and native last-used account timestamps.
  Keeper is optional only for Go proxy activity; Rust activity works without it.
- Preserve OAuth filename account hashes and quota observation timestamps.
  Show missing/stale quota data explicitly, avoid recording unchanged cached
  observations as fresh history, and disable unavailable Rust banked resets.

## [1.1.1] - 2026-09-13

### Security

- Traverse every state/config directory component with no-follow descriptors,
  validate ownership and permissions, and create missing directories relative to
  the validated parent. Reject symlinks, foreign owners, parent traversal, and
  directories writable by other users or groups.
- Create, flush, replace, and clean up JSON state through a pinned directory
  descriptor. Existing owned read-only-to-others state directories are tightened
  through `fchmod`, never a pathname. Link targets are never opened or chmodded.
- Apply the same directory traversal to management-key staging. Add regression
  coverage for ancestor/leaf symlinks, directory-swap races, hostile permissions
  and ownership, temporary-file collisions, failed writes, and concurrent writers.

### Fixed

- Use Python 3.10-compatible context cleanup in the T3 cost tests so the portable
  CI matrix also runs on the oldest supported Python version.

## [1.1.0] - 2026-09-12

### Changed

- Simplified Limits/Costs navigation with tabs and a provider menu, expandable
  token/model details, and separate quota and cost settings with fixed Save/Cancel
  controls. Usage cards default to square corners with a theme-corner option.
- Refreshed the README and screenshots, documented exactly which activity and
  token categories count, and moved detailed setup/development reference into docs.
- Expanded the marketplace description and replaced its preview with a composition
  of the menu bar, three Codex subscriptions, and combined local/T3 Costs.

### Added

- Accept transcript lines up to 16 MiB so large tool outputs do not discard otherwise readable session usage. File and scan limits remain bounded.

- Dedicated Costs settings for local Codex/Claude history and up to four remote
  T3 Code servers, included automatically with private connection tokens.
- Combined source pricing, folder deduplication, visible source status, and
  private offline T3 snapshots. Removed proxy cost history and app filters;
  Keeper remains available for last-used quota account tracking.
- Last-used CLIProxyAPI account quotas in the percentage menubar, with account
  details in tooltips and independent 15-second Keeper polling. Missing activity
  falls back to the known pool quota.

- Custom model prices in settings with exact-ID matching, optional cache rates,
  explicit zero prices, Save/Cancel, and visible cost provenance.
- Manual Costs refresh can update the public price table before its daily TTL,
  with a one-minute minimum between successful downloads.
- Incremental transcript scanning with guarded resume positions, persisted Codex
  state, provisional EOF handling, and existing privacy and resource limits.
- Clickable Codex banked resets in CLIProxyAPI mode, with account-specific
  confirmation, expiry-ordered credit selection, and idempotent retry handling.

- Proxy Limits now shows all connected accounts together with separate quota
  cards, automatic provider discovery, weekly limits by default, and Codex Pro
  20×/5× plan labels.
- Hide account emails setting, enabled by default, with numbered account labels.
- Antigravity model-group quotas, Codex code-review windows, explicit paused and
  unsupported states, and last-known readings with stale refresh notices.
- Gear-accessible settings menu with Save/Cancel, CLIProxyAPI configuration,
  monitoring and menu-bar visibility controls for each provider, display mode,
  refresh interval, and quota warning thresholds.
- Masked Management API key input with automatic private storage, key replacement,
  and preservation of the existing key when the field is left blank.
- CLIProxyAPI quota source for managed Claude, Codex, and Kimi accounts, with
  server/key-file settings, multi-account capacity selection, partial-check
  notices, and separate per-server history. Local transcript costs remain independent.

### Fixed

- Keep quota and account-activity refreshes serialized during process startup,
  and discard responses from the previous connection when settings change.
- Avoid a redundant transcript scan when opening Costs triggers multiple view
  notifications.
- Honor explicit custom prices for otherwise ambiguous model IDs such as
  `sonnet`, `opus`, and `haiku`.
- Count distinct Codex responses with identical token usage when cumulative
  counters advance. Rebuild older transcript caches with the corrected logic.
- Isolate malformed numeric transcript records and damaged scan caches, and
  keep successful Claude quota readings when optional account metadata is
  oversized or unreadable.

- Preserve canonical and provider-qualified prices instead of allowing reseller
  entries to overwrite rates. Ambiguous aliases remain unpriced; bracketed model
  variants use clearly identified base-rate estimates.
- Rebuild obsolete flattened price caches and preserve exact nanosecond mtimes
  so unchanged transcripts reliably reuse their scan cache.
- Preserve refresh requests during process startup and coalesce queued settings
  and forced-price changes into one follow-up scan.

### Security

- Reject redirects on direct provider requests so sign-in tokens cannot be
  forwarded, and avoid displaying raw unexpected collector exception details.

- Bound provider HTTP and local JSON inputs, and replaced Codex RPC `readline`
  handling with a deadline-aware incremental reader capped per message.
- Stream and cap recurring QML backend output while discarding stderr instead
  of retaining complete process streams in the long-lived shell.
- Bound transcript line/file/scan sizes, per-file and total usage records,
  persisted scan caches, model names, and output model groups; limit breaches
  now produce explicit partial/failed coverage instead of unbounded growth.

## [1.0.0] - 2026-08-23

### Added

- Omarchy-native quota monitoring for Claude Code, OpenAI Codex, and Kimi Code.
- Persistent 24-hour and seven-day quota history.
- On-demand local transcript scanning with 24-hour, seven-day, and 30-day
  token activity and API-equivalent cost estimates.
- Failure-isolated provider collection, private XDG state, offline price-cache
  fallback, and explicit partial/unavailable pricing states.
- Keyboard navigation, namespaced IPC, compact percentage chips, and support
  for horizontal and vertical bars.
- Fixture, contract, QML lint, and live Quickshell runtime tests.

[1.7.0]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.7.0
[1.6.0]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.6.0
[1.5.3]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.5.3
[1.5.2]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.5.2
[1.5.1]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.5.1
[1.5.0]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.5.0
[1.1.1]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.1.1
[1.1.0]: https://github.com/JanitorHead/omarchy-quotatank/releases/tag/v1.1.0
[1.0.0]: https://github.com/JanitorHead/omarchy-quotatank/commit/1ac7f411a75fd84bf63d8005fdefbb8867d642f4
