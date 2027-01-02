const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.resolve(__dirname, "..");
const source = fs.readFileSync(path.join(root, "UsageLogic.js"), "utf8")
  .replace(/^\.pragma library\s*/m, "");
const context = { Array, Math, Number, String, isFinite, Qt: { rgba: (r, g, b, a) => ({ r, g, b, a }) } };
vm.createContext(context);
vm.runInContext(source, context, { filename: "UsageLogic.js" });

const provider = (id, remaining, status = "ok") => ({
  id,
  name: id,
  status,
  windows: remaining === null ? [] : [{ remaining }],
});

assert.equal(context.minRemaining(provider("claude", 72)), 72);
assert.equal(context.minRemaining({ ...provider("codex", 44), windows: [{ remaining: 91 }, { remaining: 44 }] }), 44);
assert.equal(context.minRemaining({ ...provider("codex", 44), windows: { 0: { remaining: 62 }, length: 1 } }), 62);
assert.equal(context.minRemaining(provider("claude", null)), null);
assert.equal(context.minRemaining({ ...provider("codex", 44), windows: [{ remaining: null }] }), null);
assert.equal(context.severity(provider("kimi", 9), 25, 10), "critical");
assert.equal(context.severity(provider("kimi", 20), 25, 10), "warning");
assert.equal(context.severity(provider("kimi", 80), 25, 10), "ok");
assert.equal(context.severity(provider("kimi", null, "error"), 25, 10), "error");
const listLike = { 0: "first", 1: "second", length: 2 };
assert.equal(context.isListLike(listLike), true);
assert.equal(context.isListLike("not a list"), false);
assert.equal(context.isListLike({ length: 1.5 }), false);
assert.equal(context.contains(listLike, "second"), true);
assert.equal(context.contains(listLike, "missing"), false);
assert.equal(JSON.stringify(context.firstItems(listLike, 1)), '["first"]');
assert.equal(JSON.stringify(context.listOrEmpty(null)), "[]");
const mainScreen = { name: "DP-1", model: "Odyssey G80SH", serialNumber: "HNBL500080" };
assert.equal(context.onScreen([], mainScreen), true, "no barScreens shows the chips everywhere");
assert.equal(context.onScreen(null, null), true, "a missing setting shows the chips everywhere");
assert.equal(context.onScreen(["HNBL500080"], mainScreen), true, "a serial number matches");
assert.equal(context.onScreen(["DP-1"], mainScreen), true, "a connector name matches");
assert.equal(context.onScreen({ 0: "Odyssey G80SH", length: 1 }, mainScreen), true, "a model matches, from a list-like setting");
assert.equal(context.onScreen(["HNAX800182"], mainScreen), false, "another screen's serial hides the chips");
assert.equal(context.onScreen([""], { name: "", model: "", serialNumber: "" }), false, "an empty entry matches nothing");
assert.equal(context.onScreen(["DP-1"], null), false, "with no screen yet, a filtered bar stays hidden");
assert.equal(context.onScreen('["HNBL500080"]', mainScreen), true, "the stored JSON string is read");
assert.equal(context.onScreen("[]", mainScreen), true, "the default JSON string shows the chips everywhere");
assert.equal(context.onScreen("not json", mainScreen), true, "an unreadable value falls back to every screen");
assert.equal(context.errorTitle({ id: "claude", name: "Claude Code", errorKind: "expired" }), "Claude Code sign-in expired");
// The backend's own messages (scripts/usage-fetch.py), beside a button that signs in.
for (const [message, left] of [
  ["The Kimi Code sign-in has expired.", ""],
  ["No kiro-cli sign-in was found. Run `kiro-cli login`.", ""],
  ["kiro-cli is not signed in. Run `kiro-cli login`.", ""],
  ["agy is signed out. Run `agy` in a terminal to sign in, then refresh.", ""],
  ["Claude Code's sign-in has ended. Sign in again.", ""],
  ["Muse Code login not found. Run `muse login`.", ""],
  ["Kiro refused kiro-cli's token. Run `kiro-cli login` again.", "Kiro refused kiro-cli's token."],
  ["No Antigravity sign-in was found. Open Antigravity, or sign in with `agy`.", "Open Antigravity, or sign in with `agy`."],
  ["The OpenCode account sign-in has expired. Open OpenCode to renew it, or run `opencode auth login opencode` and choose OpenCode account.",
    "Open OpenCode to renew it, or run `opencode auth login opencode` and choose OpenCode account."],
  ["The OpenCode account sign-in has expired, and OpenCode Go rejected the saved key.", "The OpenCode account sign-in has expired, and OpenCode Go rejected the saved key."],
  ["", ""],
]) assert.equal(context.failureReason(message), left, message);
assert.equal(context.errorTitle({ id: "kiro", name: "Kiro", errorKind: "config" }), "Kiro cannot be read");

const providers = [provider("claude", 72), provider("codex", 44), provider("kimi", null, "error")];
const selected = context.selectedProviders(providers, { 0: "codex", 1: "kimi", length: 2 });
assert.equal(selected.length, 2);
assert.equal(selected[0].id, "codex");
assert.equal(context.barProviders(selected).length, 2);
assert.equal(context.selectedProviders(providers, []).length, 0);
assert.equal(providers.length, 3);

// Per-provider bar limits: a valid override wins, a missing or invalid slot inherits the global value.
const barLimitsText = JSON.stringify({ opencode: { top: "monthly", bottom: "weekly" }, codex: { top: "bogus" } });
assert.equal(JSON.stringify(context.barLimitsFor(barLimitsText, "opencode", "session", "none")), '{"top":"monthly","bottom":"weekly"}');
assert.equal(JSON.stringify(context.barLimitsFor(barLimitsText, "codex", "weekly", "none")), '{"top":"weekly","bottom":"none"}');
assert.equal(JSON.stringify(context.barLimitsFor(barLimitsText, "claude", "session", "monthly")), '{"top":"session","bottom":"monthly"}');
assert.equal(JSON.stringify(context.barLimitsFor("not json", "opencode", "auto", "none")), '{"top":"auto","bottom":"none"}');
// A chip shows only its longer window when that window is exhausted; otherwise both stay.
assert.equal(context.blockingWindow("weekly", 40, "monthly", 0), "monthly");
assert.equal(context.blockingWindow("monthly", 0, "weekly", 40), "monthly");
assert.equal(context.blockingWindow("session", 0, "weekly", 0), "weekly");
assert.equal(context.blockingWindow("weekly", 0, "monthly", 40), "");
assert.equal(context.blockingWindow("monthly", 40, "weekly", 0), "");
assert.equal(context.blockingWindow("weekly", 40, "monthly", 0.4), "");
assert.equal(context.blockingWindow("weekly", 40, "monthly", null), "");
assert.equal(context.blockingWindow("auto", 0, "monthly", 0), "");
assert.equal(context.blockingWindow("weekly", 0, "none", null), "");
assert.equal(context.blockingWindow("weekly", 0, "weekly", 0), "");
assert.equal(JSON.stringify(context.parseBarLimits('{"x":{"top":"daily","bottom":"weekly"}}')), '{"x":{"bottom":"weekly"}}');
assert.equal(context.serializeBarLimits(context.parseBarLimits('{"x":{}}')), "{}");
assert.equal(context.setBarLimit('{"opencode":{"top":"monthly"}}', "opencode", "top", "default"), "{}");
const edited = JSON.parse(context.setBarLimit('{"opencode":{"bottom":"weekly"}}', "opencode", "top", "monthly"));
assert.equal(edited.opencode.top, "monthly");
assert.equal(edited.opencode.bottom, "weekly");
assert.equal(context.setBarLimit('{"opencode":{"top":"monthly"}}', "opencode", "top", "daily"), '{"opencode":{"top":"monthly"}}');

// Window rows: an exact window never borrows another window's remaining; the chip fallback does.
const opencode = {
  id: "opencode",
  status: "ok",
  windows: [
    { id: "weekly", label: "Weekly", windowSeconds: 604800, remaining: 40, resetsAt: 1791763200 },
    { id: "monthly", label: "Monthly", windowSeconds: 2592000, remaining: 0, resetsAt: 1792352671 },
  ],
};
assert.equal(context.exactRemainingForWindow(opencode, "weekly"), 40);
assert.equal(context.exactRemainingForWindow(opencode, "session"), null);
assert.equal(context.remainingForWindow(opencode, "session"), 0);
assert.equal(context.windowRowFor(opencode, "weekly", false).resetsAt, 1791763200);
assert.equal(context.windowRowFor(opencode, "auto", false).resetsAt, 1792352671);
assert.equal(context.barProviders([opencode, provider("claude", null)], (p) => (p.id === "opencode" ? "session" : "weekly")).length, 1);

const discovered = [
  { id: "claude", status: "ok", accounts: [{ status: "disabled" }, { status: "ok" }] },
  { id: "codex", status: "error", accounts: { 0: { status: "error", errorKind: "timeout" }, length: 1 } },
  { id: "xai", status: "disabled", accounts: [{ status: "disabled" }] },
  { id: "kimi", status: "error", errorKind: "no_credentials" },
  { id: "gemini", status: "unsupported", accounts: [{ status: "unsupported" }] },
];
assert.equal(JSON.stringify(context.availableProviders(discovered).map(row => row.id)),
  '["claude","codex","gemini"]', "hide unconnected or paused providers, retain active accounts even when quota checks fail");
assert.equal(context.availableProviders(null).length, 0);
assert.equal(discovered.length, 5, "filtering does not change backend discovery");

const accountPool = { ...provider("codex", 90), accounts: [
  { ...provider("codex", 90), accountId: "one", account: "one@example.invalid" },
  { ...provider("codex", 23), accountId: "two", account: "two@example.invalid" },
] };
const recent = [{ id: "codex", status: "ok", accountId: "two", lastUsedAt: 123 }];
let lastAccount = context.lastUsedAccount(accountPool, recent, true);
assert.equal(lastAccount.label, "Account 2");
assert.equal(context.minRemaining(lastAccount.reading), 23, "quota must belong to the last account, not the best account");
assert.equal(lastAccount.lastUsedAt, 123);
assert.equal(context.lastUsedAccount(accountPool, recent, false).label, "two@example.invalid");
assert.equal(context.lastUsedAccount(accountPool, [{ ...recent[0], accountId: "one" }], true).label, "Account 1");
assert.equal(context.lastUsedAccount(accountPool, [], true).reading, null);
assert.equal(context.lastUsedAccount(accountPool, [{ ...recent[0], accountId: "removed" }], true).reading, null);
assert.equal(context.lastUsedAccount(accountPool, [{ ...recent[0], status: "ambiguous" }], true).label, "Multiple accounts");
assert.equal(context.lastUsedAccount({ ...accountPool, accounts: { 0: accountPool.accounts[1], length: 1 } }, recent, true).label, "Account 1");
assert.equal(context.minRemaining(context.lastUsedAccount({ ...accountPool, accounts: [
  { ...accountPool.accounts[1], status: "disabled", windows: [] }
] }, recent, true).reading), null);

const codexWindows = [
  {id: "additional-secondary", label: "Code review · Weekly limit", windowSeconds: 604800},
  {id: "codex-primary", label: "5-hour limit", windowSeconds: 18000},
  {id: "codex-secondary", label: "Weekly limit", windowSeconds: 604800}
];
assert.equal(context.accountWindows({windows: codexWindows}, false).length, 1);
assert.equal(context.accountWindows({windows: codexWindows}, false)[0].id, "codex-secondary");
assert.equal(context.accountWindows({windows: codexWindows}, true).length, 3);
assert.equal(context.accountWindows({windows: [{label: "Monthly limit"}]}, false)[0].label, "Monthly limit");
assert.equal(context.accountWindows({windows: []}, false).length, 0);
assert.equal(context.accountPlanLabel({id: "codex", planType: "pro"}), "Codex Pro · 20×");
assert.equal(context.accountPlanLabel({id: "codex", planType: "prolite"}), "Codex Pro · 5×");
assert.equal(context.accountPlanLabel({id: "codex", plan: "ChatGPT Pro"}), "Codex Pro · 20×");

const resetAccount = { ...provider("codex", 55), accountId: "reset-account", credits: { resetCreditsAvailable: 2 } };
assert.equal(context.accountResetLabel(resetAccount), "2 banked resets");
assert.equal(context.accountResetLabel({ ...resetAccount, credits: { resetCreditsAvailable: 1 } }), "1 banked reset");
assert.equal(context.accountResetLabel({ ...resetAccount, credits: { resetCreditsAvailable: 0 } }), "0 banked resets");
for (const count of [undefined, null, -1, 1.5, true, "2", NaN, Infinity])
  assert.equal(context.accountResetLabel({ ...resetAccount, credits: { resetCreditsAvailable: count } }), "");
assert.equal(context.accountResetLabel({ ...resetAccount, credits: null }), "");
assert.equal(context.accountResetLabel({ ...resetAccount, id: "claude" }), "2 banked resets");
assert.equal(context.accountResetLabel({ ...resetAccount, id: "claude", credits: { resetCreditsAvailable: 0 } }), "",
  "Claude shows its banked resets only while it has one");
assert.equal(context.accountResetLabel({ ...resetAccount, id: "kimi" }), "");
assert.equal(context.accountResetLabel({ ...resetAccount, status: "disabled" }), "");

// Where a banked reset can be applied from: only a Codex account's, through the proxy. Claude's resets come from omp
// and are applied there; this widget sends Claude nothing.
{
  const claude = (credits, extra) => ({ ...provider("claude", 40), credits: { resetCreditsAvailable: 1, ...credits }, ...extra });
  const viaOmp = claude({ resetCreditsUsable: true }, { origin: "omp" });
  assert.equal(context.accountResetShown(viaOmp), true);
  assert.deepEqual([context.accountResetActionable(viaOmp), context.accountResetNote(viaOmp)],
    [false, "Apply in omp: omp usage reset"], "omp keeps that sign-in");
  const joined = claude({ resetCreditsUsable: true }, { origin: "claude", origins: ["claude", "omp"] });
  assert.deepEqual([context.accountResetActionable(joined), context.accountResetNote(joined)],
    [false, "Apply in omp: omp usage reset"], "omp's figures stand in for the status line's, so its resets are omp's");
  const native = claude({ resetCreditsUsable: true });
  assert.deepEqual([context.accountResetActionable(native), context.accountResetNote(native)],
    [false, "Apply in Claude Code."]);
  assert.equal(context.accountResetShown(resetAccount), true, "Codex resets show when read natively too");
  assert.equal(context.accountResetActionable(resetAccount), false, "Codex resets are applied through CLIProxyAPI");
  assert.equal(context.accountResetNote(resetAccount), "Apply through CLIProxyAPI.");
  const throughProxy = { ...resetAccount, proxy: { id: "p-00000001", name: "CLIProxyAPI" } };
  assert.equal(context.accountResetActionable(throughProxy), true);
  assert.equal(context.accountResetActionable({ ...resetAccount, standIn: { id: "p-00000001", name: "CLIProxyAPI" } }), true,
    "a proxy's reading standing in for a failed one is applied through the proxy");
  assert.equal(context.accountResetActionable({ ...throughProxy, origin: "omp" }), false);
  assert.equal(context.accountResetActionable({ ...throughProxy, credits: { resetCreditsAvailable: 0 } }), false);
  assert.equal(context.accountResetActionable({ ...throughProxy, id: "claude" }), false, "the proxy never applies a Claude reset");
  const devbox = { id: "c-00000001", name: "devbox" };
  assert.deepEqual([context.accountResetActionable({ ...throughProxy, computer: devbox }),
    context.accountResetNote({ ...throughProxy, computer: devbox })], [false, "Apply on devbox, where it is signed in."]);
  assert.equal(context.accountResetNote({ ...viaOmp, computer: devbox }), "Apply in omp on devbox: omp usage reset");
  assert.equal(context.creditsHaveFunds(native.credits), false);
  assert.equal(context.creditsHaveFunds({ used: 4, limit: 50, resetCreditsAvailable: 1 }), true);
}

// Claude Code's status line: the setting Settings shows for the user to paste, and what the Claude Code card says.
{
  const { execFileSync } = require("node:child_process");
  const hook = "/home/dev/it's plugins/janitorhead.quotatank/scripts/claude-statusline.py";
  // The words a shell makes of a setting's command, after `python3`.
  const words = (command) => execFileSync("sh", ["-c", "printf '%s\\0' " + command.replace(/^python3 /, "")])
    .toString().split("\0").slice(0, -1);
  const member = (text) => JSON.parse("{" + text + "}").statusLine;
  const absent = { present: false, command: "", added: false, extra: {}, reportedAt: null };
  const whole = JSON.parse(context.claudeStatusLineSetting(absent, hook, false));
  assert.deepEqual(Object.keys(whole), ["statusLine"], "without settings.json the setting is the whole file");
  assert.equal(whole.statusLine.type, "command");
  assert.deepEqual(words(whole.statusLine.command), [hook]);
  const previous = "bash ~/it's/line.sh \"$HOME\" | tr a-z A-Z";
  const chained = member(context.claudeStatusLineSetting({ present: true, command: previous, added: false,
    extra: { padding: 2, refreshInterval: 5, hideVimModeIndicator: true } }, hook, false));
  assert.deepEqual(words(chained.command), [hook, "--", "sh", "-c", previous],
    "the status line already set runs after the hook, exactly as it was");
  assert.deepEqual([chained.padding, chained.refreshInterval, chained.hideVimModeIndicator], [2, 5, true]);
  const remote = member(context.claudeStatusLineSetting({ ...absent, present: true }, hook, true));
  assert.deepEqual(words(remote.command), [process.env.HOME + "/.cache/quotatank/claude-statusline.py",
    "--state-dir", process.env.HOME + "/.cache/quotatank/state"], "another computer runs the copy beside its readers");

  const state = (statusLine, extra) => context.claudeStatusLineState({ ...provider("claude", 40), statusLine, ...extra }, hook);
  assert.equal(context.claudeStatusLineState(provider("claude", 40), hook), null, "no sign-in to report on");
  assert.equal(state({ ...absent, present: true, command: "python3 '" + hook + "'", added: true,
    reportedAt: "2030-01-15T11:18:00Z" }), null, "nothing to say once it reports");
  assert.equal(state({ ...absent, present: true, command: "python3 x/claude-statusline.py", added: true }).text,
    "Waiting for Claude Code: open it and send a message.");
  const missing = state(absent);
  assert.deepEqual([missing.text, missing.tone], ["Not in Claude Code's status line", "off"]);
  assert.equal(missing.hint, "Claude Code reports a subscription's limits only to its status line. Save this as ~/.claude/settings.json.");
  assert.deepEqual(Object.keys(JSON.parse(missing.setting)), ["statusLine"]);
  assert.equal(state({ ...absent, present: true, command: previous }).hint, "Claude Code reports a subscription's limits only to its "
    + "status line. Replace the statusLine in ~/.claude/settings.json with this; your status line keeps running after it.");
  assert.equal(state({ ...absent, present: true }).hint, "Claude Code reports a subscription's limits only to its status line. "
    + "Add this to ~/.claude/settings.json, inside its outer braces.");
  const elsewhere = state({ ...absent, present: true }, { computer: { id: "c-00000001", name: "devbox" } });
  assert.equal(elsewhere.text, "Not in Claude Code's status line on devbox");
  assert.match(elsewhere.hint, /~\/\.claude\/settings\.json on devbox, inside/);
  assert.deepEqual(words(member(elsewhere.setting).command)[0], process.env.HOME + "/.cache/quotatank/claude-statusline.py");
  assert.equal(context.staleReasonText({ errorKind: "idle" }), "Claude Code idle");
}

// The reset badge: usable-now resets on any row; dimmed while the limit they clear is not at the warning threshold.
{
  // Plain copies: the context's objects come from another realm, so deepEqual would compare prototypes.
  const plain = (value) => JSON.parse(JSON.stringify(value));
  const fableWindow = (remaining) => ({ id: "fable-weekly", label: "Fable weekly", remaining });
  const weeklyWindow = (remaining) => ({ id: "weekly", label: "Weekly limit", remaining });
  // Local noon on 9 Mar 2030: the same calendar day in every time zone.
  const fableExpiry = new Date(2030, 2, 9, 12).getTime() / 1000;
  const fableCredits = { resetCreditsAvailable: 2, resetCreditsUsableNow: 1, resetCreditsLater: 1,
    resetCreditsLaterGroups: [{ count: 1, clears: ["Fable weekly"], expiresAt: fableExpiry }],
    resetCreditsUsableExpiresAt: fableExpiry, resetCreditsClears: ["Fable weekly"], resetCreditsUsable: true };
  const fableTooltip = "2 banked resets\n1 usable now · Fable weekly · expires 9 Mar 2030\n1 later · Fable weekly · expires 9 Mar 2030";
  // Claude's resets reach a row only through omp.
  const badgeAccount = (credits, windows, extra) => ({ ...provider("claude", 40), origin: "omp", credits: { ...fableCredits, ...credits }, windows, ...extra });
  // accountResetBadge takes the clock as an argument: the tests pass a fixed time, not the wall clock.
  const badgeNow = 1000000;
  const fable = badgeAccount({}, [fableWindow(88), weeklyWindow(60)]);
  assert.deepEqual(plain(context.accountResetBadge(fable, 25, badgeNow)),
    { label: "1 Fable", tooltip: fableTooltip + "\nApply in omp: omp usage reset", full: false, soon: false, dim: true, actionable: false });
  assert.equal(context.accountResetBadge(badgeAccount({}, [fableWindow(25)]), 25, badgeNow).dim, false, "at the warning threshold: not dimmed");
  assert.equal(context.accountResetBadge(badgeAccount({}, [fableWindow(10)]), 25, badgeNow).dim, false, "critical: not dimmed");
  const claudeFable = { id: "fable-1m-an-intentionally-long-model-label-weekly", label: "Fable 1M - an intentionally long model label weekly", remaining: 88 };
  assert.equal(context.accountResetBadge(badgeAccount({}, [claudeFable]), 25, badgeNow).dim, true, "Claude names the Fable meter after its model, and it is still the Fable weekly limit");
  assert.equal(context.accountResetBadge(badgeAccount({}, []), 25, badgeNow).dim, false, "no measured limit to compare");
  assert.equal(context.accountResetBadge(badgeAccount({ resetCreditsLater: 0, resetCreditsLaterGroups: [], resetCreditsAvailable: 1 }, [fableWindow(88)]), 25, badgeNow).tooltip,
    "1 banked reset\n1 usable now · Fable weekly · expires 9 Mar 2030\nApply in omp: omp usage reset", "no later line when none wait");
  // A full reset usable now and two Fable-only resets waiting: each line names what it clears and when it expires.
  // Local noon on these days: the same calendar day in every time zone.
  const dec10 = new Date(2030, 11, 10, 12).getTime() / 1000;
  const mar9 = new Date(2031, 2, 9, 12).getTime() / 1000;
  const mixed = badgeAccount({ resetCreditsAvailable: 3, resetCreditsLater: 2, resetCreditsClears: ["weekly", "Fable weekly"],
    resetCreditsUsableExpiresAt: dec10, resetCreditsLaterGroups: [{ count: 2, clears: ["Fable weekly"], expiresAt: mar9 }] }, [weeklyWindow(60)]);
  assert.deepEqual(plain(context.accountResetLines(mixed, 1920974400)), ["1 usable now · weekly and Fable weekly · expires 10 Dec",
    "2 later · Fable weekly · expire 9 Mar 2031"]);
  assert.equal(context.accountResetBadge(mixed, 25, 1920974400).label, "1", "a reset that clears more than Fable is not a Fable reset");
  const newYear2030 = 1893499200;
  assert.deepEqual(plain(context.accountResetLines(badgeAccount({ resetCreditsLaterGroups: undefined }, []), newYear2030)),
    ["1 usable now · Fable weekly · expires 9 Mar", "1 later"],
    "a reading without groups (an older reader elsewhere) still counts what waits");
  assert.deepEqual(plain(context.accountResetLines(badgeAccount({ resetCreditsLater: 3 }, []), newYear2030)).slice(1),
    ["1 later · Fable weekly · expires 9 Mar", "2 more later"], "waiting resets the groups miss are still counted");
  assert.deepEqual(plain(context.accountResetLines({ ...provider("codex", 55), credits: { resetCreditsAvailable: 2 } }, 1920974400)), [],
    "Codex has no usable-now split");
  const viaOmp = badgeAccount({}, [fableWindow(88)], { origin: "claude", origins: ["claude", "omp"] });
  assert.deepEqual([context.accountResetBadge(viaOmp, 25, badgeNow).label, context.accountResetBadge(viaOmp, 25, badgeNow).actionable], ["1 Fable", false],
    "a Claude Code row that omp's reading joined shows its badge but applies it in omp");
  // Quickshell hands list values over without Array.isArray(), so the clears must be read by length and index.
  const listLikeClears = { 0: "Fable weekly", length: 1 };
  assert.equal(context.accountResetBadge(badgeAccount({ resetCreditsClears: listLikeClears }, [fableWindow(88)]), 25, badgeNow).label, "1 Fable",
    "list-like clears still name the Fable reset");
  assert.equal(context.accountResetBadge(badgeAccount({ resetCreditsClears: listLikeClears }, [fableWindow(88)]), 25, badgeNow).dim, true,
    "list-like clears still dim the limit they clear");
  // A list-like windows value (Quickshell) must not throw; the clear is still found by index.
  assert.equal(context.accountResetBadge(badgeAccount({}, { 0: fableWindow(88), length: 1 }), 25, badgeNow).label, "1 Fable",
    "list-like windows still name the Fable reset");
  assert.equal(context.accountResetBadge(badgeAccount({}, { 0: fableWindow(88), length: 1 }), 25, badgeNow).dim, true,
    "list-like windows still dim the limit they clear");
  const elsewhere = badgeAccount({}, [fableWindow(88)], { computer: { id: "c-00000001", name: "devbox" } });
  assert.equal(context.accountResetBadge(elsewhere, 25, badgeNow).actionable, false, "another computer's sign-in is not applied here");
  assert.equal(context.accountResetBadge(viaOmp, 25, badgeNow).tooltip, fableTooltip + "\nApply in omp: omp usage reset",
    "a badge that is not applied here says where it is applied");
  assert.equal(context.accountResetBadge(elsewhere, 25, badgeNow).tooltip, fableTooltip + "\nApply in omp on devbox: omp usage reset",
    "another computer's badge names the computer that holds the sign-in");
  assert.equal(context.accountResetBadge(badgeAccount({ resetCreditsUsable: false, resetCreditsReason: "limit" }, [fableWindow(88)]), 25, badgeNow).actionable, false);
  const session = { resetCreditsUsableNow: 1, resetCreditsLater: 0, resetCreditsUsableExpiresAt: fableExpiry,
    resetCreditsClears: ["5-hour"], resetCreditsUsable: true };
  const sessionAccount = (windows) => ({ ...provider("claude", 40), origin: "omp", credits: { resetCreditsAvailable: 1, ...session }, windows });
  assert.deepEqual(plain(context.accountResetBadge(sessionAccount([{ id: "session", label: "5-hour limit", remaining: 80 }]), 25, badgeNow)),
    { label: "1", tooltip: "1 banked reset\n1 usable now · 5-hour · expires 9 Mar 2030\nApply in omp: omp usage reset",
      full: false, soon: false, dim: true, actionable: false });
  const codex = { ...provider("codex", 55), accountId: "reset-account", credits: { resetCreditsAvailable: 2 },
    proxy: { id: "p-00000001", name: "CLIProxyAPI" } };
  const kinds = (account) => plain(context.accountResetKinds(account, badgeNow)).map((k) => [k.name, k.label, k.ready, k.later, k.left, k.soon]);
  const long = (label, id) => ({ id, label, windowSeconds: 604800, remaining: 40 });
  const bothWeeks = [{ id: "session", label: "5-hour limit", windowSeconds: 18000, remaining: 40 }, long("Weekly limit", "weekly"), long("Fable 1M weekly", "fable-weekly")];
  const lasting = (clears, seconds) => badgeAccount({ resetCreditsClears: clears, resetCreditsUsableExpiresAt: badgeNow + seconds,
    resetCreditsLater: 0, resetCreditsLaterGroups: [] }, bothWeeks);
  assert.deepEqual(plain(context.accountResetKinds(badgeAccount({}, bothWeeks), badgeNow)).map((k) => [k.name, k.label, k.ready, k.later]),
    [["Fable only", "F", 1, 1]], "resets of one kind and last day share a row, whether usable now or later");
  assert.deepEqual(kinds(lasting(["weekly", "Fable weekly"], 2 * 86400)), [["Full reset", "", 1, 0, "2 days left", true]],
    "a reset that clears every long limit is full, and its last three days are soon");
  assert.deepEqual(kinds(lasting(["weekly"], 40 * 86400)), [["Weekly only", "7d", 1, 0, "40 days left", false]],
    "a weekly reset that leaves the Fable limit is not full");
  assert.deepEqual(kinds(lasting(["5-hour"], 5 * 3600)), [["5-hour only", "5h", 1, 0, "5h 0m left", true]]);
  assert.deepEqual(kinds(lasting(["5-hour", "Fable weekly"], 86400)), [["5-hour + Fable only", "", 1, 0, "1 day left", true]]);
  const mixedKinds = kinds(badgeAccount({ resetCreditsClears: ["weekly", "Fable weekly"], resetCreditsUsableExpiresAt: badgeNow + 86400 * 9,
    resetCreditsLater: 3 }, bothWeeks));
  assert.deepEqual(mixedKinds.map((k) => k.slice(0, 4)), [["Full reset", "", 1, 0], ["Fable only", "F", 0, 1], ["Reset", "", 0, 2]],
    "waiting resets a reading does not name come last");
  // Two of a kind on one day are ×2, whatever their hour and the order of the names; another day is another row.
  const noonIn = (days) => { const day = new Date(badgeNow * 1000); return new Date(day.getFullYear(), day.getMonth(), day.getDate() + days, 12).getTime() / 1000; };
  const waiting = (...groups) => badgeAccount({ resetCreditsUsableNow: 0, resetCreditsLater: groups.length, resetCreditsAvailable: groups.length,
    resetCreditsUsableExpiresAt: null, resetCreditsLaterGroups: groups.map(([clears, expiresAt]) => ({ count: 1, clears, expiresAt })) }, bothWeeks);
  assert.deepEqual(kinds(waiting([["weekly", "Fable weekly"], noonIn(5) + 60], [["Fable weekly", "weekly"], noonIn(5)], [["weekly", "Fable weekly"], noonIn(9)]))
    .map((k) => k.slice(0, 4)), [["Full reset", "", 0, 2], ["Full reset", "", 0, 1]]);
  // A reset that expired since the reading is gone: no coin, no badge.
  const expired = lasting(["weekly", "Fable weekly"], -60);
  assert.deepEqual(kinds(expired), []);
  assert.equal(context.accountResetBadge(expired, 25, badgeNow), null);
  const ompCodex = { ...provider("codex", 55), origin: "omp", credits: { resetCreditsAvailable: 2, resetCreditsUsableNow: 0, resetCreditsLater: 2 } };
  assert.equal(context.accountResetBadge(ompCodex, 25, badgeNow), null, "Codex resets that only wait show no badge, as Claude's");
  const lastDay = context.accountResetBadge(lasting(["weekly", "Fable weekly"], 86400), 25, badgeNow);
  assert.deepEqual([lastDay.full, lastDay.soon, lastDay.dim], [true, true, false], "the row's coin tells a full reset, and its last days are never dimmed");
  assert.deepEqual(kinds(codex), [["Reset", "", 2, 0, "", false]], "Codex does not say what a reset clears nor when it expires");
  assert.deepEqual(kinds({ ...codex, credits: { resetCreditsAvailable: 0 } }), [], "no reset, no coin");
  assert.deepEqual(kinds({ ...codex, status: "error" }), [], "a failed reading shows none");
  assert.deepEqual(plain(context.accountResetBadge(codex, 25, badgeNow)), { label: "2", tooltip: "2 banked resets", full: false, soon: false, dim: false, actionable: true },
    "Codex has no usable-now split: its count shows");
  assert.deepEqual(plain(context.accountResetBadge(resetAccount, 25, badgeNow)),
    { label: "2", tooltip: "2 banked resets\nApply through CLIProxyAPI.", full: false, soon: false, dim: false, actionable: false },
    "a native Codex row shows its count; CLIProxyAPI applies it");
  assert.equal(context.accountResetBadge(badgeAccount({ resetCreditsUsableNow: 0 }, []), 25, badgeNow), null, "later resets alone show no badge");
  assert.equal(context.accountResetBadge({ ...codex, credits: { resetCreditsAvailable: 0 } }, 25, badgeNow), null);
  assert.equal(context.accountResetBadge({ ...codex, status: "disabled" }, 25, badgeNow), null);
  assert.equal(context.accountResetBadge({ ...provider("kimi", 40), credits: { resetCreditsAvailable: 1 } }, 25, badgeNow), null);
  assert.equal(context.accountResetBadge({ ...codex, credits: null }, 25, badgeNow), null);
}

