# Backend contract

`scripts/usage-fetch.py` writes a single JSON document to standard output. The UI accepts schema version 1 and treats anything else as an unreadable backend response.

This contract covers live subscription limits only. The on-demand transcript/cost view uses a separate process and [estimated-cost contract](cost-contract.md), so a scan or pricing failure cannot replace healthy quota data.

```json
{
  "schemaVersion": 1,
  "generatedAt": "2030-01-01T00:00:00+00:00",
  "providers": [
    {
      "id": "codex",
      "name": "OpenAI Codex",
      "status": "ok",
      "errorKind": "",
      "message": "",
      "authCommand": "codex login",
      "plan": "ChatGPT Pro",
      "account": "user@example.invalid",
      "source": "Codex app-server RPC",
      "windows": [
        {
          "id": "codex-primary",
          "label": "5-hour limit",
          "used": 42.0,
          "remaining": 58.0,
          "resetsAt": 1893474000,
          "windowSeconds": 18000,
          "detail": ""
        }
      ],
      "credits": null,
      "notice": "",
      "fetchedAt": "2030-01-01T00:00:00+00:00",
      "history": {
        "h24": [0, 0, 42]
      },
      "activity": {
        "lastIncreaseAt": 1893455100,
        "lastDelta": 3.0,
        "lastReadingAt": 1893456000
      }
    }
  ],
  "detected": ["claude", "codex", "copilot"],
  "installed": ["claude", "codex", "gemini"],
  "computers": [],
  "proxies": []
}
```

All provider records have the same core keys, including error records. `status` is `ok` or `error`. Current `errorKind` values include `config`, `no_credentials`, `expired`, `cli_unavailable`, `rate_limited`, `timeout`, `network`, `http`, `rpc`, `malformed`, `unsupported`, `statusline`, and `internal`; an `ok` reading that is `stale` names why in `errorKind` (`idle` for a Claude Code status line reading, `proxy_idle` for a Claude account on a proxy). `no_credentials` means the provider is not set up on this computer; the UI hides such providers rather than reporting an error.

