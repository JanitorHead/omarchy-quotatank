<div align="center">

# Quotatank

**Every AI coding limit, account, and dollar in the Omarchy menu bar: how much is left, which account is spending it, when it comes back, and how long it lasts at your pace.**

[![Release](https://img.shields.io/github/v/release/JanitorHead/omarchy-quotatank?label=release)](https://github.com/JanitorHead/omarchy-quotatank/releases) [![License: MIT](https://img.shields.io/github/license/JanitorHead/omarchy-quotatank)](LICENSE)

[Install](#install) · [Providers](#providers) · [Accounts](#several-accounts-at-a-glance) · [Limits and pace](#limits-and-pace) · [Menu bar](#menu-bar) · [Costs](#costs) · [omp](#omp-oh-my-pi) · [Balances](#balances-not-just-percentages) · [Settings](#settings-that-apply-as-you-go)

</div>

![The menu bar chips above the Limits panel: tiles for Claude, Codex, Kimi, and OpenCode, two Claude accounts with Work spending now and in use and Personal with room and a Use button, a large 1h 12m until the 5-hour limit runs out, limits with a dashed forecast, and a runway where Personal takes over when Work runs out; beside it the Costs tab with a total 58% above the previous 30 days, a daily chart, providers, a model breakdown, and a heatmap of when you spend](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/hero.png)

Quotatank reads the plan limits and prepaid balances of **50 AI coding providers** with the sign-ins and keys you already have, on this computer and on the other computers you reach over SSH: several accounts per provider, every account behind a **CLIProxyAPI** server, and everything **omp (Oh My Pi)** is signed in to. A second tab shows what your coding agents would cost at API rates, by day, model, project, and subagent.

<sub>Screenshots use fixture data in the Tokyo Night theme.</sub>

## Providers

**50 providers**, plus every account on a proxy or in omp. Each one is read with what it already uses on this computer; nothing to configure for a sign-in, one paste for a key. [Connect a source](#connect-a-source) says what each one shows and where its credentials come from.

![Every supported provider with its mark, in three groups: 18 sign-ins on this computer, 17 coding plans with an API key, and 15 prepaid balances, plus every account on a CLIProxyAPI server](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/providers.png)

`key` marks a sign-in that can also use an API key instead.

**Sign-ins on this computer.** Plan limits and allowances (5-hour, daily, weekly, monthly), read from the CLI, app, or IDE you are signed in to.

Claude Code · OpenAI Codex · Gemini CLI · Antigravity · GitHub Copilot · Cursor · Kimi Code · OpenCode Go `key` · Grok CLI · Kiro · JetBrains AI · Nous Portal (Hermes Agent) · Muse Code (Meta) · Droid (Factory) `key` · Amp `key` · Kilo Code `key` · Codebuff `key` · Hugging Face `key`

**Coding plans with an API key.** Subscription limits and credit packs.

Z.ai Coding Plan (and BigModel) · MiniMax Coding Plan · Synthetic · Chutes · Ollama Cloud · Warp · Cline (ClinePass) · ZenMux · Alibaba Coding Plan (Qwen) · Command Code · DevPass (LLM Gateway) · xKiro · IBM Bob · Umans · Neuralwatt · Aixy · ClawRouter

**Prepaid balances.** What you can still spend, in the provider's own currency, with low-balance alerts.

OpenRouter · DeepSeek · Moonshot · Venice · DeepInfra · Vercel AI Gateway · Poe · Atlas Cloud · Charm Hyper · Sail Research · Sofya · v0 · Manus · TypeSafe (Jev) · Xiaomi MiMo

**Several accounts.** Omarchy's Claude Code, Codex, and Grok accounts, extra API keys, CLIProxyAPI accounts, and omp's accounts, each read on its own.

## Why it is different

- **Several subscriptions, one glance.** A dot per account beside the chip says which one new sessions use and whether the others have room. When the one in use runs low, the chip says where to go next; Limits lists every account, and **Use** switches.
- **A run-out time, not just a percentage.** Each limit projects from your recent rate: `runs out 17:50` when it empties before the reset, `lasts until reset` when it does not. The meter shows where your pace takes it, and a runway card shows how long your accounts last together.
- **It shows spending as it happens.** With omp, each request marks its account as spending and adds to Costs the moment it lands. Without omp, a rise between readings does the same.
- **It finds what you already use, and fixes what is missing.** Sign-ins on this computer are picked up on their own. A signed-out provider gets a **Sign in** button; one whose CLI is missing gets **Install and sign in**, through Omarchy's mise.
- **Money where money is the limit.** Prepaid providers lead with what you can still spend, in their own currency, with low-balance alerts in amounts.
- **Motion that explains, nothing more.** Changed digits roll, a live request sends one ring from its account's dot, a crossed threshold or a reset flashes once. Routine refreshes only change numbers, and motion follows Hyprland's animation setting.
- **Settings that apply as you make them.** No Save button: flip a switch and watch the bar change.
- **Private by default.** Accounts appear as Account 1, Account 2, and so on unless you name them. Keys and tokens stay in private files, never in widget settings.

## Install

Quotatank is listed in the [Omarchy plugin marketplace](https://plugins.omarchy.org/plugin.html?id=janitorhead.quotatank). To install it from a terminal:

```bash
omarchy plugin add https://github.com/JanitorHead/omarchy-quotatank.git --enable
```

Then [connect a source](#connect-a-source). To update or remove:

```bash
omarchy plugin update janitorhead.quotatank && omarchy restart shell
omarchy plugin remove janitorhead.quotatank
```

The shell keeps running the widget's previous code until it restarts ([omarchy#6981](https://github.com/omacom/omarchy/issues/6981)), and after 3.0 that code cannot run the new readers.

Installed before 18 October 2026 and `update` cannot fast-forward? See [Troubleshooting](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/configuration.md#troubleshooting).

The built-in `omarchy.agents` widget can run alongside Quotatank. To keep only Quotatank, run `omarchy plugin disable omarchy.agents`. To put the chips somewhere else in the bar, use `omarchy bar move janitorhead.quotatank left`.

<details>
<summary>Requirements</summary>

- Omarchy with schema-v1 shell plugins.
- Python 3.10 or newer. The quota and cost backends use only the standard library.
- Network access for quota checks. Costs can download the public LiteLLM price table and contact the T3 Code servers you configure; other computers are read over SSH.
- Optional: omp 18.9 or newer for omp's live account mapping.

</details>

## Several accounts at a glance

![Three views: the hover card over the Claude chip listing Work in use and spending now and Personal idle, each with a trend and 5-hour and weekly meters; four Claude accounts used together through omp, with Lab in reserve, Work holding a banked reset, Personal marked next with its end date and what it leaves over, the ended Old Pro last, a line naming the next session and another asking to remove Old Pro in omp, and Personal's detail, on track, with what its weekly limit leaves over; and Limits with every account used up, a clock in the chip, and a runway with the gap until the reset](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/accounts.png)

Every source of a second account shows the same way:

- **Claude Code, Codex, and Grok accounts added with Omarchy** (`omarchy agent account add claude work`). The account new sessions start with is marked **in use**; **Use** on another runs `omarchy agent account use` for you. The header shows Omarchy's rule: `switches at 95%` or `notifies at 95%`.
- **Several API keys for one provider.** Under **Settings → Providers**, a provider with a saved key offers **Add another key…**: name it and save it, and it is read on its own.
- **omp's accounts**, on this computer or on another one you added. An account you also use directly appears once.
- **Another computer's accounts**, read over SSH: its sign-ins, keys and omp, each named by its computer. An account signed in on both computers appears once, and when one copy fails the other stands in.
- **CLIProxyAPI accounts** for Claude, Codex, Kimi and Antigravity, and for the other providers Quotatank knows when a CLIProxyAPI plugin reports their quota, each with its plan and its banked Codex resets behind a confirmation.

In the menu bar, a dot per account sits beside the chip: filled for the account counted, a ring coloured by each other account's state. Hover the chip for every account's 5-hour and weekly use and its trend. In Limits, each row says what matters now (`spending now`, `used up · back 18:02`, `switched 16:27`) beside its 5-hour and weekly meters, which move while the account spends; pick a row for its full detail.

**One at a time or together.** Omarchy accounts are used one at a time, so the chip follows the one in use. Accounts that omp or a proxy spend at once are counted together: the chip shows the one closest to its limit among those spending. When nothing is spending and omp runs the accounts, the chip shows the one omp would use next, marked `next` in Limits. Rows sort by headroom and slide into place as that changes, and a line under the runway says how much of the window is left across all of them. **Customize** fixes either mode per provider, and hides an account you do not want to see.

**Runway.** A chart under the limits shows how long each account lasts until the 5-hour reset: one taking over from the other, or all running down side by side, and the gap with nothing left when they run out first.

## Limits and pace

Every limit has a meter and a forecast: a dashed stretch after the fill shows where the current pace takes the limit before it resets, red when it runs out first. While the account spends, the block being filled breathes and a glow travels along the forecast, quicker as the pace presses on what is left; the last dash turns red as it lands when the limit runs out first. The fill itself only moves with a new reading. Hover the meter for the pace tick, where even use would be by now, and for the time a point is reached at this pace, or when it was passed. **Live figure** adds two decimals that climb at the current rate between readings. A 5-hour limit projects from its recent rate, newest samples weighing most; weekly and monthly limits blend this window's average with the last 24 hours, so one busy hour does not predict a weekly run-out. Hover a card's status line for how the tick and the projection work.

**Banked resets.** When Anthropic grants Claude a limit reset (a launch reset, say), omp lists it, and each account row with one you can spend now shows a small coin with their count (`1 Fable` when it clears only the Fable weekly limit); a Codex account with banked resets shows its count the same way. The badge dims while that limit is still healthy. Clicking it applies a Codex reset read through CLIProxyAPI; any other badge's tooltip says where to apply it (`omp usage reset`). Under the limits each kind of banked reset is a row with a coin and how many you have (`×2`): solid for a **Full reset**, which refills every weekly limit, hollow with an initial for one limit (**Fable only**). It is bright when you can spend it now and dim while it waits, and its row says what it refills, how long it lasts and the day it expires, red in its last three days; for a Codex account read through CLIProxyAPI, **Apply…** spends one after a confirmation.

**Left over.** A limit that resets in a day or more shows what it leaves over at reset. Its verdict reads `65% left over · use 27%/day`: what stays unused at this pace, and the pace that spends it. An account row shows the leftover alone (`65% left over`) in place of its plan when no subscription end is near, and joins it to a near end (`Ends 1 Jan · 65% left over`). The deadline is the reset, or the subscription's end when that comes first. Five-hour limits, balances and credits never show it, and it shows only when the current pace would leave at least 5 points unused.

![Work's detail: 1d 1h until the Fable weekly limit runs out, the weekly limit leaves 32% over, and the banked resets show one full reset ready with two days left, another for later, and two for Fable only, to apply in omp](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/coming-up.png)

<details>
<summary>Every status line</summary>

| Status line | Meaning |
|---|---|
| `runs out 17:50 · pace 58%` | At the projected rate, the limit empties before the window resets |
| `lasts until reset` | At the projected rate, the limit lasts until the window resets |
| `32% left over · use 24%/day` | A limit that resets in a day or more would leave this much unused at the current pace; the second part is the pace that spends it |
| `45% left over when it ends · use 18%/day` | The same, when the subscription ends before the limit resets |
| `Idle 1h 2m · pace 40%` | A 5-hour limit has not risen for an hour, so no projection is made |
| `Collecting data · pace 12%` | A 5-hour limit has less than ten minutes of samples so far |
| `No recent data · pace 30%` | A 5-hour limit's newest sample is more than an hour old |
| `Pace starts after 2% of the window` | Less than 2% of the window has passed |
| `No usage yet` | Nothing has been used in this window |
| `used up` | The limit is 100% used |
| `No pace for this limit` | The provider reports no window length or reset time |

</details>

![The same Limits panel read as percent used on the left and as percent left on the right](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/used-remaining.png)

**Show limits as** flips every limit, chip, and balance between used and left; **Providers → Customize** reads a single provider the other way. Warning and critical thresholds are stored as percent left, 25% and 10% by default.

![Three panels: Codex with a used-up weekly limit and when it comes back, OpenCode Go with a sign-in expired card that quotes the command to run, and two Claude accounts both used up with a gap until the reset](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/states.png)

When something is wrong, the panel says what and what to do: a used-up limit names when it comes back, a failed refresh names the command to run, a drained balance says it needs topping up, and a subscription that is over reads **Subscription ended** and counts toward nothing. A signed-out provider has a **Sign in** button; the panel refreshes on its own until the sign-in lands. An old reading fades and says how old it is.

### Meter styles

![Six of the meter styles on the same two limits, each mid-sweep: Glass, Tanks, Rings, Race, Split-flap and Dot matrix](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/styles.png)

**Settings → Display → Meter style** offers twenty looks for limit meters, each with its own motion while the account spends: block meters (Projection, the default), lines such as Race against the clock, Glass with an aurora in its fill, a Split-flap board, a Dot matrix with a scan through its forecast, and Tanks, Gauges, Rings and Compact, which put every limit of an account in one card. Account rows follow the chosen style. A preview of a sample account that is spending sits under the setting; its arrows step through the styles.

## Menu bar

![The menu bar chip in nine states: two accounts with the one in use filled; spending now with a soft halo; near the limit with an arrow to Personal; every account used up with a clock to the reset; five accounts as three dots and a count; two accounts used together; one pool figure for every account; an old reading faded with dashed rings; and one chip per account](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/menu-bar.png)

- **Limit shown** picks the window every chip shows. The default is each provider's most constrained limit; 5-hour, 7-day, and monthly pin one window. Every line is tagged with its period (`7d 91%`); turn off **Show limit period** for narrower chips without the tag.
- **Second limit below** stacks a second limit under the first; **Show when limits reset** appends when each line resets.
- **Accounts** keeps one chip per provider with a dot per account, or gives each account its own chip.
- **Hide providers that are used up** takes a provider out of the bar until its weekly or monthly limit resets; with several accounts, only the used-up accounts leave until all of them are.
- **Chips in the bar** caps how many chips the bar holds, four by default, and folds the rest into a `+N` chip.
- **Provider colors** paints each chip and meter in the provider's brand color; alerts always use the theme's alert color.

Clicking a chip opens that provider. A desktop notification fires when a limit or a balance crosses your warning or critical threshold, and again after it recovers or resets.

## Costs

![Three Costs tabs: the last 30 days with a total 58% above the previous period, a daily chart by provider with quiet weekends, providers, a model breakdown, and an hour-by-day heatmap of a working week; the same tab with OpenAI Codex isolated and the chart rescaled to it; and the breakdown by project](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/costs.png)

Costs estimates what your recorded tokens would cost at API rates. It is not a bill, a subscription charge, or a credit balance.

- **The total** compares with the previous period of the same length.
- **The chart** keeps each day in place when you switch between 24 hours, 7 days, and 30 days; the pointer reads any bar. Hover a provider to highlight it, click it to isolate it and rescale the chart.
- **Models, Projects, Agents** break the total down; Agents sets main sessions against subagents.
- **Last 7 days by hour** shows when you spend, and names the busiest hour.
- **Live with omp**: each request adds to the total and to today's bar as it lands; the total's tooltip says how much came since the last scan.

Local Claude Code, Codex, OpenCode, omp, and (when turned on) grok CLI history are read on this computer and on the other computers you add under **Settings → Sources**; T3 Code servers add theirs. Prices come from the public LiteLLM table, and **Custom prices** set your own per exact model ID.

## omp (Oh My Pi)

If you work through [omp](https://github.com/can1357/oh-my-pi), Quotatank reads what omp knows, on this computer and on every other computer you added, each with its own switch: it merges omp's accounts into the providers you already monitor and follows omp's sessions, so requests mark their account as spending and Costs gains projects and subagents. Nothing has to listen on a port: another computer is read over SSH.

Two lines sit under the account rows when omp runs accounts together. They name the account the next session starts on and why (`Next session: Work · first in omp's order.`) and give the share at which another account takes over when drain decides (`New sessions move to Work when Personal reaches about 65%.`). They warn about one thing at a time: an omp account whose subscription has ended while omp still signs in with it (remove it in omp), or else an account omp ranks behind the next one that ends with a share left over (`Personal ends 4 Dec with 59% unused: prioritize it in omp.`; the tooltip names the omp setting). Quotatank mirrors the ranking of oh-my-pi 18.18.8 on the limits every model shares. omp ranks again for each request, so a model with its own limit or one that needs a higher plan, or a fast tier, can go to another account; the line's tooltip says so. A proxy pool or a provider without omp accounts shows neither line.

## Balances, not just percentages

![OpenRouter's panel with $26.00 used of $100.00, purchases and this week's spend, and a monthly key limit; beside it DeepSeek's balance](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/balance.png)

Prepaid providers show money: what the account can still spend, which for OpenRouter is the lowest of the balance and every spending limit's allowance. The headline adds how long it lasts at this week's rate, limits that reset become ordinary limit cards with a pace, a CNY-only DeepSeek or Moonshot account shows yuan, and Poe counts points. **Low balance** alerts are amounts in the balance's currency, `5` and `1` by default.

## Follows your theme

![The top of the Limits panel and its menu bar chips with two accounts in the Gruvbox, Nord, Kanagawa, and Catppuccin Latte themes](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/themes.png)

Colors and control borders come from the active Omarchy theme and change with it; text uses your Omarchy font, and every provider mark is the real brand mark at one size.

## Settings that apply as you go

![The Providers settings page with the monitored providers first, Claude Code's card noting that its status line last reported 2 min ago, beside the Menu bar page](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/settings.png)

The gear opens an index of seven pages, and each row already says what the page is set to. There is no Save button: every switch, selector, and valid number applies the moment it changes, so you can compare the bar with the setting still in front of you. Keys and tokens are the exception, with an explicit **Save** that writes a private file, after which the page shows **Replace** and **Remove**. The first time, a three-step setup walks Sources, Providers and Menu bar.

| Page | What lives there |
|---|---|
| **Sources** | This computer, **Other computers** you reach over SSH (each with a **Test** that says what to fix), **Read omp** for each computer that has it, **CLIProxyAPI** servers with their optional CPA Usage Keeper, and **T3 Code servers** for costs |
| **Providers** | **Found** offers providers set up here, on another computer or behind a proxy that Quotatank is not monitoring, with **Monitor** and **Ignore**. **Monitored** gives each provider in use its own card with its mark: the plan it reads (`Claude Max 20x`) or what went wrong (`Sign-in expired`, `No key saved`) and, when signed out, a **Sign in** or **Install and sign in** button; a grip to drag it into the order tiles and chips follow; **Monitor** and **Menu bar** switches; its key editor when it takes an API key, and for Claude Code the status line setting to paste; and **Customize** to read it as used or left and pin the limits its chip shows. **More providers** folds away everything else, filterable by name, with the same buttons, a link to get each tool, and a link to each provider's key page |
| **Menu bar** | Chips or the widget icon, the limit each chip shows, a second limit, the period tag, reset times and formats, one chip per provider or per account, how many chips the bar holds, hiding used-up providers |
| **Alerts** | Desktop notifications, the percentage thresholds, and the low-balance amounts |
| **Display** | Used or left, provider colors, meter style, live figure, square corners, hidden account emails, motion |
| **Costs** | Which sessions on this computer count, custom prices, and the last scan |
| **Advanced** | Refresh interval (1 to 60 minutes), **Run setup again**, diagnostics, **Back up and restore** (every setting and saved key in one passphrase-encrypted file), and **Reset to defaults**, which keeps your sources, keys, and custom prices |

Every key is listed in the [settings reference](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/configuration.md#settings).

Privacy:

- Quotatank reads existing CLI, app, and IDE sign-ins and never writes, rotates, or deletes authentication state. Quota checks are read-only and never spend quota.
- Gemini CLI access tokens last an hour. When the saved one has expired, Quotatank exchanges Gemini CLI's refresh token for a new access token that lives only in memory for that check, using the sign-in client of the Gemini CLI installed on this computer; nothing is written back.
- **Sign in** and **Install and sign in** only run when you press them, in a terminal you can see, with the provider's own sign-in command.
- Antigravity is read from its own running language server on `127.0.0.1`, using the session token that process was started with, or from `agy`'s usage report. GitHub Copilot can fall back to `gh auth token`. Both commands run without a shell, with a timeout and no browser.
- Quotatank sends Anthropic nothing and never opens Claude Code's sign-in. Claude's limits come from what Claude Code itself passes to its status line, which you set up by pasting a setting (below), and for accounts on a CLIProxyAPI server from what the proxy already saw in its own traffic; Quotatank never writes Claude Code's files. `claude auth status` tells it whether Claude Code is signed in.
- Applying a banked reset is a separate action that asks for confirmation first, and only for Codex accounts read through CLIProxyAPI. Claude resets are applied in omp or Claude Code.
- omp runs only where it is already set up, with fixed arguments, a timeout, and no secrets; it never outlives Quotatank's helper. Its sessions are read for numbers only: provider, model, tokens, cost, and time, never prompts or output.
- The CLIProxyAPI management key, the Keeper password, and T3 tokens go over HTTPS, or over plain HTTP only through Tailscale or to this computer, and there only to a server that runs as you (or root): a port another account on the computer holds gets nothing. Antigravity's session token gets the same check on `127.0.0.1`.
- Another computer is reached with `ssh`, with keys only and known host keys only; Quotatank writes only to `~/.cache/quotatank` there and passes no setting to its shell as text.
- **Use** runs `omarchy agent account use`, which changes which login new sessions start with; no credential is touched.
- API keys, management keys, and T3 tokens are saved in private files (`0600`, in a `0700` directory), never in widget settings or command-line arguments. **Remove** deletes the file. A backup holds them encrypted with your passphrase (gpg, AES-256); without the passphrase they cannot be recovered.
- Cost history stores token counts, timestamps, model names, and hashed transcript identifiers. It never stores prompts, responses, or tool output.
- HTTPS certificates are verified, and redirects are rejected. The one exception is Antigravity's loopback language server, whose self-signed certificate is accepted on `127.0.0.1` only.

## Connect a source

On first open, a short setup walks **Sources** (where your agents run), **Providers** (what was found) and **Menu bar**. Everything is read together: the same account read in two places is one row.

![Settings → Sources with Read omp on for this computer and for devbox, devbox answering and ci@buildbox not answering since its last reading; under Add a computer, workstation offered as sam or as root and homeserver as pi, and a Test of workstation as sam that connected, found Python, readied the readers, read two accounts and found its agent history (Claude Code and Oh My Pi transcripts), with Add workstation; beside it Limits, where the Codex accounts read here, on devbox and through CLIProxyAPI are one list: Work spending now, Team via proxy, and Personal on devbox](https://raw.githubusercontent.com/JanitorHead/omarchy-quotatank/main/docs/screenshots/sources.png)

```mermaid
flowchart TB
  subgraph Sources
    here["This computer<br/>sign-ins · API keys · omp · transcripts"]
    other["Other computers<br/>the same, over SSH"]
    proxy["CLIProxyAPI<br/>one row per account"]
    t3["T3 Code servers<br/>costs only"]
  end
  here --> uf["usage-fetch.py"]
  other --> uf
  proxy --> uf
  here --> cf["cost-fetch.py"]
  other --> cf
  t3 --> cf
  uf --> chips["Menu bar chips"]
  uf --> panel["Limits tab"]
  cf --> costs["Costs tab"]
```

### Sign-ins on this computer

Sign in to each tool the way you already do, or from Quotatank: **Sign in** opens the command below in a floating terminal, and **Install and sign in** first installs the CLI with `mise use -g` (the way `omarchy default agent` installs agents) when it is not on PATH. Tools that are not CLIs, such as an IDE, get a link to their download page instead. Quotatank picks up the sign-ins it finds: new installations monitor every provider below by default and show the ones that are signed in; if you set Quotatank up before, **Settings → Providers → Found on this computer** offers the new ones with one click.

| Provider | Sign in with | Shows |
|---|---|---|
| Claude Code | `claude auth login`, then its [status line](#claude-codes-status-line) | 5-hour and weekly limits |
| OpenAI Codex | `codex login` | 5-hour and weekly limits, credits |
| Gemini CLI | `gemini`, signed in with Google | Daily request limits per model |
| Antigravity | The Antigravity app or IDE while it runs, or `agy` | 5-hour and weekly limits per model group |
| GitHub Copilot | `gh auth login`, or the Copilot sign-in of your editor | Monthly chat, completions, and premium request allowances |
| Cursor | The Cursor app, or `cursor-agent login` | The monthly plan allowance and on-demand spend |
| Kimi Code | `kimi login` | Weekly and 5-hour limits |
| OpenCode Go | `opencode auth login opencode` with an OpenCode account, a Go key, or `OPENCODE_GO_API_KEY` | 5-hour, weekly, and monthly limits |
| Grok CLI | `grok login` | The billing-period allowance |
| Kiro | `kiro-cli login` | Monthly credits and overage |
| JetBrains AI | AI Assistant in any JetBrains IDE | The monthly quota and top-up credits, read from the IDE's own files |
| Nous Portal | `hermes portal` (Hermes Agent) | Monthly credits and the top-up balance |
| Muse Code | `muse login` | 5-hour and weekly subscription limits |
| Droid (Factory) | `droid`, or a saved `FACTORY_API_KEY` | Weekly and monthly token allowances |
| Amp | `amp login`, or a saved key | Free daily credits and monthly plan usage |
| Kilo Code | `kilo auth login`, or a saved key | The Kilo Pass allowance and credit balance |
| Codebuff | `codebuff login`, or a saved key | Weekly limit and credits |
| Hugging Face | `hf auth login`, or a saved token | The inference spending limit |

### Claude Code's status line

Claude Code passes its 5-hour and weekly limits to its [status line](https://code.claude.com/docs/en/statusline) after each response, and that is where Quotatank reads them: a small hook records them, so Quotatank sends Anthropic nothing and never opens Claude Code's sign-in. You add the hook yourself, once:

1. Open **Settings → Providers → Claude Code**. The card shows the setting to add, with **Copy**.
2. Paste it into `~/.claude/settings.json`: as the whole file when there is none, in place of the `statusLine` when there is one, or else inside the file's outer braces. A status line you already had keeps running after the hook, with the same input and output.
3. Use Claude Code. After its next response the card says `In Claude Code's status line · last report less than a minute ago`, and the limits show.

Claude Code reports these limits only for a Claude subscription, and only while it runs: half an hour after the last report the reading shows as saved (`Claude Code idle`), and a limit whose reset time has passed reads as reset. Omarchy's Claude accounts share one `settings.json`, so one setting covers them all, and each account's sessions report its own limits. When omp reads the same account, omp's reading is shown instead, with its model limits and banked resets. On another computer, its card gives the setting for that computer, which runs the copy of the hook Quotatank keeps in `~/.cache/quotatank` there.

### API keys

Turn the provider on under **Settings → Providers → More providers**, then save its key; **Get a key ↗** opens the page that issues one. A key in the provider's environment variable works too and takes precedence.

| Provider | Key | Shows |
|---|---|---|
| Z.ai Coding Plan | API key, or `Z_AI_API_KEY` (BigModel keys work too) | 5-hour and weekly prompt limits, monthly MCP tool calls |
| MiniMax Coding Plan | Subscription Key (`sk-cp-…`), or `MINIMAX_CODING_API_KEY` | 5-hour and weekly limits, credit packs |
| Synthetic | API key, or `SYNTHETIC_API_KEY` | 5-hour and weekly limits |
| Chutes | API key, or `CHUTES_API_KEY` | 4-hour and monthly subscription limits |
| Ollama Cloud | API key, or `OLLAMA_API_KEY` | The monthly included allowance and purchased credits |
| Warp | Personal API key, or `WARP_API_KEY` | Monthly AI credits and add-on credits |
| Cline | API key, or `CLINE_API_KEY` | ClinePass 5-hour, weekly, and monthly limits |
| ZenMux | Management key, or `ZENMUX_MANAGEMENT_API_KEY` | 5-hour and 7-day flow limits, pay-as-you-go credits |
| Alibaba Coding Plan | API key, or `ALIBABA_CODING_PLAN_API_KEY` | 5-hour, weekly, and monthly Coding Plan quotas |
| Command Code | API key, or `COMMAND_CODE_API_KEY` | Monthly plan credits, the 5-hour and weekly limits, and purchased credits; a team key shows its organisation's pool |
| DevPass | API key, or `DEVPASS_API_KEY` | Plan credits for the cycle and the premium weekly limit |
| xKiro | API key, or `XKIRO_API_KEY` | Plan windows, the daily free-token allowance, and the wallet balance |
| IBM Bob | API key, or `BOBSHELL_API_KEY` | Monthly Bobcoin usage against the team budget |
| Umans | API key, or `UMANS_AI_CODING_PLAN_API_KEY` | The 5-hour request limit (model-weighted) |
| Neuralwatt | API key, or `NEURALWATT_API_KEY` | The billing period's kWh allowance, the key's allowance, and the prepaid balance |
| Aixy | API key, or `AIXY_API_KEY` | Each budget that applies to the key |
| ClawRouter | API key, or `CLAWROUTER_API_KEY` | The monthly spend budget and the month's cost |
| OpenRouter | API key, or `OPENROUTER_API_KEY` | The key's limits, the balance, and spend |
| DeepSeek | API key, or `DEEPSEEK_API_KEY` | The platform balance per currency |
| Moonshot | API key, or `MOONSHOT_API_KEY` | The balance, international or China |
| Venice | Admin API key, or `VENICE_API_KEY` | Daily DIEM allocation and USD balance |
| DeepInfra | API key, or `DEEPINFRA_API_KEY` | The balance, spending limit, and this month's spend |
| Vercel AI Gateway | API key, or `AI_GATEWAY_API_KEY` | Gateway credits and lifetime spend |
| Poe | API key, or `POE_API_KEY` | The points balance |
| Atlas Cloud | API key with balance access, or `ATLASCLOUD_API_KEY` | The USD balance |
| Charm Hyper | API key, or `HYPER_API_KEY` | The Hypercredit balance |
| Sail Research | API key, or `SAIL_API_KEY` | The credit balance and recent spend |
| Sofya | API key, or `SOFYA_API_KEY` | Available credits, and the free-tier reset |
| v0 | API key, or `V0_API_KEY` | The billing allowance, or the prepaid balance |
| Manus | API key, or `MANUS_API_KEY` | The credit balance and the next refresh |
| TypeSafe | The console's Cookie header, or `TYPESAFE_COOKIE`: TypeSafe has no balance API for keys | The prepaid balance, this cycle's spend, and credit expiry |
| Xiaomi MiMo | The console's Cookie header, or `MIMO_COOKIE`: MiMo has no balance API for keys | The prepaid balance with its paid and granted parts, and a Token Plan's monthly credits until the period ends |

Quotatank reads existing credentials and never writes authentication state; sign-in stays with each tool. Claude Code, OpenAI Codex, OpenCode Go, OpenRouter, GitHub Copilot, and Xiaomi MiMo have been checked against live accounts. The other providers follow their documentation and established open-source readers (CodexBar, oh-my-pi) and are tested against recorded responses. Providers without public documentation (Alibaba Coding Plan, IBM Bob, ClawRouter, TypeSafe, Xiaomi MiMo) can break when the provider changes its site. The [configuration reference](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/configuration.md#providers-and-authentication) lists the files and endpoints each provider uses.

### Another computer

If your agents also run on a computer you reach over SSH with a key (a desktop you use from a laptop, say):

1. Open **Settings → Sources → Other computers**. Your computers from your SSH config and Tailscale are listed once each, with a button per user SSH can connect as (**as dev**, **as root**): pick the user your agents run as there. Or enter an SSH destination and press **Test**.
2. The Test connects, says what it found there, including the agent history Costs will read, and if a step fails, which one and the command that fixes it. When the key is refused or that user has no agent history, it offers the same computer's other users.
3. Press **Add**. Its sign-ins, keys, omp accounts and transcripts now count with this computer's.

Quotatank copies its readers to `~/.cache/quotatank` there and changes nothing else; **Remove** deletes them. **Main computer** picks where **Sign in** and **Install** open their terminal.

### CLIProxyAPI

1. Open **Settings → Sources → CLIProxyAPI** and choose **Add a proxy**.
2. Enter the server URL, for example `http://127.0.0.1:8317`, and leave the field.
3. Enter the Management API key that the server's management panel accepts and press **Save**. Client API keys and bcrypt hashes do not work.

The proxy's Claude, Codex, Kimi, and Antigravity accounts, and those of other providers with a CLIProxyAPI quota plugin (OpenCode Go, for example), join the providers you monitor, one row each, beside this computer's; an account this computer already read fine is not asked for again. Quotatank sends Anthropic nothing for a Claude account on the proxy and never asks the proxy to: it shows the limits Anthropic named in the last responses the proxy passed on for that account. The key is saved to a private file (`0600`) and is never loaded back into the form. Remote servers must allow remote management. The optional CPA Usage Keeper adds the last-used account to the menu bar; see the [account activity guide](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/keeper-deployment.md).

### omp

Nothing needs setting up: with omp signed in here or on another computer you added, **Read omp** is on for that computer under **Settings → Sources**, with how many accounts of your providers it has. Turn it off where you don't use omp. The [configuration reference](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/configuration.md#omp-oh-my-pi) has the details.

### Cost history

Open **Settings → Costs**. Local Codex CLI, Claude Code, OpenCode, and omp history are on by default, and grok CLI and pi history can be turned on; the other computers add theirs. Under **Settings → Sources**, add up to four T3 Code servers, each with a name, base URL, and connection token (usage contract version 4 or 5). Custom model prices are set on the Costs page, by exact model ID.

## Controls

| Action | Control |
|---|---|
| Open or close the panel | Left click on the bar |
| Next provider | Middle click on the bar, or `p` on Limits |
| Switch tabs | `u` for Limits, `c` for Costs |
| Refresh | `r` |
| Costs metric, token details, model breakdown | `m`, `d`, `b` |
| Settings | `s` |
| Back to the settings index, then close | Escape |

Scripts and keybindings can use the shell IPC:

```bash
omarchy-shell janitorhead.quotatank limits
omarchy-shell janitorhead.quotatank costs
omarchy-shell janitorhead.quotatank refresh
```

The other commands are `open`, `close`, `toggle`, `show`, `hide`, `next`, `configure`, `configureProviders`, `configureCosts`, and `exportJson`. While hide-emails is on, `exportJson` writes numbered account labels instead of identities. It marks each provider and account with `subscriptionEnded`, and gives each its subscription end date as `subscriptionEnds` (`YYYY-MM-DD`, or null).

## Documentation

- [Configuration and troubleshooting](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/configuration.md)
- [Quota contract](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/backend-contract.md) and [cost contract](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/cost-contract.md)
- [Development](https://github.com/JanitorHead/omarchy-quotatank/blob/main/docs/development.md), [changelog](https://github.com/JanitorHead/omarchy-quotatank/blob/main/CHANGELOG.md), and [security policy](https://github.com/JanitorHead/omarchy-quotatank/blob/main/SECURITY.md)

## Credits and license

Quotatank started as a fork of [omarchy-modelusage](https://github.com/DigitalPals/omarchy-modelusage) by DigitalPals, released under the MIT license, and is MIT licensed too. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Provider names and marks belong to their owners and do not imply endorsement.