const customRows = [{model: " vendor/Model[1m] ", inputCostPerMillionTokens: "2",
  outputCostPerMillionTokens: "8", cacheReadCostPerMillionTokens: "0", cacheWriteCostPerMillionTokens: ""}];
const customJson = context.encodeCostPrices(customRows);
assert.deepEqual(JSON.parse(customJson), {"vendor/Model[1m]": {
  inputCostPerMillionTokens: 2, outputCostPerMillionTokens: 8, cacheReadCostPerMillionTokens: 0}});
assert.equal(context.encodeCostPrices(context.decodeCostPrices(customJson)), customJson);
assert.equal(context.encodeCostPrices([]), "{}");
for (const value of ["", "-1", "Infinity", "NaN", "0x10", "true", "1e10"])
  assert.throws(() => context.encodeCostPrices([{...customRows[0], inputCostPerMillionTokens: value}]));
assert.throws(() => context.encodeCostPrices([customRows[0], customRows[0]]));
assert.throws(() => context.encodeCostPrices([{...customRows[0], model: "<unattributed>"}]));
for (const raw of ["null", "[]", "{", '{"x":{"inputCostPerMillionTokens":true,"outputCostPerMillionTokens":2}}',
  '{"x":{"inputCostPerMillionTokens":2}}', '{"x":{"inputCostPerMillionTokens":2,"outputCostPerMillionTokens":2,"extra":2}}'])
  assert.throws(() => context.decodeCostPrices(raw));
const specialId = context.encodeCostPrices([{...customRows[0], model: "__proto__"}]);
assert.ok(Object.prototype.hasOwnProperty.call(JSON.parse(specialId), "__proto__"));
console.log("Custom cost price validation: passed");

// The shared live-connection registry (omp-live.py): one object per key, stopped by its last consumer.
let created = 0, stopped = 0;
const factory = { createObject(parent) { assert.equal(parent,null); created++; return {
  stop() { stopped++; }
}; } };
assert.equal(context.acquireLive('test', factory, {}), context.acquireLive('test', factory, {}));
assert.equal(created,1);
context.releaseLive('test'); assert.equal(stopped,0);
context.releaseLive('test'); assert.equal(stopped,1);

// Threshold notifications across bars: only the oldest panel still alive notifies, against one shared record, so a
// takeover neither repeats nor loses a crossing.
const weeklyLevel = (severity) => [{ key: "claude|weekly", severity, title: "Claude · Weekly limit" }];
const leftBar = context.claimLimitNotifier();
const middleBar = context.claimLimitNotifier();
const rightBar = context.claimLimitNotifier();
assert.equal(context.notifierCrossings(leftBar, weeklyLevel("ok")).length, 0, "the first check only seeds");
assert.equal(context.notifierCrossings(middleBar, weeklyLevel("warning")).length, 0, "a bar that is not the oldest stays silent");
context.releaseLimitNotifier(middleBar);
context.releaseLimitNotifier(leftBar);
context.releaseLimitNotifier(leftBar); // a second release changes nothing
assert.equal(context.notifierCrossings(rightBar, weeklyLevel("warning")).length, 1,
  "the next bar takes over and sends the crossing the old one had not seen yet");
const newBar = context.claimLimitNotifier();
context.releaseLimitNotifier(rightBar);
assert.equal(context.notifierCrossings(newBar, weeklyLevel("warning")).length, 0, "a takeover does not repeat a crossing already sent");
assert.equal(context.notifierCrossings(newBar, weeklyLevel("critical")).length, 1, "and sends the next one");
context.releaseLimitNotifier(newBar);
// The menu bar limit setting: which window supplies the percentage, the
// fallbacks, and the spellings shared with the AI usage widget.
const windowed = (windows) => ({ id: "opencode", name: "OpenCode Go", status: "ok", windows });
const opencodeWindows = windowed([
  { id: "session", label: "5-hour limit", remaining: 100, windowSeconds: 18000 },
  { id: "weekly", label: "Weekly limit", remaining: 60, windowSeconds: 604800 },
  { id: "monthly", label: "Monthly limit", remaining: 80, windowSeconds: 2592000 },
]);
assert.equal(context.remainingForWindow(opencodeWindows, "auto"), 60, "auto keeps the most restrictive window");
assert.equal(context.remainingForWindow(opencodeWindows, "session"), 100);
assert.equal(context.remainingForWindow(opencodeWindows, "5h"), 100, "the AI usage widget spellings resolve");
assert.equal(context.remainingForWindow(opencodeWindows, "7D"), 60);
assert.equal(context.remainingForWindow(opencodeWindows, "30d"), 80);
assert.equal(context.remainingForWindow(opencodeWindows, "nonsense"), 60, "an unknown value falls back to the most restrictive window");
const weeklyOnly = windowed([{ id: "weekly", label: "Weekly limit", remaining: 42, windowSeconds: 604800 }]);
assert.equal(context.remainingForWindow(weeklyOnly, "monthly"), 42, "a missing window keeps a bar percentage");
const undated = windowed([{ id: "monthly", label: "Monthly", remaining: 25 }]);
assert.equal(context.remainingForWindow(undated, "monthly"), 25, "windows without a duration match by id or label");
assert.equal(context.remainingForWindow({ ...opencodeWindows, status: "error" }, "weekly"), null);
assert.equal(context.severity(opencodeWindows, 25, 10, 80), "ok");
assert.equal(context.severity(opencodeWindows, 25, 10, 9), "critical");
assert.equal(context.barProviders([opencodeWindows, weeklyOnly], "weekly").length, 2);
assert.equal(context.barProviders([{ ...opencodeWindows, status: "error" }], "weekly").length, 1);
assert.equal(context.windowShortLabel("session"), "5h");
assert.equal(context.windowShortLabel("7D"), "7d");
assert.equal(context.windowShortLabel("monthly"), "30d");
const noSession = windowed([
  { id: "weekly", label: "Weekly limit", remaining: 64, windowSeconds: 604800 },
  { id: "monthly", label: "Monthly limit", remaining: 58, windowSeconds: 2592000 },
]);
assert.equal(context.barTagFor(noSession, "session", true), "30d", "a fallback figure is tagged with its own period, not the chosen one");
assert.equal(context.barTagFor(noSession, "weekly", true), "7d");
assert.equal(context.barTagFor(noSession, "auto", true), "30d", "most constrained names the period of the limit it picked");
assert.equal(context.barTagFor(windowed([{ id: "quota", label: "Quota", remaining: 30 }]), "auto", true), "", "an unknown period gets no tag");
assert.equal(context.barTagFor(windowed([{ id: "quota", label: "Quota", remaining: 30 }]), "session", true), "", "an unknown fallback period gets no tag");
assert.equal(context.barTagFor({ ...noSession, status: "error" }, "weekly", false), "7d");
const failedNoWindows = { id: "codex", status: "error", errorKind: "rate_limited", windows: [] };
const failedBar = context.barProviders([failedNoWindows, provider("claude", null)], "weekly");
assert.equal(failedBar.length, 1);
assert.equal(failedBar[0].id, "codex");
assert.equal(context.errorReasonLabel("rate_limited"), "rate limited");
assert.equal(context.errorReasonLabel("expired"), "sign in");
assert.equal(context.errorReasonLabel("no_credentials"), "sign in");
assert.equal(context.errorReasonLabel("timeout"), "timeout");
assert.equal(context.errorReasonLabel("network"), "offline");
assert.equal(context.errorReasonLabel("malformed"), "bad data");
assert.equal(context.errorReasonLabel("http"), "error");
assert.equal(context.errorReasonLabel("constructor"), "error");
assert.equal(context.errorReasonLabel(undefined), "error");
assert.equal(context.errorNeedsSignIn("expired"), true);
assert.equal(context.errorNeedsSignIn("no_credentials"), true);
assert.equal(context.errorNeedsSignIn("rate_limited"), false);
assert.equal(context.windowShortLabel("auto"), "", "auto has no single period to tag");

// Second stacked bar limit: strict lookup, no fallback to the most restrictive window.
assert.equal(context.normalizeSecondaryBarWindow(""), "none");
assert.equal(context.normalizeSecondaryBarWindow("none"), "none");
assert.equal(context.normalizeSecondaryBarWindow("auto"), "none", "auto is not a valid second limit");
assert.equal(context.normalizeSecondaryBarWindow("7D"), "weekly");
assert.equal(context.normalizeSecondaryBarWindow("nonsense"), "none");
assert.equal(context.exactRemainingForWindow(weeklyOnly, "weekly"), 42);
assert.equal(context.exactRemainingForWindow(weeklyOnly, "monthly"), null, "an unreported window gets no fallback");
assert.equal(context.exactRemainingForWindow(weeklyOnly, "auto"), null);
assert.equal(context.exactRemainingForWindow({ ...weeklyOnly, status: "error" }, "weekly"), null);
assert.equal(context.exactRemainingForWindow(opencodeWindows, "monthly"), 80);
assert.equal(context.remainingForWindow(weeklyOnly, "monthly"), 42, "the primary bar keeps its fallback");
assert.equal(context.usedFromRemaining(30), 70);
assert.equal(context.usedFromRemaining(null), null);

// Shared number formatting.
assert.equal(context.formatTokens(8166), "8.17K");
assert.equal(context.formatTokens(0), "0");
assert.equal(context.formatTokens(null), "0");
assert.equal(context.formatTokens(2_500_000), "2.50M");
assert.equal(context.formatUsd(0.00122625), "$0.0012");
assert.equal(context.formatUsd(12.345), "$12.35");
assert.equal(context.formatUsd(null), "—");

// Used versus remaining: both sides of one allowance, and the label that goes
// with each. Provider dashboards show usage, so that is the default.
const halfUsed = { id: "opencode", name: "OpenCode Go", status: "ok",
  windows: [{ id: "weekly", label: "Weekly limit", used: 41.6, remaining: 58.4, windowSeconds: 604800 }] };
assert.equal(context.windowUsed(halfUsed.windows[0]), 41.6);
assert.equal(context.windowRemaining(halfUsed.windows[0]), 58.4);
assert.equal(context.usedForWindow(halfUsed, "weekly"), 41.6);
assert.equal(context.usedForWindow(halfUsed, "auto"), 41.6, "auto still resolves to the most restrictive window");
assert.equal(context.quotaText(null, "Used"), "");
const onlyRemaining = { id: "x", status: "ok", windows: [{ id: "w", label: "Weekly", remaining: 30 }] };
assert.equal(context.windowUsed(onlyRemaining.windows[0]), 70, "a window reporting one side still yields the other");
assert.equal(context.windowRemaining({ used: 12.5 }), 87.5);
assert.equal(context.windowUsed(null), null);

assert.equal(context.formatPercent(41.6), "41.6", "one decimal survives");
assert.equal(context.formatPercent(4), "4", "an integer keeps no invented decimal");
assert.equal(context.formatPercent(20.75), "20.8", "rounds to one decimal");
assert.equal(context.formatPercent(null), "");

// Alert thresholds are stored as % left. Used mode shows and enters them as % used, so 25 left is 75 used.
assert.equal(context.thresholdInMode(25, "Remaining"), 25);
assert.equal(context.thresholdInMode(25, "Used"), 75);
assert.equal(context.thresholdToLeft(75, "Used"), 25);
assert.equal(context.thresholdToLeft(25, "Remaining"), 25);
assert.equal(context.thresholdInMode(context.thresholdToLeft(37, "Used"), "Used"), 37, "a value entered in Used mode round-trips");
assert.equal(context.thresholdToLeft(150, "Remaining"), 100, "entries clamp to the 0-100 scale");
// Entry bounds in the shown unit: stored 1-100 left is 0-99 used.
assert.equal(JSON.stringify(context.thresholdBounds(1, 100, "Used")), "[0,99]");
assert.equal(JSON.stringify(context.thresholdBounds(1, 100, "Remaining")), "[1,100]");
assert.equal(JSON.stringify(context.thresholdBounds(0, 100, "Used")), "[0,100]");
// Alerts report the figure in the chosen mode; severity still gates on what is left.
assert.equal(context.alertFigure(20, "Remaining"), 20);
assert.equal(context.alertFigure(20, "Used"), 80);
assert.equal(context.alertFigure(null, "Used"), null);
assert.ok(context.alertText("warning", 20, "Used").includes("80"), "a Used alert names usage");
assert.ok(!context.alertText("warning", 20, "Used").includes("20"), "a Used alert never names the left figure");
assert.ok(context.alertText("critical", 5, "Remaining").includes("5"), "a Remaining alert names what is left");
assert.equal(context.notificationBody('Running low: 3 <img src="http://127.0.0.1:9/x"> & <b>more</b> left'),
  "Running low: 3 &lt;img src=\"http://127.0.0.1:9/x\"&gt; &amp; &lt;b&gt;more&lt;/b&gt; left",
  "a notification body's markup reaches the server escaped, ampersands first");
assert.equal(context.notificationBody("&lt;"), "&amp;lt;", "an entity in provider text stays the characters it was");
{
  const crossing = (severity, name) => ({ severity, title: name, remaining: severity === "critical" ? 4 : 18, mode: "Remaining" });
  const swings = ["warning", "critical", "warning", "critical", "critical", "warning"].map((severity, i) => crossing(severity, "Window " + i));
  const sent = context.limitNotifications(swings);
  assert.equal(sent.length, context.MAX_LIMIT_NOTIFICATIONS + 1, "a flood of crossings is a few notifications and a count");
  assert.deepEqual(sent.slice(0, 3).map((n) => [n.title, n.critical]), [["Window 1", true], ["Window 3", true], ["Window 4", true]],
    "the worst crossings are the ones shown");
  assert.equal(sent[3].body, "3 more limits crossed a threshold.");
  assert.equal(context.limitNotifications(swings.slice(0, 3)).length, 3, "up to the cap, every crossing has its own");
}

// Pace: the tick is elapsed time; the projection follows the recent rate for short limits and the
// window's average blended with the last day for weekly and monthly ones.
// `NOW` is injected so results are fixed. Samples are [epoch, used] pairs, each holding until the next.
const NOW = 1000000;
const HOUR = 3600;
const DAY = 24 * HOUR;
const WEEK = 604800;
const SESSION = 5 * HOUR;
const weekStart = NOW - WEEK / 2; // a weekly window, half elapsed
const sessionStart = NOW - SESSION / 2; // a 5-hour window, half elapsed
const weekly = (used, samples, untilReset = WEEK / 2) =>
  ({ used, windowSeconds: WEEK, resetsAt: NOW + untilReset, samples });
const session = (used, samples) => ({ used, windowSeconds: SESSION, resetsAt: NOW + SESSION / 2, samples });
// Samples every `step` seconds from `from` through `to`, all holding `used`.
const holding = (from, to, used, step = 900) => {
  const rows = [];
  for (let t = from; t <= to; t += step) rows.push([t, used]);
  return rows;
};
// Samples rising linearly from 0 at `from` to `endUsed` at `to`.
const linear = (from, to, endUsed, step = 900) => {
  const rows = [];
  for (let t = from; t <= to; t += step) rows.push([t, endUsed * (t - from) / (to - from)]);
  return rows;
};

assert.equal(context.paceForWindow(null, NOW), null);
assert.equal(context.paceForWindow({ used: 10, resetsAt: NOW + 500, samples: [] }, NOW), null, "no windowSeconds, no projection");
assert.equal(context.paceForWindow({ used: 10, windowSeconds: WEEK, resetsAt: null, samples: [] }, NOW), null, "null resetsAt is not zero");
assert.equal(context.paceForWindow({ windowSeconds: WEEK, resetsAt: NOW + 500, samples: [] }, NOW), null, "no usage figure, no projection");
assert.equal(context.paceForWindow(weekly(10, []), null), null, "no clock, no projection");

const remainingOnly = context.paceForWindow({ remaining: 40, windowSeconds: WEEK, resetsAt: NOW + WEEK / 2, samples: [] }, NOW);
assert.equal(remainingOnly.used, 60, "a remaining-only row reads used through windowUsed");

// Unknown usage (null on both sides, e.g. an Antigravity pool without a remaining fraction) stays
// unknown: no figure, no meter, no pace, never the most constrained window, never an alert.
const unknownWindow = { id: "gemini-pro", label: "Gemini Pro · 5-hour limit", used: null, remaining: null,
  resetsAt: NOW + HOUR, windowSeconds: SESSION };
assert.equal(context.windowUsed(unknownWindow), null, "null usage is not 0% used");
assert.equal(context.windowRemaining(unknownWindow), null, "null usage is not 0% left");
assert.equal(context.windowUsed({ used: "" }), null, "an empty value is unknown too");
assert.equal(context.windowUsed({ used: 0, remaining: 100 }), 0, "a real zero stays zero");
assert.equal(context.windowRemaining({ used: null, remaining: 0 }), 0, "a real zero left stays zero");
assert.equal(context.meterFill(unknownWindow, "Used"), null, "no meter fill");
assert.equal(context.meterFill(unknownWindow, "Remaining"), null);
assert.equal(context.paceForWindow(unknownWindow, NOW), null, "no pace without usage");
const partlyKnown = { id: "antigravity", status: "ok", windows: [unknownWindow,
  { id: "claude-weekly", label: "Claude · Weekly limit", used: 30, remaining: 70, windowSeconds: WEEK, resetsAt: NOW + DAY }] };
assert.equal(context.minRemaining(partlyKnown), 70, "an unknown window is never the most constrained");
assert.equal(context.exactRemainingForWindow(partlyKnown, "session"), null, "the chosen window has no figure");
assert.equal(context.remainingForWindow(partlyKnown, "session"), 70, "the chip falls back to a known window");
assert.equal(context.severity({ id: "antigravity", status: "ok", windows: [unknownWindow] }, 25, 10), "none", "no alert from unknown usage");
assert.equal(context.usedUpLongWindow({ id: "antigravity", status: "ok", windows: [{ ...unknownWindow, windowSeconds: WEEK }] }), null);
const exportedUnknown = context.exportWindows([unknownWindow], NOW)[0];
assert.equal(exportedUnknown.used, null);
assert.equal(exportedUnknown.remaining, null);
assert.equal(exportedUnknown.pace, null);

// A monthly window that reports its real calendar period (28 to 31 days) is still monthly.
for (const days of [28, 30, 31])
  assert.equal(context.windowMatches({ windowSeconds: days * DAY }, "monthly"), true, days + "-day month");
assert.equal(context.windowMatches({ windowSeconds: 27 * DAY }, "monthly"), false);
assert.equal(context.windowMatches({ windowSeconds: 32 * DAY }, "monthly"), false);
assert.equal(context.windowMatches({ windowSeconds: 31 * DAY }, "weekly"), false);
assert.equal(context.rowPeriodTag({ windowSeconds: 31 * DAY }), "30d");
assert.equal(context.exactRemainingForWindow({ id: "ollama", status: "ok",
  windows: [{ id: "monthly", label: "Monthly limit", windowSeconds: 2678400, remaining: 55 }] }, "monthly"), 55,
  "the Monthly menu bar choice finds a 31-day month");

const early = context.paceForWindow(weekly(30, [[NOW - 60, 30]], WEEK - 1000), NOW);
assert.equal(early.known, false, "under 2% elapsed there is no pace");
assert.equal(context.paceStatusText(early), "Pace starts after 2% of the window");

const unused = context.paceForWindow(weekly(0, holding(weekStart, NOW, 0)), NOW);
assert.equal(unused.state, "no-usage");
assert.equal(unused.runsOut, false);
assert.equal(context.paceText(unused), "");
assert.equal(context.paceTickText(unused), "", "no usage, no tick");
assert.equal(context.paceStatusText(unused), "No usage yet");

// Weekly limits: the window's average blended with the last day.
const noHistory = context.paceForWindow({ used: 60, windowSeconds: WEEK, resetsAt: NOW + WEEK / 2 }, NOW);
assert.equal(noHistory.method, "average");
assert.equal(noHistory.state, "projecting", "a weekly limit projects from its own average, even on the first refresh");
assert.equal(noHistory.runsOut, true, "60% used halfway through the week runs out before reset at that average");

// Used early, then quiet for three days: the quiet last day halves the rate, so it lasts.
const quietSince = NOW - 3 * DAY;
const dormant = context.paceForWindow(weekly(60, [
  ...linear(weekStart, quietSince, 60),
  ...holding(quietSince + 900, NOW, 60),
]), NOW);
assert.equal(dormant.state, "projecting");
assert.equal(dormant.runsOut, false, "a quiet last day pulls a heavy start back under the reset");

// One busy hour in a calm week does not predict a weekly run-out.
const busyHour = context.paceForWindow(weekly(20, [
  ...holding(weekStart, NOW - HOUR, 10),
  [NOW - 2700, 12.5], [NOW - 1800, 15], [NOW - 900, 17.5], [NOW, 20],
]), NOW);
assert.equal(busyHour.state, "projecting");
assert.equal(busyHour.runsOut, false, "a single burst is not a weekly trend");

// A heavy, steady week does run out, and the badge agrees: ahead of pace.
const heavy = context.paceForWindow(weekly(70, linear(weekStart, NOW, 70)), NOW);
assert.equal(heavy.runsOut, true);
assert.ok(heavy.etaSeconds > DAY && heavy.etaSeconds < 2 * DAY, "70% in 3.5 days leaves about a day and a half");
assert.ok(context.paceBadgeText(heavy).endsWith("ahead"));
assert.ok(context.paceTickText(heavy).includes("At this window's pace: runs out in"));

// A steady burn that empties the window exactly at reset is not a run-out.
const steady = context.paceForWindow(weekly(40, linear(weekStart, NOW, 40)), NOW);
assert.equal(steady.state, "projecting");
assert.equal(steady.runsOut, false, "a steady burn that lasts until reset is not a run-out");

// The first day of a week averages over a whole day, so an early session does not alarm.
const firstHours = context.paceForWindow(weekly(8, [], WEEK - 4 * HOUR), NOW);
assert.equal(firstHours.runsOut, false, "8% in the first four hours is a day's use, not a run-out");

// A banked reset applied mid-window empties the limit and leaves its reset date: use counts from `usedSince`, the last
// reading before it.
{
  const at = (hours) => NOW - hours * HOUR;
  const half = (hours) => ({ ...weekly(48, [...linear(weekStart, at(hours + 0.25), 100), ...linear(at(hours), NOW, 48)]),
    usedSince: at(hours + 0.25) });
  const applied = context.paceForWindow(half(25), NOW);
  assert.equal(applied.runsOut, true, "48% in the 25 hours since the reset is not a week's calm pace");
  assert.ok(Math.abs(applied.etaSeconds - 52 / 48 * 25 * HOUR) < HOUR, "at that rate the rest lasts about 27 hours");
  assert.ok(Math.abs(applied.expected - 100 * 25 / (25 + 84)) < 0.5, "even use is from the reset to the end of the window");
  const calm = context.paceForWindow(half(80), NOW);
  assert.equal(calm.runsOut, false, "the same 48% spread since the reset lasts");
  assert.equal(context.paceForWindow(half(1), NOW).state, "starting", "right after it, the limit is as good as new");
  const fell = weekly(20, [...holding(weekStart, at(30), 60), ...holding(at(29.75), NOW, 20)]);
  assert.equal(context.paceForWindow(fell, NOW).expected, 50, "a fall the backend does not call a reset keeps the window's start");
  assert.equal(context.limitStart({ ...weekly(5, []), usedSince: weekStart - HOUR }), weekStart, "a reset before the window is not its start");
  assert.equal(context.firstCrossing(half(25), 20) > at(25), true, "20% was passed after the reset, not in the use before it");
}

// Five-hour limits: the recent rate of the window's own samples.
const burst = context.paceForWindow(session(50, [
  ...holding(sessionStart, NOW - HOUR, 10, 300),
  [NOW - 2700, 20], [NOW - 1800, 30], [NOW - 900, 40], [NOW, 50],
]), NOW);
assert.equal(burst.method, "recent");
assert.equal(burst.state, "projecting");
assert.equal(burst.runsOut, true, "a session follows its recent rate");
assert.ok(burst.etaSeconds > 0 && burst.etaSeconds < SESSION / 2);
assert.equal(context.paceStatusText(burst), context.paceText(burst), "a drawn tick reports the same line as paceText");
assert.ok(context.paceTickText(burst).includes("At your recent rate: runs out in"));

// The meter, tick, and pace tooltip follow the chosen side; the ahead/behind verdict is the same on either side.
assert.equal(context.meterFill({ used: 20 }, "Used"), 0.2);
assert.equal(context.meterFill({ used: 20 }, "Remaining"), 0.8);
assert.equal(context.meterFill({ remaining: 80 }, "Used"), 0.2, "a remaining-only row fills the used side too");
assert.equal(context.meterFill(null, "Remaining"), null);
assert.equal(context.meterMark(burst, "Used"), burst.expected / 100);
assert.equal(context.meterMark(burst, "Remaining"), (100 - burst.expected) / 100);
assert.equal(context.meterMark(null, "Remaining"), -1, "no pace, no tick on either side");
assert.ok(context.paceTickText(burst, "Remaining").startsWith("Left 50%"), "the tooltip names the side it shows");
assert.ok(context.paceText(burst, "Remaining").endsWith("% left"), "the expected share names its side");
assert.equal(context.paceText(burst, "Used").endsWith("% left"), false);

// A session that has gone quiet is idle: tick, no projection.
const quietSession = context.paceForWindow(session(30, [
  ...linear(sessionStart, NOW - 75 * 60, 30, 300),
  ...holding(NOW - 70 * 60, NOW, 30, 300),
]), NOW);
assert.equal(quietSession.state, "idle");
assert.equal(quietSession.runsOut, false);
assert.equal(context.paceShowsMark(quietSession), true, "an idle window keeps its tick");
assert.ok(context.paceText(quietSession).startsWith("Idle "));

// Too little observed time: the tick and badge stay (they need only the clock); the projection waits.
const fresh = context.paceForWindow(session(20, [[NOW - 300, 20], [NOW, 20]]), NOW);
assert.equal(fresh.state, "collecting");
assert.equal(context.paceShowsMark(fresh), true, "collecting keeps the tick and the ahead/behind badge");
assert.ok(context.paceText(fresh).startsWith("Collecting data · pace "));
assert.ok(context.paceTickText(fresh).includes("Collecting samples"));

// A gap longer than an hour is unobserved: the rise across it is neither a rate nor idle time.
const gapped = context.paceForWindow(session(20, [[NOW - 4000, 10], [NOW - 100, 20]]), NOW);
assert.equal(gapped.state, "collecting");
assert.equal(gapped.observedSeconds, 100);

// Newest sample older than an hour: stale, not idle. The tick stays; no projection is trusted.
const silent = context.paceForWindow(session(60, holding(sessionStart, NOW - 2 * HOUR, 60, 300)), NOW);
assert.equal(silent.state, "stale");
assert.equal(context.paceShowsMark(silent), true);
assert.ok(context.paceText(silent).startsWith("No recent data · pace "));

// Usage recorded before the window started is not a rise inside it.
const previous = context.paceForWindow(session(5, [[sessionStart - HOUR, 90], ...holding(sessionStart, NOW, 5, 300)]), NOW);
assert.equal(previous.state, "idle", "the earlier window's 90% does not start a burn");
assert.equal(previous.runsOut, false);

// Quickshell can hand over lists with length and index access that fail Array.isArray(). They must read
// exactly like plain arrays; a sample list that looks empty to the reader would show "No recent data".
const asArrayLike = (items) => Object.assign({ length: items.length }, items);
const steadySamples = linear(sessionStart, NOW, 40, 300);
const listSamples = asArrayLike(steadySamples.map(asArrayLike));
assert.equal(Array.isArray(listSamples), false);
assert.equal(Array.isArray(listSamples[0]), false);
const plainBurn = context.recentBurn(steadySamples, 40, NOW, sessionStart);
const listBurn = context.recentBurn(listSamples, 40, NOW, sessionStart);
assert.notEqual(listBurn, null, "array-like samples are read, not treated as missing");
assert.ok(listBurn.percentPerSecond > 0, "array-like samples carry the same burn");
assert.deepEqual(listBurn, plainBurn);
const listPace = context.paceForWindow(session(40, listSamples), NOW);
assert.equal(listPace.state, "projecting", "array-like samples project a run-out or a steady burn");
assert.deepEqual(listPace, context.paceForWindow(session(40, steadySamples), NOW));
const weeklyList = context.paceForWindow(weekly(40, asArrayLike(linear(weekStart, NOW, 40).map(asArrayLike))), NOW);
assert.deepEqual(weeklyList, context.paceForWindow(weekly(40, linear(weekStart, NOW, 40)), NOW), "the last-day rate reads array-like samples too");

const exhausted = context.paceForWindow(weekly(140, holding(weekStart, NOW, 100)), NOW);
assert.equal(exhausted.used, 100, "used clamps before projecting");
assert.equal(exhausted.state, "exhausted");
assert.equal(context.paceText(exhausted), "Limit reached");
assert.equal(context.paceShowsMark(exhausted), false, "an exhausted window has no tick");

assert.equal(context.paceText(null), "");
const kimiOrder = context.orderedWindows([
  { id: "weekly", windowSeconds: 604800 },
  { id: "extra" },
  { id: "session", windowSeconds: 18000 },
  { id: "opus", windowSeconds: 604800 },
]).map((row) => row.id).join(",");
assert.equal(kimiOrder, "session,weekly,opus,extra", "shortest window first; ties and untimed rows keep their order");
assert.equal(context.paceShowsMark(unused), false);

assert.equal(context.formatDuration(0), "0m");
assert.equal(context.formatDuration(40), "<1m");
assert.equal(context.formatDuration(41 * 60), "41m");
assert.equal(context.formatDuration(2 * 3600 + 5 * 60), "2h 5m");
assert.equal(context.formatDuration(3 * 86400 + 4 * 3600), "3d 4h");
assert.equal(context.formatDuration(null), "");
assert.equal(context.formatDuration(3600 + 11 * 60 + 59), "1h 11m", "whole minutes left, as the reset line counts them");