After a successful provider or account reading, Quotatank atomically saves that complete reading separately in `readings.json` (mode `0600`), beside `history.json`. On `rate_limited`, `timeout`, `network`, or HTTP 408 or 5xx failures, it may return the saved reading for up to 24 hours with `stale: true` (unless the failed reading carries `subscription.ended: true`), `readAt` as the original reading time (ISO 8601, as for other computers' stale readings), and the current failure's `errorKind`, `message` and `httpStatus` when it has one. A provider that fails before listing its accounts gets back the accounts of its saved reading, each stale the same way. Stale readings do not create threshold notices, history samples, or activity. A saved reading that omp made is dropped once omp is no longer read on the computer it came from. Authentication, credentials, CLI setup, malformed, and other actionable failures remain ordinary errors (a proxy's Codex account can show what the proxy saw instead, see **Proxies**). When a stale window's `resetsAt` has passed, its `used` and `remaining` are reported as 0 and 100 respectively (a `null` stays `null`), until a fresh provider response replaces it. Saved readings older than 24 hours are dropped.

With `--refresh-key KEY` (the widget passes its monitored providers and sources), the reader also keeps `refresh.json` beside `history.json` (mode `0600`, replaced atomically) for the widget's next start: `{"lastAttemptAt": <ms>, "reading": {"key": KEY, "payload": <this output>} | null}`. It writes the file once, when a check finishes without `backendError`, with `lastAttemptAt` the time that check started. Nothing is written when a check starts. A check that fails (`backendError`) leaves the file as it was. A reading over 2 MiB, more than the widget accepts, is saved as `reading: null`. The widget shows a saved reading only when its key matches its own settings. Another computer's reader (`--reader`) saves nothing.

An error record from an HTTP failure carries the response's status as `httpStatus`, so a timeout (408) or server error (5xx) can be told apart from another 4xx.

`windows[].used` and `remaining` are percentages, or `null` when the provider reports the window but not how much of it is used (for example an Antigravity model group without a remaining fraction). The UI shows such a window without a meter, never as 0%.

`subscription` is `{"ended": true}` on a provider or account reading whose subscription the provider says is over: Kilo Code's Kilo Pass `status` is anything other than `active`, `past_due` or `trialing`; Xiaomi MiMo's Token Plan reports `expired`; every Alibaba Coding Plan instance has a status in `EXPIRED`, `INVALID`, `INACTIVE`, `DISABLED`, `TERMINATED` or `STOPPED`, or `isActive: false`; OpenCode answers a sign-in with a 403 `EntitlementError` whose `metadata` says `reason` `"ended"` for `product` `"go"`, and no other saved sign-in reads a live plan. The reading stays `ok` and keeps its balance and credits, but carries none of the subscription's windows (the Kilo Pass month, MiMo's plan credits, Alibaba's quotas, OpenCode Go's three windows). Readings that only say there is no subscription (Muse Code, Chutes) keep their notice. The panel shows an ended account as "Subscription ended" and leaves it out of least headroom, the runway and limit notices. Money it still holds stays: the chip and the tile show it, as for a pay-as-you-go account, and a low balance still notifies; without money they read `ended`. Together, the chip shows an account of the pool; one at a time, the account in use, ended or not.

Codex's accounts check adds `source` `"provider"`. `ended` is `true` when Codex lists a last active subscription for the account and reports no active entitlement, and once its `endsAt` has passed, whether the answer is new or saved. A ChatGPT Free account never ends. `endsAt` (Unix seconds) appears only when that last subscription is set not to renew (`will_renew` exactly `false`), and is the entitlement's `cancels_at`, else its `expires_at`. An answer with no entry for the account, or no entitlement, is a failed check. The check is skipped, and nothing is saved, when less than two seconds of the timeout budget remain. It is asked at most once every six hours per account, and its answer is saved in `subscriptions/codex-<sha256>.json` in the state folder. A failed check keeps the last answer and still waits six hours.

Claude Code's reader sends no request and never opens Claude Code's credentials. Its reading is the last record `scripts/claude-statusline.py` saved for the signed-in account, from what Claude Code passed to its status line: `claude-status/<name>.json` in the state folder, `{"schemaVersion": 1, "recordedAt", "email", "accountUuid", "configDir", "claudeVersion", "windows": {"five_hour": {"used", "resetsAt"}, "seven_day": {…}}}`, where `<name>` is the first 32 hex digits of the SHA-256 of `email:` and the email in lower case, or of `dir:` and the real path of Claude Code's config folder for a sign-in that names no email. The reader takes the email's record, else the folder's when it names no other account. Whether Claude Code is signed in comes from `claude auth status --json`, run for the login's folder (the primary login implicit, Omarchy's dispatcher skipped): `loggedIn: false` is `no_credentials`, an `authMethod` other than `claude.ai` or `oauth_token` is `unsupported`, and a `loginExpiresAt` in the past is `expired`. When that command is missing or answers otherwise, a sign-in the account record names (`oauthAccount` in `.claude.json`) counts. `plan` is the record's `planDisplayName`, else `Claude Max <tier>` from `organizationRateLimitTier`, and `subscription` is `{"source": "provider", "ended": true}` when `organizationType` is `claude_free`, `{"source": "provider", "ended": false}` for any other.

The reading carries `statusLine`: `{"present", "command", "added", "extra", "reportedAt"}`, that is, whether Claude Code's `settings.json` exists, its status line command (`""` without one), whether that command runs `claude-statusline.py`, the status line's `padding`, `refreshInterval` and `hideVimModeIndicator`, and when the account's record was made (ISO 8601, or `null`). Without a record, the reading is `errorKind: "statusline"` while the hook is not in the status line, else `ok` with no windows and a `notice`. With one, `windows` are `session` and `weekly` from `five_hour` and `seven_day`, a window whose `resetsAt` has passed reads 0% used, and `fetchedAt` is the record's time. A record older than 30 minutes makes the reading `stale: true`, with `readAt` and `errorKind: "idle"`: it is not saved as a good reading and adds no history sample.

`detected` lists, in collector order, every provider set up on this computer, monitored or not: a credential or IDE quota file exists, a key is saved or in the environment, or the Antigravity language server runs. It is computed from local files, the environment, and `/proc` only, with no network call, and Settings uses it to offer providers that are not monitored yet.

`installed` lists, in collector order, the providers whose command-line tool is on `PATH` (`claude`, `codex`, `gemini`, `gh` for Copilot, `cursor-agent`, `agy`, …). Settings uses it to choose between **Sign in** (the tool is there) and **Install and sign in** or a download link (it is not).

`--providers a,b,c` selects the local providers to query (any id from `PROVIDER_ORDER`). `--key-file <id>=<path>`, repeatable, passes the private key file Settings saved for an API-key provider; the provider's environment variable still takes precedence.

The `opencode` provider is a direct HTTPS call rather than a CLI RPC: OpenCode's
Go usage endpoint returns one window per plan period, mapped to `session`
(5 hours), `weekly` (7 days), and `monthly` (30 days) with `percent` as the used
share and ISO `resetsAt` timestamps. The sign-in is `OPENCODE_GO_API_KEY` /
`OPENCODE_API_KEY` when set; otherwise the active OpenCode account (Bearer
access token plus `x-org-id`) and the OpenCode Go key from OpenCode 2's
`credential` table, then the key in OpenCode 1's `auth.json`, tried in that order
until one is accepted. An account reading sets `account` to the account's email.
`OPENCODE_API_BASE_URL` may override the endpoint and must be `https`. The request
identifies itself with a plugin User-Agent because the endpoint rejects Python's
default agent. When every sign-in is rejected, or the only one is an account
sign-in past its expiry, the result is `expired` with `opencode auth login opencode`
as the command; an expired account sign-in and a rejected key are both named.

`barWindow` and `barWindowSecondary` are display-only settings: they select which reported
windows supply a menu-bar chip's lines. `barWindow` falls back to the provider's most restrictive
window; `barWindowSecondary` does not, and never changes this contract.

`hideAccountEmails` is a QML display setting, enabled by default: it substitutes numbered account labels and omits account identity from settings without changing the backend contract.

Percentages are numbers in the inclusive range 0–100. `resetsAt` is a Unix timestamp in seconds or `null`. `windowSeconds` is the known window duration or `null`. Additional windows require no UI schema change.

Each window of a provider or account whose refresh succeeded may carry `samples`: rows of `[unixSeconds, used]` for that window, kept for seven days. The desktop uses them for pacing. Samples are not attached to windows of failed refreshes. A stand-in's windows are sampled like any other: it is the same account, read elsewhere. Another computer's stand-in with a different plan than the account last had here (one email, two subscriptions) is not, and neither is a stale reading.

A window longer than a day carries `usedSince` (Unix seconds) once it was reset ahead of time, as a banked reset does: its use fell by 10 points or more while `resetsAt` stayed (within two minutes). It is the time of the last reading before the fall, and pacing counts from there instead of from the window's start. A fall that moves the date (a rolling limit) or comes with another login or plan is not a reset, and one the next reading undoes is forgotten. `history.json` keeps it under `resets` until the window's date or the login changes, past the seven days of samples, and whose use each series is under `owners`: the plan, and a digest of the account's name.

The provider history chart records the binding active quota window: the highest `used` percentage among the provider's current windows. For proxy pools this is independent of the last-used menubar account and prevents an idle model-specific window from hiding usage in another active window. Pacing never uses this maximum; it reads each window's own `samples`.

Every entry in `accounts` keeps series of its own, recorded exactly like its provider's: its own `history` buckets and its own window `samples`. They live in the same `history.json` under `<providerId>@<accountId>`; the file stays at schema 2, so earlier files load unchanged. A provider keeps series for at most 64 accounts: the accounts of the current reading first, in order, then the most recently read ones. Accounts beyond that carry no `samples` or `activity`, and their `history` stays empty. An account's series is dropped once it has gone seven days without a successful reading. When the file would grow past the 2 MiB ceiling it is read back with, the least recently read account series are dropped first, so account history never costs the provider history.

Each provider, and each account within that limit, carries `activity`, computed from its samples on every refresh. `lastIncreaseAt` is when any of its windows last rose (Unix seconds), `lastDelta` the largest rise in percentage points among the windows that rose then, and `lastReadingAt` when its last successful reading was taken. A fall, such as a window reset, is not a rise. A field is `null` while it is unknown within the seven days of samples: the rise fields until a window's reading is higher than its previous one, `lastReadingAt` until a reading succeeds. A provider with accounts reports the latest activity of its accounts, because its own fields can switch from one account to another (the active login, the pool's best account) without any use.

`credits`, when present, has this stable shape:

```json
{
  "label": "Extra usage",
  "currency": "USD",
  "used": 12.5,
  "limit": 50.0,
  "remaining": 37.5,
  "total": null,
  "unlimited": false,
  "resetCreditsAvailable": null
}
```

For Codex, `resetCreditsAvailable` is the nonnegative integer banked manual-reset balance. The proxy adapter maps `rate_limit_reset_credits.available_count` to it, independently of paid credits; `applicable_available_count` is not substituted for the banked total. Account cards show this balance beside the plan, including zero, and hide the badge when unknown. Failed refreshes retain it with the existing stale-reading notice, except when a proxy's Codex account shows what the proxy last saw ([Proxies](#proxies)), where it is unknown.

For Claude, banked resets (limit resets that Anthropic grants, a launch reset, say) come only from omp ([below](#omp-accounts)). `credits` then carries `resetCreditsAvailable`, `resetCreditsExpiresAt`, and their split by whether a reset can be spent now. `resetCreditsUsableNow` counts the resets left in the grant spent next, while it can be spent now; `resetCreditsLater` is the rest. `resetCreditsUsableExpiresAt` is when that usable grant expires (Unix seconds), and `resetCreditsClears` names the limits it clears, as the rows name them (`5-hour`, `weekly`, `Fable weekly`, …). When no reset is usable now, `resetCreditsUsableExpiresAt` is `null` and `resetCreditsClears` is empty. `resetCreditsLaterGroups` describes the resets that wait: one `{count, clears, expiresAt}` per set of limits cleared and expiry, the soonest expiry first (`expiresAt` is `null`, and last, when the grant has none); the counts add up to `resetCreditsLater`. The panel shows Claude's count only above zero.

### Explicit reset actions

`ResetBackend.qml` invokes `scripts/reset-credit.py --provider codex` separately from usage polling, for a Codex account read through a proxy (its reading names `proxy`, or its `standIn` is a proxy): `--cliproxy-url` and `--cliproxy-key-file` name that proxy, and `--account-id` the proxy's id for the account (`standIn.accountId` for a stand-in). `--action prepare` resolves the selected opaque `--account-id` against the current managed Codex accounts and fetches `GET https://chatgpt.com/backend-api/wham/rate-limit-reset-credits` through management `api-call`. Its version-1 JSON response includes `ok`, `availableCount`, optional/unknown `applicableAvailableCount`, a `credits` array (`id`, `title`, `description`, `grantedAt`, nullable `expiresAt`), a target fingerprint, and a UUID `requestId`. Only available, unexpired `codex_rate_limits` credits are offered, sorted by expiry, grant time, then ID; no-expiry credits sort last. The applicable count is preserved without imposing undocumented eligibility semantics.

After confirmation, `--action consume` re-resolves the account and verifies the target fingerprint (opaque account ID, auth index, and ChatGPT account ID). Missing, ambiguous, paused, or replaced targets fail before submitting. The fixed upstream `/consume` endpoint receives `credit_id` and `redeem_request_id`. Both actions use the selected `auth_index`, `$TOKEN$` substitution, and `ChatGPT-Account-Id`; provider credentials never enter QML. Requests share a 12-second deadline, with a 30-second QML process bound, inherited 2 MiB HTTP ceiling, and 256 KiB QML output ceiling.

Successful action responses expose `outcome`: `reset`, `nothing_to_reset`, `no_credit`, or `already_redeemed`. HTTP success alone is insufficient. Failures expose a safe `message` and `uncertain` flag. Ambiguous submissions retain the same account, selected credit, and UUID for retries; they are never automatically resubmitted. Closing the panel preserves this in-memory state while the widget remains loaded. Changing connections invalidates confirmations and suppresses old process results. Confirmation freshness is capped at two minutes, and known expired credits cannot be submitted. Polling never calls the consume endpoint. The client contract is based on OpenAI Codex commit `c4017a87aacc7558002b7cb510025e967c1d765e`; these are internal ChatGPT endpoints.

Quotatank applies no Claude reset. omp holds the sign-in of the accounts it lists resets for, and `omp usage reset` applies them; a Claude Code row's tooltip says to apply one in Claude Code.

Unsupported or unavailable fields are `null`; they are not overloaded with sentinel strings. History arrays are pre-bucketed percentages so QML never has to parse or aggregate the bounded on-disk sample set.

## Accounts on this computer

A local provider can have several Omarchy logins (`claude`, `codex`, `grok`) or several API keys (`--extra-key`). Each reading then carries its own identity, and the provider-level fields describe the active one. `accountId` is the Omarchy id (`main` for the default login) or the extra key's `KEYID` (`primary` for the primary key). `active` marks the reading the provider-level fields describe, `primary` marks the default login or primary key, and `accountCount` is the number of entries in `accounts`. Omarchy logins also carry `label`, cleaned and capped at 40 characters. With one login and no extra keys, the output has none of these fields and is unchanged.

Omarchy logins come from `${XDG_STATE_HOME:-~/.local/state}/omarchy/agents/accounts/<provider>.json`, read with the 2 MiB local JSON ceiling. A missing or unreadable file means the default login only, silently. Each `home` must be an absolute path that resolves strictly inside `accounts/<provider>/`; other entries are skipped, as are reserved ids `main` and `primary` on non-primary entries, duplicate ids, and a second primary-flagged entry. The primary login is the entry flagged `primary` (an empty `home` means the default folder). When no primary entry survives, a built-in `main` at `~/.claude`, `~/.codex`, or `~/.grok` is placed first. Logins otherwise keep registry order. `active` names the login shown in the provider-level fields: a login id, or `primary` for the default login. A missing or unknown value falls back to the first login. With two or more logins, the primary reads its default folder even when `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, or `GROK_HOME` points elsewhere. With one login, those variables apply as before.

`--extra-key PROVIDER=KEYID=PATH`, repeatable, adds an API key for an API-key provider. `KEYID` is `k-` followed by eight lowercase hex digits. `PATH` follows the `--key-file` rules: a regular file with mode 0600 owned by the user. Each extra key is read only from its own file, and the provider's environment variable never overrides it. Entries with an unknown or non-API-key provider, a malformed `KEYID`, or an empty path are ignored. When a `KEYID` repeats for a provider, the first path wins. The primary key (environment variable, then `--key-file`) is listed first with `accountId` `primary`. When the primary has no key at all (`errorKind` `no_credentials`), it is left out of `accounts`, and the provider-level fields describe the first extra key whose `status` is `ok`, or else the first extra key.

Logins and keys are read with at most four concurrent reads under one shared deadline. A failing login or key keeps its own `status` and error fields and does not affect the others. Tokens and keys are never written to the output.

Each entry in `accounts` carries `origin`, the kind of reading: `omarchy` (an Omarchy login), `key` (an API key, primary or extra), `signin` (the provider's single native reading), `omp` (an account read from omp), or `proxy` (a CLIProxyAPI account). `source` keeps its meaning: a human description of the API that answered. A provider with two or more Omarchy logins also carries `accountSwitch` from the registry: `{"mode": "manual" | "auto", "threshold": 50..100}`. `auto` means Omarchy moves new sessions to the account with the most headroom at the threshold, `manual` that it only notifies. A missing or invalid value reads as Omarchy's default, `manual` at 95.

## omp accounts

omp (Oh My Pi) keeps its own subscription sign-ins. `--omp local` adds them as accounts of the providers Quotatank already reads. omp is a source, never a provider, so it adds nothing to `detected` or `installed`.

- `--omp local` runs `omp usage --json --no-extensions`: omp is found on `PATH` (plus the usual user bin folders) and runs without stdin, with a 45-second deadline and a 2 MiB output ceiling. Its error output is discarded and no secret is passed to it. It runs in one fixed, empty folder, `omp-workdir` inside the state folder (`--state-dir`, else `${XDG_STATE_HOME:-~/.local/state}/omarchy/quotatank`), created private (0700), so no project's omp settings apply and a stopped run leaves nothing elsewhere. `--omp off`, the default, runs nothing.
- omp runs only once it has set itself up on this computer: `agent.db` in omp's agent folder (`${PI_CODING_AGENT_DIR:-~/.omp/agent}`) must be a regular file. Only its existence is checked; it is never opened. omp's first run creates its state (its credential database there and about 110 MB under `~/.omp`), which is the user's to start, so an omp that is installed but unused gives `local: "unused"` and nothing runs, not even `omp --version`.

Only providers named by `--providers` are touched. omp provider ids map to `anthropic` → `claude`, `openai-codex` → `codex`, `opencode-go` → `opencode`, `kimi-code` → `kimi`, `zai` and `zai-coding-plan` → `zai`, `google-antigravity` → `antigravity`, `cursor` → `cursor`, `github-copilot` → `copilot`, and `minimax-code` (omp 18.11's id), `minimax-coding-plan` and `minimax` → `minimax`; other omp providers are ignored. omp is read for at most 64 reports, 64 disabled sign-ins and 32 limits per report.

Each omp report becomes an account entry shaped like any provider reading:

- `accountId` is `omp-` followed by the first 12 hex digits of the SHA-256 of `<omp provider id>|<email in lower case>`. Without an email, omp's account id takes the email's place, and without either, the report's position. A later report with the same id (one email in two organizations) gets `-2`, `-3`, … in report order. `scripts/omp-live.py` derives the same ids.
- `source` is `"omp usage report"` and `origin` is `"omp"`. `label` is empty, `account` is the email (or empty), `active` and `primary` are false, `authCommand` is empty, and `fetchedAt` is the report's time.
- `plan` names Codex tiers as the Codex reader does (`plus` → ChatGPT Plus) and other plans as omp gives them. Organization names are never shown: Claude names a personal organization after its email, which would bypass `hideAccountEmails`.
- In `windows`, `used` is omp's `usedFraction` × 100 and `resetsAt` is in seconds. Claude's `anthropic:5h` and `anthropic:7d` become `session` (5-hour limit) and `weekly` (Weekly limit), as Claude Code's reader names them, and `anthropic:7d:<meter>` a model-scoped weekly window (`fable-weekly`, "Fable weekly"). Codex's primary and secondary windows become `codex-primary` and `codex-secondary`, labelled by their length as the Codex reader labels them; a model-scoped one becomes, for example, `spark-primary` "GPT-5.3-Codex-Spark · 5-hour limit". Other limits keep omp's label, followed by their period unless the label names it ("Premium Requests · Monthly limit"), and an id made from omp's limit id. `windowSeconds` comes from omp's `durationMs`, else from its window id (`5h`, `7d`, `monthly`, …). A limit without a used share or without a window, such as Claude's extra usage, is left out, and a quota omp lists once per model family that shares it is listed once.
- `credits.resetCreditsAvailable` is omp's `resetCredits.availableCount`, in the shape the Codex reader uses. When omp lists its `resetCredits.credits`, it is instead the usable-now count plus the later count, so the header matches its lines. `credits.resetCreditsExpiresAt` is the `expiresAt`, in Unix seconds or `null`, of the entry in `resetCredits.credits` whose `id` is `resetCredits.nextCreditId`: the reset omp spends next. It is absent when omp names no next credit. `resetCreditsUsable` and `resetCreditsReason` are never set: omp applies these resets (`omp usage reset`).
- `resetCreditsUsableNow`, `resetCreditsLater`, `resetCreditsLaterGroups`, `resetCreditsUsableExpiresAt` and `resetCreditsClears` split omp's live resets (not expired or redeemed) by their `usable` flag: `resetCreditsUsableNow` counts the resets left in the next usable grant (omp spends one grant at a time), the rest are `resetCreditsLater`, grouped in `resetCreditsLaterGroups` by the limits they clear and their expiry, the earliest expiry is that grant's, and the limits it clears are the ones the usable grant names.
- Each `disabledCredentials` entry becomes an account with `status: "error"`, `errorKind: "expired"` and the message "Signed out of omp on this computer. Sign in again there." (in another computer's reading, its destination takes the place of "this computer"). omp's `cause` text is never passed on.
- `policy` is omp's policy for a report's account, when the report has one: `priority`, `reservePct`, `reserveSource` (`global` or `override`), `reclaimAbovePct`, `remainingPct` and `state` (`unknown`, `exhausted`, `eligible` or `inside-reserve`). Only these fields are passed on, and only those with values of the expected kind; the field is absent when none remain. Disabled sign-ins carry no policy.

A disabled sign-in of an account that also has a report is not listed.

omp accounts are merged into each requested provider's result before history is recorded:

1. An omp account whose email matches, case-insensitively, the `account` of the provider-level reading or of an `accounts` entry is not added. The native reading stays, being the more reliable one, and gains `origins: [<origin>, "omp"]` and `ompAccountId`, the `accountId` the omp account would have had (the first one's, when both organizations of one email match). Live omp requests name omp's ids (see `scripts/omp-live.py`), so a reader looks an account up by `accountId` or `ompAccountId`. The native origin is the reading's own `origin`, else `key` (API-key providers), `omarchy` (Omarchy logins) or `signin` (a single reading). Native readings carry no organization, so both organizations of one email match the native reading.
   When that native reading failed and the omp account's reading is `ok`, the native reading takes omp's reading fields, the ones a stand-in takes under **Other computers** (rule 4; its `plan` only when it had none), and its own failure message becomes `notice`: the account keeps its id, origin and place, and shows omp's figures instead of an error beside a copy of itself. A Claude Code status line reading takes omp's `ok` reading the same way even when it did not fail, since omp's has the model limits and banked resets; its `stale`, `readAt` and status line message are dropped. Claude Code and Codex readings that fail while signed in still name their account in `account`, from the account record (`.claude.json`, the ID token in Codex's `auth.json`), so this holds at login before the network is up. A signed-out Claude Code (`claude auth status` answers `loggedIn: false`, or without that answer, an account record that names no sign-in) reads `no_credentials` without an `account`, so rule 3 makes its omp accounts the provider.
   An omp account that names no email (an API key, such as OpenCode Go's) is the native reading whose limits match it: both readings are `ok`, every omp window with a `resetsAt` resets within one second of a native window of the same length (when both state one), and at least one of those resets is off the hour. Resets on the hour can be calendar boundaries that every account shares, so they alone never match. A rolling window nobody has started resets one window length after its reading's `fetchedAt` (within two seconds); such a window says when it was read, not whose it is, and is left out on both sides. The matched reading gains `origins` and `ompAccountId` as above.
2. Other omp accounts are appended to `accounts`, and `accountCount` counts every entry. A provider that had no `accounts` first lists its own reading as `accounts[0]` with `accountId` `main` (`primary` for an API-key provider), `active` and `primary` true, and `origin` `signin` (`key`); its provider-level fields stay that reading.
3. When the provider's own reading failed with `no_credentials` or `cli_unavailable` and has no `accounts`, the provider becomes its omp accounts: the summary is the first one with `status: "ok"` (else the first), marked `active`. When a single native reading failed for another reason (an expired sign-in, for example) and omp adds accounts, the native reading stays first in `accounts` with its error, and the first omp account with `status: "ok"` becomes the summary and is marked `active`. A provider with Omarchy logins keeps its in-use login as the summary even when it fails.
4. With `--omp local`, omp's pooled capacity adds `pool: {"source": "omp", "windows": [{"windowSeconds", "meter", "accounts", "usedAccounts", "remainingAccounts"}]}` in account-equivalents, at most 16 windows; `meter` is a string or `null`.

The merge works on a copy of the native results. When omp's data breaks it, omp is reported as `error` ("omp usage returned unreadable data.") and left out, so omp data can never take a native reading down. Numbers too large for a float count as missing.

The payload always has a top-level `omp` object:

```json
"omp": {"local": "ok", "message": "", "accounts": 3, "localAccounts": 3, "signedOut": 0,
        "installed": true}
```

`local` is `off`, `ok`, `missing` (omp is not on `PATH`), `unused` (omp is on `PATH` but has not set itself up; message "omp is installed but not set up on this computer.") or `error`. `message` is the fixed sentence for the `local` state and never quotes omp's output or the token. `accounts` counts the omp accounts merged for the requested providers, and `localAccounts` counts the accounts this computer's omp has for them, each once, disabled sign-ins included; `signedOut` is how many of them are only disabled sign-ins. `installed` tells whether omp is on `PATH`, whatever the flags.

## Other computers

`--computer ID=HOST`, repeatable, reads another computer too. `ID` is `c-` and eight hex digits, `HOST` an SSH destination (`name` or `user@name`; ports and options belong in `~/.ssh/config`). Malformed or repeated ids are ignored, and at most 16 computers are read.

Each computer runs this same collector as a reader, `usage-fetch.py --reader` with the same `--providers`, over `ssh` with keys only (`BatchMode=yes`), known host keys only (`StrictHostKeyChecking=yes`), an 8-second connection timeout and one shared connection per computer. It gets `--omp local` when `--computer-omp ID` (repeatable) names the computer, else `--omp off`; this computer's `--omp` does not reach it. A reader reads that computer alone: no `--computer`, no `--proxy`, no history. The readers live in `~/.cache/quotatank/readers/<bundle id>/` there, copied once per version, and each install renames a new `~/.cache/quotatank/claude-statusline.py` link to that version's hook over the old one, so the status line command set there never names a version; nothing is written outside `~/.cache/quotatank/`, and `scripts/computer-check.py --remove` deletes it. The destination is one argument after `--`, and no setting reaches the remote shell as text. A computer's answer is checked before use: unknown providers and odd shapes are left out.

The last good answer is kept in `computers/<id>.json` in the state folder. When a computer does not answer, its last answer is used with `status: "stale"`, and each of its readings gets `stale: true` and `readAt`. Without `--computer-omp` for that computer, what omp read or added there is left out of that answer.

A computer's readings merge into this computer's, computers in order:

1. Each reading names its computer, `computer: {"id", "name"}` (`name` is the destination), and its `accountId` and `ompAccountId` get the computer's id in front (`c-0011aabb/main`), so no two computers share an account id. A provider with a single reading gets `accountId` `<id>/main` (`<id>/primary` for an API-key provider).
2. A provider that is not set up on one side (`no_credentials` or `cli_unavailable`, with no `accounts`) is the other side's result.
3. Otherwise each reading of the computer is matched with this computer's: the same email and plan (the same email when either has no plan); without an email, the same limits (as for omp accounts), or, for an API key, the same plan, balance and limits, one key set on both computers.
4. A matched reading stays this computer's. Its `liveIds` lists the other reading's ids (at most four), which live requests there name the account by. When this computer's reading failed or is stale and the other is `ok`, it stands in: the reading takes the other's reading fields, `status`, `errorKind`, `message`, `httpStatus`, `windows`, `credits`, `source`, `fetchedAt`, `plan` and `subscription` (dropping its own of each the other lacks, except `plan`), gains `standIn: {"id", "name", "accountId"}` (the source, and its id for the account), and its own failure becomes `notice`, except an omp sign-in that expired, which needs no notice while the account is read elsewhere. A provider summary that copies its leading account follows that account's stand-in.
5. An unmatched reading is appended to `accounts` with `active: false`.

The payload lists the computers, with `--computer` only:

```json
"computers": [{"id": "c-0011aabb", "host": "devbox", "status": "ok", "readAt": "2030-01-01T00:00:00+00:00",
               "installed": ["claude"], "detected": ["claude", "codex"], "omp": {"local": "ok", "installed": true, "localAccounts": 2, "signedOut": 0}}]
```

`status` is `ok`, `stale` or `error`. A failure adds `kind` (`host-key`, `auth`, `passphrase`, `dns`, `unreachable`, `refused`, `timeout` or `failed`), a fixed `message`, and `fix`, a command to run on this computer, or empty. The computers' `detected` providers join the payload's `detected`.

## Proxies

`--proxy ID=URL`, repeatable, reads the accounts a CLIProxyAPI server holds; `--proxy-key-file ID=PATH` names the file with that proxy's management key (else `CLIPROXY_API_KEY_FILE`, else `cliproxy.key` in the private folder). `ID` is `p-` and eight hex digits; malformed or repeated ids are ignored, and at most four proxies are read. Dashboard URLs ending in `/management.html`, management API URLs ending in `/v8/management`, `/v8/management/credentials`, `/v0/management` or `/v0/management/auth-files`, and reverse-proxy path prefixes are accepted.

A proxy is read once this computer's providers are: an account this computer read fine (`ok`, not stale) is recognised by its email and not queried again, except a Claude account without windows or read from a status line, since what the proxy saw of it costs no request. A reading of a kimi.ai account names `site: "kimi.ai"`: it is not the kimi.com account with the same email. Codex, Kimi and Antigravity have quota lookups, and the other providers of Quotatank's are read when their accounts have a quota plugin (`supports_quota` and `quota_plugin_id` in the v8 account list), only when `--providers` names them; the proxy's `opencode-go`, `kimi-ai`, `gemini-cli` and `xai` are `opencode`, `kimi`, `gemini` and `grok`; a provider the proxy holds no account of is left out. An account whose sign-in the proxy lost (`renewal_state: "expired_sign_in_required"`) is an `expired` error and causes no request; one it can only no longer renew is read until its token expires. A proxy's record uses `source: "CLIProxyAPI management API"` (`"Claude's last response through CLIProxyAPI"` for Claude) and an empty `authCommand`, and always has `accounts`: each bounded account reading with an opaque `accountId`, label, plan, windows, credits and status. Paused accounts have `status: "disabled"` and are not queried. The provider-level fields describe the successful account with the lowest binding `used` percentage, before those that show older limits the proxy saw and those without limits; `accountCount` includes paused accounts, and `availableCount` counts successful quota lookups. Codex `planType` keeps the wire tier, so `pro` and `prolite` show as Pro 20× and Pro 5×.

Codex, Kimi and Antigravity accounts are always read with their lookup, the others through their quota plugin. A plugin is asked with `GET /v8/management/plugins/{id}/quota?auth_index=…`; each bucket of its answer is a window, named after its group when there are several, and a bucket without a `remainingFraction` from 0 to 1 is left out. An answer with more windows than a reading holds says so in `notice`.

A Claude account causes no request, not even with a quota plugin. Its windows are the `anthropic-ratelimit-unified-*` headers of the last responses the proxy passed on, which the v8 account list carries (`quota`, and `model_quotas`, where only Fable responses have the Fable weekly limit). The newest response that names the account's own limits counts, and for the Fable limit the newest one that has it, at most 24 hours older (`seenAt` on that window, in Unix seconds; more than half an hour old, it adds no history sample); a response without limits (a bare `Retry-After`) is passed over. `fetchedAt` is the time of that newest response. Half an hour later the reading is `stale`, with that time as `readAt` and `errorKind: "proxy_idle"`. Like a status line record, it has no maximum age. A limit whose reset has passed reads 0% used without a `resetsAt`. An account with a `quota` but no limits in it has no windows and a `notice`; one without `quota` (an older proxy) is left out.

Quota requests use `GET /v8/management/credentials` and `POST /v8/management/requests/api-call` (on a proxy that answers 404 there, `/v0/management/auth-files` and `/v0/management/api-call`), with `$TOKEN$` substitution; provider tokens stay on the server. Fixed Codex and Kimi usage URLs use upstream GET; Antigravity's `retrieveUserQuotaSummary` uses a read-only upstream POST containing the managed account's project ID. Antigravity model-group buckets and Codex code-review and additional windows use the window contract. Missing Antigravity quota fractions produce `used: null` and `remaining: null`, with no meter. The collector never requests the model catalog or client API keys.

When a Codex lookup fails with `rate_limited`, `timeout`, `network`, `http` or `malformed`, the account shows the limits in the `x-codex-*` headers of the last response with limits that the proxy passed on for it in the past 24 hours, which the v8 account list carries (`quota`, and `model_quotas` for model limits). That reading is `ok` and `stale`, with `source: "Last response through CLIProxyAPI"`, `fetchedAt` and `readAt` as the time the proxy saw the response, and the lookup's `errorKind`, `message` and `httpStatus`. A limit whose reset has passed reads 0% used without a `resetsAt`. The headers name no banked resets, so `resetCreditsAvailable` is null. A newer saved reading of the account is used instead, whatever the failure. Limits the proxy saw, Claude's too, keep their own time as `readAt` when the proxy itself stops answering. Without such headers the failure stays an error.

Proxies merge last, after the other computers, as a computer does, with three differences: readings name `proxy: {"id", "name": "CLIProxyAPI"}`, their account ids are not prefixed (they are the proxy's own), and an account matches by email and site alone (a proxy names plans its own way), or by its limits when either reading names no email. The limits a proxy saw of a Claude account replace a failed reading, one without windows, and an older one that is stale or from a status line; a fresh reading by omp stays. A status line reading that stays takes the proxy's Fable weekly limit, seen at most 24 hours before it. A status line that is not set up leaves no `notice` once the proxy's limits stand in. A reading without a plan leaves the account its own. When the proxy's lookup of an account fails that another source read fine, the account stays as it is and gets the note "CLIProxyAPI could not read it: …" in `notice`. The last good answer is kept in `proxies/<id>.json` and stands in, stale, when the proxy does not answer.

With `--proxy`, the payload lists the proxies: `"proxies": [{"id": "p-1a2b3c4d", "status": "ok", "readAt": "…", "detected": ["codex"]}]`. `status` is `ok`, `stale` or `error`; a failure adds `errorKind` and `message`. `detected` names the providers the proxy holds accounts of, and joins the payload's `detected`.

Every source records history in the one `history.json`, each account under its own `accountId`.

## Backup helper

`scripts/backup.py` reads one JSON request line on stdin and writes one JSON line: `{"ok": true, …}` or `{"ok": false, "error": "<fixed message>"}` (exit 1). Actions:

- `{"action": "export", "path", "passphrase", "settings"}` collects every secret the settings reference (`*KeyFile` settings, the `keyFile`, `keeperPasswordFile` and `tokenFile` fields of `sources` rows, and `extraKeys` files), replaces each reference with `secret:<n>`, and writes `{"format": "quotatank-backup", "version": 1, "createdAt", "pluginVersion", "settings", "secrets"}` encrypted with gpg. Reply: `path`, `settings`, `secrets` counts.
- `{"action": "inspect", "path", "passphrase"}` decrypts and validates without writing anything. Reply: `createdAt`, `pluginVersion`, `settings`, `preferences`, `secrets`, `providers` (ids with a key), `skipped` (settings this version does not know).
- `{"action": "restore", "path", "passphrase", "include": {"preferences": bool, "keys": bool}}` writes the selected secrets to new private key files and replies with `settings` pointing at them; unknown settings are dropped and counted in `skipped`. Secret values never appear in a reply.

## Resource ceilings

Provider HTTP bodies and local JSON inputs are read with a 2 MiB ceiling before parsing. An oversized HTTP response becomes a provider-local `malformed` error and cannot suppress healthy providers. Codex app-server output is read incrementally in bounded chunks with a 2 MiB ceiling per JSON-RPC line; the same request deadline remains active even when a line is incomplete. `history.json` keeps account series only while the file stays within its 2 MiB ceiling, at most 64 per provider.

CLIProxyAPI management responses have the same 2 MiB ceiling. The management key file is capped at 8 KiB, checked for ownership and private permissions, and opened without following symlinks or blocking on FIFOs. After listing accounts, only the monitored providers a proxy has limits for (Claude, Codex, Kimi, Antigravity, and those with a quota plugin) are read, at most 32 accounts each, with at most four providers running, four account workers per provider, and a shared timeout budget; queued checks do not receive fresh timeout budgets. The QML process timeout remains the final wall-clock bound. TLS verification stays enabled and management redirects are rejected.

`UsageBackend.qml` streams stdout into a buffer capped at 2 MiB and terminates the backend if that ceiling is crossed. Stderr is drained without retention. This keeps the recurring collector from growing the long-lived Quickshell process even if a backend or provider CLI misbehaves.

A reply under that byte cap can still hold thousands of items, and the panel builds a card, row or dot per item. So the output has item ceilings, applied by `bound_providers` after omp is merged and before history is recorded: at most 64 provider records, 64 `accounts` per provider, 16 `windows` per provider or account (the reader's first ones, which are its main windows), 120 characters in `name`, `plan`, `account`, `label` and `source`, and 80 in a window's `id` and `label`. Omarchy's registry is read for at most 64 logins (the primary included) and `--extra-key` for at most 8 keys per provider, before any of them is read. `UsageBackend.qml` cuts the parsed reply to the same counts (`boundUsagePayload` in `UsageLogic.js`), so the panel's work stays bounded whatever the collector prints. `reset-credit.py` offers the 8 credits that expire soonest, and `ResetBackend.qml` shows at most 8.

Every CLI the collector runs (`omp`, `agy`, `claude auth status`, `gh auth token`) runs in a session and process group of its own, without stdin, with a deadline and output ceilings, and the group is stopped when the CLI is done. Quickshell stops the collector with SIGTERM to the collector alone and kills it with SIGKILL when the shell reloads; neither reaches those groups. So on SIGTERM, SIGHUP or SIGINT the collector kills every running CLI's process group and exits with 128 + the signal, and each CLI is started with `PR_SET_PDEATHSIG`, so the kernel kills it when the collector dies of SIGKILL (helpers the CLI started itself are covered only by the signal path). `scripts/omp-live.py` does the same for its omp runs, and also when it stops because its stdout closed.

## Last-used proxy account activity

`UsageActivityBackend.qml` runs `scripts/proxy-activity.py` every 15 seconds when the
switched-on proxy under **Settings → Sources** has a Keeper URL (its `keeperUrl` and
`keeperPasswordFile` in `sources`). Keeper never feeds Costs. The process reads the proxy's
account list, logs in to Keeper, reads `status` and `usage/identities`, and logs
out. No quota calls, request contents, consuming queues, or history exports are
used. Keeper must collect from that proxy.

The version-1 response contains `providers` and a safe `error` string. Each
provider activity record has `id`, `status` (`ok` or `ambiguous`), `accountId`
(the same opaque hash used by quota cards, or empty on a tie), and `lastUsedAt`
(Unix seconds). Keeper OAuth identities match by provider and auth index; only
current proxy accounts and nondeleted Keeper identities participate. The newest
`last_used_at` wins, including recorded failed requests. Equal timestamps from
different accounts produce an ambiguous result. No exact account is inferred
from priorities, quota remaining, token refresh timestamps, or activity buckets.

The menubar resolves this hash against quota `accounts`, using the matching
account's binding remaining percentage. Account labels appear only in tooltips,
respecting the privacy setting. Missing, ambiguous, or unmatched activity falls
back to the provider pool quota, explicitly identified in the tooltip. A known
last-used account with paused or unavailable quotas still shows no percentage. Quotas retain their normal refresh
cadence. Icon mode exposes account activity in the tooltip. Account activity
errors retain the previous reading with an explicit tooltip notice; connection
changes clear it and reject results from the previous process. Successful empty
responses clear old activity. The worker has a 10-second request budget (plus
bounded logout), a 15-second QML watchdog, a 2 MiB identity response ceiling, a
4096-identity limit, and a 64 KiB QML output ceiling. Only opaque account hashes
and timestamps cross the activity process boundary; no activity is persisted.
