import QtQuick
import Quickshell
import "UsageLogic.js" as UsageLogic

// Limits with several accounts: rows and their status lines, reordering by model moves, the Use
// command, forecasts on limit cards, the runway and its gap, and the event notice. The components run
// offscreen; on Wayland the whole panel follows a synthetic backend through a Use and an Omarchy switch.
ShellRoot {
  id: root
  readonly property real now: Date.now() / 1000
  property var motion: null
  property var list: null
  property var renewal: null
  property var resetList: null
  property string renewalOn: ""
  property var rising: null
  property var group: null
  property var quiet: null
  property var leftoverCard: null
  property var groupLeftover: null
  property var claudeResets: null
  property var codexResets: null
  property int applies: 0
  property var runwayCard: null
  property var notice: null
  property var markupNotice: null
  // Port 9 (discard) on loopback: were the tag ever read as rich text, nothing would answer.
  readonly property string markup: '<img src="http://127.0.0.1:9/quotatank-markup.png">Suspended'
  property var events: null
  property var widget: null
  property var argvs: []
  property var used: []
  property int refreshes: 0
  property int dismissals: 0
  property var workRow: null
  property int phase: 0
  property int ticks: 0
  property int waitTicks: 0
  readonly property string markers: Quickshell.env("QUOTATANK_ACCOUNTS_MARKERS")

  FloatingWindow {
    visible: true
    implicitWidth: 460
    implicitHeight: 1400
    color: "black"
    Item { id: host; anchors.fill: parent }
  }

  function check(condition, message) {
    if (!condition) {
      console.error("LIMITS TEST FAILED: " + message)
      Qt.exit(1)
      throw new Error(message)
    }
  }
  function create(name, props) {
    var component = Qt.createComponent(Quickshell.env("QUOTATANK_REPO_URL") + "/" + name)
    check(component.status === Component.Ready, component.errorString())
    var object = component.createObject(host, props || {})
    check(object !== null, "create " + name)
    return object
  }
  function find(item, name) {
    if (!item) return null
    if (item.objectName === name) return item
    var children = item.children || []
    for (var i = 0; i < children.length; i++) {
      var found = find(children[i], name)
      if (found) return found
    }
    return null
  }
  // Text items that would read markup: anything but PlainText. Provider text must stay text.
  function markupSinks(item, found) {
    found = found || []
    if (!item) return found
    if (item.textFormat !== undefined && item.textFormat !== Text.PlainText)
      found.push((item.objectName || String(item)) + " = " + item.textFormat)
    var children = item.children || []
    for (var i = 0; i < children.length; i++) markupSinks(children[i], found)
    return found
  }
  function textShowing(item, text) {
    if (!item) return null
    if (item.textFormat !== undefined && item.text === text) return item
    var children = item.children || []
    for (var i = 0; i < children.length; i++) {
      var found = textShowing(children[i], text)
      if (found) return found
    }
    return null
  }
  // A 5-hour window rising at `rate` %/s over its last 50 minutes, or holding still.
  function session(used, rate, resetsIn) {
    var samples = []
    for (var span = 3000; span >= 0; span -= 300)
      samples.push([now - span, rate ? Math.max(0, used - rate * span) : used])
    return { id: "session", label: "5-hour limit", used: used, remaining: 100 - used, windowSeconds: 18000,
      resetsAt: now + (resetsIn || 9000), samples: samples }
  }
  function weekly(used) {
    return { id: "weekly", label: "Weekly limit", used: used, remaining: 100 - used, windowSeconds: 604800,
      resetsAt: now + 3 * 86400, samples: [] }
  }
  // A weekly window whose used share rises at `rate` %/s over its last 50 minutes: the pace leaves room at reset.
  function weeklyPace(used, rate) {
    var samples = []
    for (var span = 3000; span >= 0; span -= 300)
      samples.push([now - span, used - rate * span])
    return { id: "weekly", label: "Weekly limit", used: used, remaining: 100 - used, windowSeconds: 604800,
      resetsAt: now + 3 * 86400, samples: samples }
  }
  function login(id, extra) {
    return Object.assign({ id: "claude", name: "Claude Code", status: "ok", accountId: id, label: id,
      origin: "omarchy", windows: [session(10, 0), weekly(20)] }, extra || {})
  }
  // omp routing fixtures: the tests/test_usage_logic.js shapes (a window resets in `resetIn` seconds from now).
  function ompWindow(id, used, resetIn, seconds) {
    return { id: id, label: id === "weekly" ? "Weekly limit" : "5-hour limit", used: used, remaining: 100 - used,
      resetsAt: now + resetIn, windowSeconds: seconds }
  }
  function ompLogin(accountId, windows, extra) {
    return login(accountId, Object.assign({ origin: "omp", activity: {}, windows: windows }, extra || {}))
  }
  function ompProvider(ompAccounts) {
    return { id: "claude", name: "Claude Code", status: "ok", windows: ompAccounts[0].windows, accounts: ompAccounts }
  }
  readonly property var ompCool: [ompWindow("session", 10, 7200, 18000), ompWindow("weekly", 30, 300000, 604800)]
  // The routing lines come from the logic, as the panel gets them: accountState(...).routing for the provider.
  function ompRouting(provider, mode) {
    var state = UsageLogic.accountState(provider, { modes: '{"claude":"' + mode + '"}', nowSeconds: now,
      recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10, extraKeys: "{}", hideEmails: true })
    return state ? state.routing : null
  }
  // The text of the three omp routing slots, top to bottom (" " where a slot is empty).
  function ompLines(panel) {
    var lines = []
    for (var i = 0; i < 3; i++) lines.push(find(panel, "ompRoutingLine-" + i).text)
    return lines
  }
  property var ompPair: null
  property var ompDrain: null
  property var ompEnded: null
  property var ompNone: null
  readonly property var accounts: [
    login("work", { active: true, plan: "Claude Max 5x", activity: { lastIncreaseAt: now - 60 },
      windows: [session(70, 0.01), weekly(31)] }),
    login("old", { plan: "Claude Pro", subscription: { ended: true } }),
    login("personal", { plan: "Claude Max 20x" }),
    login("spare", { plan: "Claude Pro", windows: [session(100, 0, 3600), weekly(50)] }),
    login("broken", { status: "error", errorKind: "expired", windows: [] })
  ]

  function stateOf(mode) {
    return UsageLogic.accountState({ id: "claude", status: "ok", accounts: accounts }, { modes: JSON.stringify({ claude: mode }),
      nowSeconds: now, recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10 })
  }

  Component.onCompleted: {
    motion = create("Motion.qml", { preference: "reduced" })
    list = create("AccountList.qml", { width: 420, providerId: "claude", accounts: accounts,
      names: ["Work", "Old", "Personal", "Spare", "Broken"], accountState: stateOf("single"), nowSeconds: now, motion: motion })
    list.useRequested.connect(function(accountId) { root.used = root.used.concat([accountId]) })
    // A login whose subscription ends in 21 days: within 30 days its status line says when it ends.
    var renewalDay = new Date((now + 21 * 86400) * 1000)
    renewalOn = [renewalDay.getFullYear(), String(renewalDay.getMonth() + 1).padStart(2, "0"), String(renewalDay.getDate()).padStart(2, "0")].join("-")
    var renewalEnds = { endsAt: (Math.floor(now / 86400) + 22) * 86400, endsOn: renewalOn, source: "manual", ended: false }
    var renewalAccounts = [login("renewal", { plan: "Claude Pro", subscription: renewalEnds }),
      login("paced", { plan: "Claude Pro", windows: [weeklyPace(20, 0.0002)], subscription: renewalEnds })]
    renewal = create("AccountList.qml", { width: 420, providerId: "claude", accounts: renewalAccounts, names: ["Renewal"],
      accountState: UsageLogic.accountState({ id: "claude", status: "ok", accounts: renewalAccounts }, { modes: JSON.stringify({ claude: "single" }),
        nowSeconds: now, recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10 }), nowSeconds: now, motion: motion })
    // Banked resets: the badge shows where the account's usable resets are; it dims while the limit it clears is high.
    var fableWindow = { id: "fable-weekly", label: "Fable weekly", used: 40, remaining: 60, windowSeconds: 604800,
      resetsAt: now + 3 * 86400, samples: [] }
    var resetAccounts = [
      login("tenure", { origin: "omp", windows: [session(10, 0), fableWindow],
        credits: { resetCreditsAvailable: 2, resetCreditsUsable: true, resetCreditsUsableNow: 1, resetCreditsLater: 1,
          resetCreditsUsableExpiresAt: now + 10 * 86400, resetCreditsClears: ["Fable weekly"], resetCreditsReason: "" } }),
      // A proxied Codex account: the one kind of reset applied from here.
      login("proxied", { id: "codex", origin: "proxy", proxy: { id: "p-1a2b3c4d", name: "CLIProxyAPI" },
        credits: { resetCreditsAvailable: 2 } }),
      login("empty", { credits: { resetCreditsAvailable: 0, resetCreditsUsableNow: 0, resetCreditsLater: 0 } }),
      login("both", { credits: { resetCreditsAvailable: 1, resetCreditsUsable: true, resetCreditsUsableNow: 1, resetCreditsLater: 0,
          resetCreditsUsableExpiresAt: now + 3 * 86400, resetCreditsClears: [], resetCreditsReason: "" } })
    ]
    resetList = create("AccountList.qml", { width: 420, providerId: "claude", accounts: resetAccounts,
      names: ["Tenure", "Proxied", "Empty", "Both"], warningThreshold: 25, criticalThreshold: 10, resetsActionable: true,
      accountState: UsageLogic.accountState({ id: "claude", status: "ok", accounts: resetAccounts }, { modes: JSON.stringify({ claude: "single" }),
        nowSeconds: now, recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10 }), nowSeconds: now, motion: motion })
    rising = create("LimitCard.qml", { width: 420, window: session(70, 0.01), nowSeconds: now, motion: motion })
    quiet = create("LimitCard.qml", { width: 420, window: Object.assign(session(31, 0), { label: markup }), nowSeconds: now, motion: motion })
    var paceWindow = weeklyPace(20, 0.0002)
    var paceAccount = { id: "claude", windows: [paceWindow], subscription: { endsAt: now + 30 * 86400, source: "manual", ended: false } }
    leftoverCard = create("LimitCard.qml", { width: 420, window: paceWindow, nowSeconds: now, motion: motion, account: paceAccount })
    groupLeftover = create("LimitGroupCard.qml", { width: 420, nowSeconds: now, motion: motion, meterStyle: "tanks",
      windows: [paceWindow], account: paceAccount })
    group = create("LimitGroupCard.qml", { width: 420, nowSeconds: now, motion: motion, spending: true, meterStyle: "tanks",
      windows: [session(70, 0.01), weekly(31), Object.assign(weekly(12), { id: "extra", label: markup })] })
    var provider = { id: "claude", status: "ok", accounts: [accounts[0], login("personal", { windows: [session(60, 0), weekly(10)] })] }
    runwayCard = create("RunwayCard.qml", { width: 420, motion: motion, nowSeconds: now, names: ["Work", "Personal"],
      counted: [0], runway: UsageLogic.accountRunway(provider, "single", [0], now, [0, 1]) })
    // Banked resets, one row per kind: Claude's through omp, and a Codex count that can be applied here.
    claudeResets = create("BankedResets.qml", { width: 420, nowSeconds: now, account: login("banked", { origin: "omp",
      credits: { resetCreditsAvailable: 6, resetCreditsUsableNow: 1, resetCreditsClears: ["weekly", "Fable weekly"],
        resetCreditsUsableExpiresAt: now + 86400, resetCreditsLater: 5,
        resetCreditsLaterGroups: [{ count: 5, clears: ["Fable weekly"], expiresAt: now + 40 * 86400 }] } }) })
    codexResets = create("BankedResets.qml", { width: 420, nowSeconds: now, actionable: true,
      account: { id: "codex", accountId: "c", status: "ok", windows: [], proxy: { id: "p-1a2b3c4d", name: "Proxy" }, credits: { resetCreditsAvailable: 2 } } })
    codexResets.applyRequested.connect(function() { root.applies++ })
    ompPair = create("OmpRouting.qml", { width: 420,
      routing: ompRouting(ompProvider([ompLogin("Work", ompCool), ompLogin("Personal", ompCool)]), "together") })
    ompDrain = create("OmpRouting.qml", { width: 420,
      routing: ompRouting(ompProvider([ompLogin("Work", [ompWindow("session", 10, 7200, 18000), ompWindow("weekly", 30, 360000, 604800)]),
        ompLogin("Personal", [ompWindow("session", 10, 7200, 18000), ompWindow("weekly", 30, 180000, 604800)])]), "together") })
    ompEnded = create("OmpRouting.qml", { width: 420,
      routing: ompRouting(ompProvider([ompLogin("Work", ompCool, { subscription: { endsAt: now - 86400, endsOn: "2020-01-01", source: "manual", ended: true } }),
        ompLogin("Personal", ompCool)]), "together") })
    ompNone = create("OmpRouting.qml", { width: 420,
      routing: ompRouting(ompProvider([login("Primary", { origin: "key", windows: ompCool })]), "together") })
    notice = create("EventNotice.qml", { width: 420, motion: motion, shown: true,
      text: "Omarchy moved new Claude sessions to Personal at 16:27: Work reached 95%. Running sessions stay on Work." })
    notice.dismissed.connect(function() { root.dismissals++ })
    markupNotice = create("EventNotice.qml", { width: 420, motion: motion, shown: true, text: markup })
    events = create("AccountEvents.qml", { providers: team("work", 90) })
    events.runArgv = function(argv) { root.argvs = root.argvs.concat([argv]) }
    events.refreshRequested.connect(function() { root.refreshes++ })
  }

  function team(active, workUsed) {
    return [{ id: "claude", name: "Claude Code", status: "ok", accountSwitch: { mode: "auto", threshold: 95 }, accounts: [
      login("work", { active: active === "work", windows: [session(workUsed, 0), weekly(31)] }),
      login("personal", { active: active === "personal", windows: [session(3, 0), weekly(39)] })
    ] }]
  }

  function rowText(accountId) {
    var row = list.rowFor(accountId)
    return row ? row.statusText : "(no row)"
  }

  function checkComponents() {
    // Rows: one per account, each with the most useful status line.
    check(list.view.count === 5, "a row per account")
    check(rowText("work") === "spending now", "spending now beats the plan: " + rowText("work"))
    check(rowText("personal") === "65% left over", "an idle account with room left shows what is left over: " + rowText("personal"))
    check(rowText("spare").indexOf("used up · back ") === 0, "used up says when it is back: " + rowText("spare"))
    check(rowText("broken") === "sign-in expired", "a failed reading says why: " + rowText("broken"))
    check(rowText("old") === "Subscription ended", "an ended subscription says so: " + rowText("old"))
    check(!find(list.rowFor("old"), "accountMeters").visible && find(list.rowFor("work"), "accountMeters").visible,
      "an ended subscription shows no meters")
    check(list.rowFor("old").severity === "error", "an ended subscription has the error ring")
    check(list.view.itemAt(4) === list.rowFor("old"), "an ended subscription is the last row")
    check(list.rowFor("work").inUse && !list.rowFor("work").canUse, "the account in use is tagged, not offered")
    check(list.rowFor("personal").useButton.visible, "another login offers Use")
    check(!list.rowFor("old").useButton.visible, "an ended login without money offers no Use")
    check(list.rowFor("work").counted && !list.rowFor("personal").counted, "the chip's account has the filled dot")
    var renewalStatus = renewal.rowFor("renewal").statusText
    var renewalMonth = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(renewalOn.slice(5, 7)) - 1]
    // The day, and the year only when it is not this year: the same text the row takes from subscriptionEndText.
    var renewalYear = Number(renewalOn.slice(0, 4))
    var renewalText = Number(renewalOn.slice(8, 10)) + " " + renewalMonth + (renewalYear === new Date().getFullYear() ? "" : " " + renewalYear)
    check(renewalStatus.indexOf("Ends " + renewalText) === 0,
      "a subscription ending within 30 days says when it ends: " + renewalStatus)
    // The leftover joins the same line: what the pace leaves unused by the subscription end, per account.
    check(renewal.rowFor("paced").statusText === "Ends " + renewalText + " · 65% left over",
      "the largest leftover joins the Ends line: " + renewal.rowFor("paced").statusText)
    // The badge: the usable reset's label, dimmed while the limit it clears is above the warning threshold, and
    // applied from here only where Quotatank can apply it today (an omp row keeps its sign-in in omp).
    var tenure = resetList.rowFor("tenure"), proxied = resetList.rowFor("proxied"), empty = resetList.rowFor("empty")
    check(tenure.resetBadge !== null && tenure.resetBadge.label === "1 Fable", "an omp row shows its usable reset: " + JSON.stringify(tenure.resetBadge))
    check(find(tenure, "accountResetBadge").visible && find(tenure, "accountResetLabel").text === "1 Fable", "the badge's label is on the row")
    check(tenure.resetBadge.dim && !find(tenure, "accountResetAction").enabled, "an omp reset is dimmed and not applied here")
    check(proxied.resetBadge !== null && proxied.resetBadge.label === "2" && find(proxied, "accountResetAction").enabled,
      "a proxied Codex reset can be applied here")
    check(empty.resetBadge === null && !find(empty, "accountResetBadge").visible, "no badge without usable resets")
    // The Use button and the reset chip never share space: where both show, they sit side by side on every row.
    function apart(a, b, row) {
      var pa = a.mapToItem(row, 0, 0), pb = b.mapToItem(row, 0, 0)
      return pa.x + a.width <= pb.x || pb.x + b.width <= pa.x
    }
    var both = resetList.rowFor("both")
    check(find(both, "accountUseButton").visible && find(both, "accountResetBadge").visible, "a row can show Use and a reset chip together")
    ;["tenure", "proxied", "empty", "both"].forEach(function(id) {
      var row = resetList.rowFor(id), use = find(row, "accountUseButton"), chip = find(row, "accountResetBadge")
      check(!use.visible || !chip.visible || apart(use, chip, row), "the Use button and the reset chip do not overlap on " + id)
    })
    list.rowFor("personal").useButton.clicked()
    check(root.used.length === 1 && root.used[0] === "personal", "Use asks for that account")
    list.events = ({ "claude@personal": { kind: "switch", at: now - 60 } })
    check(rowText("personal").indexOf("switched ") === 0, "a recent switch outranks the plan: " + rowText("personal"))

    // Together: least headroom first, by moves that keep each row's delegate.
    workRow = list.rowFor("work")
    check(list.view.itemAt(0) === workRow, "Work starts first")
    check(JSON.stringify(stateOf("together").order) === "[3,0,2,4,1]", "together: least headroom first, ended last: "
      + JSON.stringify(stateOf("together").order))
    list.accountState = stateOf("together")

    // omp's next account: its row shows "next" beside the name; a row with no tag keeps an empty tag line.
    var ompNow = [login("pool-a", { origin: "omp" }), login("pool-b", { origin: "omp", windows: [session(60, 0), weekly(60)] })]
    var ompSet = UsageLogic.accountState({ id: "claude", status: "ok", accounts: ompNow }, { modes: JSON.stringify({ claude: "together" }),
      nowSeconds: now, recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10 })
    var ompList = create("AccountList.qml", { width: 420, providerId: "claude", accounts: ompNow, names: ["Account 1", "Account 2"],
      accountState: ompSet, nowSeconds: now, motion: motion })
    check(ompSet.ompTags[0] === "next", "omp's next account is tagged: " + JSON.stringify(ompSet.ompTags))
    var nextTag = find(ompList.rowFor("pool-a"), "accountOmpTag")
    check(nextTag && nextTag.text === "next", "the row shows next beside its name")
    var plainTag = find(ompList.rowFor("pool-b"), "accountOmpTag")
    check(plainTag && plainTag.text === ompSet.ompTags[1], "each row shows its state's tag: " + (plainTag ? plainTag.text : "(none)"))
    var loginTag = find(list.rowFor("work"), "accountOmpTag")
    check(loginTag && loginTag.text === "", "a login beside omp accounts gets no tag")
    // A proxy account beside omp accounts gets no omp tag: CLIProxyAPI is not omp's pool.
    var proxyNow = ompNow.concat([login("proxy-x", { origin: "proxy", proxy: { id: "p-1a2b3c4d", name: "CLIProxyAPI" } })])
    var proxySet = UsageLogic.accountState({ id: "claude", status: "ok", accounts: proxyNow }, { modes: JSON.stringify({ claude: "together" }),
      nowSeconds: now, recentByAccount: {}, warningThreshold: 25, criticalThreshold: 10 })
    check(proxySet.ompTags[2] === "", "a proxy account gets no omp tag: " + JSON.stringify(proxySet.ompTags))

    // Limit cards: a dashed forecast where the pace runs out before the reset, none without a pace.
    check(rising.forecastSegment !== null && rising.meter.blocks.forecastActive, "a fast pace draws the forecast")
    check(rising.forecastSegment.runsOut === true, "the forecast runs out before the reset")
    check(rising.verdict.text.indexOf("runs out ") === 0 && rising.verdict.urgent, "the footer says when: " + rising.verdict.text)
    check(!rising.meter.blocks.tickVisible, "the pace tick hides until the pointer is on the meter")
    check(quiet.forecastSegment === null && !quiet.meter.blocks.forecastActive, "no pace, no forecast")
    // A weekly limit with room at reset: the footer says what is left and the pace that spends it.
    check(find(leftoverCard, "limitVerdict").text === "65% left over · use 27%/day",
      "a leftover is the verdict: " + find(leftoverCard, "limitVerdict").text)
    // The group card gives every limit the same leftover verdict as its limit card.
    check(find(groupLeftover, "tankVerdict").text === "65% left over · use 27%/day",
      "a group card's leftover is the verdict: " + find(groupLeftover, "tankVerdict").text)
    // Banked resets: a row per kind, its coin (solid for a full reset) and how many there are.
    var fullKind = find(claudeResets, "bankedResetKind-0"), fableKind = find(claudeResets, "bankedResetKind-1")
    check(claudeResets.visible && fullKind && fullKind.name === "Full reset" && fullKind.stateText === "ready" && fullKind.countText === "×1" && find(fullKind, "bankedResetCoin").full,
      "the reset usable now comes first and reads as full: " + (fullKind ? fullKind.name + " " + fullKind.stateText : "(none)"))
    check(fullKind.leftText === "1 day left" && fullKind.dayText.indexOf("expires ") === 0 && find(fullKind, "bankedResetCoin").soon,
      "a kind says how long it lasts and its last day: " + fullKind.leftText + " " + fullKind.dayText)
    check(fableKind && fableKind.name === "Fable only" && fableKind.countText === "×5" && fableKind.stateText === "later"
      && find(fableKind, "bankedResetCoin").label === "F", "each kind says how many there are: " + (fableKind ? fableKind.countText + " " + fableKind.name : "(none)"))
    check(find(claudeResets, "bankedResetNote").text === "Apply in omp: omp usage reset" && !find(claudeResets, "bankedResetApply").visible,
      "resets applied elsewhere say where")
    check(find(codexResets, "bankedResetKind-0").countText === "×2" && find(codexResets, "bankedResetKind-1") === null,
      "Codex resets are one kind")
    find(codexResets, "bankedResetApply").clicked()
    check(applies === 1, "Apply asks for the confirmation")
    var none = create("BankedResets.qml", { width: 420, nowSeconds: now, account: login("none", {}) })
    check(!none.visible, "no resets, no section")
    // omp's routing: its next account and why; the switch point only when drain decides; one warning; no block without omp.
    check(find(ompPair, "ompRoutingLine-0").text === "Next session: Work · first in omp's order.",
      "omp's next account and why: " + find(ompPair, "ompRoutingLine-0").text)
    check(find(ompPair, "ompRoutingLine-0").line.tooltip === "Next session: Work · first in omp's order.\nomp ranks again for each request: a model with its own limit or one that needs a higher plan, or a fast tier, can go to another account.",
      "the next account's tooltip says omp ranks per request: " + find(ompPair, "ompRoutingLine-0").line.tooltip)
    check(find(ompPair, "ompRoutingLine-1").text === " " && find(ompPair, "ompRoutingLine-2").text === " ",
      "stored order gives no switch point or warning")
    check(find(ompDrain, "ompRoutingLine-1").text === "New sessions move to Work when Personal reaches about 65%.",
      "the switch point when drain decides: " + find(ompDrain, "ompRoutingLine-1").text)
    check(find(ompDrain, "ompRoutingLine-1").line.tooltip.indexOf("Running sessions keep their account while active.") >= 0,
      "the switch point explains that running sessions stay")
    var endedLines = ompLines(ompEnded)
    check(endedLines.indexOf("Work has ended: remove it in omp.") >= 0,
      "an ended omp account is warned: " + endedLines.join(" | "))
    check(endedLines.indexOf(" ") === -1 || endedLines.slice(endedLines.indexOf(" ")).every(function (t) { return t === " " }),
      "the lines fill the slots from the top")
    check(!ompNone.visible && find(ompNone, "ompRoutingLine-0").text === " ", "no omp account, no routing block")
    // The block stays with an ended omp account: the warning is what the user needs to see.
    check(ompEnded.visible && ompLines(ompEnded)[0] !== " ", "an ended omp account keeps the routing block visible")
    rising.liveFigure = true
    check(find(rising, "limitFigure").text === "70%", "a limit nobody is spending has no live decimals")
    rising.spending = true
    var spentWindow = rising.window
    rising.window = session(0, 0)
    check(find(rising, "limitFigure").text === "0%", "nor does one the spending does not reach: " + find(rising, "limitFigure").text)
    rising.window = spentWindow
    rising.spending = false
    rising.liveFigure = false
    // Spending: the meter would sweep, but reduced motion keeps it still; the live figure climbs.
    rising.spending = true
    rising.readingAt = now - 50
    check(rising.live.moving && !rising.meter.blocks.sweeping, "reduced motion: spending, yet no sweep")
    check(find(rising, "limitFigure").text === "70%" && !find(rising, "limitDecimals").visible, "no live figure unless asked for")
    check(find(rising, "limitDecimals").text === "", "and its hidden decimals have nothing to roll")
    rising.liveFigure = true
    check(find(rising, "limitFigure").text === "70" && find(rising, "limitDecimals").text === ".50%",
      "live figure: the reading plus 50 s at 0.01%/s")
    rising.quotaMode = "Remaining"
    check(rising.meter.blocks.forecastActive && rising.forecastSegment.to <= 0.3001, "Remaining forecasts inside the fill")
    check(rising.live.end < rising.live.start, "Remaining: the sweep runs leftward")
    check(find(rising, "limitFigure").text === "29" && find(rising, "limitDecimals").text === ".50%", "Remaining counts what is left down")
    rising.quotaMode = "Used"

    // Every meter style loads for a card or the group card and for an account row, and draws text as text.
    UsageLogic.METER_STYLES.forEach(function(style) {
      var holder = style.layout === "group" ? group : rising
      holder.meterStyle = style.id
      check(style.layout === "group" ? find(group, "limitGroupMeter").item !== null : rising.meter !== null,
        style.id + ": the card loads its meter")
      check(markupSinks(holder).length === 0, style.id + ": the card reads no markup")
      list.meterStyle = style.id
      check(find(list.rowFor("work"), "accountMeterView-0").item !== null, style.id + ": the account row loads its meter")
    })
    rising.meterStyle = "projection"
    list.meterStyle = "projection"

    // Runway: both accounts run out before the reset, so a gap lane says how long nothing is left.
    check(runwayCard.runway.gap > 0, "the runway has a gap")
    check(find(runwayCard, "runwayLane-gap") !== null, "the gap lane is drawn")
    check(find(runwayCard, "runwayLane-account-1") !== null, "Personal takes over in its own lane")
    // The account in use has ended: the runway starts from the live one and the card asks to switch to it.
    runwayCard.names = ["Old", "Work"]
    runwayCard.runway = UsageLogic.accountRunway({ id: "claude", status: "ok", accounts: [
      login("old", { active: true, subscription: { ended: true } }), Object.assign({}, accounts[0], { active: false })] },
      "single", [0], now, [0, 1])
    check(runwayCard.hint === "The account in use has ended: switch to Work.", "an ended account in use: " + runwayCard.hint)

    // Notice: open with its text, closed by its button.
    check(notice.height > 0 && notice.visible, "the notice opens")
    find(notice, "eventNoticeDismiss").clicked()
    check(root.dismissals === 1, "the notice can be dismissed")

    // Markup-shaped provider text is drawn as the characters it is, by no text item that reads markup.
    var shown = textShowing(markupNotice, markup)
    check(shown !== null && shown.textFormat === Text.PlainText, "a notice shows markup as text")
    shown = textShowing(quiet, markup)
    check(shown !== null && shown.textFormat === Text.PlainText, "a limit label shows markup as text")
    var sinks = markupSinks(host)
    check(sinks.length === 0, "text items that read markup: " + sinks.join(", "))

    // Use runs Omarchy's command and asks for a reading; the next readings make the notices.
    events.track(now)
    var personal = UsageLogic.providerAccounts(events.providers[0])[1]
    check(events.use("claude", personal, "single", false), "Use starts")
    check(root.argvs.length === 1 && JSON.stringify(root.argvs[0])
      === JSON.stringify(["omarchy", "agent", "account", "use", "claude", "personal"]), "Use runs omarchy agent account use: "
      + JSON.stringify(root.argvs))
    check(events.useBusyId === "personal", "the row waits for the switch")
    check(!events.use("claude", personal, "single", false), "a second click while waiting does nothing")
  }

  Timer {
    interval: 40
    running: true
    repeat: true
    onTriggered: {
      root.ticks++
      root.check(root.ticks < 400, "timed out in phase " + root.phase)
      if (root.phase === 0) {
        if (root.list.view.count < 5) return
        root.checkComponents()
        root.phase++
      } else if (root.phase === 1 && root.refreshes > 0) {
        root.check(root.list.rowModel.get(0).rowKey === "claude@spare", "the model moved Spare to the top")
        root.check(root.list.view.itemAt(1) === root.workRow, "Work's delegate survived the move")
        root.check(root.list.rowFor("work") === root.workRow, "no row was rebuilt")
        root.check(root.list.view.itemAt(0).y < root.workRow.y, "rows sit in the new order")
        root.events.providers = root.team("personal", 92)
        root.events.track(Date.now() / 1000)
        root.check(root.events.useBusyId === "", "the reading that shows the switch stops the spinner")
        root.check(root.events.notice && root.events.notice.manual === true, "the switch is the one Use asked for")
        root.check(UsageLogic.eventNoticeText(root.events.notice, root.events.providers[0], { work: "Work", personal: "Personal" },
          function() { return "16:27" }, root.events.notice.manual)
          === "New Claude sessions now use Personal. Running sessions stay on Work.", "the notice says what changed")
        root.events.providers = root.team("work", 92)
        root.events.track(Date.now() / 1000)
        root.check(root.events.notice.manual === false && root.events.notice.accountId === "work",
          "a switch Omarchy made on its own is its own notice")
        root.check(root.events.eventLog["claude@work"].kind === "switch", "the row of the new account mentions it")
        if (Quickshell.env("QT_QPA_PLATFORM") === "offscreen") {
          console.log("Limits QML contract: passed")
          Qt.quit()
          return
        }
        root.widget = Qt.createComponent(Quickshell.env("QUOTATANK_REPO_URL") + "/Panel.qml").createObject(host, {
          moduleName: "test.limits", ipcTarget: "test.limits",
          settings: { enabledProviders: ["claude", "kimi"], refreshIntervalSec: 3600, barDisplayMode: "Percentages" } })
        root.check(root.widget !== null, "panel loads")
        root.phase++
      } else if (root.phase === 2 && root.widget.providers.length === 2) {
        var w = root.widget
        w.selectProviderId("claude")
        root.check(w.accountOverview && w.accountMode === "single", "two Omarchy logins, one at a time")
        root.check(w.accountList.view.count === 2, "a row per login")
        root.check(w.providerOptions[0].dots && w.providerOptions[0].dots.dots.length === 2
          && w.providerOptions[0].dots.dots[0].counted, "the tile has a dot per login, the one in use filled")
        root.check(w.accountList.headerText === "Omarchy · switches at 95%", "the header says how logins switch")
        root.check(w.limitCards.count === 2, "the detail shows the selected login's limits")
        root.check(w.runwayVisible && w.runway.gap > 0, "both logins run out before the reset: a gap")
        root.check(w.errorBody({ errorKind: "expired", message: "The Kimi Code sign-in has expired." }, true) === "",
          "beside Sign in, the card does not repeat its title or the command")
        w.selectProviderId("kimi")
        root.check(!w.runwayVisible, "a limit that lasts draws no runway")
        root.check(!w.accountOverview && w.detail === w.provider, "a single account keeps the provider layout")
        root.check(w.limitCards.count === 2 && w.headline.figure !== "", "its cards and headline are as before")
        // The large answer: used up, the tightest limit, all lasting, or nothing when the reading is past its resets.
        function answerOf(windows) {
          var line = w.headlineFor({ id: "kimi", status: "ok", windows: windows })
          return line.figure + "|" + line.caption + "|" + line.urgent
        }
        function answer(used, resetsIn) {
          return answerOf([Object.assign(root.weekly(used), { resetsAt: Date.now() / 1000 + resetsIn, samples: [] })])
        }
        root.check(answer(100, 7300).indexOf("Used up|weekly limit · back in 2h") === 0, "a limit already reached: " + answer(100, 7300))
        root.check(/^On track\|the weekly limit resets in (1h 0m|59m \d+s)\|false$/.test(answer(95, 3600)), "a nearly full limit that lasts: " + answer(95, 3600))
        root.check(answer(10, 3600) === "On track|every limit lasts until it resets|false", "a limit with room: " + answer(10, 3600))
        root.check(answer(95, -60) === "Reset|weekly limit · waiting for the next reading|false", "a reading past its reset waits: " + answer(95, -60))
        var untimed = { resetsAt: null, samples: [] }
        root.check(answer(0, 3600) === "On track|every limit lasts until it resets|false", "an unused limit: " + answer(0, 3600))
        var quiet = Object.assign(root.weekly(85), { id: "session", label: "5-hour limit", windowSeconds: 18000, resetsAt: Date.now() / 1000 + 7200, samples: [] })
        var roomy = Object.assign(root.weekly(10), { resetsAt: Date.now() / 1000 + 3600, samples: [] })
        root.check(answerOf([quiet, roomy]) === "85% used|of the 5-hour limit|true", "a limit without a known pace is not said to last: " + answerOf([quiet, roomy]))
        root.check(answerOf([Object.assign(root.weekly(100), untimed), roomy]) === "Used up|weekly limit|true", "a limit used up without a reset time: "
          + answerOf([Object.assign(root.weekly(100), untimed), roomy]))
        root.check(answerOf([Object.assign(root.weekly(40), untimed)]) === "40% used|of the weekly limit|false", "a limit without a reset time says its use")
        root.check(answerOf([Object.assign(root.weekly(40), untimed, { label: "Pro · Daily limit" })]) === "40% used|of Pro · Daily limit|false", "a model's limit keeps its name")
        // A low balance is what is left on the tile too, and a prepaid one without a size has no meter to fill.
        function balanceTile(remaining, total) {
          var tile = w.providerTile({ id: "openrouter", name: "OpenRouter", status: "ok", windows: [],
            credits: { currency: "USD", spendable: remaining, remaining: remaining, total: total, used: total === null ? null : total - remaining } })
          return tile.figure + " " + tile.unit + " " + tile.metered
        }
        root.check(balanceTile(3.4, 100) === "$3.40 left true", "a low balance: " + balanceTile(3.4, 100))
        root.check(balanceTile(60, 100) === "$40.00 used true", "a balance with room: " + balanceTile(60, 100))
        root.check(balanceTile(12.5, null) === "$12.50 left false", "a balance without a size: " + balanceTile(12.5, null))
        root.check(w.providerTile({ id: "kimi", status: "error", errorKind: "expired", windows: [] }).metered === false, "a failure has no meter")
        // The detail lives in the panel's popup: walk it from its content root.
        var content = w.accountList
        while (content.parent) content = content.parent
        var detailNotice = root.find(content, "detailNotice")
        root.check(detailNotice && detailNotice.text === root.markup && detailNotice.textFormat === Text.PlainText,
          "the provider's notice shows markup as text")
        var panelSinks = root.markupSinks(content).concat(root.markupSinks(w))
        root.check(panelSinks.length === 0, "panel text items that read markup: " + panelSinks.join(", "))
        var only = UsageLogic.listOrEmpty(w.provider.accounts)
        root.check(w.detailAccount === (only.length === 1 ? only[0] : w.provider), "one account: the meters follow that account")
        w.selectProviderId("claude")
        root.check(w.detailAccount === w.selectedAccount && w.selectedAccount !== null,
          "several accounts: the meters follow the selected login")
        // The recorder stands in for Omarchy: it notes the command and switches the synthetic registry.
        w.accountEvents.runArgv = function(argv) {
          root.argvs = root.argvs.concat([argv])
          Quickshell.execDetached(["touch", root.markers + "/used-personal"])
        }
        var row = w.accountList.rowFor("personal")
        root.check(row && row.useButton.visible, "Personal offers Use")
        row.useButton.clicked()
        root.check(JSON.stringify(root.argvs[root.argvs.length - 1])
          === JSON.stringify(["omarchy", "agent", "account", "use", "claude", "personal"]), "the panel's Use button runs the command")
        root.check(w.accountList.rowFor("personal").useBusy, "the button spins while it waits")
        root.phase++
      } else if (root.phase === 3 && root.widget.noticeText !== "") {
        var panel = root.widget
        root.check(panel.noticeText === "New Claude sessions now use Personal. Running sessions stay on Work.",
          "the panel's notice: " + panel.noticeText)
        root.check(panel.accountList.rowFor("personal").inUse && panel.accountEvents.useBusyId === "", "Personal is in use")
        Quickshell.execDetached(["touch", root.markers + "/omarchy-switched"])
        root.phase++
      } else if (root.phase === 4) {
        // Give the marker a moment to land, then read again.
        if (++root.waitTicks < 10) return
        root.widget.refreshNow()
        root.phase++
      } else if (root.phase === 5 && root.widget.noticeEvent && root.widget.noticeEvent.accountId === "work") {
        root.check(root.widget.noticeText.indexOf("Omarchy moved new Claude sessions to Work at ") === 0
          && root.widget.noticeText.indexOf("Personal reached 96%") > 0, "Omarchy's own switch: " + root.widget.noticeText)
        // One provider's answer with thousands of limits: the panel keeps a card's worth of them.
        Quickshell.execDetached(["touch", root.markers + "/flood"])
        root.waitTicks = 0
        root.phase++
      } else if (root.phase === 6) {
        if (++root.waitTicks < 10) return
        root.widget.refreshNow()
        root.phase++
      } else if (root.phase === 7) {
        var flooded = root.widget.providers.filter(function(row) { return row.id === "kimi" })[0]
        if (!flooded || UsageLogic.listOrEmpty(flooded.windows).length <= 2) return
        root.check(flooded.windows.length === UsageLogic.USAGE_LIST_LIMITS.windows,
          "the reading keeps " + UsageLogic.USAGE_LIST_LIMITS.windows + " of its 5000 limits: " + flooded.windows.length)
        root.widget.selectProviderId("kimi")
        root.phase++
      } else if (root.phase === 8) {
        root.check(root.widget.limitCards.count === UsageLogic.USAGE_LIST_LIMITS.windows,
          "a card per kept limit: " + root.widget.limitCards.count)
        root.check(!root.widget.setupWanted && !root.widget.configuring, "settings carried over from before skip setup")
        // A failure offers to sign in when that is the way out and a click does it, else to read again.
        var failureCard = root.widget.accountList
        while (failureCard.parent) failureCard = failureCard.parent
        failureCard = root.find(failureCard, "providerFailure")
        function actionFor(kind) {
          root.widget.usageBackend.payload = Object.assign({}, root.widget.usageBackend.payload,
            { providers: [{ id: "kimi", name: "Kimi Code", status: "error", errorKind: kind, message: "Synthetic failure.", windows: [], accounts: [] }] })
          root.widget.selectProviderId("kimi")
          return failureCard.actionText
        }
        root.check(actionFor("timeout") === "Try again", "a failed read: " + actionFor("timeout"))
        root.check(actionFor("expired") === "Sign in", "an expired sign-in: " + actionFor("expired"))
        root.check(actionFor("config") === "Try again", "a setup problem: " + actionFor("config"))
        // A fresh install, with a bar that saves: setup first, then Limits.
        root.fresh = Qt.createComponent(Quickshell.env("QUOTATANK_REPO_URL") + "/Panel.qml").createObject(host, {
          moduleName: "test.fresh", ipcTarget: "test.fresh", bar: savingBar, settings: {} })
        root.check(root.fresh !== null, "a fresh panel loads")
        root.phase++
      } else if (root.phase === 9 && root.fresh.providers.length > 0) {
        var f = root.fresh
        root.check(f.configuring && f.settingsForm.setupStep === 1 && f.settingsForm.page === "sources",
          "a fresh install opens setup on Sources")
        root.check(savingShell.saved && savingShell.saved.setupDone === false, "setup stays pending until it finishes")
        f.settingsForm.setupGo(2)
        f.viewMode = "limits"
        f.beginSetupIfWanted()
        root.check(f.configuring && f.settingsForm.setupStep === 2, "opening the panel again resumes setup where it was left")
        f.settingsForm.finishSetup()
        root.check(f.viewMode === "limits" && savingShell.saved.setupDone === true, "finishing setup lands on Limits")
        console.log("Limits QML contract: passed")
        Qt.quit()
      }
    }
  }

  property var fresh: null
  QtObject {
    id: savingShell
    property var saved: null
    property var bar: savingBar
    property var barConfig: ({ position: "top" })
    property var shellConfig: ({ version: 1, plugins: [], bar: { layout: { left: [], center: [], right: [] } } })
    function firstPartyServiceFor(id) { return null }
    function serviceFor(id) { return null }
    function updateEntryInline(moduleName, settings) { saved = JSON.parse(JSON.stringify(settings)); return true }
  }
  QtObject {
    id: savingBar
    property bool vertical: false
    property int barSize: 26
    property string position: "top"
    property string fontFamily: "monospace"
    property color foreground: "#f4f4f5"
    property color barForeground: foreground
    property color background: "#09090b"
    property color urgent: "#ef4444"
    property bool foregroundAnimationEnabled: false
    property var activePopout: null
    property var clickTargets: []
    property var shell: savingShell
    function run(command) {}
    function showTooltip(target, text) {}
    function hideTooltip(target) {}
    function requestPopout(owner) { activePopout = owner }
    function releasePopout(owner) { if (activePopout === owner) activePopout = null }
    function registerClickTarget(target) { clickTargets.push(target) }
    function unregisterClickTarget(target) {}
    function switchPanelFrom(owner, direction) { return false }
  }
}