// Secondary text is less prominent than the main text and still reads, on dark and light themes alike.
{
  const color = (hex) => ({ r: parseInt(hex.slice(0, 2), 16) / 255, g: parseInt(hex.slice(2, 4), 16) / 255, b: parseInt(hex.slice(4), 16) / 255 });
  const luminance = (c) => [c.r, c.g, c.b].map((v) => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const contrast = (a, b) => { const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };
  for (const [name, text, surface] of [["tokyo-night", "a9b1d6", "1a1b26"], ["gruvbox", "d4be98", "282828"],
    ["catppuccin-latte", "4c4f69", "eff1f5"], ["white", "000000", "ffffff"]]) {
    const quiet = contrast(context.quiet(color(text), color(surface)), color(surface));
    assert.ok(quiet >= 4.5 && quiet < contrast(color(text), color(surface)), name + ": " + quiet);
  }
  assert.deepEqual(context.quiet(color("777777"), color("ffffff")), color("777777"), "a text that barely reads is left as it is");
}

// Threshold crossings: notify only on a move to a worse severity, seed silently on first sight.
const reading = (key, severity) => ({ key, severity });
const step = (previous, readings) => context.severityCrossings(previous, readings);

const seeded = step({}, [reading("codex|weekly", "ok")]);
assert.equal(seeded.crossings.length, 0, "first sighting seeds silently");
assert.equal(seeded.state["codex|weekly"], "ok");

const warned = step(seeded.state, [reading("codex|weekly", "warning")]);
assert.equal(warned.crossings.length, 1, "ok to warning notifies");
assert.equal(warned.crossings[0].severity, "warning");

const stillWarned = step(warned.state, [reading("codex|weekly", "warning")]);
assert.equal(stillWarned.crossings.length, 0, "staying at warning does not repeat");

const critical = step(stillWarned.state, [reading("codex|weekly", "critical")]);
assert.equal(critical.crossings.length, 1, "warning to critical notifies");

const recovered = step(critical.state, [reading("codex|weekly", "ok")]);
assert.equal(recovered.crossings.length, 0, "recovery never notifies");
assert.equal(recovered.state["codex|weekly"], "ok");

const rearmed = step(recovered.state, [reading("codex|weekly", "warning")]);
assert.equal(rearmed.crossings.length, 1, "a reset re-arms the next crossing");

const jumped = step({ "codex|weekly": "ok" }, [reading("codex|weekly", "critical")]);
assert.equal(jumped.crossings.length, 1, "a jump straight to critical notifies once");

const unknown = step(rearmed.state, [reading("codex|weekly", "none")]);
assert.equal(unknown.crossings.length, 0, "no reading is not a crossing");
assert.equal(unknown.state["codex|weekly"], "warning", "no reading keeps the last known severity");

const dropped = step({ "codex|weekly": "critical" }, []);
assert.equal(Object.keys(dropped.state).length, 0, "a window that disappears is forgotten");
assert.equal(step(dropped.state, [reading("codex|weekly", "critical")]).crossings.length, 0, "a returning window seeds again");

const batch = step({ "codex|weekly": "ok", "claude|session": "ok" },
  [reading("codex|weekly", "warning"), reading("claude|session", "critical")]);
assert.equal(batch.crossings.length, 2, "each window crosses independently in one refresh");

const exported = (hideEmails) => JSON.parse(context.exportSnapshot([{
  id: "codex", name: "Codex", status: "ok",
  windows: [{ label: "weekly", used: 60, remaining: 40, resetsAt: 1080, windowSeconds: 100 }],
  accounts: [{ account: "alice@example.com", windows: [{ label: "weekly", remaining: 40, resetsAt: 1080, windowSeconds: 100 }] }],
}], 1050, hideEmails));
const hidden = exported(true);
assert.equal(hidden.generatedAt, 1050);
assert.equal(hidden.providers[0].accounts[0].label, "Account 1");
assert.equal(exported(undefined).providers[0].accounts[0].label, "Account 1");
assert.equal(exported(false).providers[0].accounts[0].label, "alice@example.com");
const exportedWindow = hidden.providers[0].windows[0];
assert.equal(exportedWindow.used, 60);
assert.equal(exportedWindow.remaining, 40);
assert.equal(exportedWindow.resetsAt, 1080);
assert.equal(exportedWindow.pace.expected, 70);
assert.equal(exportedWindow.pace.state, "stale", "no samples in the export: no projection from the average");
assert.equal(exportedWindow.pace.runsOut, false);
const endedExport = JSON.parse(context.exportSnapshot([{
  id: "kilo", name: "Kilo Code", status: "ok", windows: [], subscription: { ended: true },
  accounts: [{ accountId: "primary", status: "ok", windows: [], subscription: { ended: true } },
    { accountId: "k-0123abcd", status: "ok", windows: [] }],
}], 1050, true));
assert.deepEqual([endedExport.providers[0].subscriptionEnded, endedExport.providers[0].accounts.map((row) => row.subscriptionEnded)],
  [true, [true, false]], "the export says which accounts have ended");
assert.equal(hidden.providers[0].subscriptionEnded, false);

// Bar reset text: a window of at most a day shows a time; longer windows show a date.
assert.equal(context.barResetKind({ id: "session", windowSeconds: 18000 }), "time")
assert.equal(context.barResetKind({ id: "x", windowSeconds: 86400 }), "time")
assert.equal(context.barResetKind({ id: "x", windowSeconds: 86401 }), "date")
assert.equal(context.barResetKind({ id: "weekly", windowSeconds: 604800 }), "date")
assert.equal(context.barResetKind({ id: "monthly", windowSeconds: 2592000 }), "date")
assert.equal(context.barResetKind({ id: "session" }), "time")
assert.equal(context.barResetKind({ id: "weekly" }), "date")
// The chosen format applies only to its kind; unknown stored values fall back to the default.
assert.equal(context.barResetFormat("time", "24h", "DD/MM"), "HH:mm")
assert.equal(context.barResetFormat("time", "12h", "MM/DD"), "h:mm AP")
assert.equal(context.barResetFormat("time", "bogus", "DD/MM"), "HH:mm")
assert.equal(context.barResetFormat("date", "12h", "DD/MM"), "dd/MM")
assert.equal(context.barResetFormat("date", "24h", "MM/DD"), "MM/dd")
assert.equal(context.barResetFormat("date", "24h", "D MMM"), "d MMM")
assert.equal(context.barResetFormat("date", "24h", "constructor"), "dd/MM")
assert.equal(context.normalizeBarResetChoice("date", "12h"), "DD/MM")
assert.equal(context.normalizeBarResetChoice("time", "12h"), "12h")
assert.equal(context.normalizeBarResetChoice("time", undefined), "24h")

// Provider colours: one per provider, all different, and mid-tones a chip can use on dark and on light
// bars (contrast against white and against a dark bar). Unknown ids fall back, including prototype keys.
const luminance = (hex) => {
  const channel = (offset) => {
    const value = parseInt(hex.slice(offset, offset + 2), 16) / 255;
    return value <= 0.03928 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
};
const brandColors = context.LOCAL_PROVIDER_IDS.map((id) => context.providerAccent(id, null));
assert.ok(brandColors.every((color) => /^#[0-9a-f]{6}$/.test(color)), "every provider has a colour");
assert.equal(new Set(brandColors).size, context.LOCAL_PROVIDER_IDS.length, "no two providers share a colour");
for (const id of context.LOCAL_PROVIDER_IDS) {
  const shade = luminance(context.providerAccent(id, null));
  assert.ok(1.05 / (shade + 0.05) >= 1.9 && (shade + 0.05) / (luminance("#16161e") + 0.05) >= 3.4, id + " reads on light and dark bars");
}
assert.equal(context.providerAccent("local-codex", "#ffffff"), "#ffffff")
assert.equal(context.providerAccent("", "#ffffff"), "#ffffff")
assert.equal(context.providerAccent("constructor", "#ffffff"), "#ffffff")

// Money providers (OpenRouter): what can be spent, its alert level, and how long it lasts.
const wallet = (spendable, extra = {}) => ({ id: "openrouter", status: "ok", windows: [],
  credits: { currency: "USD", spendable, remaining: null, ...extra } });
assert.equal(context.spendable(wallet(17.5)), 17.5);
assert.equal(context.spendable(wallet(-2)), 0, "an overdrawn allowance reads as nothing left");
assert.equal(context.spendable(wallet(null)), null, "spend without a balance or limit has no figure");
assert.equal(context.spendable({ id: "codex", credits: { currency: "", remaining: 5 } }), null, "credit counts are not money");
assert.equal(context.barProviders([wallet(4)], "auto").length, 1, "a balance alone earns a chip");
assert.equal(context.barProviders([wallet(null)], "auto").length, 0);
assert.equal(context.moneySeverity(5, 5, 1), "warning", "the warning amount itself warns");
assert.equal(context.moneySeverity(1, 5, 1), "critical");
assert.equal(context.moneySeverity(5.01, 5, 1), "ok");
assert.equal(context.moneySeverity(null, 5, 1), "none");
const wednesdayNoon = Date.UTC(2026, 9, 14, 12) / 1000; // 2.5 days into the UTC week
assert.equal(context.moneyRunway(30, 10, wednesdayNoon), "about 8 days", "$10 over 2.5 days is $4 a day");
assert.equal(context.moneyRunway(100, 5, wednesdayNoon), "about 7 weeks");
assert.equal(context.moneyRunway(1, 10, wednesdayNoon), "less than a day");
assert.equal(context.moneyRunway(30, 0, wednesdayNoon), "", "no spend this week, no runway");
assert.equal(context.moneyRunway(30, 10, Date.UTC(2026, 9, 12, 2) / 1000), "", "too early in the week to project");
assert.equal(context.rowPeriodTag({ windowSeconds: 86400 }), "1d");
assert.equal(context.rowPeriodTag({ windowSeconds: 2592000 }), "30d");
assert.equal(context.rowPeriodTag({ id: "x" }), "");

// Used-up weekly or monthly limits hide a chip on request; short limits refill soon and never do.
const usedUp = (rows) => ({ id: "codex", status: "ok", windows: rows });
assert.equal(context.usedUpLongWindow(usedUp([{ id: "session", remaining: 0, windowSeconds: 18000 }])), null, "a used-up 5-hour limit refills soon");
assert.equal(context.usedUpLongWindow(usedUp([{ id: "weekly", remaining: 0.4, windowSeconds: 604800 }])), null, "a little left is not used up");
assert.equal(context.usedUpLongWindow(usedUp([{ id: "weekly", remaining: 0, windowSeconds: 604800, resetsAt: 9 }])).resetsAt, 9);
assert.equal(context.usedUpLongWindow(usedUp([{ id: "monthly", label: "Monthly limit", remaining: 0 }])).id, "monthly", "an untimed monthly row counts by its name");
assert.equal(context.usedUpLongWindow(usedUp([
  { id: "monthly", remaining: 0, windowSeconds: 2592000, resetsAt: 50 },
  { id: "weekly", remaining: 0, windowSeconds: 604800, resetsAt: 20 },
])).id, "weekly", "the soonest return is reported");
assert.equal(context.usedUpLongWindow({ ...usedUp([{ id: "weekly", remaining: 0, windowSeconds: 604800 }]), status: "error" }), null);

// With several accounts only the used-up ones leave the bar; the provider goes once none is left.
const spentWeek = [{ id: "weekly", remaining: 0, windowSeconds: 604800 }];
const roomyWeek = [{ id: "weekly", remaining: 75, windowSeconds: 604800 }];
const spentAccount = { accountId: "a", status: "ok", windows: spentWeek };
const roomyAccount = { accountId: "b", status: "ok", windows: roomyWeek };
const pair = { id: "claude", status: "ok", windows: spentWeek, accounts: [spentAccount, roomyAccount] };
const trimmed = context.withoutUsedUpAccounts(pair);
assert.deepEqual(trimmed.accounts.map((account) => account.accountId), ["b"], "the used-up lead leaves, the other stays");
assert.equal(trimmed.windows, roomyWeek, "the provider's figures follow the account left");
assert.equal(pair.accounts.length, 2, "the reading itself is untouched");
assert.equal(context.withoutUsedUpAccounts({ ...pair, accounts: [spentAccount, { ...spentAccount, accountId: "c" }] }), null);
const roomyPair = { ...pair, windows: roomyWeek, accounts: [roomyAccount, { ...roomyAccount, accountId: "c" }] };
assert.equal(context.withoutUsedUpAccounts(roomyPair), roomyPair);
assert.equal(context.withoutUsedUpAccounts(usedUp(spentWeek)), null, "a single reading used up still hides");
assert.equal(context.withoutUsedUpAccounts({ ...pair, accounts: [{ ...spentAccount, status: "error" }, spentAccount] }).accounts.length, 1,
  "a failed account is not used up");

// Money follows Show limits as, against whichever allowance binds.
const balanceBound = { id: "openrouter", status: "ok", windows: [],
  credits: { currency: "USD", spendable: 1.58, remaining: 1.58, total: 75, used: 73.42 } };
const usedView = context.moneyView(balanceBound, "Used");
assert.equal(usedView.unit, "used");
assert.equal(usedView.amount.toFixed(2), "73.42");
assert.equal(Math.round(usedView.share), 98);
assert.equal(context.moneyView(balanceBound, "Remaining").amount, 1.58);
const limitBound = { id: "openrouter", status: "ok",
  windows: [{ unit: "usd", remainingAmount: 4, limitAmount: 10, remaining: 40 }],
  credits: { currency: "USD", spendable: 4, remaining: 50, total: 60 } };
assert.equal(context.moneyView(limitBound, "Used").amount, 6, "a key limit holding back spending is the allowance shown");
assert.equal(context.moneyView(limitBound, "Used").total, 10);
assert.equal(context.moneyView(limitBound, "Used").limit, limitBound.windows[0], "and is named, so its meter is drawn once");
assert.equal(context.moneyView(balanceBound, "Used").limit, null);
const unknownSize = { id: "openrouter", status: "ok", windows: [], credits: { currency: "USD", spendable: 4, remaining: null } };
assert.equal(context.moneyView(unknownSize, "Used").unit, "left", "without the allowance's size, used cannot be told");
assert.equal(usedView.text, "$73.42", "the view carries the figure formatted in its currency");
const yuan = { id: "deepseek", status: "ok", windows: [], credits: { currency: "CNY", spendable: 80, remaining: 80, total: null } };
assert.equal(context.spendable(yuan), 80, "a balance in another currency still counts as money");
assert.equal(context.moneyView(yuan, "Used").text, "¥80.00", "DeepSeek balances show in their own currency");
assert.equal(context.moneyCurrency(yuan), "CNY");
assert.equal(context.moneyCurrency({ id: "claude" }), "USD", "providers without money default to dollars");
assert.equal(context.formatMoney(1234.5, "EUR"), "€1,234.50");
assert.equal(context.formatMoney(-0.004, "USD"), "-$0.0040");
assert.equal(context.formatMoney(3, "CHF"), "CHF 3.00", "an unknown currency keeps its code");
assert.equal(context.formatMoney(2345678, "POINTS"), "2.35M points", "a points balance stays short on a chip");
assert.equal(context.formatMoney(850, "CREDITS"), "850 credits");
assert.equal(context.formatMoney(12.5, "credits"), "12.5 credits");
assert.equal(context.formatMoney(-3, "POINTS"), "-3 points");
assert.equal(context.providerShortName({ id: "openrouter", name: "OpenRouter" }), "OpenRouter");
assert.equal(context.providerShortName({ id: "claude", name: "Claude Code" }), "Claude");
assert.equal(context.providerShortName({ id: "gemini-cli", name: "Gemini CLI" }), "Gemini CLI", "proxy providers keep their name");

// Per-provider "Show limits as" overrides follow the global choice unless set.
assert.equal(context.quotaModeFor("{}", "claude", "Used"), "Used");
assert.equal(context.quotaModeFor("{}", "claude", "Remaining"), "Remaining");
const modes = context.setQuotaMode("{}", "claude", "Remaining");
assert.equal(context.quotaModeFor(modes, "claude", "Used"), "Remaining", "an override wins over the global choice");
assert.equal(context.quotaModeFor(modes, "codex", "Used"), "Used", "other providers keep the global choice");
assert.equal(context.setQuotaMode(modes, "claude", "default"), "{}", "default removes the override");
assert.equal(context.setQuotaMode(modes, "claude", "bogus"), modes, "unknown values change nothing");
assert.deepEqual(Object.keys(context.parseQuotaModes('{"claude":"Remaining","kimi":"nope","x":1}')), ["claude"], "only canonical values are kept");
assert.equal(context.quotaModeFor("not json", "claude", "Remaining"), "Remaining", "unreadable overrides fall back to the global choice");
assert.equal(context.quotaModeLabel("Remaining"), "Left");
console.log("Per-provider quota modes: passed");

// Provider order: listed ids first, the rest after in their natural order; moves keep the full list.
const sample = [{ id: "claude" }, { id: "codex" }, { id: "kimi" }, { id: "opencode" }];
assert.equal(context.orderProviders(sample, "[]").map(p => p.id).join(","), "claude,codex,kimi,opencode");
assert.equal(context.orderProviders(sample, '["kimi","claude"]').map(p => p.id).join(","), "kimi,claude,codex,opencode", "unlisted providers follow the listed ones");
assert.equal(context.orderProviders(sample, '["ghost","codex"]').map(p => p.id).join(","), "codex,claude,kimi,opencode", "ids that are not present are ignored");
assert.equal(context.orderProviders(sample, "nope").map(p => p.id).join(","), "claude,codex,kimi,opencode", "unreadable order keeps the natural order");
assert.equal(context.parseProviderOrder('["codex","codex","Bad Id",3]').join(","), "codex", "duplicates and invalid ids are dropped");
assert.equal(context.parseProviderOrder(JSON.stringify(Array.from({ length: 5000 }, (_, i) => "p" + i))).length,
  context.USAGE_LIST_LIMITS.providers, "a saved order keeps only as many ids as there can be providers");
console.log("Provider order: passed");

// What a helper prints is cut to the shell's item ceilings before anything builds a card, a row or a dot.
{
  const many = (count, make) => Array.from({ length: count }, (_, i) => make(i));
  const windows = (count) => many(count, (i) => ({ id: "w" + i, used: 1 }));
  const usage = context.boundUsagePayload({ schemaVersion: 1, providers: many(100, (i) => ({
    id: "p" + i, windows: windows(5000), accounts: many(100, (j) => ({ accountId: "a" + j, windows: windows(20) })) })) });
  const limits = context.USAGE_LIST_LIMITS;
  assert.equal(usage.providers.length, limits.providers);
  assert.ok(usage.providers.every((p) => p.windows.length === limits.windows && p.accounts.length === limits.accounts
    && p.accounts.every((a) => a.windows.length === limits.windows)), "every provider and account is cut");
  assert.equal(usage.providers[0].windows.map((w) => w.id).slice(0, 2).join(","), "w0,w1", "the helper's first items are kept");
  const small = { providers: [{ id: "claude", windows: [{ id: "session" }], accounts: null }] };
  assert.equal(JSON.stringify(context.boundUsagePayload(small)), JSON.stringify({ providers: [{ id: "claude", windows: [{ id: "session" }], accounts: null }] }),
    "a reply within the ceilings is left as it is");
  const cost = context.boundCostPayload({ providers: many(100, (i) => ({ id: "p" + i })), models: many(1000, (i) => ({ model: "m" + i })),
    periods: many(500, () => ({ providers: many(100, (i) => ({ id: "p" + i })) })), projects: many(100, () => ({})) });
  for (const field of ["providers", "models", "periods", "projects"])
    assert.equal(cost[field].length, context.COST_LIST_LIMITS[field], "cost " + field);
  assert.ok(cost.periods.every((period) => period.providers.length === context.COST_LIST_LIMITS.providers), "each period's providers");
  const credits = { credits: many(1000, (i) => ({ id: "c" + i })) };
  context.boundField(credits, "credits", context.RESET_CREDIT_LIMIT);
  assert.equal(credits.credits.length, context.RESET_CREDIT_LIMIT);
}
console.log("Helper item ceilings: passed");

// Reset restores exactly what a fresh install gets: the registry matches manifest.json.
const manifestDefaults = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "manifest.json"), "utf8")).barWidget.defaults;
for (const key of Object.keys(context.DEFAULT_SETTINGS))
  assert.equal(JSON.stringify(context.DEFAULT_SETTINGS[key]), JSON.stringify(manifestDefaults[key]), "reset default for " + key + " matches the manifest");
const keyFileSettings = context.KEY_PROVIDER_IDS.map((id) => id + "KeyFile");
for (const kept of ["sources", "mainComputer", "ompLocal", ...keyFileSettings, "costPriceOverrides", "accountNames", "subscriptionEnds"])
  assert.ok(!(kept in context.DEFAULT_SETTINGS), kept + " survives a reset");
assert.equal(context.changedFromDefaults({}).length, 0, "missing keys already read as defaults");
assert.equal(context.changedFromDefaults({ quotaMode: "Remaining", barWindow: "auto", sources: '[{"id":"p-1a2b3c4d","kind":"proxy"}]' }).join(","), "quotaMode",
  "only preferences that differ count; connections never do");
assert.equal(context.DEFAULT_SETTINGS.barShowPeriods, true, "chips show their limit period by default");
assert.equal(context.changedFromDefaults({ barShowPeriods: false }).join(","), "barShowPeriods", "hiding the period is a preference Reset restores");
assert.equal(context.changedFromDefaults({ barChipValues: '{"claude":"pool"}' }).join(","), "barChipValues", "a chip choice is a preference Reset restores");
assert.equal(context.changedFromDefaults({ accountNames: '{"claude":{"c-1a2b3c4d":"Work"}}' }).length, 0, "custom account names are not a preference: Reset keeps them");
console.log("Reset defaults: passed");

// 2.0 moved the private folder: saved 1.x paths follow it, JSON settings included; nothing else changes.
const asJson = (value) => JSON.parse(JSON.stringify(value));
const legacyKey = "/home/u/.config/omarchy/model-usage/management-keys/k1";
assert.deepEqual(asJson(context.legacyPathSettings({
  openrouterKeyFile: legacyKey, factoryKeyFile: "/home/u/keys/f.key", refreshIntervalSec: 900,
  extraKeys: JSON.stringify({ zai: [{ id: "k-0123abcd", name: "Work", file: legacyKey }] }),
  sources: JSON.stringify([{ id: "t3-1", kind: "t3", name: "Lab", url: "https://t3.example", tokenFile: "/home/u/.config/omarchy/quotatank/k2" }]) })), {
  openrouterKeyFile: "/home/u/.config/omarchy/quotatank/management-keys/k1",
  extraKeys: JSON.stringify({ zai: [{ id: "k-0123abcd", name: "Work", file: "/home/u/.config/omarchy/quotatank/management-keys/k1" }] }) });
assert.deepEqual(asJson(context.legacyPathSettings({ cliproxyKeyFile: "/home/u/model-usage/k" })), {}, "only the omarchy folder moves");
assert.deepEqual(asJson(context.legacyPathSettings(null)), {});

// The provider registry: every provider once, set up one of three ways, offered by name in the
// manifest's provider lists. Sign-in providers are monitored by default; every provider gets a chip.
const widget = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "manifest.json"), "utf8")).barWidget;
const schema = Object.fromEntries(widget.schema.map((entry) => [entry.key, entry]));
const registry = [...context.LOCAL_PROVIDERS];
const registryIds = registry.map((entry) => entry.id);
for (const key of ["enabledProviders", "barProviders", "dismissedProviders"])
  assert.equal(JSON.stringify(schema[key].options), JSON.stringify(registry.map((entry) => ({ value: entry.id, label: entry.name }))),
    key + " offers every provider by name, in order");
assert.equal(context.DEFAULT_SETTINGS.enabledProviders.join(","), registry.filter((entry) => entry.auth !== "key").map((entry) => entry.id).join(","),
  "every provider with a sign-in of its own is monitored by default");
assert.equal(context.DEFAULT_SETTINGS.barProviders.join(","), registryIds.join(","), "every monitored provider gets a chip");
assert.equal(context.KEY_PROVIDER_IDS.join(","), registry.filter((entry) => entry.auth !== "signin").map((entry) => entry.id).join(","));
for (const entry of registry) {
  assert.ok(["signin", "key", "both"].includes(entry.auth), entry.id + " is set up by sign-in, key, or both");
  assert.ok(entry.name && entry.short && entry.signIn, entry.id + " has a name, a short name, and a setup hint");
  assert.equal(typeof entry.money, "boolean");
  assert.equal(typeof entry.lightIcon, "boolean");
  assert.ok(entry.keysUrl === "" || /^https:\/\/\S+$/.test(entry.keysUrl), entry.id + " links to an https key page");
  if (entry.auth !== "signin") {
    assert.match(entry.keyEnv, /^[A-Z][A-Z0-9_]*$/, entry.id + " names the environment variable that wins over a saved key");
    assert.equal(manifestDefaults[entry.id + "KeyFile"], "", entry.id + " has a key file setting");
  }
}
console.log("Provider registry: passed");

// Settings → Providers places every provider exactly once from the last refresh.
const settingsReadings = [
  { id: "claude", status: "ok", plan: "Max" },
  { id: "codex", status: "error", errorKind: "expired" },
  { id: "gemini", status: "error", errorKind: "no_credentials" },
  { id: "amp", status: "error", errorKind: "no_credentials" },
  { id: "kimi", status: "error", errorKind: "no_credentials" },
  { id: "openrouter", status: "error", errorKind: "no_credentials" },
];
const placed = context.providerSections(context.orderProviders(context.LOCAL_PROVIDERS, '["codex"]'),
  ["claude", "codex", "gemini", "amp", "kimi", "openrouter", "cursor"], ["deepseek"], settingsReadings,
  ["kimi", "copilot", "deepseek"], { ampKeyFile: "/private/amp.key" });
const placedIds = (section) => placed[section].map((entry) => entry.id).join(",");
assert.equal(placedIds("listed"), "codex,claude,kimi,cursor,amp,openrouter",
  "rows: connected, failing, found here though signed out, not checked yet, keyed, and key-only, in the saved order");
assert.equal(placedIds("waiting"), "gemini", "a monitored sign-in that is not signed in waits out of sight");
assert.equal(placedIds("found"), "copilot", "set up here, not monitored, not dismissed");
assert.equal(placedIds("moreSignIns"), "opencode,antigravity,grok,kiro,jetbrains,nous,muse,factory,kilo,codebuff,huggingface");
assert.equal(placedIds("moreKeys"), "zai,minimax,synthetic,chutes,ollama,warp,zenmux,clinepass,alibaba,commandcode,devpass,xkiro,ibmbob,umans,"
  + "neuralwatt,aixy,clawrouter,deepseek,moonshot,venice,deepinfra,vercel,poe,atlascloud,hyper,sailresearch,sofya,v0,manus,typesafe,mimo",
  "a dismissed provider stays available under More providers");
assert.equal(["listed", "waiting", "found", "moreSignIns", "moreKeys"].reduce((total, section) => total + placed[section].length, 0),
  registryIds.length, "no provider is listed twice or lost");
assert.equal(context.foundProviders(["poe", "gemini", "claude"], ["claude"], ["poe"]).map((entry) => entry.id).join(","), "gemini");

// The status line under a monitored provider: what the last check found and what to do.
const statusOf = (id, reading, hasKey = false, checking = false) => context.providerStatus(context.localProvider(id), reading, hasKey, checking);
assert.equal(statusOf("claude", { status: "ok", plan: "Max" }).text, "Max");
assert.equal(statusOf("claude", { status: "ok", plan: "" }).text, "", "a working provider needs no word");
assert.equal(statusOf("claude", { status: "ok" }).tone, "ok");
assert.equal(statusOf("deepseek", { status: "ok", plan: "API key" }).text, "", "a key provider's own row already says API key");
assert.equal(statusOf("opencode", { status: "ok", plan: "OpenCode Go" }).text, "", "a plan named like its provider is not repeated");
assert.deepEqual([statusOf("claude", { status: "error", errorKind: "statusline", plan: "Claude Max" }).text,
  statusOf("claude", { status: "error", errorKind: "statusline", plan: "Claude Max" }).tone], ["Signed in · Claude Max", "muted"],
  "a sign-in waiting for its status line is not an error: the Claude Code card says what to add");
assert.equal(statusOf("gemini", { status: "error", errorKind: "no_credentials" }).text, "Not signed in. " + context.localProvider("gemini").signIn);
assert.equal(statusOf("gemini", { status: "error", errorKind: "no_credentials" }).tone, "muted", "not signed in is not an error");
assert.equal(statusOf("openrouter", { status: "error", errorKind: "no_credentials" }).text, "No key saved");
assert.equal(statusOf("openrouter", { status: "error", errorKind: "no_credentials" }, true, true).text, "Checking…",
  "a reading from before the key was saved is not shown as missing");
assert.equal(statusOf("claude", { status: "error", errorKind: "expired" }).text, "Sign-in expired. " + context.localProvider("claude").signIn);
assert.equal(statusOf("claude", { status: "error", errorKind: "expired" }).tone, "error");
assert.equal(statusOf("deepseek", { status: "error", errorKind: "expired" }).text, "Key rejected");
assert.equal(statusOf("amp", { status: "error", errorKind: "expired" }, true).text, "Key rejected", "a saved key is what was rejected");
assert.equal(statusOf("amp", { status: "error", errorKind: "expired" }).text, "Sign-in expired. " + context.localProvider("amp").signIn);
assert.equal(statusOf("poe", { status: "error", errorKind: "timeout", message: "The provider did not answer in time." }).text,
  "The provider did not answer in time.", "other failures show the backend's short message");
assert.equal(statusOf("poe", { status: "error", errorKind: "rate_limited" }).text, "Rate limited");
assert.equal(statusOf("poe", { status: "error", errorKind: "constructor" }).text, "Error", "unknown kinds stay generic");
assert.equal(statusOf("poe", null, false, true).text, "Checking…");
assert.equal(statusOf("poe", null).text, "Not checked yet");

// Monitor switches keep the registry order; keys, filters, and the Limits pointer read the registry.
assert.equal(context.withMember(["codex"], "claude", true, context.LOCAL_PROVIDER_IDS).join(","), "claude,codex", "added in registry order");
assert.equal(context.withMember(["claude", "codex"], "claude", false, context.LOCAL_PROVIDER_IDS).join(","), "codex");
assert.equal(context.withMember(["ghost", "codex"], "kimi", true, context.LOCAL_PROVIDER_IDS).join(","), "codex,kimi", "ids the registry does not know are dropped");
assert.equal(context.keySaved({ poeKeyFile: "/private/poe.key" }, "poe"), true);
assert.equal(context.keySaved({ poeKeyFile: " " }, "poe"), false);
assert.equal(context.keySaved(null, "poe"), false);

// Several keys per provider: the setting round-trips, bad rows are dropped, and only monitored
// providers reach the backend.
let extra = context.addExtraKey("{}", "openrouter", { id: "k-0123abcd", label: "  Work  ", file: "/private/a.key" });
extra = context.addExtraKey(extra, "openrouter", { id: "k-89abcdef", label: "", file: "/private/b.key" });
extra = context.renamePrimaryKey(extra, "openrouter", "Personal");
assert.deepEqual([...context.extraKeysFor(extra, "openrouter").keys.map((key) => key.label)], ["Work", ""]);
assert.deepEqual([...context.extraKeyArguments(extra, ["openrouter"])],
  ["--extra-key", "openrouter=k-0123abcd=/private/a.key", "--extra-key", "openrouter=k-89abcdef=/private/b.key"]);
assert.deepEqual([...context.extraKeyArguments(extra, ["claude"])], [], "a provider that is not monitored passes no keys");
assert.equal(Object.keys(context.parseExtraKeys('{"openrouter":{"keys":[{"id":"bad","file":"/x"},{"id":"k-00000000","file":""}]},"claude":{"keys":[]}}')).length, 0,
  "rows without a valid id or file, and providers that take no key, are dropped");
assert.equal(context.extraKeysFor(context.removeExtraKey(extra, "openrouter", "k-0123abcd"), "openrouter").keys.length, 1);
assert.equal(context.extraKeysFor(context.removeExtraKey(context.renamePrimaryKey(context.removeExtraKey(extra, "openrouter", "k-0123abcd"),
  "openrouter", ""), "openrouter", "k-89abcdef"), "openrouter").keys.length, 0);
assert.match(context.newExtraKeyId(), /^k-[0-9a-f]{8}$/);
// Account cards: chosen names first, emails only when shown, numbered otherwise.
assert.equal(context.accountName({ id: "openrouter", accountId: "primary" }, extra, true, 1), "Personal");
assert.equal(context.accountName({ id: "openrouter", accountId: "k-89abcdef" }, extra, true, 3), "Key 3");
assert.equal(context.accountName({ id: "claude", label: "Work", active: true, account: "me@example.com" }, "{}", true, 2), "Work · in use");
assert.equal(context.accountName({ id: "claude", label: "Work", active: false, account: "me@example.com" }, "{}", false, 2), "Work · me@example.com");
assert.equal(context.accountName({ id: "codex", accountId: "0123456789abcdef", account: "proxy@example.com" }, "{}", true, 4), "Account 4");
assert.equal(context.accountName({ id: "codex", accountId: "0123456789abcdef", account: "proxy@example.com" }, "{}", false, 4), "proxy@example.com");
assert.deepEqual([...context.secretPaths({ poeKeyFile: "/k/poe.key", extraKeys: extra, refreshIntervalSec: 900,
  sources: JSON.stringify([
    { id: "p-1a2b3c4d", kind: "proxy", url: "https://proxy.example", keyFile: "/k/proxy.key", keeperUrl: "", keeperPasswordFile: "/k/keeper.key" },
    { id: "t3-1", kind: "t3", name: "Home", url: "https://t3.example", tokenFile: "/k/t3.key" }]) })].sort(),
  ["/k/keeper.key", "/k/poe.key", "/k/proxy.key", "/k/t3.key", "/private/a.key", "/private/b.key"]);
assert.equal(context.keyHint(context.localProvider("openrouter")), "OPENROUTER_API_KEY, if set, is used first.");
assert.equal(context.keyHint(context.localProvider("amp")), "Optional: used instead of the sign-in. AMP_API_KEY, if set, is used first.");
assert.equal(context.filterProviders(context.LOCAL_PROVIDERS, " DEEP ").map((entry) => entry.id).join(","), "deepseek,deepinfra");
assert.equal(context.filterProviders(context.LOCAL_PROVIDERS, "copilot").map((entry) => entry.id).join(","), "copilot");
assert.equal(context.filterProviders(context.LOCAL_PROVIDERS, "").length, registryIds.length);
assert.equal(context.joinNames(["A"]), "A");
assert.equal(context.joinNames(["A", "B", "C"]), "A, B and C");
const providerEntries = (...ids) => ids.map((id) => context.localProvider(id));
assert.equal(context.foundSummary([]), "", "nothing found, no line");
assert.equal(context.foundSummary(providerEntries("gemini", "copilot")), "Gemini CLI and GitHub Copilot found on this computer");
assert.equal(context.foundSummary(providerEntries("gemini", "copilot", "cursor")), "Gemini CLI, GitHub Copilot and Cursor found on this computer");
assert.equal(context.foundSummary(providerEntries("gemini", "copilot", "cursor", "kiro")), "Gemini CLI, GitHub Copilot and 2 more found on this computer");
console.log("Provider settings: passed");

// Chips in the bar: the providers closest to a limit stay, in their usual order; the rest fold away.
const chipRow = (id, remaining) => ({ id, remaining });
const chipPressure = (row) => row.remaining;
const chipIds = (rows) => Array.from(rows, (row) => row.id);
const chipRows = [chipRow("claude", 80), chipRow("codex", 5), chipRow("gemini", 60), chipRow("copilot", 30), chipRow("cursor", 90)];
const capped = context.limitChips(chipRows, 3, chipPressure);
assert.deepEqual(chipIds(capped.shown), ["codex", "gemini", "copilot"], "the three under most pressure, in bar order");
assert.deepEqual(chipIds(capped.hidden), ["claude", "cursor"], "the rest go to the overflow chip");
assert.deepEqual(chipIds(context.limitChips(chipRows, 0, chipPressure).shown), chipIds(chipRows), "0 shows every chip");
assert.equal(context.limitChips(chipRows, 5, chipPressure).hidden.length, 0, "a cap the bar does not reach hides nothing");
assert.deepEqual(chipIds(context.limitChips([chipRow("a", 50), chipRow("b", 50), chipRow("c", 50)], 2, chipPressure).shown),
  ["a", "b"], "ties keep the earlier provider, so chips do not shuffle");
assert.deepEqual(chipIds(context.limitChips([chipRow("a", null), chipRow("b", 40)], 1, (row) => row.remaining === null ? NaN : row.remaining).shown),
  ["b"], "unknown pressure counts as untouched");
console.log("Chip cap: passed");

// One-click setup: sign in with the CLI that is there, install it with mise and sign in, or link out.
const entryOf = (id) => context.localProvider(id);
const signedOut = { status: "error", errorKind: "no_credentials" };
assert.equal(context.setupAction(entryOf("gemini"), signedOut, ["gemini"]).kind, "signin");
assert.equal(context.setupAction(entryOf("gemini"), signedOut, ["gemini"]).command, entryOf("gemini").login);
assert.equal(context.setupAction(entryOf("gemini"), { status: "error", errorKind: "expired" }, ["gemini"]).kind, "signin", "an expired sign-in is fixed the same way");
const install = context.setupAction(entryOf("gemini"), signedOut, []);
assert.equal(install.kind, "install", "a missing CLI with a mise package installs, then signs in");
assert.equal(install.command, "mise use -g " + entryOf("gemini").mise + " && " + entryOf("gemini").login);
assert.equal(context.setupAction(entryOf("kiro"), signedOut, []).kind, "link", "no mise package: link to where the tool comes from");
assert.equal(context.setupAction(entryOf("kiro"), signedOut, []).url, entryOf("kiro").installUrl);
assert.equal(context.setupAction(entryOf("gemini"), signedOut, null).kind, "signin", "before the backend says, the CLI is assumed present");
assert.equal(context.setupAction(entryOf("gemini"), { status: "ok" }, ["gemini"]).kind, "", "a connected provider offers nothing");
assert.equal(context.setupAction(entryOf("gemini"), { status: "error", errorKind: "timeout" }, ["gemini"]).kind, "", "other failures are not fixed by signing in");
assert.equal(context.setupAction(entryOf("zai"), null, []).kind, "", "API-key providers are set up with a key, not a sign-in");
assert.equal(context.setupAction(entryOf("jetbrains"), signedOut, []).kind, "link", "an IDE is got, not signed in to");
assert.equal(context.providerStatus(entryOf("gemini"), { status: "error", errorKind: "expired" }, false, false, true).text,
  "Sign-in expired", "beside a Sign in button the status drops the instruction");
console.log("Provider setup: passed");

// ---- 1.9 QmlCosts ----
{
  const day = context.costBucketDate("2030-01-09");
  assert.equal(day.getFullYear() * 10000 + (day.getMonth() + 1) * 100 + day.getDate(), 20300109,
    "a day bucket is that calendar day where the user is, not UTC midnight");
  assert.equal(day.getHours(), 0);
  assert.equal(context.costBucketDate("garbage"), null);
  assert.equal(context.costBucketDate(""), null);
  assert.equal(context.costBucketKey("2030-01-09"), "d2030-01-09");
  assert.equal(context.costBucketKey("2030-01-15T10:27:13Z"), context.costBucketKey("2030-01-15T10:37:13Z"),
    "a rescan minutes later keeps every rolling hour bucket on its bar");
  assert.notEqual(context.costBucketKey("2030-01-15T10:27:13Z"), context.costBucketKey("2030-01-15T11:27:13Z"));
  assert.equal(context.costBucketKey("nonsense"), "");
  assert.equal(context.costDayName(new Date(2030, 0, 15)), "Tue");
  assert.equal(context.dayText(new Date(2030, 0, 9, 12).getTime() / 1000, 1000000), "9 Jan 2030");
  assert.equal(context.costPeriodPhrase(1), "24 h");
  assert.equal(context.costPeriodPhrase(30), "30 days");

  assert.equal(context.costDeltaText(context.costDelta(12.34, 10.46), 7), "▲ 18% vs previous 7 days");
  assert.equal(context.costDeltaText(context.costDelta(8, 10), 30), "▼ 20% vs previous 30 days");
  assert.equal(context.costDeltaText(context.costDelta(10, 10.04), 1), "Same as previous 24 h");
  assert.equal(context.costDeltaText(context.costDelta(1000, 1), 7), "▲ 99,900% vs previous 7 days");
  assert.equal(context.costDelta(5, null), null, "no previous window, no delta");
  assert.equal(context.costDelta(null, 5), null, "an unpriced total has no delta");
  assert.equal(context.costDelta(5, 0), null, "an empty previous window has no meaningful ratio");
  assert.equal(context.costDeltaText(null, 7), "");

  const dimensions = {
    models: [
      { provider: "codex", providerName: "OpenAI Codex", model: "gpt-5.6-sol", costUsd: 4.84, totalTokens: 1400000, basePricedRecords: 3 },
      { provider: "claude", providerName: "Claude Code", model: "claude-opus-4-6", costUsd: 7.5, totalTokens: 3800000, customPricedRecords: 2 },
      { provider: "kimi", providerName: "Kimi", model: "kimi-k2", costUsd: null, totalTokens: 9000000 },
      { provider: "kimi", providerName: "Kimi", model: "kimi-k2", costUsd: null, totalTokens: 1 }
    ],
    projects: [
      { id: "other", name: "Other", costUsd: 9, totalTokens: 10, records: 3 },
      { id: "a1", name: "web-shop", costUsd: 3, totalTokens: 5, records: 1 },
      { id: "b2", name: "billing-api", costUsd: 5, totalTokens: 5, records: 1375 }
    ],
    agents: [{ id: "subagent", costUsd: 2, totalTokens: 100, records: 4 }, { id: "main", costUsd: 6, totalTokens: 50, records: 9 }]
  };
  assert.equal(context.costBreakdownModes(dimensions).map(mode => mode.label).join(","), "Models,Projects,Agents");
  assert.equal(context.costBreakdownModes({ models: [], projects: [] }).map(mode => mode.value).join(","), "model",
    "Project and Agent appear only when the payload has them");
  const models = context.costBreakdownRows(dimensions, "model", "cost");
  assert.equal(models.map(row => row.name).join(","), "claude-opus-4-6,gpt-5.6-sol,kimi-k2,kimi-k2", "largest cost first, unpriced last");
  assert.equal(models.map(row => row.context).join("|"),
    "Claude · custom prices|Codex|Kimi · no price|Kimi · no price",
    "a model row notes only a price that is not the usual one, beside the provider's short name");
  assert.equal(context.costBreakdownRows({ models: [{ provider: "lab", providerName: "Lab server", model: "m", costUsd: 1, basePricedRecords: 1 }] },
    "model", "cost")[0].context, "Lab server", "a source outside the registry keeps its own name");
  assert.equal(new Set(models.map(row => row.key)).size, 4, "repeated models still get unique keys");
  assert.equal(models[0].fraction.toFixed(4), (7.5 / 12.34).toFixed(4), "a bar is a share of the total");
  assert.equal(models[1].fraction.toFixed(4), (4.84 / 12.34).toFixed(4));
  assert.equal(models[2].fraction, 0);
  assert.equal(context.costBreakdownRows(dimensions, "model", "tokens")[0].name, "kimi-k2", "Tokens ranks by tokens, priced or not");
  const projects = context.costBreakdownRows(dimensions, "project", "cost");
  assert.equal(projects.map(row => row.name).join(","), "billing-api,web-shop,Other", "the folded Other folder stays last");
  assert.equal(projects[0].context + "|" + projects[1].context, "1,375 requests|1 request");
  const agents = context.costBreakdownRows(dimensions, "agent", "cost");
  assert.equal(agents.map(row => row.name + " · " + row.context).join("|"),
    "Main sessions · what you type|Subagents · tasks and workpools");

  const grid = fill => Array.from({ length: 7 }, (_, d) => Array.from({ length: 24 }, (_, h) => fill(d, h)));
  const days = ["2030-01-09", "2030-01-10", "2030-01-11", "2030-01-12", "2030-01-13", "2030-01-14", "2030-01-15"];
  const heatmap = {
    days,
    cost: grid((d, h) => (d === 6 && h === 15 ? 4.2 : d === 0 && h === 3 ? null : 1)),
    records: grid((d, h) => (d === 6 && h === 15 ? 63 : d === 0 && h === 3 ? 2 : 1))
  };
  const heat = context.costHeatmapGrid(heatmap, "cost");
  assert.equal(heat.cells.length, 168, "seven days of 24 hours");
  assert.equal(heat.dayNames.join(","), "Wed,Thu,Fri,Sat,Sun,Mon,Tue");
  assert.equal(heat.busiest, 6 * 24 + 15);
  assert.equal(heat.cells[heat.busiest].level, 1);
  assert.equal(heat.cells[0].level.toFixed(4), Math.sqrt(1 / 4.2).toFixed(4), "levels use a square-root scale");
  assert.ok(heat.cells[3].unpriced && heat.cells[3].level === 0, "only-unpriced hours are marked, not scaled");
  assert.equal(context.costHeatmapText(heat.cells[heat.busiest], "15:00"), "Tue 15:00 · $4.20 · 63 requests");
  assert.equal(context.costHeatmapText(heat.cells[3], "03:00"), "Wed 03:00 · not priced · 2 requests");
  assert.equal(context.costHeatmapText({ dayName: "Mon", cost: 0, records: 0 }, "04:00"), "Mon 04:00 · no requests");
  assert.equal(context.costHeatmapGrid(heatmap, "tokens").busiest, 6 * 24 + 15, "Tokens weighs hours by requests");
  assert.equal(context.costHeatmapGrid({ days: days.slice(1), cost: heatmap.cost, records: heatmap.records }, "cost"), null);
  assert.equal(context.costHeatmapGrid({ days, cost: heatmap.cost.map((row, d) => (d === 2 ? row.slice(1) : row)), records: heatmap.records }, "cost"), null);
  assert.equal(context.costHeatmapGrid(null, "cost"), null);

  const cached = context.costCacheSummary({ cachedInputTokens: 4200000, uncachedInputTokens: 850000, cacheCreationTokens: 120000,
    cacheSavingsUsd: 21.5 });
  assert.deepEqual([cached.percent, cached.saved], ["81%", "saved $21.50"]);
  const nearlyAll = context.costCacheSummary({ cachedInputTokens: 999999, uncachedInputTokens: 1 });
  assert.deepEqual([nearlyAll.percent, nearlyAll.saved], ["99%", ""], "a remainder never rounds up to all of it");
  assert.equal(context.costCacheSummary({ cachedInputTokens: 0, uncachedInputTokens: 10 }), null);
  assert.equal(context.costCacheSummary({}), null);

  const local = [{ id: "local-claude", kind: "local", included: true }, { id: "local-omp", kind: "local", provider: "omp", included: true }];
  assert.equal(context.costSourceSummary(local, true), "This computer · live");
  assert.equal(context.costSourceSummary([{ id: "lab-claude", kind: "t3", name: "Lab · Claude", included: true },
    { id: "lab-codex", kind: "t3", name: "Lab · Codex", included: true }, { id: "x", kind: "t3", name: "Off", included: false }], false),
    "T3 on Lab", "a server counts once, excluded ones not at all");
  assert.equal(context.costSourceSummary([], true), "", "nothing to name, nothing to call live");
  assert.equal(context.costSourceSummary(local.concat(["A", "B", "C"].map(name => ({ id: name, kind: "t3", name, included: true }))), false),
    "This computer + 3 more sources");
  assert.ok(context.costScanHasOmp(local));
  assert.ok(!context.costScanHasOmp([{ id: "local-omp", kind: "local", provider: "omp", included: false }]));

  // Live requests come from omp's request log; a scan counts from when it started (`generatedAt`).
  const charted = ["claude", "codex"];
  let requestLog = [];
  for (const event of [{ provider: "claude", costUsd: 0.25, tokens: 1000, at: 200, source: "local" },
    { provider: "claude", costUsd: 0.17, tokens: 500, at: 210, source: "local" },
    { provider: "codex", costUsd: null, tokens: 300, at: 220, source: "local" },
    { provider: "claude", costUsd: 5, tokens: 5, at: 90, source: "local" },
    { provider: "grok", costUsd: 5, tokens: 5, at: 230, source: "local" },
    { provider: "claude", costUsd: 9, tokens: 9, at: 240, source: "remote" }])
    requestLog = context.noteOmpLog(requestLog, event, 300);
  const live = context.costLiveTotals(requestLog, 100, charted);
  assert.equal(live.cost.claude.toFixed(2), "0.42");
  assert.equal(JSON.stringify(live.tokens), '{"claude":1500,"codex":300}');
  assert.equal(live.cost.codex, undefined, "an unpriced request adds tokens, not cost");
  assert.equal(live.requests, 3, "requests already in the scan, off the chart or not from here are skipped");
  const later = context.costLiveTotals(requestLog, 205, charted);
  assert.equal(later.requests + "|" + later.cost.claude.toFixed(2), "2|0.17",
    "a scan that started at 205 holds the request at 200, not the one at 210 that arrived while it ran");
  assert.equal(context.costLiveTotals(requestLog, "not a time", charted).requests, 0);
  const logged = context.noteOmpLog([], { provider: "claude", costUsd: 0.1, tokens: 1, at: 1000 }, 1000);
  assert.equal(context.noteOmpLog(logged, { provider: "claude", costUsd: 0.1, tokens: 1, at: 1001 }, 1001), logged,
    "the log grows in place: no copy per request");
  assert.equal(context.noteOmpLog(logged, null, 1000 + context.OMP_LOG_SECONDS + 60).length, 0, "old requests leave the log");
  const longLog = [];
  for (let i = 0; i < context.OMP_LOG_LIMIT + 10; i++) longLog.push([999, "claude", 0.01, 1, "local"]);
  assert.equal(context.noteOmpLog(longLog, { provider: "claude", costUsd: 1, tokens: 1, at: 1000 }, 1000).length, context.OMP_LOG_LIMIT,
    "the log stays bounded");

  const keyedList = keys => ({ keys, ops: [], count() { return this.keys.length }, keyAt(index) { return this.keys[index] },
    move(from, to) { this.ops.push("move"); this.keys.splice(to, 0, this.keys.splice(from, 1)[0]) },
    insert(index, key) { this.ops.push("insert"); this.keys.splice(index, 0, key) } });
  const list = keyedList(["a", "b", "c", "d"]);
  context.syncKeyedOrder(list, ["c", "a", "e"]);
  assert.equal(list.keys.join(","), "c,a,e,b,d", "kept keys move, new ones insert, stale ones trail in order");
  assert.equal(list.ops.join(","), "move,insert");
  const settled = keyedList(["a", "b"]);
  context.syncKeyedOrder(settled, ["a", "b"]);
  assert.equal(settled.ops.length, 0, "an unchanged order touches nothing");
  console.log("Costs tab: passed");
}

// ---- Sources: the `sources` setting, and the move of 2.3's source settings into it.
{
  const plain = (value) => JSON.parse(JSON.stringify(value));
  const proxy = { id: "p-1a2b3c4d", kind: "proxy", url: " https://proxy.example ", keyFile: "/k/proxy.key", keeperUrl: "", keeperPasswordFile: "" };
  const computer = { id: "c-0011aabb", kind: "computer", host: "devbox" };
  const t3 = { id: "t3-1700000000000-42", kind: "t3", name: "Lab", url: "https://t3.example", tokenFile: "", on: false };
  const parsed = plain(context.parseSources({ sources: JSON.stringify([proxy, computer, t3, computer,
    { id: "c-0011aabc", kind: "computer", host: "-oProxyCommand=x" }, { id: "c-0011aabd", kind: "computer", host: "a b" },
    { id: "p-zz", kind: "proxy", url: "x" }, { id: "x-00000000", kind: "laptop" }, { ...proxy, id: "p-99999999", url: 7 }, null]) }));
  assert.deepEqual(parsed.map((entry) => entry.id), ["p-1a2b3c4d", "c-0011aabb", "t3-1700000000000-42"],
    "duplicates, unsafe destinations, bad ids, unknown kinds and wrong types are left out");
  assert.equal(parsed[0].url, "https://proxy.example", "text is trimmed");
  assert.equal(parsed[0].on, true, "an entry is on unless switched off");
  assert.equal(parsed[2].on, false);
  assert.deepEqual(plain(context.parseSources({ sources: "not json" })), []);
  assert.deepEqual(plain(context.parseSources({})), []);
  for (const host of ["devbox", "rafa@devbox.tail1234.ts.net", "build_box", "10.0.0.2"]) assert.ok(context.validDestination(host), host);
  for (const host of ["", "-oProxyCommand=x", "a b", "a;b", "devbox:22", "@devbox", "x".repeat(256)]) assert.ok(!context.validDestination(host), host);

  assert.equal(context.activeProxy({ sources: JSON.stringify([{ ...proxy, on: false }]) }), null, "a switched-off proxy reads nothing");
  assert.equal(context.activeProxy({ sources: JSON.stringify([computer, proxy]) }).id, "p-1a2b3c4d");
  assert.deepEqual(JSON.parse(context.t3ServersJson({ sources: JSON.stringify([proxy, t3, { ...t3, id: "t3-2", name: "" }]) })),
    [{ id: "t3-1700000000000-42", name: "Lab", url: "https://t3.example", tokenFile: "", enabled: false }],
    "T3 entries pass in t3_costs.py's shape, half-typed ones not at all");
  const id = context.newSourceId("computer", [computer]);
  assert.ok(/^c-[0-9a-f]{8}$/.test(id) && id !== computer.id);
  const settings = { sources: JSON.stringify([proxy, computer]) };
  assert.deepEqual(JSON.parse(context.sourcesWith(settings, "c-0011aabb", { ...computer, on: false })).map((entry) => entry.on), [true, false],
    "an entry is replaced in place");
  assert.deepEqual(JSON.parse(context.sourcesWith(settings, "p-1a2b3c4d", null)).map((entry) => entry.id), ["c-0011aabb"]);
  assert.equal(JSON.parse(context.sourcesWith(settings, "t3-9", { ...t3, id: "t3-9" })).length, 3, "a new entry is appended");

  const migrate = (settings) => plain(context.migrateSources(settings));
  assert.equal(context.migrateSources({ sourcesVersion: 1, usageSource: "cliproxy" }), null, "it runs once");
  const fresh = migrate({});
  assert.deepEqual(fresh, { changes: { sourcesVersion: 1, setupDone: false, sources: "[]" }, notice: false },
    "a fresh install has nothing to move and opens setup");
  assert.equal(context.setupWanted(context.migrateSources({}).changes), true);
  assert.equal(migrate({ refreshIntervalSec: 600 }).changes.setupDone, true, "settings carried over skip setup");
  assert.equal(context.setupWanted({ refreshIntervalSec: 600 }), false, "no setupDone is a setup already done");
  assert.equal(migrate({ setupDone: false }).changes.setupDone, undefined, "a pending setup stays pending");
  const moved = migrate({ usageSource: "cliproxy", cliproxyUrl: "https://proxy.example", cliproxyKeyFile: "/k/proxy.key",
    costKeeperUrl: "https://proxy.example/keeper", costKeeperPasswordFile: "/k/keeper.key", ompStatsUrl: "http://devbox:3847",
    ompGatewayUrl: "", ompGatewayKeyFile: "", refreshIntervalSec: 600,
    costT3Servers: JSON.stringify([{ id: "t3-1", name: "Lab", url: "https://t3.example", tokenFile: "/k/t3.key", enabled: false }]) });
  const movedSources = JSON.parse(moved.changes.sources);
  assert.deepEqual(movedSources.map((entry) => [entry.kind, entry.on]), [["proxy", true], ["t3", false]]);
  assert.deepEqual([movedSources[0].url, movedSources[0].keyFile, movedSources[0].keeperUrl, movedSources[0].keeperPasswordFile],
    ["https://proxy.example", "/k/proxy.key", "https://proxy.example/keeper", "/k/keeper.key"], "the proxy keeps its key and its Keeper");
  assert.equal(movedSources[1].tokenFile, "/k/t3.key");
  assert.equal(moved.notice, true, "omp stats on another computer leaves a notice");
  assert.equal(moved.changes.sourcesNotice, "ompRemote");
  for (const key of ["usageSource", "cliproxyUrl", "cliproxyKeyFile", "costKeeperUrl", "costKeeperPasswordFile", "ompStatsUrl",
    "ompGatewayUrl", "ompGatewayKeyFile", "costT3Servers"])
    assert.equal(moved.changes[key], null, key + " is removed");
  assert.equal("refreshIntervalSec" in moved.changes, false, "other settings are left alone");
  const direct = JSON.parse(migrate({ usageSource: "direct", cliproxyUrl: "https://proxy.example", costKeeperUrl: "https://proxy.example/keeper" }).changes.sources);
  assert.deepEqual(direct.map((entry) => [entry.kind, entry.on, entry.keeperUrl]), [["proxy", false, "https://proxy.example/keeper"]],
    "a Keeper set up for a proxy that was not in use stays with that proxy, switched off");
  assert.equal(JSON.parse(migrate({ usageSource: "direct", cliproxyUrl: "http://127.0.0.1:8317" }).changes.sources).length, 0,
    "an unused proxy default is not a source");
  const unused = JSON.parse(migrate({ usageSource: "direct", cliproxyUrl: "https://proxy.example", cliproxyKeyFile: "/k/proxy.key" }).changes.sources);
  assert.deepEqual(unused.map((entry) => [entry.kind, entry.on, entry.url, entry.keyFile]), [["proxy", false, "https://proxy.example", "/k/proxy.key"]],
    "a proxy set up but not in use stays, switched off, with its key");
  assert.equal(JSON.parse(migrate({ usageSource: "direct", cliproxyUrl: "http://127.0.0.1:8317/", cliproxyKeyFile: "/k/proxy.key" }).changes.sources)[0].keyFile,
    "/k/proxy.key", "a saved key is a proxy set up, also at the default address");
  const keeperOnly = JSON.parse(migrate({ usageSource: "direct", costKeeperUrl: "http://127.0.0.1:8318" }).changes.sources);
  assert.deepEqual(keeperOnly.map((entry) => [entry.kind, entry.on, entry.url]), [["proxy", false, "http://127.0.0.1:8317"]],
    "a Keeper set up for the proxy at its default address keeps that proxy");
  assert.deepEqual(migrate({ usageSource: "cliproxy", enabledProviders: ["claude", "gemini"] }).changes.enabledProviders,
    ["codex", "kimi", "antigravity"], "proxy mode keeps the bar to what the proxy read");
  assert.equal("enabledProviders" in migrate({ usageSource: "direct", enabledProviders: ["claude"] }).changes, false,
    "direct mode keeps its providers");
  assert.equal(JSON.parse(migrate({ costT3Servers: "not json" }).changes.sources).length, 0, "unreadable T3 settings move nothing");

  // Other computers.
  const devbox = { id: "c-00000001", kind: "computer", host: "devbox", on: true };
  const buildbox = { id: "c-00000002", kind: "computer", host: "rafa@buildbox", on: false };
  const withComputers = (extra) => ({ sources: JSON.stringify([devbox, buildbox]), ...extra });
  assert.deepEqual(Array.from(context.computerArguments(withComputers())), ["--computer", "c-00000001=devbox"],
    "a switched-off computer is not read");
  assert.equal(context.mainComputer(withComputers()).id, "c-00000001", "automatic: the one switched-on computer");
  assert.equal(context.mainComputer(withComputers({ mainComputer: "this" })), null);
  assert.equal(context.mainComputer({ sources: JSON.stringify([devbox, { ...buildbox, on: true }]) }), null,
    "automatic with two computers: this computer");
  assert.equal(context.mainComputer(withComputers({ mainComputer: "c-00000002" })), null, "a switched-off main computer is not used");
  assert.deepEqual(plain(context.mainComputerOptions(withComputers()).map((option) => option.label)),
    ["Automatic (devbox)", "This computer", "devbox"]);
  const payload = { installed: ["claude"], computers: [{ id: "c-00000001", host: "devbox", status: "stale",
    readAt: "2030-01-15T12:00:00Z", message: "devbox cannot be reached from here.", installed: ["codex"],
    omp: { installed: true, local: "ok" } }] };
  const clock = (seconds) => new Date(seconds * 1000).toISOString().slice(11, 16);
  assert.deepEqual(plain(context.computerLine(devbox, context.computerState(payload, devbox.id), clock)),
    { tone: "error", text: "Not answering since 12:00. devbox cannot be reached from here." });
  assert.equal(context.computerLine(devbox, null, clock).text, "Read with the next refresh");
  assert.equal(context.computerLine(buildbox, null, clock).text, "Off");
  const claude = context.localProvider("claude");
  const signedOut = { id: "claude", status: "error", errorKind: "no_credentials" };
  assert.equal(context.setupActionFor(claude, signedOut, payload, null).command, "claude auth login", "on this computer, as before");
  const there = context.setupActionFor(claude, signedOut, payload, devbox);
  assert.equal(there.kind, "install", "what is installed on the main computer decides");
  assert.equal(there.label, "Install and sign in on devbox");
  assert.equal(there.command, "ssh -t devbox 'mise use -g claude && claude auth login'");
  const ompThere = context.setupActionFor(context.localProvider("codex"), { id: "codex", status: "error", errorKind: "no_credentials" }, payload, devbox);
  assert.equal(ompThere.command, "ssh -t devbox 'omp login'", "omp on the main computer signs in for the providers it reads");
  assert.deepEqual(plain(context.ompLiveComputers(withComputers(), payload.computers).map((entry) => entry.id)), ["c-00000001"]);
  // Each computer has its own omp switch; an entry from before 3.5 has none and follows ompLocal.
  assert.equal(context.ompLiveComputers(withComputers({ ompLocal: false }), payload.computers).length, 0);
  const ownSwitch = (omp, extra) => ({ sources: JSON.stringify([{ ...devbox, omp }, buildbox]), ...extra });
  assert.equal(context.ompLiveComputers(ownSwitch(true, { ompLocal: false }), payload.computers).length, 1, "omp off here, on there");
  assert.equal(context.ompLiveComputers(ownSwitch(false), payload.computers).length, 0, "omp on here, off there");
  assert.deepEqual(Array.from(context.ompUsageArguments(withComputers())), ["--omp", "local", "--computer-omp", "c-00000001"]);
  assert.deepEqual(Array.from(context.ompUsageArguments(ownSwitch(true, { ompLocal: false }))), ["--computer-omp", "c-00000001"]);
  assert.deepEqual(Array.from(context.ompUsageArguments(ownSwitch(false))), ["--omp", "local"]);
  assert.deepEqual(Array.from(context.computerArguments(ownSwitch(false))), ["--computer", "c-00000001=devbox"], "the computer itself is still read");
  const offHere = context.ompLocalChanges(withComputers(), false);
  assert.equal(offHere.ompLocal, false);
  assert.deepEqual(Array.from(context.ompUsageArguments(offHere)), ["--computer-omp", "c-00000001"],
    "switching omp off here leaves the other computers as they were");
  // A backup from before 3.5 with omp off: the computers that stay lose it too, and only they.
  const restored = { settings: { ompLocal: false }, ompOffEverywhere: true };
  const after = { ...ownSwitch(true), ...context.restoredChanges(ownSwitch(true), restored) };
  assert.deepEqual(Array.from(context.ompUsageArguments(after)), [], "restored off, off everywhere");
  assert.equal(context.sourcesOf(after, "computer").length, context.sourcesOf(ownSwitch(true), "computer").length);
  for (const [now, then, expected] of [[true, false, ["--computer-omp", "c-00000001"]], [false, true, ["--omp", "local"]]]) {
    const before = withComputers({ ompLocal: now });
    const merged = { ...before, ...context.restoredChanges(before, { settings: { ompLocal: then } }) };
    assert.deepEqual(Array.from(context.ompUsageArguments(merged)), expected, "a newer backup's switch is this computer's alone");
  }
  assert.deepEqual(plain(context.restoredChanges(ownSwitch(true), { settings: { quotaMode: "Used" } })), { quotaMode: "Used" });
  const stillOff = context.ompLocalChanges(withComputers({ ompLocal: false }), true);
  assert.deepEqual(Array.from(context.ompUsageArguments(stillOff)), ["--omp", "local"], "and switching it on here does not turn them on");
  assert.equal(context.computersSummary(withComputers(), payload), "devbox not answering");
  assert.equal(context.computersSummary(withComputers(), null), "devbox");
  assert.equal(context.computersSummary({}, null), "None");

  const tested = (reply) => plain(context.computerTestResult(reply, "devbox"));
  const refused = tested({ ok: false, steps: [{ id: "ssh", ok: false, text: "devbox did not accept this computer's SSH key.", fix: "ssh-copy-id devbox" }] });
  assert.deepEqual([refused.addable, refused.fix, refused.lines.length], [false, "ssh-copy-id devbox", 1], "a refused key cannot be added yet");
  const empty = tested({ ok: false, steps: [{ id: "ssh", ok: true, text: "Connected to devbox" },
    { id: "found", ok: false, text: "Nothing to read there yet.", fix: "" }] });
  assert.equal(empty.addable, true, "a computer that answered can be added before anything is signed in there");
  assert.equal(tested({ ok: false, thisComputer: true, steps: [{ id: "found", ok: false, text: "devbox is this computer." }] }).addable, false);
  const old = tested({ ok: false, steps: [{ id: "ssh", ok: true, text: "Connected" }, { id: "python", ok: false, text: "Python on devbox is older than 3.10.",
    fix: "Install Python 3.10 or newer there." }] });
  assert.deepEqual([old.fix, old.lines[2]], ["", { tone: "info", text: "Install Python 3.10 or newer there." }], "a fix that is not a command is a note");
  assert.equal(tested({ probeError: "timeout" }).lines[0].text, "No answer within 120 s. Check that devbox is on and online.");
  for (const reply of [{ probeError: "tooLarge" }, { ok: true }, { steps: "nothing" }])
    assert.deepEqual(tested(reply).lines.map((line) => line.tone), ["error"], "an answer that cannot be read still says so: " + JSON.stringify(reply));
  assert.deepEqual(tested({ ok: true, steps: [{ id: "found", ok: true, text: "1 account: Claude" },
    { id: "harnesses", ok: true, text: "Installed there, not read: Codex" }] }).lines.map((line) => line.tone), ["ok", "info"]);
  const remoteOmp = { id: "claude", accountId: "c-00000001/omp-0123456789ab", origin: "omp", computer: { id: "c-00000001", name: "devbox" },
    status: "ok", windows: [], credits: { resetCreditsAvailable: 1, resetCreditsUsable: true } };
  assert.equal(context.accountResetNote(remoteOmp), "Apply in omp on devbox: omp usage reset", "an omp sign-in on devbox is applied there");

  // Readings from another computer.
  const remoteAccount = { id: "claude", accountId: "c-00000001/main", status: "ok", computer: { id: "c-00000001", name: "devbox" },
    windows: [], origin: "omarchy" };
  assert.equal(context.accountSourceKind(remoteAccount), "computer");
  assert.equal(context.accountCanUse(remoteAccount, "single"), false, "Use switches Omarchy logins on this computer only");
  assert.equal(context.accountStatusLine(remoteAccount, false, 0, null).text, "on devbox");
  const staleLine = context.accountStatusLine({ ...remoteAccount, stale: true, readAt: "2030-01-15T12:00:00Z" }, false, 0, null);
  assert.equal(staleLine.text + " " + clock(staleLine.at), "devbox not answering since 12:00");
  const limitedLine = context.accountStatusLine({ id: "claude", accountId: "main", status: "ok", windows: [], stale: true,
    errorKind: "rate_limited", readAt: "2030-01-15T14:02:00+00:00" }, false, 0, null);
  assert.equal(limitedLine.text + " " + clock(limitedLine.at), "rate limited · last reading 14:02");
  const requestTimeoutLine = context.accountStatusLine({ id: "claude", accountId: "main", status: "ok", windows: [], stale: true,
    errorKind: "http", httpStatus: 408, readAt: "2030-01-15T14:02:00+00:00" }, false, 0, null);
  assert.equal(requestTimeoutLine.text + " " + clock(requestTimeoutLine.at), "timed out · last reading 14:02",
    "HTTP 408 is a timeout, not an outage");
  assert.equal(context.accountStatusLine({ id: "claude", status: "ok", windows: [], standIn: { id: "c-00000001", name: "devbox" } }, false, 0, null).text, "read on devbox");
  const proxyAccount = { id: "claude", accountId: "auth-1", status: "ok", windows: [], plan: "max", origin: "proxy",
    proxy: { id: "p-00000001", name: "CLIProxyAPI" } };
  assert.equal(context.accountStatusLine(proxyAccount, false, 0, null).text, context.accountPlanLabel(proxyAccount) + " · via proxy",
    "a plan does not hide that the account was read through a proxy");
  assert.equal(context.accountLiveAt({ id: "claude", accountId: "main", liveIds: ["c-00000001/omp-0123456789ab"] },
    { "claude@c-00000001/omp-0123456789ab": 1800000000 }), 1800000000, "a request on devbox counts for the same account here");
  assert.equal(context.costSourceSummary([{ kind: "local", included: true }, { kind: "computer", name: "devbox", status: "stale", included: true }], false),
    "This computer + devbox (last known)");
  console.log("Sources: passed");
}

// ---- 1.9 QmlSettings ----
// omp on this computer: the backends' flags, what Settings says, and the live feed's lines. Then the
// per-provider account mode, and the clipboard rule for settings fields.
{
  const plain = (value) => JSON.parse(JSON.stringify(value));
  const args = (value) => Array.from(value);
  assert.deepEqual(args(context.ompUsageArguments({})), ["--omp", "local"], "omp on this computer is read unless turned off");
  assert.deepEqual(args(context.ompUsageArguments({ ompLocal: false })), [], "turned off, omp gets no flag");
  assert.deepEqual(args(context.ompLiveArguments({}, null)), [], "the live feed waits until the backend finds omp");
  assert.deepEqual(args(context.ompLiveArguments({}, { local: "missing" })), [], "no omp, no feed");
  assert.deepEqual(args(context.ompLiveArguments({}, { local: "ok" })), ["--local", "--accounts"]);
  assert.deepEqual(args(context.ompLiveArguments({}, { local: "off", installed: true })), ["--local", "--accounts"]);
  assert.deepEqual(args(context.ompLiveArguments({ ompLocal: false }, { local: "ok" })), [], "turned off, omp's sessions are not followed");
  assert.deepEqual(args(context.ompLiveArguments({}, { local: "unused", installed: true })), [],
    "omp installed but not signed in to anything: nothing to follow here");
  assert.equal(context.ompFound({ local: "unused", installed: true }), true, "omp that is not set up is still found");

  // The CLIProxyAPI key, the Keeper password and T3 tokens go over plain HTTP only to this computer or over Tailscale.
  const secret = (text) => context.secretServerUrlProblem(text, "invalid");
  for (const kept of ["http://127.0.0.1:8317", "http://localhost:8317/", "http://[::1]:8317/keeper", "http://devbox:3773/base",
    "http://100.101.102.103:8317", "https://proxy.example.com/keeper", "https://192.168.1.20:8317"])
    assert.equal(secret(kept), "", kept + " may carry a secret");
  for (const lan of ["http://192.168.1.20:8317", "http://10.0.0.2/keeper", "http://proxy.example.com:8317", "http://[fd00::1]:8317"])
    assert.equal(secret(lan), context.SECRET_HTTP_PROBLEM, lan + " would send a secret in the clear");
  for (const bad of ["http://user:secret@127.0.0.1:8317", "http://127.0.0.1:8317/?key=x", "http://127.0.0.1:8317/#x",
    "http://127.0.0.1:8317/a/../b", "ftp://127.0.0.1", "http://127.0.0.1:99999", "127.0.0.1:8317"])
    assert.equal(secret(bad), "invalid", bad + " is not a server URL");

  const row = (status, on = true) => plain(context.ompSwitch(status, on));
  assert.deepEqual(row({ local: "ok", localAccounts: 3, signedOut: 0, accounts: 4 }), { shown: true, note: "3 accounts", problem: "" });
  assert.equal(row({ local: "ok", localAccounts: 1 }).note, "1 account");
  assert.equal(row({ local: "ok", localAccounts: 2, signedOut: 2 }).note, "2 accounts · 2 signed out");
  assert.equal(row({ local: "ok", localAccounts: 0 }).note, "no accounts of your providers", "omp may be signed in to one not monitored");
  assert.equal(row(null).note, "looking for it…");
  assert.equal(row({ local: "missing" }).note, "not installed");
  assert.equal(row({ local: "unused", installed: true }).note, "not signed in to anything");
  assert.deepEqual(row({ local: "error", message: "omp usage did not finish in time." }),
    { shown: true, note: "", problem: "omp usage did not finish in time." });
  assert.notEqual(row({ local: "error" }).problem, "", "another computer's failure comes without omp's sentence");
  assert.deepEqual(row({ local: "off", installed: true }, false), { shown: true, note: "", problem: "" }, "off, it stays to be switched on");
  assert.equal(row(null, false).shown, true, "off, and nothing read yet");
  for (const [status, on] of [[null, true], [{ local: "missing" }, true], [{ local: "off", installed: false }, false]])
    assert.equal(row(status, on).shown, false, "no omp there, no switch: " + JSON.stringify(status));

  assert.equal(context.ompLocalCostState([], []), "Off");
  assert.equal(context.ompLocalCostState([], ["claude"]), "Not yet read");
  assert.equal(context.ompLocalCostState([{ id: "local-claude", status: "ok" }], ["claude"]), "None found");
  assert.equal(context.ompLocalCostState([{ id: "local-omp", status: "ok" }], ["claude"]), "On");

  const line = (value) => context.parseOmpLiveLine(JSON.stringify(value));
  const request = { schemaVersion: 1, type: "request", source: "local", provider: "claude", model: "claude-opus-5-5",
    credentialId: 7, costUsd: 0.42, tokens: 1200, subagent: false, at: 1800000000 };
  assert.deepEqual(plain(line(request)), { type: "request", source: "local", provider: "claude", model: "claude-opus-5-5",
    credentialId: 7, costUsd: 0.42, tokens: 1200, subagent: false, at: 1800000000 });
  for (const broken of [{ provider: "Claude!" }, { credentialId: 1.5 }, { costUsd: -1 }, { at: "now" }, { tokens: -3 }, { schemaVersion: 2 }])
    assert.equal(line({ ...request, ...broken }), null, JSON.stringify(broken) + " breaks a request line");
  assert.equal(plain(line({ ...request, credentialId: null, costUsd: null })).credentialId, null, "background spend has no credential");
  assert.equal(context.parseOmpLiveLine("{not json"), null);
  assert.equal(context.parseOmpLiveLine(JSON.stringify({ ...request, model: "x".repeat(70000) })), null, "an oversized line is refused");
  assert.deepEqual(plain(line({ schemaVersion: 1, heartbeat: true })), { type: "heartbeat" });
  assert.deepEqual(plain(line({ type: "accounts", map: { 7: { provider: "claude", accountId: "omp-0123456789ab" },
    x: { provider: "claude", accountId: "omp-0123456789ab" }, 8: { provider: "codex", accountId: "someone@example.com" } } })),
  { type: "accounts", map: { 7: { provider: "claude", accountId: "omp-0123456789ab" } } }, "malformed map entries are left out");
  assert.deepEqual(plain(line({ type: "future" })), { type: "other" }, "a newer helper's lines are skipped, not fatal");

  const map = { 7: { provider: "claude", accountId: "omp-0123456789ab" } };
  const resolved = context.resolveOmpRequest(context.parseOmpLiveLine(JSON.stringify(request)), map);
  assert.equal(resolved.accountId, "omp-0123456789ab");
  assert.equal(resolved.accountKey, "claude@omp-0123456789ab");
  assert.equal(context.resolveOmpRequest({ ...request, credentialId: 9 }, map).accountId, undefined, "an unknown credential stays unattributed");
  assert.equal(context.resolveOmpRequest({ ...request, provider: "codex" }, map).accountId, undefined, "another provider's credential is not this account");
  const now = 1800000000;
  assert.equal(context.noteOmpRequest({}, resolved, now)["claude@omp-0123456789ab"], now);
  const recent = context.noteOmpRequest({ "codex@omp-aaaaaaaaaaaa": now - 4000 }, { ...resolved, at: now + 50 }, now);
  assert.deepEqual(Object.keys(recent), ["claude@omp-0123456789ab"], "an hour without requests drops an account");
  assert.equal(recent["claude@omp-0123456789ab"], now, "a request is never in the future");
  const many = {};
  for (let i = 0; i < 300; i++) many["claude@omp-" + String(i).padStart(12, "0")] = now - 300 + i;
  const capped = context.noteOmpRequest(many, null, now);
  assert.equal(Object.keys(capped).length, context.OMP_RECENT_LIMIT, "recentByAccount stays bounded");
  assert.ok(!("claude@omp-000000000000" in capped) && "claude@omp-000000000299" in capped, "the oldest accounts go first");
  const steady = { "claude@omp-0123456789ab": now - 10 };
  assert.equal(context.noteOmpRequest(steady, { ...request, at: now }, now), steady,
    "a request omp's map cannot name changes nothing: the same map comes back");
  assert.equal(context.noteOmpRequest(steady, { ...resolved, at: now - 20 }, now), steady, "an older request changes nothing either");
  assert.notEqual(context.noteOmpRequest(steady, { ...resolved, at: now }, now), steady, "a newer request is a new map");
  const event = context.parseOmpLiveLine(JSON.stringify(request));
  assert.equal(context.resolveOmpRequest(event, map), event, "a request is named in place, not copied");

  // One reading of accountModes: Settings shows what the panel applies, text or parsed.
  assert.deepEqual(plain(context.parseAccountModes('{"claude":"together","codex":"single","kimi":"sometimes","Bad Id":"single"}')),
    { claude: "together", codex: "single" });
  assert.deepEqual(plain(context.parseAccountModes("not json")), {});
  assert.deepEqual(plain(context.parseAccountModes({ claude: "together", Claude: "single" })), { claude: "together" });
  assert.equal(context.accountModeChoice('{"Claude":"together"}', "Claude"), "",
    "an id Settings does not show is not applied either");
  assert.equal(context.accountModeChoice({ codex: "single" }, "codex"), "single");
  assert.equal(context.setAccountMode('{"claude":"together"}', "codex", "single"), '{"claude":"together","codex":"single"}');

  // One reading of barChipValues: what each provider's menu bar chip shows, "account" (default) or "pool".
  assert.deepEqual(plain(context.parseBarChipValues('{"claude":"pool","codex":"account","kimi":"total","Bad Id":"pool"}')),
    { claude: "pool", codex: "account" });
  assert.deepEqual(plain(context.parseBarChipValues("not json")), {});
  assert.equal(context.barChipValue('{"claude":"pool"}', "claude"), "pool");
  assert.equal(context.barChipValue('{"claude":"pool"}', "codex"), "account", "an unset provider shows its account");
  assert.equal(context.setBarChipValue('{"claude":"pool"}', "codex", "pool"), '{"claude":"pool","codex":"pool"}');
  assert.equal(context.setBarChipValue('{"claude":"pool"}', "claude", "account"), "{}", "account is the default, so it is not stored");
  assert.equal(context.setAccountMode('{"claude":"together"}', "claude", "auto"), "{}", "Automatic removes the override");
  assert.equal(context.accountModeLabel("single") + "/" + context.accountModeLabel("together") + "/" + context.accountModeLabel(undefined),
    "One at a time/Together/Automatic");

  // Hidden accounts: Limits, the bar and the notices read the provider without them.
  const withOmp = {
    id: "opencode", status: "ok", accountId: "main", active: true, account: "dev@example.com", windows: [{ id: "session", used: 10 }],
    pool: { source: "omp", windows: [] }, accountCount: 3,
    accounts: [
      { id: "opencode", status: "ok", accountId: "main", active: true, origin: "signin", account: "dev@example.com", windows: [{ id: "session", used: 10 }], accountCount: 3 },
      { id: "opencode", status: "error", accountId: "omp-aaaaaaaaaaaa", active: false, origin: "omp", windows: [], accountCount: 3 },
      { id: "opencode", status: "ok", accountId: "omp-bbbbbbbbbbbb", active: false, origin: "omp", windows: [{ id: "session", used: 70 }], accountCount: 3 },
    ],
  };
  const hideOne = context.setAccountHidden("{}", "opencode", "omp-aaaaaaaaaaaa", true);
  assert.equal(hideOne, '{"opencode":["omp-aaaaaaaaaaaa"]}');
  const twoLeft = context.withoutHiddenAccounts([withOmp], hideOne)[0];
  assert.deepEqual(plain(twoLeft.accounts.map((account) => [account.accountId, account.accountCount])),
    [["main", 2], ["omp-bbbbbbbbbbbb", 2]]);
  assert.equal(twoLeft.accountCount, 2);
  assert.equal(withOmp.accounts.length, 3, "the backend's reading is left as it was, for Settings to list");
  assert.equal(context.accountName(twoLeft.accounts[1], "{}", true, 2), "Account 3", "an unnamed account keeps its number");
  // One account left is the reading on its own, as a provider with one account reads; omp's pool stays.
  const single = context.withoutHiddenAccounts([withOmp],
    context.setAccountHidden(hideOne, "opencode", "omp-bbbbbbbbbbbb", true))[0];
  assert.equal(single.accounts, undefined);
  assert.equal(single.accountCount, undefined);
  assert.deepEqual([single.accountId, single.windows[0].used, single.pool.source], ["main", 10, "omp"]);
  // Hiding the active account hands the summary to the first other one that read fine.
  const leadHidden = context.withoutHiddenAccounts([withOmp], '{"opencode":["main"]}')[0];
  assert.deepEqual([leadHidden.accountId, leadHidden.windows[0].used, leadHidden.account], ["omp-bbbbbbbbbbbb", 70, undefined],
    "the hidden account's fields do not linger in the summary");
  // Hiding every account changes nothing (turning the provider off does that), and so does an unknown id.
  const all = '{"opencode":["main","omp-aaaaaaaaaaaa","omp-bbbbbbbbbbbb"]}';
  assert.equal(context.withoutHiddenAccounts([withOmp], all)[0], withOmp);
  assert.equal(context.withoutHiddenAccounts([withOmp], '{"opencode":["k-00000000"]}')[0], withOmp);
  assert.equal(context.setAccountHidden(hideOne, "opencode", "omp-aaaaaaaaaaaa", false), "{}", "showing the last hidden one forgets the provider");
  assert.deepEqual(plain(context.parseHiddenAccounts('{"opencode":["main","main",7,""],"Bad Id":["main"],"codex":"main"}')),
    { opencode: ["main"] });
  assert.equal(context.accountSettingsLabel(withOmp.accounts[2], "{}", true, 2), "Account 3 · omp");
  assert.equal(context.accountSettingsLabel({ ...withOmp.accounts[0], origins: ["signin", "omp"] }, "{}", false, 0),
    "dev@example.com · sign-in + omp");

  // The 1.7.3 clipboard rule: an editable TextInput (what TextField is built on) fetches every clipboard
  // change, so the only text input in the widget is SettingsField's read-only secret field.
  for (const file of fs.readdirSync(root).filter((name) => name.endsWith(".qml"))) {
    const text = fs.readFileSync(path.join(root, file), "utf8");
    const inputs = text.match(/\b(?:TextInput|TextField)\s*\{/g) || [];
    if (file === "SettingsField.qml") assert.ok(inputs.length === 1 && /Ui\.TextField \{[^}]*readOnly: true/.test(text), "SettingsField's secret input stays read-only");
    else assert.equal(inputs.length, 0, file + " declares no text input; settings fields use SettingsField");
  }
}
console.log("omp settings, live feed and account modes: passed");

// ---- 1.9 QmlLimits ----
{
  const plain = (value) => JSON.parse(JSON.stringify(value));
  // A 5-hour window, half elapsed, rising at `perSecond` over its last 50 minutes (a steady recent rate).
  const rising = (used, perSecond, extra = {}) => {
    const samples = [];
    for (let t = NOW - 3000; t <= NOW; t += 300) samples.push([t, used - perSecond * (NOW - t)]);
    return { id: "session", label: "5-hour limit", used, remaining: 100 - used, windowSeconds: SESSION,
      resetsAt: NOW + SESSION / 2, samples, ...extra };
  };
  const quiet = (used) => ({ id: "session", label: "5-hour limit", used, remaining: 100 - used,
    windowSeconds: SESSION, resetsAt: NOW + SESSION / 2, samples: [] });
  const week = (used) => ({ id: "weekly", label: "Weekly limit", used, remaining: 100 - used,
    windowSeconds: WEEK, resetsAt: NOW + 3 * DAY, samples: [] });
  const login = (accountId, windows, extra = {}) => ({ id: "claude", name: "Claude Code", status: "ok",
    accountId, label: accountId, windows, ...extra });

  // Spending now: a rise in the last 15 minutes, or a live omp request in the last two.
  const rose = (seconds) => ({ id: "claude", accountId: "work", activity: { lastIncreaseAt: NOW - seconds } });
  assert.equal(context.spendingNow(rose(900), NOW, {}), true);
  assert.equal(context.spendingNow(rose(901), NOW, {}), false, "older than 15 minutes is not spending now");
  assert.equal(context.spendingNow({ id: "claude", accountId: "work" }, NOW, { "claude@work": NOW - 120 }), true);
  assert.equal(context.spendingNow({ id: "claude", accountId: "work" }, NOW, { "claude@work": NOW - 121 }), false);
  assert.equal(context.spendingNow({ id: "claude", accountId: "work" }, NOW, { "codex@work": NOW }), false, "keys include the provider");
  assert.equal(context.spendingNow(rose(10), null, {}), false, "no clock, no claim");
  // A native login omp also reads (merged by email) carries omp's id; omp's live requests name it so.
  const merged = { id: "claude", accountId: "work", origin: "omarchy", origins: ["omarchy", "omp"], ompAccountId: "omp-0123456789ab" };
  assert.equal(context.spendingNow(merged, NOW, { "claude@omp-0123456789ab": NOW - 30 }), true,
    "a live omp request reaches the native account omp shares");
  assert.equal(context.accountLiveAt(merged, { "claude@work": NOW - 90, "claude@omp-0123456789ab": NOW - 30 }), NOW - 30, "the newest key wins");
  assert.equal(context.spendingNow({ ...merged, id: "codex" }, NOW, { "claude@omp-0123456789ab": NOW }), false, "still per provider");
  assert.equal(context.accountMode({ id: "claude", accounts: [merged, { id: "claude", accountId: "personal", activity: { lastIncreaseAt: NOW - 60 } }] }, "{}", NOW, { "claude@omp-0123456789ab": NOW - 30 }), "together", "and makes the shared account count as used");
  assert.equal(context.accountAnswersTo(merged, "omp-0123456789ab"), true);
  assert.equal(context.accountAnswersTo(merged, "work"), true);
  assert.equal(context.accountAnswersTo(merged, "omp-ffffffffffff"), false);
  assert.equal(context.accountAnswersTo(merged, ""), false);

  // One recent map: live omp requests, and through a proxy each account's last request.
  const recentMap = plain(context.mergeRecentActivity({ "claude@omp-0123456789ab": NOW - 50, "codex@a1": NOW - 400 },
    [{ id: "codex", status: "ok", accountId: "a1", lastUsedAt: NOW - 100 }, { id: "codex", status: "ok", accountId: "a2", lastUsedAt: NOW - 900 },
     { id: "codex", status: "ambiguous", lastUsedAt: NOW - 1 }]));
  assert.deepEqual(recentMap, { "claude@omp-0123456789ab": NOW - 50, "codex@a1": NOW - 100, "codex@a2": NOW - 900 },
    "the newest sign wins; ambiguous rows add nothing");

  // Mode: the Settings choice wins; a proxy, an omp pool, or two accounts rising within an hour mean together.
  const pair = (a, b) => ({ id: "claude", accounts: [rose(a), { ...rose(b), accountId: "personal" }] });
  assert.equal(context.accountMode(pair(10, 5000), "{}", NOW, {}), "single");
  assert.equal(context.accountMode(pair(10, 3500), "{}", NOW, {}), "together");
  assert.equal(context.accountMode({ ...pair(10, 3500), accountSwitch: { mode: "auto", threshold: 95 } }, "{}", NOW, {}),
    "single", "Omarchy switching logins: sessions left on the old one do not make it used together");
  assert.equal(context.accountMode(pair(10, 3500), '{"claude":"single"}', NOW, {}), "single", "the user's choice wins");
  assert.equal(context.accountMode(pair(10, 5000), '{"claude":"together"}', NOW, {}), "together");
  assert.equal(context.accountMode(pair(10, 5000), '{"claude":"sideways"}', NOW, {}), "single", "unknown choices are automatic");
  assert.equal(context.accountMode(pair(10, 5000), "not json", NOW, {}), "single");
  const proxyLogins = { id: "claude", accounts: pair(9000, 9000).accounts.map((entry) => ({ ...entry, proxy: { id: "p-00000001", name: "CLIProxyAPI" } })) };
  assert.equal(context.accountMode(proxyLogins, "{}", NOW, {}), "together", "a proxy spends its accounts together");
  assert.equal(context.accountMode({ id: "claude", accounts: [proxyLogins.accounts[0], rose(9000)] }, "{}", NOW, {}), "single",
    "a proxy's account beside this computer's own login is one at a time");
  assert.equal(context.accountMode({ ...pair(9000, 9000), pool: { source: "omp", windows: [] } }, "{}", NOW, {}), "together");
  assert.equal(context.accountMode(pair(10, 9000), "{}", NOW, { "claude@personal": NOW - 3000 }), "together",
    "a live omp request counts as activity");

  // Counted accounts: the in-use one alone; together, every account spending now, else the least headroom.
  const work = login("work", [rising(70, 0.01), week(31)], { active: true, activity: { lastIncreaseAt: NOW - 60 } });
  const personal = login("personal", [quiet(3), week(39)], { active: false });
  const spare = login("spare", [quiet(100), week(90)], { active: false });
  const claude = { id: "claude", name: "Claude Code", status: "ok", accountId: "work", accounts: [work, personal, spare] };
  const countedOf = (provider, mode, recent) =>
    context.countedAccounts(provider, mode, NOW, recent, context.ompRankedFor(provider, mode, NOW));
  assert.deepEqual(Array.from(countedOf(claude, "single", {})), [0]);
  const noActive = { ...claude, accountId: "personal", accounts: [{ ...work, active: undefined }, personal, spare] };
  assert.deepEqual(Array.from(countedOf(noActive, "single", {})), [1], "falls back to the summary's account");
  assert.deepEqual(Array.from(countedOf(claude, "together", { "claude@spare": NOW - 30 })), [0, 2],
    "together counts every account spending now, in account order");
  const idle = { ...claude, accounts: [{ ...work, activity: null }, personal, spare] };
  assert.deepEqual(Array.from(countedOf(idle, "together", {})), [0],
    "nothing spending: the least headroom that still has room, not the used-up one");
  const allOut = { ...claude, accounts: [login("a", [quiet(100)]), login("b", [quiet(100)])] };
  assert.deepEqual(Array.from(countedOf(allOut, "together", {})), [0]);
  assert.deepEqual(Array.from(context.countedAccounts(idle, "together", NOW, {}, [{ index: 2 }])), [2],
    "the ranking passed in decides omp's account");
  assert.deepEqual(Array.from(countedOf({ id: "claude" }, "single", {})), []);

  // Row order: stable (Omarchy logins, keys, omp) one at a time; least headroom first together.
  const mixed = [login("omp-1a2b3c4d5e6f", [quiet(10)], { origin: "omp" }), login("k-0123abcd", [quiet(50)]),
    login("main", [quiet(95)]), login("broken", [], { status: "error" })];
  assert.deepEqual(Array.from(context.accountOrder(mixed, "single")), [2, 3, 1, 0]);
  assert.deepEqual(Array.from(context.accountOrder(mixed, "together")), [2, 1, 0, 3], "unknown headroom goes last");
  assert.deepEqual(Array.from(context.accountOrder([login("a", [quiet(40)]), login("b", [quiet(40)])], "together")), [0, 1],
    "ties keep the stable order, so rows do not shuffle");

  // A keyed list reaches the wanted order by moves and inserts; kept items survive.
  const items = ["a", "b", "c", "d"].map((key) => ({ key }));
  const keep = items[2];
  const adapter = {
    count: () => items.length, keyAt: (i) => items[i].key,
    move: (from, to) => items.splice(to, 0, items.splice(from, 1)[0]),
    insert: (i, key) => items.splice(i, 0, { key }),
  };
  context.syncKeyedOrder(adapter, ["c", "a", "e"]);
  assert.deepEqual(items.slice(0, 3).map((item) => item.key), ["c", "a", "e"]);
  assert.equal(items[0], keep, "a moved item is the same object");
  assert.deepEqual(items.slice(3).map((item) => item.key).sort(), ["b", "d"], "stale items are left at the end");

  // Status line priority: failure > used up > spending now > recent event > plan > source.
  const clock = (epoch) => "@" + (epoch - NOW);
  const line = (account, event = null) => plain(context.accountStatusLine(account, context.spendingNow(account, NOW, {}), NOW, event));
  assert.equal(line(login("w", [], { status: "error", errorKind: "expired" })).text, "sign-in expired");
  const exhausted = login("w", [{ ...quiet(100), resetsAt: NOW + 600 }, { ...week(100), resetsAt: NOW + DAY }],
    { activity: { lastIncreaseAt: NOW - 30 }, plan: "Claude Max 5x" });
  assert.deepEqual(line(exhausted), { kind: "usedup", text: "used up", at: NOW + DAY, tone: "urgent" },
    "used up beats spending now; back when every used-up window has reset");
  const blockedTwice = login("w", [{ ...quiet(100), resetsAt: NOW + 3600 }, { ...week(100), resetsAt: null }]);
  assert.deepEqual(line(blockedTwice), { kind: "usedup", text: "used up", at: null, tone: "urgent" },
    "a used-up window without a reset time still blocks: no back time");
  const endingSoon = login("w", [quiet(3)], { activity: { lastIncreaseAt: NOW - 60 },
    subscription: { endsAt: NOW + 10 * DAY, endsOn: "2030-12-03", ended: false } });
  assert.equal(line(endingSoon).kind, "ends", "the end date beats spending now");
  assert.equal(context.accountUsedUp(blockedTwice).resetsAt, null, "the hover card reads the same helper");
  assert.equal(context.accountUsedUp(login("w", [quiet(99.6)])), null, "room left is not used up");
  assert.equal(context.compactPercent(99.6, "Used"), 99, "a meter never rounds into used up");
  assert.equal(context.compactPercent(99.6, "Remaining"), 1);
  assert.equal(context.compactPercent(100, "Used") + "|" + context.compactPercent(100, "Remaining"), "100|0");
  assert.equal(context.compactPercent(31.4, "Used") + "|" + context.compactPercent(null, "Used"), "31|null");
  assert.equal(line({ ...work, plan: "Claude Max 5x" }, { kind: "switch", at: NOW - 60 }).kind, "spending");
  assert.deepEqual(line(login("p", [quiet(3)], { plan: "Claude Max 20x" }), { kind: "switch", at: NOW - 600 }),
    { kind: "switch", text: "switched", at: NOW - 600, tone: "accent" });
  assert.equal(line(login("p", [quiet(3)], { plan: "Claude Max 20x" }), { kind: "reset", at: NOW - 4 * HOUR }).text,
    "Claude Max 20x", "an event older than three hours gives way to the plan");
  assert.equal(line(login("omp-0123456789ab", [quiet(3)], { origin: "omp" })).text, "omp");
  assert.equal(line(login("k-0123abcd", [quiet(3)])).text, "key");
  assert.equal(line(login("w", [quiet(3)], { status: "ok", stale: true, plan: "Pro" })).kind, "stale");

  // Use: Omarchy's switch command, never anything an option parser could misread.
  assert.deepEqual(Array.from(context.accountUseArgv("claude", { accountId: "personal" })),
    ["omarchy", "agent", "account", "use", "claude", "personal"]);
  assert.deepEqual(Array.from(context.accountUseArgv("claude", { accountId: "main", primary: true })),
    ["omarchy", "agent", "account", "use", "claude", "primary"], "the built-in login is Omarchy's primary");
  assert.equal(context.accountUseArgv("claude", { accountId: "--help" }), null);
  assert.equal(context.accountUseArgv("claude", { accountId: "two words" }), null);
  assert.equal(context.accountUseArgv("../x", { accountId: "work" }), null);
  assert.equal(context.accountCanUse(personal, "single"), true);
  assert.equal(context.accountCanUse(work, "single"), false, "the account in use offers no Use");
  assert.equal(context.accountCanUse(personal, "together"), false);
  assert.equal(context.accountCanUse(login("k-0123abcd", [quiet(3)]), "single"), false, "keys have no Use");
  assert.equal(context.accountCanUse({ ...personal, proxy: { id: "p-00000001", name: "CLIProxyAPI" } }, "single"), false,
    "proxy accounts have no Use");

  // How new sessions pick an account: one text for the ACCOUNTS header and the hover card.
  assert.equal(context.accountModeText({ ...claude, accountSwitch: { mode: "auto", threshold: 95 } }, "single"),
    "Omarchy · switches at 95%");
  assert.equal(context.accountModeText({ ...claude, accountSwitch: { mode: "manual", threshold: 90 } }, "single"),
    "Omarchy · notifies at 90%");
  assert.equal(context.accountModeText(claude, "single"), "");
  assert.equal(context.accountModeText({ ...claude, pool: { source: "omp" } }, "together"), "Used together · omp");
  const throughProxy = (account) => ({ ...account, proxy: { id: "p-00000001", name: "CLIProxyAPI" } });
  assert.equal(context.accountModeText({ ...claude, accounts: claude.accounts.map(throughProxy) }, "together"), "Used together · CLIProxyAPI");
  assert.equal(context.accountModeText({ ...claude, accounts: [{ ...work, origins: ["omarchy", "omp"] }, personal] }, "together"), "Used together · omp", "an account omp also reads counts as omp");
  assert.equal(context.accountSourceKind({ accountId: "work", source: "Claude OAuth usage API" }), "omarchy",
    "source describes the API; only origin names the kind");
  assert.equal(context.accountSourceKind({ accountId: "a1", origin: "proxy" }), "proxy");
  assert.equal(context.accountSourceKind({ accountId: "a1", origin: "omarchy", proxy: { id: "p-00000001" } }), "proxy",
    "a reading that came through a proxy is the proxy's, whatever its origin there");
  assert.equal(context.accountSourceKind({ origin: "omp", accountId: "x" }), "omp");
  assert.equal(context.accountSourceKind({ accountId: "k-0123abcd" }), "key");
  assert.equal(context.accountSourceKind({ accountId: "primary" }), "key");
  assert.equal(context.accountSourceKind({ accountId: "omp-0123456789ab" }), "omp");
  assert.equal(context.accountSourceKind({ accountId: "" }), "omarchy", "one fallback for every surface");

  // One account state per provider: what the chip, its dots, the tile, the rows and the runway read.
  const stateOf = (provider, extra = {}) => plain(context.accountState(provider, { modes: "{}", nowSeconds: NOW,
    recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10, ...extra }));
  const single = stateOf(claude);
  assert.equal(single.mode, "single");
  assert.deepEqual(single.counted, [0]);
  assert.equal(single.value, 0);
  assert.deepEqual(single.spending, [true, false, false]);
  assert.deepEqual(single.inUse, [true, false, false], "in use: the active login, one at a time");
  assert.deepEqual(single.rings, ["ok", "ok", "critical"], "rings follow each account's tightest limit");
  assert.deepEqual(single.dots.dots.map((dot) => [dot.index, dot.state, dot.counted, dot.spending]),
    [[0, "ok", true, true], [1, "ok", false, false], [2, "critical", false, false]]);
  const weeklyBound = login("tight", [quiet(10), week(80)]);
  assert.deepEqual(stateOf({ id: "claude", accounts: [work, weeklyBound] }).rings, ["ok", "warning"],
    "an account at warning on its weekly limit rings warning whatever window a chip shows");
  const together = stateOf(claude, { modes: '{"claude":"together"}', recentByAccount: { "claude@spare": NOW - 30 } });
  assert.equal(together.mode, "together");
  assert.deepEqual(together.counted, [0, 2], "together: every account spending now");
  assert.deepEqual(together.inUse, [false, false, false], "nothing is \"in use\" when accounts are used together");
  assert.deepEqual(together.order, [2, 0, 1], "rows: least headroom first");
  assert.deepEqual(together.stable, [0, 1, 2], "dots keep the stable order");
  const proxyAccounts = [0, 1, 2].map((i) => ({ id: "codex", accountId: String(i), status: "ok", origin: "proxy",
    windows: [{ ...quiet([30, 60, 90][i]), id: "primary" }] }));
  const proxied = { id: "codex", status: "ok", accountId: "2", accounts: proxyAccounts };
  const viaProxy = stateOf(proxied, { recentByAccount: context.mergeRecentActivity(null,
    [{ id: "codex", status: "ok", accountId: "1", lastUsedAt: NOW - 30 }, { id: "codex", status: "ok", accountId: "0", lastUsedAt: NOW - 3600 }]) });
  assert.equal(viaProxy.mode, "together");
  assert.deepEqual(viaProxy.counted, [1], "through a proxy the account that just served a request is counted, not an hour-old last one");
  assert.equal(viaProxy.value, 1);
  assert.deepEqual(viaProxy.inUse, [false, false, false]);
  assert.deepEqual(stateOf(proxied).counted, [2], "nothing spending: the least headroom");
  const many = { id: "claude", accounts: ["a", "b", "c", "d", "e"].map((id) => login(id, [quiet(10)])) };
  const manyState = stateOf(many, { modes: '{"claude":"together"}', recentByAccount: { "claude@e": NOW } });
  assert.deepEqual(manyState.dots.dots.map((dot) => dot.index), [0, 1, 4], "five accounts: three dots, the counted one kept");
  assert.equal(manyState.dots.extra, 2);
  assert.equal(manyState.dots.dots[2].counted, true);
  assert.deepEqual(stateOf({ id: "claude", accounts: [work] }).dots, { dots: [], extra: 0 }, "one account, no dots");
  assert.equal(context.accountState({ id: "claude" }, {}), null);
  assert.deepEqual(Array.from(context.pickAccounts([2, 0, 1, 3], [3], 2)), [2, 3], "counted first, listed in order");

  // Clock times: the time today or within 12 hours, the weekday within six days, the date beyond.
  const at = (hours) => NOW + hours * HOUR;
  assert.equal(context.clockPattern(at(2), NOW, "HH:mm"), "HH:mm");
  assert.equal(context.clockPattern(at(-11), NOW, "h:mm AP"), "h:mm AP");
  assert.equal(context.clockPattern(at(20), NOW, "HH:mm"), new Date(at(20) * 1000).toDateString() === new Date(NOW * 1000).toDateString()
    ? "HH:mm" : "ddd HH:mm", "20 hours ahead carries the weekday unless it is still today");
  assert.equal(context.clockPattern(at(5 * 24), NOW, "HH:mm"), "ddd HH:mm");
  assert.equal(context.clockPattern(at(10 * 24), NOW, "HH:mm"), "d MMM HH:mm", "a monthly reset names its date");
  assert.equal(context.clockPattern("never", NOW, "HH:mm"), "HH:mm");

  // Forecast: where this pace takes a limit by its reset.
  const hot = context.windowForecast(rising(70, 0.01), NOW);
  assert.ok(Math.abs(hot.rate - 0.01) < 1e-9, "the projection's rate is exposed");
  assert.equal(hot.runsOut, true);
  assert.ok(Math.abs(hot.runsOutAt - (NOW + 3000)) < 1);
  assert.equal(hot.projected, 100);
  assert.deepEqual(plain(context.forecastSegment(hot, "Used")), { from: 0.7, to: 1, runsOut: true });
  assert.deepEqual(plain(context.forecastSegment(hot, "Remaining")), { from: 0, to: 0.3, runsOut: true },
    "Remaining: the part of the fill this pace spends");
  assert.deepEqual(plain(context.forecastText(hot, clock)), { text: "runs out @3000 · 1h 40m early", urgent: true });
  const calm = context.windowForecast(rising(20, 0.002), NOW);
  assert.equal(calm.runsOut, false);
  assert.ok(Math.abs(calm.projected - 38) < 0.01, "20% + 0.002%/s over 9000 s");
  assert.equal(context.forecastText(calm, clock).text, "lasts until reset");
  assert.equal(context.forecastSegment(context.windowForecast(quiet(20), NOW), "Used"), null, "no rate, no forecast segment");
  assert.equal(context.forecastText(context.windowForecast({ ...quiet(100) }, NOW), clock).text, "used up");

  // Live meters: still unless the account is spending; the beat quickens with the pressure on the limit.
  assert.equal(context.liveMeter(hot, false, "Used").moving, false, "not spending, not moving");
  assert.equal(context.liveMeter(context.windowForecast(quiet(100), NOW), true, "Used").moving, false, "a used-up limit does not move");
  const live = context.liveMeter(hot, true, "Used");
  assert.ok(Math.abs(live.pressure - 3) < 1e-9, "0.01%/s against the 30% left over 9000 s");
  assert.ok(Math.abs(live.ratePerHour - 36) < 1e-9);
  assert.equal(live.period, 1.2, "pressure 3 beats at the floor: a quicker beat reads as a flicker");
  assert.deepEqual([live.start, live.end, live.runsOut], [0.7, 1, true], "the sweep runs from the fill's edge to the end");
  const draining = context.liveMeter(hot, true, "Remaining");
  assert.ok(Math.abs(draining.start - 0.3) < 1e-9 && draining.end === 0, "Remaining: the sweep runs leftward to what is left at reset");
  const easy = context.liveMeter(calm, true, "Used");
  assert.ok(easy.pressure < 1 && easy.period > live.period, "a pace that lasts beats slower");
  assert.ok(context.liveMeter(context.windowForecast({ ...quiet(1) }, NOW), true, "Used").period === 3.2, "no rate, the slowest beat");
  assert.equal(context.liveMeter(context.windowForecast({ ...quiet(1) }, NOW), true, "Used").start, -1, "no rate, no sweep");
  // Animations run on the absolute clock, so their speed must hold still from one second's tick to the next:
  // a drifting beat jumped every meter to a new phase each second. Pressure drifts; tempo and beat do not.
  const later = context.liveMeter(context.windowForecast(rising(20, 0.002), NOW + 1), true, "Used");
  assert.ok(later.pressure !== easy.pressure, "the pressure drifts as the reset nears");
  assert.deepEqual([later.tempo, later.period], [easy.tempo, easy.period], "one second later the tempo and the beat are the same");
  assert.equal(easy.tempo, 0.25, "the pressure in steps of 0.25: " + easy.pressure);

  // Live figure: the reading plus what the rate adds since, capped at 15 minutes and at 100.
  assert.equal(context.liveEstimate(hot, NOW - 100, NOW, true), 71);
  assert.equal(context.liveEstimate(hot, NOW - 100, NOW, false), 70, "not spending, the reading");
  assert.equal(context.liveEstimate(hot, NOW - 3600, NOW, true), 79, "at most 15 minutes of extrapolation");
  assert.equal(context.liveEstimate(context.windowForecast(rising(99.5, 0.01), NOW), NOW - 600, NOW, true), 100);
  assert.equal(context.liveEstimate(hot, NOW + 5, NOW, true), 70, "a reading from the future adds nothing");

  // Scrub: below the fill, when use passed that point; above it, when this pace gets there.
  const scrubbed = rising(70, 0.01);
  assert.deepEqual(plain(context.meterScrub(scrubbed, 50, "Used", NOW)), { kind: "passed", percent: 50, at: NOW - 1800 });
  assert.equal(context.scrubText(context.meterScrub(scrubbed, 50, "Used", NOW), "Used", clock), "50% · passed @-1800");
  assert.deepEqual(plain(context.meterScrub(scrubbed, 85, "Used", NOW)), { kind: "at", percent: 85, at: NOW + 1500 });
  assert.equal(context.scrubText(context.meterScrub(scrubbed, 85, "Used", NOW), "Used", clock), "85% · at @1500 at this pace");
  assert.equal(context.meterScrub(rising(20, 0.002), 90, "Used", NOW).kind, "after-reset");
  assert.equal(context.meterScrub(quiet(20), 90, "Used", NOW).kind, "idle");
  assert.equal(context.scrubText(context.meterScrub(quiet(20), 90, "Used", NOW), "Used", clock), "90% · not being used now");
  assert.equal(context.meterScrub(scrubbed, 10, "Used", NOW).kind, "earlier", "before the first sample of the window");
  assert.equal(context.scrubText(context.meterScrub(scrubbed, 50, "Remaining", NOW), "Remaining", clock),
    "50% left · passed @-1800", "Remaining reads the same point as what was left");

  // Runway, one at a time: the in-use account runs out, the next takes over at the same pace.
  const runwayOf = (accounts, mode, counted) => plain(context.accountRunway({ id: "claude", accounts }, mode, counted, NOW,
    context.accountOrder(accounts, mode)));
  const first = login("work", [rising(70, 0.01), week(31)], { active: true });
  const takeover = runwayOf([first, login("personal", [quiet(20), week(39)])], "single", [0]);
  assert.equal(takeover.horizon, SESSION / 2);
  assert.deepEqual(takeover.lanes.map((lane) => [lane.index, lane.kind, Math.round(lane.start), Math.round(lane.end)]),
    [[0, "runs", 0, 3000], [1, "takesover", 3000, 9000]]);
  assert.equal(takeover.gap, 0, "Personal lasts until the reset");
  assert.equal(takeover.spending, true);
  const gap = runwayOf([first, login("personal", [quiet(60), week(39)])], "single", [0]);
  assert.deepEqual(gap.lanes.map((lane) => [lane.kind, Math.round(lane.end)]), [["runs", 3000], ["runs", 7000]]);
  assert.equal(Math.round(gap.gap), 2000, "both run out 2000 s before the reset");
  const blocked = runwayOf([login("work", [quiet(100)], { active: true }), login("personal", [quiet(90)])], "single", [0]);
  assert.deepEqual(blocked.lanes.map((lane) => lane.kind), ["usedup", "lasts"], "the next account takes over at once");
  assert.equal(blocked.gap, 0);
  const empty = runwayOf([login("work", [quiet(100)], { active: true }), login("personal", [quiet(100)])], "single", [0]);
  assert.equal(empty.gap, SESSION / 2, "every account used up: the whole wait is a gap");
  const restful = runwayOf([login("work", [quiet(10)], { active: true }), login("personal", [quiet(20)])], "single", [0]);
  assert.deepEqual(restful.lanes.map((lane) => lane.kind), ["lasts", "notneeded"]);
  assert.equal(restful.spending, false);
  // Together: every account runs down side by side, each at its own pace.
  const both = runwayOf([first, login("personal", [rising(60, 0.005), week(39)])], "together", [0, 1]);
  assert.deepEqual(both.lanes.map((lane) => [lane.index, lane.kind, Math.round(lane.start), Math.round(lane.end)]),
    [[0, "runs", 0, 3000], [1, "runs", 0, 8000]]);
  assert.equal(Math.round(both.gap), 1000);
  const oneIdle = runwayOf([first, login("personal", [quiet(60)])], "together", [0]);
  assert.equal(oneIdle.gap, 0, "an account not being spent lasts, so there is no gap");
  assert.deepEqual(oneIdle.lanes.map((lane) => !!lane.idle), [false, true], "the account not being spent is marked idle");
  // A provider without accounts is its own single lane.
  const solo = plain(context.accountRunway({ id: "claude", status: "ok", windows: [rising(70, 0.01)] }, "single", [], NOW, []));
  assert.deepEqual(solo.lanes.map((lane) => lane.kind), ["runs"]);
  assert.equal(Math.round(solo.gap), 6000);
  assert.equal(context.accountRunway({ id: "kimi", status: "ok", windows: [week(40)] }, "single", [], NOW, []), null,
    "no short window, no runway");
  const runwayPool = { id: "claude", status: "ok", accounts: [login("work", [week(45)]), login("personal", [week(45)]), login("ultra", [quiet(10)])] };
  assert.equal(context.poolLine(runwayPool, { windowSeconds: WEEK }), "55% left this week across 2 accounts");
  const failedPool = { id: "claude", status: "ok", accounts: [login("work", [week(45)]), { accountId: "broken", status: "error", windows: [] }] };
  assert.equal(context.poolLine(failedPool, { windowSeconds: WEEK }), "55% left this week across 1 of 2 accounts",
    "an account that failed without a reading is in the pool but not counted, so the line says so");
  assert.equal(context.poolLine({ id: "claude", status: "ok", accounts: [login("work", [week(45)])] }, { windowSeconds: SESSION }), "",
    "no account carries the 5-hour window, so no pool line");
  assert.equal(context.poolLine({ id: "claude", status: "ok", accounts: [login("work", [quiet(45)])] }, { windowSeconds: SESSION }), "",
    "one account is no pool, so no pool line");

  // The pool total of a window: what is left across the accounts that carry it, as a mean share of the
  // accounts with a reading. An Ultra with no 5-hour limit is out of the 5-hour pool, a stale reading counts,
  // an ended subscription is out, and an account that failed without any reading counts in `total` only.
  const poolOf = (accounts, selector = "session") => context.poolTotal({ id: "claude", name: "Claude Code", status: "ok", accounts }, selector);
  const poolWork = login("work", [quiet(60)]);
  const poolPersonal = login("personal", [quiet(20)]);
  const poolUltra = login("ultra", [week(10)]);
  assert.deepEqual(plain(poolOf([poolWork, poolPersonal])), { percent: 60, counted: 2, total: 2, window: "session" });
  assert.deepEqual(plain(poolOf([poolWork, poolPersonal, poolUltra])), { percent: 60, counted: 2, total: 2, window: "session" }, "an Ultra with no 5-hour limit is out of the 5-hour pool");
  assert.deepEqual(plain(poolOf([poolWork, poolPersonal, poolUltra], "weekly")), { percent: 90, counted: 1, total: 1, window: "weekly" });
  assert.deepEqual(plain(poolOf([poolWork, poolPersonal, login("stale", [quiet(80)], { status: "error" })])), { percent: 47, counted: 3, total: 3, window: "session" }, "a stale reading still counts");
  assert.deepEqual(plain(poolOf([poolWork, poolPersonal, { id: "claude", accountId: "broken", status: "error", windows: [] }])), { percent: 60, counted: 2, total: 3, window: "session" }, "an account that failed without a reading is counted in the total only");
  assert.deepEqual(plain(poolOf([poolWork, poolPersonal, login("old", [quiet(10)], { subscription: { ended: true } })])), { percent: 60, counted: 2, total: 2, window: "session" }, "an ended subscription is out");
  assert.deepEqual(plain(context.poolTotal(context.withoutHiddenAccounts([{ id: "claude", name: "Claude Code", status: "ok", accounts: [poolWork, poolPersonal, poolUltra] }], '{"claude":["personal"]}')[0], "session")), { percent: 40, counted: 1, total: 1, window: "session" }, "a hidden account is out");
  assert.equal(poolOf([]), null, "no account in the pool");
  assert.deepEqual(plain(context.poolTotal({ id: "kimi", status: "ok", windows: [quiet(30)] }, "session")), { percent: 70, counted: 1, total: 1, window: "session" }, "a provider without accounts is its own pool");
  // The menu bar's default window is auto: the pool chip shows the window whose pool has the least left.
  assert.deepEqual(plain(poolOf([poolWork, poolPersonal, poolUltra], "auto")), { percent: 60, counted: 2, total: 2, window: "session" },
    "auto pools the 5-hour window when its pool has less left than the weekly one");
  assert.deepEqual(plain(poolOf([login("work", [quiet(10), week(80)]), login("personal", [quiet(10), week(70)])], "auto")),
    { percent: 25, counted: 2, total: 2, window: "weekly" }, "and the weekly window when that pool has less left");

  // Events: the first reading seeds; then a switch, a reset after heavy use, and an omp sign-in lost.
  const team = (active, workUsed) => ({ id: "claude", name: "Claude Code", status: "ok", accounts: [
    login("work", [quiet(workUsed), week(31)], { active: active === "work" }),
    login("personal", [quiet(3), week(39)], { active: active === "personal" }),
  ] });
  const seeded = context.accountEvents({}, [team("work", 90)], NOW, 25);
  assert.equal(seeded.events.length, 0, "the first reading only seeds");
  const switched = context.accountEvents(seeded.state, [team("personal", 96)], NOW + 900, 25);
  assert.equal(switched.events.length, 1);
  assert.deepEqual(plain(switched.events[0]), { id: "switch|claude|personal|" + (NOW + 900), kind: "switch",
    provider: "claude", accountId: "personal", from: "work", fromUsed: 96, label: "", at: NOW + 900 });
  const names = { work: "Work", personal: "Personal" };
  assert.equal(context.eventNoticeText(switched.events[0], team("personal", 96), names, () => "16:27", false),
    "Omarchy moved new Claude sessions to Personal at 16:27: Work reached 96%. Running sessions stay on Work.");
  assert.equal(context.eventNoticeText(switched.events[0], team("personal", 96), names, () => "16:27", true),
    "New Claude sessions now use Personal. Running sessions stay on Work.");
  const proxyPair = (best) => ({ id: "codex", status: "ok", accountId: best, accounts: [
    { id: "codex", accountId: "a1", status: "ok", windows: [quiet(10)] },
    { id: "codex", accountId: "a2", status: "ok", windows: [quiet(20)] }] });
  const proxySeed = context.accountEvents({}, [proxyPair("a1")], NOW, 25);
  assert.equal(context.accountEvents(proxySeed.state, [proxyPair("a2")], NOW + 900, 25).events.length, 0,
    "a proxy's summary following headroom is no switch");
  const before = { id: "codex", name: "OpenAI Codex", status: "ok", windows: [{ ...quiet(92), id: "primary", resetsAt: NOW - 30 }] };
  const after = { id: "codex", name: "OpenAI Codex", status: "ok", windows: [{ ...quiet(2), id: "primary", resetsAt: NOW + SESSION - 30 }] };
  const resetSeed = context.accountEvents({}, [before], NOW - 60, 25);
  const reset = context.accountEvents(resetSeed.state, [after], NOW, 25);
  assert.equal(reset.events.length, 1);
  assert.equal(reset.events[0].kind, "reset");
  assert.equal(reset.events[0].at, NOW - 30, "a reset happened when the old window ended");
  assert.equal(context.eventNoticeText(reset.events[0], after, {}, () => "18:02", false), "Codex's 5-hour limit reset at 18:02.");
  const lightSeed = context.accountEvents({}, [{ ...before, windows: [{ ...quiet(40), id: "primary", resetsAt: NOW - 30 }] }], NOW - 60, 25);
  assert.equal(context.accountEvents(lightSeed.state, [after], NOW, 25).events.length, 0, "a lightly used limit resets quietly");
  const idleAfter = { ...after, windows: [{ ...quiet(0), id: "primary", resetsAt: null }] };
  assert.equal(context.accountEvents(resetSeed.state, [idleAfter], NOW, 25).events.length, 1,
    "a window whose provider reports no reset time once idle has reset too, as the chip flashes it");
  const rollingSeed = context.accountEvents({}, [{ ...before, windows: [{ ...quiet(92), id: "primary", resetsAt: null }] }], NOW - 60, 25);
  assert.equal(context.accountEvents(rollingSeed.state, [{ ...before, windows: [{ ...quiet(70), id: "primary", resetsAt: null }] }], NOW, 25)
    .events.length, 0, "a rolling window shedding old use is no reset");
  const ompAccount = (status) => ({ id: "claude", status: "ok", accounts: [
    login("main", [quiet(5)], { active: true, origin: "signin" }),
    { id: "claude", accountId: "omp-0123456789ab", origin: "omp", status, errorKind: status === "error" ? "expired" : "", windows: [] }] });
  const ompSeed = context.accountEvents({}, [ompAccount("ok")], NOW, 25);
  const expired = context.accountEvents(ompSeed.state, [ompAccount("error")], NOW + 900, 25);
  assert.equal(expired.events.length, 1);
  assert.equal(context.eventNoticeText(expired.events[0], ompAccount("error"), { "omp-0123456789ab": "Team" }, clock, false),
    "Team is signed out of omp on this computer. Sign in again there.");
  assert.equal(context.eventNoticeText({ ...expired.events[0], where: "devbox" }, ompAccount("error"), {}, clock, false),
    "An account is signed out of omp on devbox. Sign in again there.");
  assert.equal(context.eventNoticeText(expired.events[0], ompAccount("error"), { "omp-0123456789ab": "me@example.com" }, clock, false),
    "me@example.com is signed out of omp on this computer. Sign in again there.", "a name stays as it is written");
  assert.equal(context.accountEvents(expired.state, [ompAccount("error")], NOW + 1800, 25).events.length, 0, "said once");

  // An ended subscription: one line that says so, an error ring, and the bottom of the list.
  const ended = (accountId, windows, extra = {}) => login(accountId, windows, { subscription: { ended: true }, plan: "Claude Pro", ...extra });
  assert.deepEqual(line(ended("old", [quiet(3)], { activity: { lastIncreaseAt: NOW - 30 } })),
    { kind: "ended", text: "Subscription ended", at: null, tone: "urgent" }, "ended beats spending now and the plan");
  assert.equal(line(ended("old", [], { status: "error", errorKind: "rate_limited" })).text, "Subscription ended",
    "ended beats the provider's error");
  assert.equal(line(login("old", [quiet(3)], { subscription: { ended: false }, plan: "Claude Pro" })).text, "Claude Pro");
  const withEnded = [ended("old", [quiet(95)]), login("work", [quiet(50)], { active: true }), login("personal", [quiet(20)])];
  assert.deepEqual(Array.from(context.accountOrder(withEnded, "single")), [1, 2, 0], "ended goes last one at a time");
  assert.deepEqual(Array.from(context.accountOrder(withEnded, "together")), [1, 2, 0],
    "and together, however little room it reports");
  assert.deepEqual(stateOf({ id: "claude", accounts: withEnded }).rings, ["error", "ok", "ok"], "an ended account rings as an error");
  // It counts toward nothing: together it is never counted, spending or not. One at a time the account in use
  // stays counted once it has ended, so the chip keeps showing where new sessions still go.
  const endedTeam = { id: "claude", accountId: "work", accounts: withEnded };
  const togetherEnded = stateOf(endedTeam, { modes: '{"claude":"together"}' });
  assert.deepEqual([togetherEnded.counted, togetherEnded.value], [[1], 1], "the least headroom among the live accounts");
  assert.deepEqual(stateOf(endedTeam, { modes: '{"claude":"together"}', recentByAccount: { "claude@old": NOW - 30 } }).counted, [1],
    "an ended account spending now is not counted either");
  assert.equal(context.leastHeadroomIndex(withEnded, null), 1);
  const noLimits = { id: "claude", accountId: "old", accounts: [ended("old", [], { active: true }), login("work", [])] };
  assert.deepEqual(stateOf(noLimits, { modes: '{"claude":"together"}' }).counted, [1],
    "together without a limit to compare, the live account is counted, not the ended one in use");
  const endedInUse = { id: "claude", accountId: "old", accounts: [ended("old", [quiet(95)], { active: true }), login("work", [quiet(50)])] };
  const stuck = stateOf(endedInUse);
  assert.deepEqual([stuck.mode, stuck.counted, stuck.value, stuck.inUse], ["single", [0], 0, [true, false]],
    "one at a time, the ended account in use stays counted");
  // The runway has no lane for it, and its limits make no reset notice.
  const sharing = [ended("old", [rising(70, 0.01)]), login("work", [rising(60, 0.005)])];
  assert.deepEqual(runwayOf(sharing, "together", [1]).lanes.map((lane) => lane.index), [1], "together: no lane for the ended account");
  const stuckRunway = runwayOf([ended("old", [rising(70, 0.01)], { active: true }), login("work", [rising(60, 0.005)])], "single", [0]);
  assert.deepEqual([stuckRunway.base, stuckRunway.lanes.map((lane) => lane.index)], [1, [1]],
    "one at a time: the live account is the runway, not the ended one in use");
  assert.equal(context.accountRunway({ id: "claude", status: "ok", subscription: { ended: true }, windows: [rising(70, 0.01)] },
    "single", [], NOW, []), null, "a provider whose only reading has ended has no runway");
  assert.equal(stuckRunway.endedInUse, 0, "and it names the ended account in use, which the card asks to leave");
  assert.equal(runwayOf(sharing, "together", [1]).endedInUse, -1, "together, no account is the one in use");
  assert.equal(context.accountCanUse(ended("old", []), "single"), false, "an ended account without money offers no Use");
  assert.equal(context.accountCanUse(ended("old", [], { credits: { remaining: 5, spendable: 5, currency: "USD" } }), "single"),
    true, "with money left it still does: that money spends");
  assert.equal(context.endedWithoutMoney(ended("old", [])), true, "ended with no money left");
  assert.equal(context.endedWithoutMoney(ended("old", [], { credits: { remaining: 5, spendable: 5, currency: "USD" } })), false,
    "ended but money left: not ended-without-money");
  assert.equal(context.endedWithoutMoney(login("w", [quiet(3)])), false, "a live subscription is not ended");
  const endedSeed = context.accountEvents({}, [{ ...before, subscription: { ended: true } }], NOW - 60, 25);
  assert.equal(context.accountEvents(endedSeed.state, [{ ...after, subscription: { ended: true } }], NOW, 25).events.length, 0,
    "an ended account's limit resets quietly");
}
console.log("1.9 QmlLimits accounts, forecast and runway: passed");

// Manual "Subscription ends" dates (`subscriptionEnds`: provider id → account id → YYYY-MM-DD): the last day of
// a subscription that will not renew. It runs through that day and is ended from the day after on.
{
  const plain = (value) => JSON.parse(JSON.stringify(value));
  // Local noon of a calendar day, so the day is the same in every time zone.
  const epoch = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d, 12).getTime() / 1000 };
  const provider = { id: "claude", name: "Claude Code", status: "ok", accountId: "main", active: true, accounts: [
    { id: "claude", status: "ok", accountId: "main", active: true, origin: "omarchy", windows: [] },
    { id: "claude", status: "ok", accountId: "omp-0123456789ab", active: false, origin: "omp", windows: [] },
  ] };
  const accountOf = (reading, accountId) => reading.accounts.find((account) => account.accountId === accountId);
  const raw = context.setSubscriptionEnds("{}", "claude", "omp-0123456789ab", "2030-06-10");
  assert.equal(raw, '{"claude":{"omp-0123456789ab":"2030-06-10"}}');
  const lastDay = context.withSubscriptionEnds([provider], raw, epoch("2030-06-10"))[0];
  const nextDay = context.withSubscriptionEnds([provider], raw, epoch("2030-06-11"))[0];
  assert.equal(context.subscriptionEnded(accountOf(lastDay, "omp-0123456789ab")), false, "the end date itself is still subscribed");
  assert.equal(context.subscriptionEnded(accountOf(nextDay, "omp-0123456789ab")), true, "ended from the day after");
  assert.equal(context.subscriptionEnded(accountOf(nextDay, "main")), false, "the other accounts have no date");
  assert.equal(accountOf(lastDay, "omp-0123456789ab").subscription.endsOn, "2030-06-10");
  assert.equal(context.withSubscriptionEnds([provider], raw, epoch("2030-06-01"))[0].accounts[1].subscription.ended, false,
    "a date ahead is not ended");
  assert.equal(context.setSubscriptionEnds(raw, "claude", "omp-0123456789ab", ""), "{}", "clearing removes the key");
  assert.deepEqual(plain(context.withSubscriptionEnds([provider], "{}", epoch("2030-06-11"))[0]), plain(provider),
    "without dates the reading is left as it was");
  assert.equal(context.setSubscriptionEnds("{}", "claude", "main", "2030-02-30"), "{}", "a date that is not real is ignored");
  assert.equal(context.setSubscriptionEnds("{}", "claude", "main", "10/06/2030"), "{}", "only YYYY-MM-DD");
  // A subscription the provider reports as ended stays ended, whatever the date says.
  const reported = { ...provider, accounts: [provider.accounts[0], { ...provider.accounts[1], subscription: { ended: true } }] };
  assert.equal(context.subscriptionEnded(accountOf(context.withSubscriptionEnds([reported], raw, epoch("2030-06-01"))[0], "omp-0123456789ab")), true,
    "a provider's own ended stays");
  // A date Codex reports wins over the manual one, and is judged on its own day.
  const providerDated = { ...provider, accounts: [provider.accounts[0], { ...provider.accounts[1], subscription: { source: "provider", ended: false, endsAt: epoch("2030-07-01") } }] };
  assert.deepEqual(plain(accountOf(context.withSubscriptionEnds([providerDated], raw, epoch("2030-06-11"))[0], "omp-0123456789ab").subscription),
    { source: "provider", ended: false, endsAt: epoch("2030-07-01"), endsOn: "2030-07-01" }, "the provider's date beats the manual one");
  assert.equal(context.subscriptionEnded(accountOf(context.withSubscriptionEnds([providerDated], raw, epoch("2030-07-01"))[0], "omp-0123456789ab")), true,
    "the provider's date ends the subscription on its day");
  // A date Codex reports with no manual setting ends the subscription too: the row, the detail and the export read it.
  const codex = { id: "codex", name: "Codex", status: "ok", accountId: "main", active: true, windows: [], accounts: [
    { id: "codex", status: "ok", accountId: "main", active: true, origin: "omarchy", windows: [], subscription: { source: "provider", ended: false, endsAt: epoch("2030-12-03") } }] };
  const codexAt = (now) => context.withSubscriptionEnds([codex], "{}", now)[0].accounts[0];
  assert.equal(codexAt(epoch("2030-11-20")).subscription.endsOn, "2030-12-03", "the provider's day is the end date");
  assert.equal(context.accountStatusLine(codexAt(epoch("2030-11-20")), false, epoch("2030-11-20"), null).text, "Ends 3 Dec", "the row shows Codex's end");
  assert.equal(context.subscriptionEnded(codexAt(epoch("2030-12-03"))), true, "Codex's day ends it");
  assert.equal(JSON.parse(context.exportSnapshot([context.withSubscriptionEnds([codex], "{}", epoch("2030-11-20"))[0]], epoch("2030-11-20"), false))
    .providers[0].accounts[0].subscriptionEnds, "2030-12-03", "the export carries Codex's end");
  // The day a provider reports, for the settings line: "" unless the provider dated it.
  assert.equal(context.providerSubscriptionEndsOn({ source: "provider", ended: false, endsAt: epoch("2030-07-01") }), "2030-07-01",
    "a provider's end day");
  assert.equal(context.providerSubscriptionEndsOn({ source: "manual", endsAt: epoch("2030-07-01") }), "", "a manual date is not the provider's");
  // One login (no accounts, no accountId) is "main", so its manual end date applies to it.
  const oneLogin = { id: "claude", name: "Claude Code", status: "ok", active: true, windows: [] };
  assert.equal(context.subscriptionEnded(context.withSubscriptionEnds([oneLogin], context.setSubscriptionEnds("{}", "claude", "main", "2030-06-10"), epoch("2030-06-11"))[0]), true,
    "a one login's end date ends it");
  assert.equal(context.providerSubscriptionEndsOn(undefined), "", "no subscription, no day");
  // The row says when a dated subscription stops: "Ends <date>" within 30 days, urgent within 7 days.
  const statusAt = (iso, now, extra = {}) => context.accountStatusLine(context.withSubscriptionEnds([{ id: "claude", name: "Claude Code",
    status: "ok", accountId: "main", active: true, windows: [], ...extra }], context.setSubscriptionEnds("{}", "claude", "main", iso), now)[0], false, now, null);
  const endsAt = new Date(2030, 5, 11).getTime() / 1000; // local midnight: the instant a 10 Jun end date stops the subscription
  assert.deepEqual(plain(statusAt("2030-06-10", endsAt - 30 * DAY)), { kind: "ends", text: "Ends 10 Jun", at: null, tone: "dim" },
    "the row shows the end date 30 days out");
  assert.equal(statusAt("2030-06-10", endsAt - 30 * DAY - 1).text.startsWith("Ends"), false, "no end date more than 30 days out");
  assert.equal(statusAt("2030-06-10", endsAt - 7 * DAY).tone, "urgent", "urgent 7 days out");
  assert.equal(statusAt("2030-06-10", endsAt - 7 * DAY - 1).tone, "dim", "not urgent more than 7 days out");
  assert.equal(statusAt("2030-12-03", epoch("2030-12-04") - 3 * DAY).text, "Ends 3 Dec", "day without a leading zero");
  assert.equal(statusAt("2030-06-10", endsAt).text, "Subscription ended", "ended from the day after");
  assert.equal(statusAt("2030-06-10", endsAt - DAY, { status: "error", errorKind: "rate_limited" }).text, "rate limited",
    "an error still wins over the end date");
  // The row shows the largest leftover: after the end date within 30 days, or on its own; a row with neither keeps its plan.
  const weekly = { id: "weekly", label: "Weekly limit", used: 40, remaining: 60, windowSeconds: WEEK, resetsAt: NOW + WEEK / 2, samples: [] };
  const planned = { id: "claude", name: "Claude Code", status: "ok", accountId: "main", active: true, plan: "Claude Max 5x", windows: [weekly] };
  assert.deepEqual(plain(context.accountStatusLine(planned, false, NOW, null)), { kind: "leftover", text: "20% left over", at: null, tone: "dim" },
    "a leftover with no near end date stands alone, in place of the plan");
  const planOnly = { ...planned, windows: [] };
  assert.equal(context.accountStatusLine(planOnly, false, NOW, null).text, context.accountPlanLabel(planOnly), "a row with neither keeps its plan");
  const dated = context.accountStatusLine({ id: "claude", name: "Claude Code", status: "ok", accountId: "main", active: true, windows: [weekly],
    subscription: { endsAt: NOW + 20 * DAY, endsOn: "1970-01-13", source: "manual", ended: false } }, false, NOW, null);
  assert.equal(dated.text, "Ends 13 Jan · 20% left over", "the end date, then the leftover");
  assert.equal(dated.kind, "ends");
  // The limit card's verdict states the leftover, at the reset or at the subscription end, with the daily share.
  const clockOf = (t) => "at " + t
  const leftoverAtReset = context.windowLeftover(weekly, null, NOW)
  assert.equal(context.forecastText(context.windowForecast(weekly, NOW), clockOf, leftoverAtReset).text,
    "20% left over · use 17%/day", "the verdict at the reset");
  const endingSoon = { subscription: { endsAt: NOW + 2 * DAY, endsOn: "1970-01-13", source: "manual", ended: false } }
  const leftoverAtEnd = context.windowLeftover(weekly, endingSoon, NOW)
  assert.equal(leftoverAtEnd.deadline, "end", "the subscription end comes first");
  assert.match(context.forecastText(context.windowForecast(weekly, NOW), clockOf, leftoverAtEnd).text,
    /^\d+% left over when it ends · use 30%\/day$/, "the verdict at the subscription end");
  assert.equal(context.forecastText(context.windowForecast(weekly, NOW), clockOf).text, "lasts until reset",
    "no leftover, the verdict stays as it was");
  // A window nobody has used yet leaves its whole share over, the same as the row's leftover.
  const unusedWeek = { used: 0, windowSeconds: WEEK, resetsAt: NOW + WEEK / 2, samples: holding(weekStart, NOW, 0) };
  assert.equal(context.forecastText(context.windowForecast(unusedWeek, NOW), clockOf, context.windowLeftover(unusedWeek, null, NOW)).text,
    "100% left over · use 29%/day", "an unused window states its leftover, not 'not used yet'");
  // The JSON export carries the end date beside subscriptionEnded, on each account and on the provider.
  const exportOf = (raw) => JSON.parse(context.exportSnapshot(context.withSubscriptionEnds([provider], raw, epoch("2030-06-01")),
    epoch("2030-06-01"), false)).providers[0];
  assert.deepEqual(exportOf(raw).accounts.map((row) => row.subscriptionEnds), [null, "2030-06-10"],
    "each account exports its end date, or null");
  assert.equal(exportOf(raw).subscriptionEnds, null, "the provider has no date of its own");
  assert.equal(exportOf(context.setSubscriptionEnds("{}", "claude", "main", "2030-06-10")).subscriptionEnds, "2030-06-10",
    "the provider exports the date of the account in use");
  // Settings reads the date it shows for one account back out of the setting.
  assert.equal(context.subscriptionEndOf(raw, "claude", "omp-0123456789ab"), "2030-06-10");
  assert.equal(context.subscriptionEndOf(raw, "claude", "main"), "");
  assert.equal(context.subscriptionEndOf("{}", "claude", "main"), "");
  // The panel and the row say the last day as "3 Dec"; the year shows only when it is not the current year.
  const thisYear = epoch("2030-06-01");
  assert.equal(context.subscriptionEndText("2030-12-03", thisYear), "3 Dec", "this year: no year");
  assert.equal(context.subscriptionEndText("2031-01-05", thisYear), "5 Jan 2031", "next year: the year shows");
  assert.equal(context.subscriptionEndText("2030-06-10", epoch("2031-02-01")), "10 Jun 2030", "a year past: the year shows");
  assert.equal(context.subscriptionEndText("2030-06-10", null), "10 Jun 2030", "no clock: the year shows");
  assert.equal(context.subscriptionEndText("10/06/2030", thisYear), "", "only YYYY-MM-DD");
  assert.equal(context.subscriptionEndText("", thisYear), "", "no date, no text");
  assert.equal(statusAt("2031-01-05", epoch("2030-12-29")).text, "Ends 5 Jan 2031", "the row shows the year across New Year");
}
console.log("1.9 Manual subscription end dates: passed");

// Custom account names (`accountNames`: provider id → account id → name): a name for an account that carries
// none of its own (omp, proxy, another computer, native sign-in). It replaces the email and "Account N", hidden
// or not, and never reaches an Omarchy login or an extra key.
{
  const plain = (value) => JSON.parse(JSON.stringify(value));
  const epoch = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d, 12).getTime() / 1000 };
  const provider = { id: "claude", name: "Claude Code", status: "ok", accountId: "main", active: true, accounts: [
    { id: "claude", status: "ok", accountId: "main", active: true, origin: "omarchy", label: "Work", account: "work@example.com", windows: [] },
    { id: "claude", status: "ok", accountId: "omp-0123456789ab", active: false, origin: "omp", account: "personal@example.com", accountNumber: 2, windows: [] },
    { id: "claude", status: "ok", accountId: "k-1a2b3c4d", active: false, origin: "key", account: "key@example.com", windows: [] },
  ] };
  const raw = context.setAccountName("{}", "claude", "omp-0123456789ab", "Personal");
  assert.equal(raw, '{"claude":{"omp-0123456789ab":"Personal"}}');
  assert.equal(context.accountNameOf(raw, "claude", "omp-0123456789ab"), "Personal");
  assert.equal(context.accountNameOf(raw, "claude", "main"), "");
  const named = context.withAccountNames([provider], raw)[0];
  assert.equal(context.accountName(named.accounts[1], "{}", true, 2), "Personal", "a custom name replaces Account N when emails are hidden");
  assert.equal(context.accountName(named.accounts[1], "{}", false, 2), "Personal", "and replaces the email when emails are shown");
  assert.equal(context.accountName(provider.accounts[1], "{}", true, 2), "Account 2", "without a name: Account N as before");
  assert.equal(context.accountName(provider.accounts[1], "{}", false, 2), "personal@example.com", "without a name: the email as before");
  assert.equal(context.barAccountName(named.accounts[1], 1, "{}"), "Personal", "the bar, hover card and accessible name use it");
  assert.equal(context.accountSettingsLabel(named.accounts[1], "{}", true, 1), "Personal · omp", "Settings says where it is read from");
  assert.equal(context.lastUsedAccount(named, [{ id: "claude", status: "ok", accountId: "omp-0123456789ab", lastUsedAt: epoch("2030-06-10") }], true).label,
    "Personal", "last used names it");
  const exported = context.exportProviders([named], epoch("2030-06-11"), true);
  assert.equal(exported[0].accounts[1].label, "Personal", "the export names it");
  assert.equal(JSON.stringify(exported).includes("personal@example.com"), false, "hidden emails never reach the export");
  assert.equal(context.exportProviders([named], epoch("2030-06-11"), false)[0].accounts[1].label, "Personal", "the export names it with emails shown too");
  // An Omarchy login and an extra key keep their own names: a stored name for them is ignored.
  const stored = context.setAccountName(raw, "claude", "main", "Other");
  const kept = context.withAccountNames([provider], context.setAccountName(stored, "claude", "k-1a2b3c4d", "Mine"));
  assert.equal(kept[0].accounts[0].customName, undefined, "an Omarchy login keeps its own name");
  assert.equal(kept[0].accounts[2].customName, undefined, "an extra key keeps its own name");
  assert.equal(context.accountName(kept[0].accounts[0], "{}", true, 1), "Work · in use", "the login still says its own name");
  // Clearing removes the entry; a blank name is no name; a long name is cut to 40 characters.
  assert.equal(context.setAccountName(raw, "claude", "omp-0123456789ab", ""), "{}", "clearing removes the name");
  assert.equal(context.setAccountName("{}", "claude", "omp-0123456789ab", "   "), "{}", "a blank name is no name");
  assert.equal(JSON.parse(context.setAccountName("{}", "claude", "omp-0123456789ab", "a".repeat(60)))
    .claude["omp-0123456789ab"].length, 40, "a long name is cut to 40 characters");
  assert.deepEqual(plain(context.withAccountNames([provider], "{}")[0]), plain(provider), "without names the reading is left as it was");
  assert.deepEqual(plain(context.withAccountNames([provider], "not json")[0]), plain(provider), "a broken setting is ignored");
  // Invalid provider ids are dropped; the valid rows are kept.
  assert.deepEqual(plain(context.parseAccountNames('{"Bad Id":{"main":"X"},"claude":{"main":"Y"}}')), { claude: { main: "Y" } }, "an invalid provider id is dropped");
  // A key reading is keyed "primary" (or its k- id), so a stored name for "primary" never reaches it.
  const keyReading = { id: "claude", status: "ok", accountId: "primary", origin: "key", active: false, windows: [] };
  assert.equal(context.withAccountNames([{ ...provider, accounts: [keyReading] }], context.setAccountName("{}", "claude", "primary", "Mine"))[0].accounts[0].customName, undefined,
    "a key reading takes no name");
  // One login (no accounts, no accountId) is "main": it takes a name.
  const oneLogin = { id: "claude", name: "Claude Code", status: "ok", active: true, windows: [] };
  assert.equal(context.withAccountNames([oneLogin], context.setAccountName("{}", "claude", "main", "Work"))[0].customName, "Work", "a one login takes the name under main");
}
console.log("1.10 Custom account names: passed");

// Leftover: what a subscription limit of a day or more will still have unused at its deadline (the reset, or
// the subscription end when that comes first), at the pace the runway uses. Silent when the pace would use it all,
// when the pace is unknown, and below 5 points.
{
  const plain = (value) => JSON.parse(JSON.stringify(value));
  const week = (extra = {}) => ({ id: "weekly", label: "Weekly limit", used: 40, remaining: 60, windowSeconds: WEEK,
    resetsAt: NOW + WEEK / 2, samples: [], ...extra });
  const account = (subscription = null) => ({ id: "claude", accountId: "main", status: "ok", windows: [], subscription });
  // A weekly limit, 40% used and half elapsed: the pace is 40 points over 3.5 days, so 20 points are left at the reset.
  const atReset = plain(context.windowLeftover(week(), account(), NOW));
  assert.equal(Math.round(atReset.percent), 20, "at the pace, 20 points are left at the reset");
  assert.equal(atReset.deadline, "reset");
  assert.equal(atReset.days, 3.5);
  assert.equal(Math.round(atReset.perDay), 17, "the 60 points left over 3.5 days");
  // Hours before the reset, no share per day: it would be more than there is.
  const late = week({ used: 10, remaining: 90, resetsAt: NOW + 5 * HOUR });
  const verdict = (row) => context.forecastText(context.windowForecast(row, NOW), String, context.windowLeftover(row, account(), NOW)).text;
  assert.match(verdict(late), /^\d+% left over$/);
  assert.equal(verdict(week()), "20% left over · use 17%/day");
  // The subscription ends in two days, before the reset: the deadline moves to that end.
  const ending = plain(context.windowLeftover(week(), account({ endsAt: NOW + 2 * DAY, endsOn: "2030-01-01", source: "manual", ended: false }), NOW));
  assert.equal(ending.deadline, "end", "the earlier subscription end is the deadline");
  assert.equal(ending.days, 2);
  assert.equal(Math.round(ending.percent), 37, "40 points at the pace over 3.5 days leave 60 - 22.9 = 37 points over 2 days");
  assert.equal(Math.round(ending.perDay), 30, "the 60 points left over the 2 days to the subscription end");
  // Silent: the pace would use it all, the pace is unknown, less than 5 points are left, the window is shorter than a day.
  assert.equal(context.windowLeftover(week({ used: 80, remaining: 20 }), account(), NOW), null, "the pace would use the rest");
  assert.equal(context.windowLeftover(week({ used: 65, remaining: 35 }), account(), NOW), null, "2.5 points left is below 5");
  assert.equal(context.windowLeftover(week({ used: 100, remaining: 0 }), account(), NOW), null, "exhausted");
  assert.equal(context.windowLeftover(week({ resetsAt: NOW + WEEK - HOUR }), account(), NOW), null, "the pace is unknown this early");
  assert.equal(context.windowLeftover(week(), account({ endsAt: NOW + 2 * DAY, ended: true }), NOW), null, "an ended subscription has no leftover");
  const session = { id: "session", label: "5-hour limit", used: 20, remaining: 80, windowSeconds: SESSION, resetsAt: NOW + SESSION / 2, samples: [] };
  assert.equal(context.windowLeftover(session, account(), NOW), null, "5-hour windows are never leftover");
  // accountLeftover gives an account its largest leftover (with the window it comes from), or null.
  const monthly = { id: "monthly", label: "Monthly limit", used: 10, remaining: 90, windowSeconds: 30 * DAY, resetsAt: NOW + 15 * DAY, samples: [] };
  const roomy = { id: "claude", accountId: "a", status: "ok", windows: [week({ used: 40, remaining: 60 }), monthly, session] };
  const full = { id: "claude", accountId: "b", status: "ok", windows: [week({ used: 80, remaining: 20 })] };
  const roomyLeftover = plain(context.accountLeftover(roomy, NOW));
  assert.equal(roomyLeftover.window, "monthly", "the largest leftover of the account");
  assert.equal(Math.round(roomyLeftover.percent), 80);
  assert.equal(context.accountLeftover(full, NOW), null, "no leftover for the account that will use it all");
}
console.log("1.9 Leftover at the reset: passed");

// ---- 1.9 QmlBar ----
{
  const now = 1760000000;
  const win = (id, used, resetIn, seconds) => ({ id, label: id === "weekly" ? "Weekly limit" : "5-hour limit", used,
    remaining: 100 - used, resetsAt: now + resetIn, windowSeconds: seconds });
  const login = (accountId, label, used, extra = {}) => ({ id: "claude", accountId, label, status: "ok", origin: "omarchy",
    windows: [win("session", used, 7200, 18000), win("weekly", 30, 300000, 604800)], activity: {}, ...extra });
  const claude = (accounts, extra = {}) => ({ id: "claude", name: "Claude Code", status: "ok", windows: accounts[0].windows,
    accounts, ...extra });
  const stateOf = (provider, extra = {}) => context.accountState(provider, { modes: "{}", nowSeconds: now,
    recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10, ...extra });
  // The chip's strip from the provider's state; `counted` pins what the state would decide.
  const strip = (provider, counted, mode, extra = {}) => {
    const state = stateOf(provider, { modes: JSON.stringify({ claude: mode }) });
    if (counted) state.counted = counted;
    return context.barAccountStrip(provider, state, { selector: "auto", nowSeconds: now, ...extra });
  };
  const plain = (value) => JSON.parse(JSON.stringify(value));

  // Names: never an email in the bar.
  assert.equal(context.barAccountName({ id: "claude", label: "Work", active: true, account: "me@example.com" }, 0, "{}"), "Work");
  assert.equal(context.barAccountName({ id: "codex", accountId: "f00d", account: "me@example.com" }, 2, "{}"), "Account 3");
  assert.deepEqual(plain(context.barAccountInitials(["Work", "Wife", "Account 3", "personal", "—"])), ["Wo", "Wi", "3", "P", "?"]);
  assert.deepEqual(plain(context.barAccountInitials(["Team A", "Team B"])), ["1", "2"], "same two letters fall back to the number");

  // Rings and the value account.
  assert.equal(context.accountRingState(login("a", "A", 50), 25, 10), "ok");
  assert.equal(context.accountRingState(login("a", "A", 80), 25, 10), "warning");
  assert.equal(context.accountRingState(login("a", "A", 95), 25, 10), "critical");
  assert.equal(context.accountRingState({ ...login("a", "A", 10), status: "error" }, 25, 10), "error");
  assert.equal(context.accountRingState({ ...login("a", "A", 10), status: "disabled" }, 25, 10), "error", "a paused account is dashed too");
  assert.equal(context.accountRingState({ ...login("a", "A", 10), windows: [] }, 25, 10), "unknown");
  assert.equal(context.accountRingState({ ...login("a", "A", 10), windows: [win("session", 10, 60, 18000), win("weekly", 100, 9000, 604800)] },
    25, 10), "critical", "blocked on a used-up weekly limit whatever the chip shows");
  assert.equal(context.accountUsedUp(login("a", "A", 40)), null);
  assert.equal(context.accountUsedUp({ ...login("a", "A", 0), windows: [win("session", 100, 600, 18000), win("weekly", 100, 9000, 604800)] }).resetsAt,
    now + 9000, "back once every used-up window has reset");
  assert.equal(context.accountUsedUp({ ...login("a", "A", 0), windows: [{ id: "m", used: 100, remaining: 0, resetsAt: null }] }).resetsAt, null);
  assert.equal(context.barValueIndex(claude([login("a", "A", 40), login("b", "B", 70)]), [0, 1], "auto"), 1, "least headroom");
  assert.equal(context.barValueIndex(claude([login("a", "A", 100), login("b", "B", 70)]), [0, 1], "auto"), 1,
    "a used-up account yields to one with room");
  assert.equal(context.barValueIndex(claude([login("a", "A", 40)]), [], "auto"), -1);

  // The strip: the state's dots, +N, the switch hint, and the clock pie once every account is used up.
  const two = claude([login("main", "Work", 72, { active: true }), login("personal", "Personal", 3)], { accountSwitch: { mode: "manual", threshold: 95 } });
  const twoStrip = strip(two, [0], "single");
  assert.deepEqual(plain(twoStrip.dots), [{ index: 0, state: "ok", counted: true, spending: false }, { index: 1, state: "ok", counted: false, spending: false }]);
  assert.equal(twoStrip.extra, 0);
  assert.equal(twoStrip.hint, "", "no hint while the login in use has room");
  const fiveStrip = strip(claude([0, 1, 2, 3, 4].map((i) => login("a" + i, "", 10 + i * 10))), null, "together");
  assert.deepEqual(plain(fiveStrip.dots.map((dot) => dot.index)), [0, 1, 4], "the least headroom is counted and keeps its dot");
  assert.equal(fiveStrip.extra, 2);
  assert.equal(context.barAccountStrip(claude([login("a", "A", 10)]), stateOf(claude([login("a", "A", 10)])), { nowSeconds: now }).dots.length, 0,
    "one account, no dots");
  const busy = [login("main", "Work", 92, { active: true }), login("personal", "Personal", 3),
    login("lab", "Lab", 1, { windows: [win("session", 1, 7200, 18000), win("weekly", 5, 300000, 604800)] })];
  assert.equal(strip(claude(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single").hint, "→ Lab",
    "suggests the login with the most room");
  assert.equal(strip(claude(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single").hintKind, "switch");
  assert.equal(strip(claude(busy, { accountSwitch: { mode: "auto", threshold: 95 } }), [0], "single").hint, "");
  assert.equal(strip(claude(busy), [0], "single").hint, "", "no Omarchy switching, no hint");
  assert.equal(strip(claude(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0, 1], "together").hint, "");
  assert.equal(strip(claude(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single", { stale: true }).hint, "");
  const keyed = [login("main", "Work", 92, { active: true }), login("k-0123abcd", "Spare key", 3, { origin: "key" })];
  assert.equal(strip(claude(keyed, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single").hint, "",
    "only another Omarchy login can be switched to");
  const spent = [login("main", "Work", 100, { active: true }), { ...login("personal", "Personal", 100), windows: [win("session", 100, 3600, 18000)] }];
  const spentStrip = strip(claude(spent), [0], "single");
  assert.equal(spentStrip.allUsedUp, true);
  assert.equal(spentStrip.resetAt, now + 3600, "the earliest reset");
  assert.equal(spentStrip.pieFraction, 0.8);
  assert.equal(spentStrip.hint, "1h 0m");
  assert.equal(spentStrip.hintKind, "reset");
  const spentAndBroken = [login("main", "Work", 100), { ...login("lab", "Lab", 0), status: "error", windows: [] }];
  assert.equal(strip(claude(spentAndBroken), [0], "single").allUsedUp, true, "a failed account cannot be used either");
  const noReset = [{ ...login("a", "A", 0), windows: [{ id: "m", used: 100, remaining: 0, resetsAt: null }] },
    { ...login("b", "B", 0), windows: [{ id: "m", used: 100, remaining: 0, resetsAt: null }] }];
  assert.equal(strip(claude(noReset), [0], "single").hint, "used up");
  assert.equal(strip(claude(noReset), [0], "single").pieFraction, -1);
  console.log("Bar account strip: passed");

  // Chips per account: at most four per provider and within the bar's cap, keyed so chips keep their state.
  const codex = { id: "codex", name: "OpenAI Codex", status: "ok", windows: [],
    accounts: [0, 1, 2, 3, 4].map((i) => ({ id: "codex", accountId: "omp-00" + i, label: "", status: "ok", windows: [win("session", 10 * i, 600, 18000)] })) };
  const states = (provider) => stateOf(provider);
  const dotsEntries = context.barChipEntries([two, codex], "dots", states, "{}", 4);
  assert.deepEqual(plain(dotsEntries.map((entry) => entry.key)), ["claude", "codex"]);
  const chipEntries = context.barChipEntries([two, codex], "chips", states, "{}", 0);
  assert.deepEqual(plain(chipEntries.map((entry) => entry.key)),
    ["claude@main", "claude@personal", "codex@omp-000", "codex@omp-001", "codex@omp-002", "codex@omp-003"]);
  assert.deepEqual(plain(chipEntries.map((entry) => entry.initial)), ["W", "P", "1", "2", "3", "4"]);
  assert.deepEqual(plain(chipEntries.filter((entry) => entry.counted).map((entry) => entry.key)), ["claude@main", "codex@omp-000"]);
  assert.equal(context.barChipEntries([{ ...two, status: "error" }], "chips", states, "{}", 4).length, 1, "a failed provider keeps one chip");
  assert.equal(context.barChipEntries([claude([login("a", "A", 1)])], "chips", states, "{}", 4)[0].accountIndex, -1);
  assert.equal(context.barChipEntries([codex], "chips", states, "{}", 2).length, 2, "a provider never takes more chips than the cap");
  assert.equal(context.barChipCount(codex, "chips", 0), 4);
  assert.equal(context.barChipCount(codex, "chips", 3), 3);
  assert.equal(context.barChipCount(codex, "dots", 3), 1);
  // A pool chip is one chip for the provider, whatever the account mode, and keeps the provider's key.
  assert.equal(context.barChipCount(codex, "chips", 0, "pool"), 1);
  assert.deepEqual(plain(context.barChipEntries([two], "chips", states, "{}", 0, '{"claude":"pool"}')),
    [{ key: "claude", providerId: "claude", accountIndex: -1, initial: "", counted: false }]);
  // The cap counts chips: with "One chip per account" a provider weighs as many chips as it shows.
  const size = (provider) => context.barChipCount(provider, "chips", 4);
  const pressure = (provider) => provider.id === "codex" ? 5 : provider.id === "claude" ? 20 : 60;
  const kimi = { id: "kimi", status: "ok", windows: [win("session", 40, 600, 18000)] };
  const capped = context.limitChips([two, codex, kimi], 4, pressure, size);
  assert.deepEqual(plain(capped.shown.map((provider) => provider.id)), ["codex"], "Codex's four chips fill a cap of four");
  assert.deepEqual(plain(capped.hidden.map((provider) => provider.id)), ["claude", "kimi"], "the rest fold into +N");
  assert.deepEqual(plain(context.limitChips([two, kimi], 3, pressure, size).shown.map((provider) => provider.id)), ["claude", "kimi"],
    "two chips and one fit a cap of three");
  assert.deepEqual(plain(context.limitChips([two, codex, kimi], 5, pressure, size).shown.map((provider) => provider.id)), ["codex", "kimi"],
    "a provider that no longer fits leaves its room to a smaller one");
  assert.equal(context.limitChips([two, codex, kimi], 0, pressure, size).hidden.length, 0, "0 shows every chip");

  // One-shot flashes: a reset only when the window's reset time moved on (as Limits notices), an alert
  // only for the same account and window.
  const reading = (key, severity, used, resetIn) => ({ key, severity, used, resetsAt: resetIn === null ? null : now + resetIn });
  assert.equal(context.barFlashKind(null, reading("main|auto", "critical", 95, 600), now), "", "the first reading only seeds");
  assert.equal(context.barFlashKind(reading("main|auto", "ok", 70, 600), reading("main|auto", "warning", 80, 600), now), "alert");
  assert.equal(context.barFlashKind(reading("main|auto", "warning", 80, 600), reading("main|auto", "critical", 92, 600), now), "alert");
  assert.equal(context.barFlashKind(reading("main|auto", "critical", 92, 600), reading("main|auto", "critical", 95, 600), now), "",
    "never repeated for the same crossing");
  assert.equal(context.barFlashKind(reading("main|auto", "critical", 95, -30), reading("main|auto", "ok", 2, 18000), now), "reset",
    "the window's reset time passed and moved on");
  assert.equal(context.barFlashKind(reading("main|auto", "critical", 95, -30), reading("main|auto", "ok", 0, null), now), "reset",
    "an idle window that reports no reset time after its reset");
  assert.equal(context.barFlashKind(reading("main|auto", "warning", 80, 9000), reading("main|auto", "warning", 77, 9000), now), "",
    "a rolling window shedding old use is no reset");
  assert.equal(context.barFlashKind(reading("main|auto", "warning", 80, null), reading("main|auto", "warning", 70, null), now), "",
    "nor is one that never reports a reset time");
  assert.equal(context.barFlashKind(reading("main|auto", "warning", 80, 9000), reading("main|auto", "ok", 10, 27000), now), "",
    "a reset time that moves while the old one is far off is no reset");
  assert.equal(context.barFlashKind(reading("main|auto", "critical", 95, -30), reading("personal|auto", "ok", 3, 18000), now), "",
    "an account switch is not a reset");
  assert.equal(context.barFlashKind(reading("personal|auto", "ok", 3, 600), reading("main|auto", "critical", 95, 600), now), "",
    "a stressed account joining the count is not a new crossing");
  assert.equal(context.barFlashKind(reading("main|auto", "none", null, null), reading("main|auto", "critical", 95, 600), now), "");
  assert.equal(context.windowWasReset({ used: 95, resetsAt: now - 30 }, { used: 2, resetsAt: now + 18000 }, now), true);
  assert.equal(context.windowWasReset({ used: 95, resetsAt: now + 3600 }, { used: 2, resetsAt: now + 18000 }, now), false);
  assert.equal(context.windowWasReset({ used: 95, resetsAt: now - 30 }, { used: 95.2, resetsAt: now + 18000 }, now), false);
  assert.equal(context.readingStale(now * 1000, now * 1000 - 1000, 900, true, null), true, "the last refresh failed");
  assert.equal(context.readingStale(now * 1000, now * 1000 - 1000, 900, false, { stale: true }), true, "a kept last-known reading");
  assert.equal(context.readingStale(now * 1000, now * 1000 - 1801000, 900, false, null), true, "older than two intervals");
  assert.equal(context.readingStale(now * 1000, now * 1000 - 1799000, 900, false, null), false);
  assert.equal(context.readingStale(now * 1000, 0, 900, false, null), false, "no reading yet is not stale");
  // A reset before the interval ends brings the next check forward, a little past it and never under a minute.
  const resetting = (seconds) => [{ id: "claude", status: "ok", windows: [], accounts: [{ accountId: "work", status: "ok",
    windows: [{ label: "Weekly limit", used: 100, remaining: 0, resetsAt: now + seconds }] }] }];
  assert.equal(context.refreshWaitMs([], now * 1000, 900), 900000, "without a reset, the interval");
  assert.equal(context.refreshWaitMs(resetting(300), now * 1000, 900), 315000);
  assert.equal(context.refreshWaitMs(resetting(5), now * 1000, 900), 60000, "never under a minute");
  assert.equal(context.refreshWaitMs(resetting(-5), now * 1000, 900), 900000, "a reset already past at the last check does not loop");
  assert.equal(context.refreshWaitMs(resetting(7200), now * 1000, 900), 900000);
  assert.equal(context.requestContradictsReading(resetting(300), { provider: "claude", accountId: "work" }), true,
    "a request from a used-up account means it was reset");
  assert.equal(context.requestContradictsReading(resetting(300), { provider: "claude", accountId: "other" }), false);
  assert.equal(context.requestContradictsReading(resetting(300), { provider: "codex", accountId: "work" }), false);
  assert.equal(context.refreshDelayMs(now * 1000, now * 1000 - 300000, 900000), 600000,
    "a restarted panel waits for the remaining refresh interval");
  assert.equal(context.refreshDelayMs(now * 1000, now * 1000 - 900000, 900000), 0,
    "a due refresh runs immediately");
  assert.equal(context.refreshDelayMs(now * 1000, now * 1000 + 6 * 3600000, 900000), 900000,
    "a check time ahead of the clock waits one interval at most");
  const readAtIso = new Date((now - 120) * 1000).toISOString();
  const offsetClock = function (seconds) { return "T+" + (seconds - now) };
  assert.equal(context.staleReadingText({ stale: true, errorKind: "rate_limited", readAt: readAtIso }, offsetClock),
    "Rate limited · last reading T+-120");
  assert.equal(context.staleReadingText({ stale: true, errorKind: "timeout", readAt: readAtIso }, offsetClock),
    "Timed out · last reading T+-120");
  assert.equal(context.staleReadingText({ stale: true, errorKind: "http", readAt: readAtIso }, offsetClock),
    "Unavailable · last reading T+-120");
  assert.equal(context.staleReadingText({ stale: true, errorKind: "http", httpStatus: 408, readAt: readAtIso }, offsetClock),
    "Timed out · last reading T+-120");
  assert.equal(context.staleReadingText({ stale: true, errorKind: "malformed", readAt: readAtIso }, offsetClock),
    "Bad data · last reading T+-120");
  assert.equal(context.staleReadingText({ stale: true, readAt: readAtIso }, offsetClock), "",
    "another computer's stale reading has no local failure to name");
  assert.equal(context.barAgoText(30), "less than a minute");
  assert.equal(context.barAgoText(42 * 60), "42 min");
  assert.equal(context.barAgoText(2 * 3600 + 300), "2h 5m");

  // Hover card text, from the same state.
  const clock = (seconds) => "T+" + (seconds - now);
  const hoverAccounts = [
    login("main", "Work", 64, { active: true, activity: { lastIncreaseAt: now - 60, lastDelta: 4, lastReadingAt: now - 60 } }),
    login("personal", "Personal", 20, { activity: { lastIncreaseAt: now - 3600, lastDelta: 4, lastReadingAt: now - 3600 } }),
    { ...login("lab", "Lab", 100), windows: [win("session", 100, 3600, 18000)] },
    { ...login("old", "Old", 0), status: "error", errorKind: "expired", windows: [] },
    login("spare", "Spare", 10, { activity: { lastIncreaseAt: now - 7200, lastDelta: 2, lastReadingAt: now - 60 } }),
  ];
  const hoverOf = (provider, extra = {}, stateExtra = {}) => context.barHoverModel(provider, stateOf(provider, stateExtra),
    { nowSeconds: now, formatClock: clock, ...extra });
  const switching = claude(hoverAccounts, { accountSwitch: { mode: "auto", threshold: 95 } });
  const hover = hoverOf(switching, { readAtSeconds: now - 60 });
  assert.equal(hover.title, "Claude · 5 accounts");
  assert.equal(hover.modeText, "Omarchy · switches at 95%");
  assert.deepEqual(plain(hover.rows.map((row) => row.status)), ["spending now", "+4 last reading", "used up · back T+3600", "sign in", "idle"]);
  assert.deepEqual(plain(hover.rows.map((row) => row.tone)), ["accent", "dim", "urgent", "urgent", "dim"]);
  assert.deepEqual(plain(hover.rows.map((row) => row.inUse)), [true, false, false, false, false]);
  assert.deepEqual(plain(hover.rows.map((row) => row.key)), ["main", "personal", "lab", "old", "spare"], "rows are keyed by account");
  assert.equal(hover.more, 0);
  assert.equal(hover.readText, "Read at T+-60");
  assert.equal(hoverOf(claude(hoverAccounts, { accountSwitch: { mode: "manual", threshold: 90 } })).modeText, "Omarchy · notifies at 90%");
  assert.equal(hoverOf(claude(hoverAccounts), {}, { modes: '{"claude":"single"}' }).modeText, "", "no Omarchy switching, nothing");
  assert.equal(hoverOf(claude(hoverAccounts, { pool: { source: "omp" } })).modeText, "Used together · omp",
    "the same words as the ACCOUNTS header");
  // A list-like counted set (Quickshell) must not throw; the ended in-use account still gets its notice.
  const endedMain = { ...claude(hoverAccounts), accounts: [{ ...hoverAccounts[0], subscription: { ended: true } }, ...hoverAccounts.slice(1)] };
  const listCounted = { ...stateOf(endedMain, { modes: '{"claude":"single"}' }), counted: { 0: 0, length: 1 } };
  assert.equal(context.barHoverModel(endedMain, listCounted, { nowSeconds: now, formatClock: clock }).notice, "Subscription ended: switch account",
    "a list-like counted set still gets the ended notice");
  const viaProxy = claude(hoverAccounts.map((account) => ({ ...account, proxy: { id: "p-00000001", name: "CLIProxyAPI" } })));
  const proxyHover = hoverOf(viaProxy, {}, {});
  assert.equal(proxyHover.modeText, "Used together · CLIProxyAPI");
  assert.deepEqual(plain(proxyHover.rows.map((row) => row.inUse)), [false, false, false, false, false],
    "\"in use\" only one at a time, as the rows say");
  assert.equal(hoverOf(claude(hoverAccounts), { readAtSeconds: now - 42 * 60, stale: true }).readText, "Read 42 min ago");
  const together = claude(hoverAccounts, { pool: { source: "omp" } });
  assert.deepEqual(plain(hoverOf(together).rows.map((row) => row.inUse)), [false, false, false, false, false]);
  // Many accounts: six rows, the counted ones first, then those closest to a limit; the rest are "+N more".
  const crowd = claude(Array.from({ length: 9 }, (_, i) => {
    const used = [5, 50, 10, 90, 20, 15, 80, 30, 60][i];
    return login("a" + i, "Account " + (i + 1), used, { windows: [win("session", used, 7200, 18000)] });
  }), { pool: { source: "omp" } });
  const crowdHover = hoverOf(crowd, {}, { recentByAccount: { "claude@a0": now } });
  assert.equal(crowdHover.rows.length, 6);
  assert.equal(crowdHover.more, 3);
  assert.deepEqual(plain(crowdHover.rows.map((row) => row.key)), ["a0", "a1", "a3", "a6", "a7", "a8"],
    "counted a0, then the five with the least room, in the dots' order");
  assert.equal(context.barAccessibleName(two, stateOf(two), { selector: "session", quotaMode: "Used" }), "Claude, Work in use, 72% used, Personal 3% used");
  assert.equal(context.barAccessibleName(two, stateOf(two), { selector: "session", quotaMode: "Remaining" }),
    "Claude, Work in use, 28% left, Personal 97% left");
  assert.equal(context.barAccessibleName(two, stateOf(two), { selector: "auto", quotaMode: "Used" }), "Claude, Work in use, 72% used, Personal 30% used",
    "the chip's window: here the weekly limit is Personal's tightest");
  assert.equal(context.barAccessibleName(two, stateOf(two), { selector: "session", quotaMode: "Used", accountIndex: 1 }), "Claude, Personal 3% used",
    "a chip per account names its own account");
  assert.equal(context.barAccessibleName(claude(busy, { accountSwitch: { mode: "manual", threshold: 95 } }),
    stateOf(claude(busy, { accountSwitch: { mode: "manual", threshold: 95 } })), { selector: "session", quotaMode: "Used",
      strip: strip(claude(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single") }).split(", ").pop(), "switch to Lab");
  assert.equal(context.barAccessibleName(claude(spent), stateOf(claude(spent)), { selector: "session", quotaMode: "Used",
    strip: strip(claude(spent), [0], "single") }).split(", ").slice(-2).join(", "), "all used up, back in 1h 0m");

  // An ended subscription: one at a time, the chip keeps the account in use, rings it as an error and says why
  // on hover; together, a live account is shown. A provider whose only reading has ended keeps its chip.
  const endedLogin = (accountId, label, extra = {}) => ({ ...login(accountId, label, 0), windows: [], subscription: { ended: true }, ...extra });
  // The provider-level fields are the account in use, as the backend copies them.
  const stuck = { ...claude([endedLogin("main", "Work", { active: true }), login("personal", "Personal", 30)]), windows: [],
    subscription: { ended: true } };
  const single = { modes: '{"claude":"single"}' };
  assert.deepEqual(plain(context.barProviders([stuck, { id: "alibaba", status: "ok", windows: [], subscription: { ended: true } }], "auto")
    .map((provider) => provider.id)), ["claude", "alibaba"], "an ended reading keeps its chip");
  assert.equal(context.barValueIndex(stuck, stateOf(stuck, single).counted, "auto"), 0, "the chip shows the ended account in use");
  assert.equal(context.barValueIndex(stuck, [0, 1], "auto"), 1, "a live counted account wins over an ended one");
  assert.deepEqual(plain(strip(stuck, null, "single").dots), [{ index: 1, state: "ok", counted: false, spending: false },
    { index: 0, state: "error", counted: true, spending: false }], "its dot is counted, with the error ring, and comes last");
  const stuckHover = hoverOf(stuck, {}, single);
  assert.equal(stuckHover.notice, "Subscription ended: switch account");
  assert.deepEqual(plain(stuckHover.rows.map((row) => [row.key, row.status, row.tone, row.state])),
    [["personal", "idle", "dim", "ok"], ["main", "Subscription ended", "urgent", "error"]], "in the dots' order");
  assert.equal(hoverOf(stuck, {}, { modes: '{"claude":"together"}' }).notice, "", "together, new sessions go to a live account");
  assert.equal(hover.notice, "", "nothing to say while the account in use is live");
  assert.equal(context.barAccessibleName(stuck, stateOf(stuck, single), { selector: "auto", quotaMode: "Used" }),
    "Claude, Work in use, subscription ended, Personal 30% used");
  console.log("Bar chips, flashes and hover card: passed");
}

// ---- 1.10 omp's next account: the comparator from omp 18.18.8 (rank.ts) ----
{
  const now = 1760000000;
  const plain = (value) => JSON.parse(JSON.stringify(value));
  const ompWin = (id, used, resetIn, seconds) => ({ id, label: id === "weekly" ? "Weekly limit" : "5-hour limit",
    used, remaining: 100 - used, resetsAt: now + resetIn, windowSeconds: seconds });
  const ompAccount = (accountId, windows, extra = {}) => ({ id: "claude", accountId, label: accountId, status: "ok",
    origin: "omp", windows, activity: {}, ...extra });
  const ompProvider = (accounts, extra = {}) => ({ id: "claude", name: "Claude Code", status: "ok",
    windows: accounts[0].windows, accounts, ...extra });
  const together = (provider) => context.accountState(provider, { modes: '{"claude":"together"}', nowSeconds: now,
    recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10 });
  const cool = [ompWin("session", 10, 7200, 18000), ompWin("weekly", 30, 300000, 604800)];

  const solo = together(ompProvider([ompAccount("Work", cool)]));
  assert.deepEqual(plain(solo.ompTags), ["next"]);
  assert.deepEqual(plain(solo.routing.next), { text: "Next session: Work · only account with room.", tooltip: "Next session: Work · only account with room." }, "the routing line names omp's next account and why");

  const blocked = [ompWin("session", 100, 3600, 18000), ompWin("weekly", 40, 300000, 604800)];
  const pair = together(ompProvider([ompAccount("Work", blocked), ompAccount("Personal", cool)]));
  assert.equal(pair.routing.next.text, "Next session: Personal · only account with room.", "a blocked account loses to a usable one, even when listed first");

  const reserved = { ...ompAccount("Work", cool), policy: { state: "inside-reserve", priority: 0 } };
  const reserve = together(ompProvider([reserved, ompAccount("Personal", cool)]));
  assert.equal(reserve.routing.next.text, "Next session: Personal · the others are in reserve.", "an account inside its reserve loses to one outside it");

  const hotWin = [ompWin("session", 90, 3600, 18000), ompWin("weekly", 30, 300000, 604800)];
  const hot = together(ompProvider([ompAccount("Work", hotWin), ompAccount("Personal", cool)]));
  assert.equal(hot.routing.next.text, "Next session: Personal · Work's 5-hour window is nearly full.", "a 5 h window at 85% or more loses to a cooler account");

  const boosted = { ...ompAccount("Personal", cool), policy: { state: "regular", priority: 2 } };
  const prio = together(ompProvider([ompAccount("Work", cool), boosted]));
  assert.equal(prio.routing.next.text, "Next session: Personal · higher priority in omp.", "a higher policy priority wins between equal accounts");

  const measured = together(ompProvider([ompAccount("Work", []), ompAccount("Personal", cool)]));
  assert.equal(measured.routing.next.text, "Next session: Personal · the only one with a usage reading.", "an account with a usage reading beats one with none");

  // A reading whose origins include omp is an omp account; an omp sign-in in error is never next.
  const fromOrigins = together(ompProvider([{ ...ompAccount("Work", cool), origin: "omarchy", origins: ["omarchy", "omp"] }]));
  assert.equal(fromOrigins.routing.next.text, "Next session: Work · only account with room.", "a reading whose origins include omp is an omp account");
  const erroring = together(ompProvider([{ ...ompAccount("Work", cool), status: "error" }, ompAccount("Personal", cool)]));
  assert.equal(erroring.routing.next.text, "Next session: Personal · only account with room.", "an omp sign-in in error is never next");

  // Both have the same 5 h use and are measured. Work has less weekly use but six days of
  // headroom to spend; Personal must spend half its weekly headroom in one day.
  const slow = [ompWin("session", 10, 3600, 18000), ompWin("weekly", 20, 518400, 604800)];
  const fast = [ompWin("session", 10, 3600, 18000), ompWin("weekly", 50, 86400, 604800)];
  const drain = together(ompProvider([ompAccount("Work", slow), ompAccount("Personal", fast)]));
  assert.equal(drain.routing.next.text, "Next session: Personal · most room per hour before its reset.", "the account that must spend its weekly headroom faster goes first");

  // Real case: 67% of weekly left with 5 days to reset needs 13.4% a day; 37.1% left with 7 days
  // needs 5.3% a day. Both are cool, measured, same priority, no reserve. The faster drain goes
  // first whichever order omp lists them in.
  const need134 = [ompWin("session", 10, 3600, 18000), ompWin("weekly", 33, 5 * 86400, 604800)];
  const need53 = [ompWin("session", 10, 3600, 18000), ompWin("weekly", 62.9, 7 * 86400, 604800)];
  const drainFirst = together(ompProvider([ompAccount("Personal", need53), ompAccount("Work", need134)]));
  assert.equal(drainFirst.routing.next.text, "Next session: Work · most room per hour before its reset.", "13.4% a day beats 5.3% a day when listed second");
  const drainLast = together(ompProvider([ompAccount("Work", need134), ompAccount("Personal", need53)]));
  assert.equal(drainLast.routing.next.text, "Next session: Work · most room per hour before its reset.", "13.4% a day beats 5.3% a day when listed first");

  // Work's weekly allowance is spent with no reset time, so it is not blocked, yet it must still
  // yield to Personal, which has allowance left (rank.ts allowanceSpent, #13889).
  const spent = [ompWin("session", 10, 7200, 18000), { ...ompWin("weekly", 100, 0, 604800), resetsAt: null }];
  const allowance = together(ompProvider([ompAccount("Work", spent), ompAccount("Personal", cool)]));
  assert.equal(allowance.routing.next.text, "Next session: Personal · the others are past their allowance.", "an account with its allowance spent yields to one with allowance left");

  // Work's untouched Codex 5 h window earns a priority boost that outranks Personal's higher
  // policy priority (rank.ts hasPriorityBoost, which only Codex windows set).
  const boostWork = [ompWin("codex-primary", 0, 3600, 18000), ompWin("codex-secondary", 30, 300000, 604800)];
  const boostPersonal = [ompWin("codex-primary", 10, 3600, 18000), ompWin("codex-secondary", 30, 300000, 604800)];
  const boost = together(ompProvider([ompAccount("Personal", boostPersonal, { policy: { state: "regular", priority: 2 } }),
    ompAccount("Work", boostWork)]));
  assert.equal(boost.routing.next.text, "Next session: Work · its 5-hour window is untouched.", "an untouched 5 h window outranks a higher policy priority");

  // Work sits inside its reserve, Hotty's 5 h window is at 90%, Personal is cool and goes next.
  const reserveWork = { ...ompAccount("Work", cool), policy: { state: "inside-reserve", priority: 0 } };
  const hotty = [ompWin("session", 90, 3600, 18000), ompWin("weekly", 30, 300000, 604800)];
  const tags = together(ompProvider([reserveWork, ompAccount("Personal", cool), ompAccount("Hotty", hotty)]));
  assert.deepEqual(plain(tags.ompTags), ["in reserve", "next", "5h nearly full"], "each account gets one tag");

  // Identical accounts: rank.ts breaks the tie by the order omp lists them, so the first one wins.
  const twins = together(ompProvider([ompAccount("Work", cool), ompAccount("Personal", cool)]));
  assert.equal(twins.routing.next.text, "Next session: Work · first in omp's order.", "equal accounts keep their listed order");

  // Without omp accounts there is no ranking: the strip shows nothing extra.
  const plainApi = together(ompProvider([{ ...ompAccount("Work", cool), origin: "api" }]));
  assert.equal(plainApi.routing.next, null, "without omp accounts there is no routing line");
  assert.deepEqual(plain(plainApi.ompTags), []);

  // A Claude Code or Omarchy login in the same provider is not an omp account: omp cannot route to it,
  // even with the most room, so the next account is one of omp's own and the login gets no tag.
  const login = { ...ompAccount("Account 1", [ompWin("session", 0, 7200, 18000), ompWin("weekly", 0, 300000, 604800)]),
    origin: "omarchy" };
  const withLogin = together(ompProvider([login, ompAccount("Work", cool), ompAccount("Personal", cool)]));
  assert.equal(withLogin.routing.next.text, "Next session: Work · first in omp's order.", "the next account is one omp holds, not the login with the most room");
  assert.deepEqual(plain(withLogin.ompTags), ["", "next", ""], "the login gets no tag");

  // Nothing spending: the idle chip counts omp's next account, even when another account has less headroom.
  const reserveHeld = ompAccount("Work", [ompWin("session", 60, 7200, 18000), ompWin("weekly", 60, 300000, 604800)],
    { policy: { state: "inside-reserve" } });
  const idle = together(ompProvider([reserveHeld, ompAccount("Personal", [ompWin("session", 10, 7200, 18000),
    ompWin("weekly", 10, 300000, 604800)])]));
  assert.equal(idle.routing.next.text, "Next session: Personal · the others are in reserve.", "Personal is outside its reserve, so omp picks it");
  assert.deepEqual(plain(idle.counted), [1], "the idle chip counts the next account, not the least headroom");
  console.log("1.10 omp's next account: passed");

  // The omp routing block (ticket 48): the line under the account rows names omp's next account and why.
  const routed = (provider, extra = {}) => {
    const lines = context.accountState(provider, { modes: '{"claude":"together"}', nowSeconds: now,
      recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10, extraKeys: "{}", hideEmails: true, ...extra }).routing;
    const textOf = (line) => (line ? line.text : "");
    return { next: textOf(lines.next), switchPoint: textOf(lines.switchPoint), warning: textOf(lines.warning) };
  };
  const onlyRoute = routed(ompProvider([ompAccount("Work", cool)]));
  assert.equal(onlyRoute.next, "Next session: Work · only account with room.");
  assert.equal(onlyRoute.switchPoint, "");
  assert.equal(onlyRoute.warning, "");
  // Every candidate blocked: the line says no account has room, not that this one is the only one with room.
  assert.equal(routed(ompProvider([ompAccount("Work", blocked)])).next,
    "Next session: Work · no account has room; its limit resets first.");
  // Unnamed omp accounts carry their row number, counted from 1: the second row is "Account 2".
  const unnamed = (accountId, windows, extra = {}) => ({ ...ompAccount(accountId, windows, extra), label: "" });
  assert.equal(routed(ompProvider([unnamed("omp-aaaaaaaaaaaa", blocked), unnamed("omp-bbbbbbbbbbbb", cool)])).next,
    "Next session: Account 2 · only account with room.", "the next account is named by its row number");
  const endedUnnamed = unnamed("omp-aaaaaaaaaaaa", cool, { subscription: { endsAt: now - DAY, endsOn: "2020-01-01", source: "manual", ended: true } });
  assert.equal(routed(ompProvider([endedUnnamed, unnamed("omp-bbbbbbbbbbbb", cool)])).warning,
    "Account 1 has ended: remove it in omp.", "the ended line names the row number");
  // The account in use is named as rows name it: a routing line never adds " · in use".
  assert.equal(routed(ompProvider([ompAccount("Work", cool, { active: true })])).next,
    "Next session: Work · only account with room.", "the account in use has no in-use mark in its routing line");

  // Each reason omp gives for its pick names what decided it.
  assert.equal(routed(ompProvider([ompAccount("Work", blocked), ompAccount("Personal", cool)])).next,
    "Next session: Personal · only account with room.");
  assert.equal(routed(ompProvider([reserved, ompAccount("Personal", cool)])).next,
    "Next session: Personal · the others are in reserve.");
  assert.equal(routed(ompProvider([ompAccount("Work", hotWin), ompAccount("Personal", cool)])).next,
    "Next session: Personal · Work's 5-hour window is nearly full.");
  assert.equal(routed(ompProvider([ompAccount("Work", cool), boosted])).next,
    "Next session: Personal · higher priority in omp.");
  assert.equal(routed(ompProvider([ompAccount("Work", []), ompAccount("Personal", cool)])).next,
    "Next session: Personal · the only one with a usage reading.");
  const soonWeekly = [ompWin("session", 10, 7200, 18000), ompWin("weekly", 30, 100000, 604800)];
  assert.equal(routed(ompProvider([ompAccount("Work", cool), ompAccount("Personal", soonWeekly)])).next,
    "Next session: Personal · most room per hour before its reset.");
  // Equal drain (1800 / 257143 s and 0.7 / 360000 s agree within rank.ts's tolerance): the used step decides.
  assert.equal(routed(ompProvider([ompAccount("Work", [ompWin("session", 10, 7200, 18000), ompWin("weekly", 30, 360000, 604800)]),
    ompAccount("Personal", [ompWin("session", 10, 7200, 18000), ompWin("weekly", 50, 257143, 604800)])])).next,
    "Next session: Work · most room per hour before its reset.");
  const spentNoReset = [ompWin("session", 10, 7200, 18000), { id: "weekly", label: "Weekly limit", used: 100,
    remaining: 0, windowSeconds: 604800 }];
  assert.equal(routed(ompProvider([ompAccount("Work", spentNoReset), ompAccount("Personal", cool)])).next,
    "Next session: Personal · the others are past their allowance.");
  assert.equal(routed(ompProvider([ompAccount("Work", [ompWin("codex-primary", 0, 7200, 18000), ompWin("weekly", 30, 300000, 604800)]),
    ompAccount("Personal", cool)])).next, "Next session: Work · its 5-hour window is untouched.");
  assert.equal(routed(ompProvider([ompAccount("Work", cool), ompAccount("Personal", cool)])).next,
    "Next session: Work · first in omp's order.");

  // L15: a proxy account gets no omp tag, even when it is listed as an omp account; a pool of proxies has none.
  const proxy = { id: "p-00000001", name: "CLIProxyAPI" };
  const proxiedPair = together(ompProvider([{ ...ompAccount("Work", cool), proxy }, ompAccount("Personal", cool)]));
  assert.deepEqual(plain(proxiedPair.ompTags), ["", "next"], "a proxy account gets no omp tag");
  const proxiedPool = ompProvider([{ ...ompAccount("Work", cool), proxy }, { ...ompAccount("Personal", cool), proxy }]);
  assert.deepEqual(plain(together(proxiedPool).ompTags), [], "a pool of proxy accounts gets no omp tags");
  assert.equal(routed(proxiedPool).next, "", "a pool of proxy accounts shows no omp routing");
  // L15: drain decides the pick, but the runner has no weekly window to drain against, so there is no switch point.
  const noRunnerWeekly = ompProvider([ompAccount("Work", slow), ompAccount("Personal", [ompWin("session", 10, 3600, 18000)])]);
  assert.equal(together(noRunnerWeekly).routing.next.text, "Next session: Work · most room per hour before its reset.");
  assert.equal(routed(noRunnerWeekly).switchPoint, "", "no switch point when the share cannot be computed");

  // The switch point: the share at which the next account's drain falls to the runner-up's. Only shown
  // when drain decides the pick (the weekly drain first, then the 5-hour one).
  const weeklyNext = ompAccount("Personal", [ompWin("session", 10, 7200, 18000), ompWin("weekly", 30, 180000, 604800)]);
  const weeklyRunner = ompAccount("Work", [ompWin("session", 10, 7200, 18000), ompWin("weekly", 30, 360000, 604800)]);
  const weekly = routed(ompProvider([weeklyRunner, weeklyNext]));
  assert.equal(weekly.next, "Next session: Personal · most room per hour before its reset.");
  assert.equal(weekly.switchPoint, "New sessions move to Work when Personal reaches about 65%.");
  const fiveHourNext = ompAccount("Personal", [ompWin("session", 10, 7200, 18000), ompWin("weekly", 30, 300000, 604800)]);
  const fiveHourRunner = ompAccount("Work", [ompWin("session", 10, 14400, 18000), ompWin("weekly", 30, 300000, 604800)]);
  assert.equal(routed(ompProvider([fiveHourRunner, fiveHourNext])).switchPoint,
    "New sessions move to Work when Personal reaches about 55%.");
  assert.equal(routed(ompProvider([ompAccount("Work", cool), boosted])).switchPoint, "");

  // The warning: an omp account whose subscription has ended comes first; otherwise the account behind next
  // with the most left over at its subscription end. Omp keeps signing in with an ended account, so the line
  // says to remove it; the leftover names the next account, which omp spends it after.
  const endedWork = { ...ompAccount("Work", cool), subscription: { endsAt: now - DAY, endsOn: "2020-01-01", source: "manual", ended: true } };
  assert.equal(routed(ompProvider([endedWork, ompAccount("Personal", cool)])).warning,
    "Work has ended: remove it in omp.", "an ended omp account is named");
  assert.equal(routed(ompProvider([endedWork, ompAccount("Personal", cool)]), { modes: '{"claude":"single"}' }).warning, "",
    "the ended line is omp-mode only, like the rest of omp's routing");
  const endingWeekly = { ...ompAccount("Work", [ompWin("session", 100, 3600, 18000), { ...ompWin("weekly", 40, WEEK / 2, WEEK), samples: [] }]),
    subscription: { endsAt: now + 2 * DAY, endsOn: "2030-01-01", source: "manual", ended: false } };
  assert.equal(routed(ompProvider([endingWeekly, ompAccount("Personal", cool)])).warning,
    "Work ends 1 Jan 2030 with 37% unused: prioritize it in omp.",
    "a runner-up with leftover at its subscription end is named");
  // Silent for a proxy pool (even with an ended omp account) and for a provider without omp accounts.
  const proxyWork = { ...endedWork, proxy: {} };
  assert.deepEqual(plain(routed(ompProvider([proxyWork, { ...ompAccount("Personal", cool), proxy: {} }]))), { next: "", switchPoint: "", warning: "" },
    "a proxy pool gets no routing line");
  const keyAccount = { id: "claude", accountId: "primary", label: "Primary", status: "ok", origin: "key", windows: cool, activity: {} };
  assert.deepEqual(plain(routed(ompProvider([keyAccount]))), { next: "", switchPoint: "", warning: "" },
    "a provider without omp accounts gets no routing line");
}

console.log("UsageLogic.js: all assertions passed");
