import QtQuick
import Quickshell

// Menu bar chip contract (DESIGN §1–2). The "components" phase runs offscreen in a window of its own, so
// animations really run: motion tokens and reduced motion, rolling digits, account dots, hints, the
// clock pie and the hover card, each driven from UsageLogic's helpers by synthetic accounts. The "panel"
// phase needs a Wayland session (Panel.qml creates a layer-shell panel): it loads Panel.qml with the
// synthetic multi-account backend and counts the chips it renders in both account modes.
ShellRoot {
  id: root

  readonly property string repoUrl: Quickshell.env("QUOTATANK_REPO_URL")
  readonly property string phaseName: Quickshell.env("QUOTATANK_BAR_PHASE") || "components"
  readonly property real now: Math.floor(Date.now() / 1000)
  readonly property var thresholds: ({ warningThreshold: 25, criticalThreshold: 10 })
  property var logic: null
  property var stage: null
  property var motion: null
  property var number: null
  property var closedStage: null
  property var closedNumber: null
  property var dots: null
  property var cardWindow: null
  property var card: null
  property var widget: null
  property var live: null
  property int step: 0
  property int ticks: 0
  property int waited: 0
  property var savedPayload: null
  property var onePersonalLeft: null
  property var endedPayload: null
  property var poolPayload: null
  property var noFigurePayload: null
  property var ompIdlePayload: null
  property var failedPoolPayload: null
  property var autoPoolPayload: null

  Item {
    id: panelHost
    width: 800
    height: 26
  }

  function check(condition, message) {
    if (condition) return
    console.error("BAR TEST FAILED: " + message)
    Qt.exit(1)
    throw new Error("bar contract stopped")
  }

  function create(name, parent, props) {
    var component = Qt.createComponent(repoUrl + "/" + name)
    check(component.status === Component.Ready, name + ": " + component.errorString())
    var object = component.createObject(parent, props || {})
    check(object !== null, "create " + name)
    return object
  }

  function namedChild(item, name) {
    if (!item) return null
    if (item.objectName === name) return item
    var children = item.children || []
    for (var i = 0; i < children.length; i++) {
      var found = namedChild(children[i], name)
      if (found) return found
    }
    return null
  }

  // The open panel's items live in its own window, not under the widget: climb from the account list to the top of
  // that tree to search it.
  function panelRoot() {
    var item = widget.accountList
    while (item && item.parent) item = item.parent
    return item
  }

  // The day the detail gives for the subscription's end, "" while it gives none.
  function listedEnd() {
    var meta = namedChild(panelRoot(), "accountDetailMeta")
    var text = meta ? String(meta.text) : ""
    var at = text.indexOf(" · ends ")
    return at < 0 ? "" : text.slice(at + 8)
  }

  function namedChildren(item, prefix, out) {
    if (!item) return out
    if (String(item.objectName).indexOf(prefix) === 0) out.push(item)
    var children = item.children || []
    for (var i = 0; i < children.length; i++) namedChildren(children[i], prefix, out)
    return out
  }

  function win(id, label, used, resetIn, seconds) {
    return { id: id, label: label, used: used, remaining: 100 - used, resetsAt: now + resetIn, windowSeconds: seconds }
  }

  function account(id, label, used, extra) {
    return Object.assign({ id: "claude", accountId: id, label: label, status: "ok", origin: "omarchy",
      windows: [win("session", "5-hour limit", used, 7200, 18000), win("weekly", "Weekly limit", 30, 300000, 604800)],
      activity: {}, history: { h24: [10, 20, 30, 40, 50, used] } }, extra || {})
  }

  function provider(accounts, extra) {
    return Object.assign({ id: "claude", name: "Claude Code", status: "ok", windows: accounts[0].windows,
      accounts: accounts }, extra || {})
  }

  // The chip's strip, from the provider's account state (UsageLogic.accountState) in `mode`; `counted`
  // documents the account the state counts there.
  function strip(data, counted, mode, extra) {
    var state = logic.state(data, Object.assign({ modes: '{"claude":"' + mode + '"}', nowSeconds: now }, thresholds))
    check(JSON.stringify(Array.prototype.slice.call(state.counted)) === JSON.stringify(counted) || mode === "together",
      "the state counts " + JSON.stringify(counted))
    return logic.strip(data, state, Object.assign({ selector: "auto", nowSeconds: now }, extra || {}))
  }

  // Runs one step per tick; a step returns false to wait for animations or processes.
  readonly property var componentSteps: [
    function () {
      root.stage = Qt.createQmlObject('import QtQuick; import Quickshell; FloatingWindow { visible: true; implicitWidth: 520; '
        + 'implicitHeight: 360; color: "transparent"; property alias host: host; Item { id: host; anchors.fill: parent } }',
        root, "barStage")
      root.logic = Qt.createQmlObject('import QtQuick; import "' + repoUrl + '/UsageLogic.js" as UsageLogic; QtObject { '
        + 'function state(p, o) { return UsageLogic.accountState(p, o) } '
        + 'function strip(p, s, o) { return UsageLogic.barAccountStrip(p, s, o) } '
        + 'function hover(p, s, o) { return UsageLogic.barHoverModel(p, s, o) } }', root, "barLogic")
      root.motion = create("Motion.qml", root, {})
      return true
    },
    function () {
      if (motion.probe.running || waited < 2) return false
      check(!motion.systemReduced && !motion.reduced, "Hyprland with animations on keeps motion")
      check(motion.duration(motion.row) === 260 && motion.duration(motion.ping) === 700, "tokens pass through")
      var styleMotion = motion.styleReduceMotion !== undefined
      var animations = styleMotion ? Qt.createQmlObject('import QtQuick; import qs.Commons; QtObject { '
        + 'function set(on) { Style.reduceMotion = !on } }', root, "styleMotion")
        : { set: function (on) { motion.applyOption('{"option":"animations:enabled","int":' + (on ? 1 : 0) + ',"set":true}') } }
      animations.set(false)
      check(motion.reduced && motion.duration(motion.digit) === 0,
        styleMotion ? "Omarchy's reduced motion reduces motion" : "Hyprland animations off reduce motion")
      animations.set(true)
      check(!motion.reduced, "motion comes back with the animations")
      motion.preference = "reduced"
      var tokens = [motion.micro, motion.row, motion.morph, motion.digit, motion.popIn, motion.popOut, motion.flash, motion.ping]
      for (var i = 0; i < tokens.length; i++) check(motion.duration(tokens[i]) === 0, "reduced motion zeroes token " + tokens[i])
      motion.preference = "system"
      check(!motion.reduced && motion.duration(motion.micro) === 160, "the setting follows Hyprland again")
      root.number = create("RollingNumber.qml", stage.host, { text: "72%", motion: motion })
      number.font.pixelSize = 11
      return true
    },
    function () {
      check(number.renderedText() === "72%" && number.implicitWidth > 0, "first value shows without rolling")
      check(number.directionOf("72%", "75%") === 1 && number.directionOf("75%", "72%") === -1, "direction follows the value")
      check(number.directionOf("$1,234.50", "$1,234.00") === -1 && number.directionOf("—", "5%") === 0, "money and dashes")
      number.text = "75%"
      check(number.rolling, "a changed digit rolls")
      return true
    },
    function () {
      if (number.rolling) return false
      check(number.renderedText() === "75%", "rolled digits settle on the new value, got " + number.renderedText())
      number.text = "100%"
      return true
    },
    function () {
      if (number.rolling) return false
      check(number.renderedText() === "100%", "a longer value slides in whole, got " + number.renderedText())
      number.text = "9%"
      return true
    },
    // The closed panel: its window never draws, and a reading still changes the numbers in it.
    function () {
      root.closedStage = Qt.createQmlObject('import QtQuick; import Quickshell; FloatingWindow { visible: false; '
        + 'property alias host: host; Item { id: host; anchors.fill: parent } }', root, "closedStage")
      root.closedNumber = create("RollingNumber.qml", closedStage.host, { text: "71%", motion: motion })
      closedNumber.text = "72%"
      check(closedNumber.rolling, "a digit rolls in the closed panel too")
      return true
    },
    function () {
      if (closedNumber.rolling) return waited < 50 ? false : check(false, "a roll ends while the panel is closed")
      check(closedNumber.renderedText() === "72%", "and settles on the new value, got " + closedNumber.renderedText())
      closedNumber.text = "100%"
      return true
    },
    function () {
      if (closedNumber.rolling) return waited < 50 ? false : check(false, "a slide ends while the panel is closed")
      check(closedNumber.renderedText() === "100%", "a longer value slides in whole, got " + closedNumber.renderedText())
      closedStage.destroy()
      return true
    },
    function () {
      if (number.rolling) return false
      check(number.renderedText() === "9%", "a shorter value slides in whole, got " + number.renderedText())
      motion.preference = "reduced"
      number.text = "42%"
      check(!number.rolling && number.renderedText() === "42%", "reduced motion changes digits at once")
      motion.preference = "system"
      var two = provider([account("main", "Work", 72, { active: true }), account("personal", "Personal", 3)],
        { accountSwitch: { mode: "manual", threshold: 95 } })
      root.dots = create("AccountDots.qml", stage.host, { y: 40, motion: motion, strip: strip(two, [0], "single") })
      return true
    },
    function () {
      check(dots.dotCount === 2, "two accounts, two dots")
      var first = namedChild(dots, "accountDot-0")
      var second = namedChild(dots, "accountDot-1")
      check(first.counted && !first.dashed, "the account in use is counted")
      check(!second.counted && !second.dashed && second.dotState === "ok", "the other account is a hollow ok ring")
      check(namedChild(dots, "accountDotsFill").shown && namedChild(dots, "accountDotsFill").x === 0, "filled dot on the first slot")
      check(!namedChild(dots, "accountDotsMore").visible, "no +N with two accounts")
      check(!namedChild(dots, "accountDotsHint").shown, "no hint while the account in use has room")
      check(!namedChild(dots, "accountDotsPie").shown, "no pie while accounts have room")
      var switched = provider([account("main", "Work", 72), account("personal", "Personal", 3, { active: true })])
      dots.strip = strip(switched, [1], "single")
      return true
    },
    function () {
      var fill = namedChild(dots, "accountDotsFill")
      if (fill.x !== dots.pitch) return waited < 40 ? false : check(false, "filled dot slides to the new account")
      var five = provider([0, 1, 2, 3, 4].map(function (i) { return account("a" + i, "Account " + (i + 1), 10 + i * 10, { active: i === 4 }) }))
      dots.strip = strip(five, [4], "single")
      return true
    },
    function () {
      check(dots.dotCount === 3, "five accounts show three dots")
      check(namedChild(dots, "accountDot-2").counted && namedChild(dots, "accountDot-2").info.index === 4,
        "the counted fifth account keeps a dot")
      var more = namedChild(dots, "accountDotsMore")
      check(more.visible && more.text === "+2", "and +2 for the rest")
      var failing = provider([account("main", "Work", 40, { active: true }),
        account("broken", "Lab", 0, { status: "error", errorKind: "expired", windows: [] })])
      dots.strip = strip(failing, [0], "single")
      return true
    },
    function () {
      check(namedChild(dots, "accountDot-1").dashed && namedChild(dots, "accountDot-1").dotState === "error",
        "a failed account is a dashed ring")
      check(!namedChild(dots, "accountDot-0").dashed, "a healthy account keeps a solid ring")
      // One at a time, an ended subscription in use stays counted: a dashed error ring, after the live login.
      var ended = provider([account("main", "Work", 0, { active: true, windows: [], subscription: { ended: true } }),
        account("personal", "Personal", 30)], { windows: [], subscription: { ended: true } })
      dots.strip = strip(ended, [0], "single")
      var endedDot = namedChild(dots, "accountDot-1")
      check(endedDot.info.index === 0 && endedDot.counted && endedDot.dashed && endedDot.dotState === "error",
        "an ended account in use is a counted dashed ring, last: " + JSON.stringify(endedDot.info))
      dots.stale = true
      check(namedChild(dots, "accountDot-0").dashed && !namedChild(dots, "accountDotsFill").shown,
        "a stale reading dashes every ring and drops the fill")
      dots.stale = false
      // Hint rules: the counted Omarchy login is critical and another login is below warning.
      var busy = [account("main", "Work", 92, { active: true }), account("personal", "Personal", 3)]
      dots.strip = strip(provider(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single")
      var hint = namedChild(dots, "accountDotsHint")
      check(hint.shown && hint.text === "→ Personal", "manual switching suggests the login with room")
      dots.strip = strip(provider(busy, { accountSwitch: { mode: "auto", threshold: 95 } }), [0], "single")
      check(!hint.shown, "no hint when Omarchy switches by itself")
      dots.strip = strip(provider(busy), [0], "single")
      check(!hint.shown, "no hint without Omarchy switching")
      var warm = [account("main", "Work", 92, { active: true }), account("personal", "Personal", 80)]
      dots.strip = strip(provider(warm, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single")
      check(!hint.shown, "no hint when the other login is at warning too")
      dots.strip = strip(provider(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0, 1], "together")
      check(!hint.shown, "no hint when accounts are used together")
      dots.strip = strip(provider(busy, { accountSwitch: { mode: "manual", threshold: 95 } }), [0], "single", { stale: true })
      check(!hint.shown, "no hint from a stale reading")
      // Every account used up: one clock pie towards the earliest reset, and the time left beside it.
      var spent = [account("main", "Work", 100, { active: true }),
        account("personal", "Personal", 100, { windows: [win("session", "5-hour limit", 100, 3600, 18000)] })]
      dots.strip = strip(provider(spent), [0], "single")
      check(dots.allUsedUp && namedChild(dots, "accountDotsPie").shown, "all used up shows the pie")
      check(Math.abs(namedChild(dots, "accountDotsPie").fraction - 0.8) < 0.01, "pie fills towards the earliest reset")
      check(hint.shown && hint.text === "1h 0m", "the hint names the time to that reset, got " + hint.text)
      return true
    },
    function () {
      if (namedChild(dots, "accountDotsPie").opacity !== 1) return waited < 40 ? false : check(false, "pie fades in")
      var spending = account("main", "Work", 64, { active: true, activity: { lastIncreaseAt: now - 60, lastDelta: 4, lastReadingAt: now - 60 } })
      var data = provider([spending, account("personal", "Personal", 100, { windows: [win("session", "5-hour limit", 100, 3600, 18000)] })],
        { accountSwitch: { mode: "auto", threshold: 95 } })
      var model = logic.hover(data, logic.state(data, Object.assign({ modes: "{}", nowSeconds: now }, thresholds)), { nowSeconds: now,
        readAtSeconds: now - 120, formatClock: function (seconds) { return Qt.formatTime(new Date(seconds * 1000), "HH:mm") } })
      // Hosted like Panel.qml's: a popup that shows while the card is open or fading, and lets go of its
      // anchor once the fade-out ends, so the card leaves its window from inside that last frame.
      root.cardWindow = Qt.createQmlObject('import QtQuick; import Quickshell; PopupWindow { property var stageWindow: null; '
        + 'property bool held: true; property Item card: null; visible: held && !!card && (card.open || card.opacity > 0); '
        + 'color: "transparent"; implicitWidth: 400; implicitHeight: 300; anchor.window: held ? stageWindow : null; '
        + 'anchor.rect.x: 10; anchor.rect.y: 70; anchor.rect.width: 1; anchor.rect.height: 1 }', root, "cardWindow")
      cardWindow.stageWindow = stage
      root.card = create("AccountHoverCard.qml", cardWindow.contentItem, { model: model, motion: motion, open: true })
      card.opacityChanged.connect(function () { if (card.opacity === 0 && !card.open) cardWindow.held = false })
      cardWindow.card = card
      return true
    },
    function () {
      if (card.opacity !== 1) return waited < 40 ? false : check(false, "hover card fades in")
      check(namedChild(card, "hoverCardTitle").text === "Claude · 2 accounts", "card names the provider and count")
      check(namedChild(card, "hoverCardMode").text === "Omarchy · switches at 95%", "card says how Omarchy switches")
      check(namedChild(card, "hoverCardStatus-0").text === "spending now", "spending account says so")
      check(namedChild(card, "hoverCardStatus-1").text.indexOf("used up · back ") === 0, "used-up account says when it is back")
      check(namedChild(card, "hoverCardRead").text.indexOf("Read at ") === 0, "footer says when the reading was taken")
      check(namedChildren(card, "hoverCardRow-", []).length === 2, "one row per account")
      check(namedChild(card, "hoverCardMore").text === "", "nothing more to list")
      var firstRow = namedChild(card, "hoverCardRow-0")
      var data = provider([account("main", "Work", 65, { active: true }), account("personal", "Personal", 100,
        { windows: [win("session", "5-hour limit", 100, 3600, 18000)] })], { accountSwitch: { mode: "auto", threshold: 95 } })
      card.model = logic.hover(data, logic.state(data, Object.assign({ modes: "{}", nowSeconds: now + 30 }, thresholds)),
        { nowSeconds: now + 30, readAtSeconds: now - 90, formatClock: function (seconds) { return "T" } })
      check(namedChild(card, "hoverCardRow-0") === firstRow, "a new reading updates the rows in place")
      // Many accounts: six rows at most, then "+N more".
      var crowd = provider([0, 1, 2, 3, 4, 5, 6, 7, 8].map(function (i) { return account("c" + i, "Account " + (i + 1), 10 + i * 9) }),
        { pool: { source: "omp", windows: [] } })
      card.model = logic.hover(crowd, logic.state(crowd, Object.assign({ modes: "{}", nowSeconds: now }, thresholds)), { nowSeconds: now })
      check(namedChildren(card, "hoverCardRow-", []).length === 6, "the card lists six accounts at most")
      check(namedChild(card, "hoverCardMore").text === "+3 more", "and says how many more: " + namedChild(card, "hoverCardMore").text)
      // One at a time with the account in use ended, the card says to switch.
      var notice = namedChild(card, "hoverCardNotice")
      check(!notice.visible, "no notice while the account in use is live")
      var stuck = provider([account("main", "Work", 0, { active: true, windows: [], subscription: { ended: true } }),
        account("personal", "Personal", 30)], { windows: [], subscription: { ended: true } })
      card.model = logic.hover(stuck, logic.state(stuck, Object.assign({ modes: '{"claude":"single"}', nowSeconds: now }, thresholds)),
        { nowSeconds: now })
      check(notice.visible && notice.text === "Subscription ended: switch account", "the card says the account in use has ended: "
        + notice.text)
      check(!namedChild(card, "hoverCardRead").visible, "in the footer, where the reading time was")
      check(namedChild(card, "hoverCardStatus-1").text === "Subscription ended", "and its row says so")
      // Provider tiles keep their delegates across readings: a tick changes figures, not tiles.
      var tileOptions = function (figure) {
        return ["claude", "codex"].map(function (id) { return { value: id, label: id, name: id, iconUrl: "", mark: "C", figure: figure,
          unit: "used", fill: 0.4, metered: true, alert: false, failed: false, dots: null } })
      }
      root.widget = create("ProviderTiles.qml", stage.host, { y: 300, width: 400, options: tileOptions("40%"), motion: motion })
      card.open = false
      return true
    },
    function () {
      var tile = namedChild(widget, "providerTile-claude")
      check(tile !== null, "a tile per provider")
      var focused = tile.activeFocus
      widget.options = widget.options.map(function (option) { return Object.assign({}, option, { figure: "41%" }) })
      check(namedChild(widget, "providerTile-claude") === tile && tile.modelData.figure === "41%", "the tile survives a new reading")
      check(tile.activeFocus === focused, "and keeps keyboard focus")
      widget.options = [widget.options[1], widget.options[0]]
      check(namedChild(widget, "providerTile-claude") === tile, "a new order moves tiles instead of rebuilding them")
      widget.destroy()
      root.widget = null
      return true
    },
    function () {
      if (card.opacity !== 0) return waited < 40 ? false : check(false, "hover card fades out")
      check(!cardWindow.held && !cardWindow.visible, "the faded card's window closes")
      console.log("Bar QML contract: passed (components)")
      Qt.quit()
      return false
    }
  ]

  // The counted accounts as the chip's dots, the provider's tile and the Limits rows show them.
  function countedEverywhere(providerId) {
    var chip = namedChild(widget, "barChip-" + providerId)
    var chipDots = chip && chip.strip ? chip.strip.dots.filter(function (dot) { return dot.counted }).map(function (dot) { return dot.index }) : []
    var tile = widget.providerOptions.filter(function (option) { return option.value === providerId })[0]
    var tileDots = tile && tile.dots ? tile.dots.dots.filter(function (dot) { return dot.counted }).map(function (dot) { return dot.index }) : []
    var rows = []
    for (var i = 0; i < widget.proxyAccounts.length; i++) {
      var row = widget.accountList.rowFor(String(widget.proxyAccounts[i].accountId))
      if (row && row.counted) rows.push(i)
    }
    return JSON.stringify(chipDots) + " | " + JSON.stringify(tileDots) + " | " + JSON.stringify(rows)
  }
  // A copy of the backend's payload with Claude's first account's 5-hour window changed.
  function changeWork(change) {
    var copy = JSON.parse(JSON.stringify(widget.usageBackend.payload))
    change(copy.providers.filter(function (provider) { return provider.id === "claude" })[0].accounts[0].windows[0])
    widget.usageBackend.payload = copy
  }
  // A copy of the first payload whose Claude login in use (Work) has an ended subscription, holding `credits` or
  // none; the provider-level fields are that login's, as the backend copies them.
  function endedClaude(credits) {
    var copy = JSON.parse(JSON.stringify(savedPayload))
    var claude = copy.providers.filter(function (provider) { return provider.id === "claude" })[0]
    var readings = [claude, claude.accounts[0]]
    for (var i = 0; i < readings.length; i++) {
      readings[i].windows = []
      readings[i].subscription = { ended: true }
      readings[i].credits = credits
    }
    return copy
  }

  readonly property var panelSteps: [
    function () {
      root.live = Qt.createQmlObject('import QtQuick; QtObject { signal request(var event); '
        + 'property var recentByAccount: ({}); property var requestLog: []; property int requestRevision: 0; '
        + 'property string state: "live"; property string message: "" }', root, "live")
      root.widget = create("Panel.qml", panelHost, { moduleName: "test.bar", ipcTarget: "test.bar",
        settings: { enabledProviders: ["claude", "codex"], barProviders: ["claude", "codex"], barAccountMode: "chips",
          refreshIntervalSec: 3600 } })
      widget.ompActivity = live
      return true
    },
    function () {
      if (widget.providers.length < 2) return waited < 150 ? false : check(false, "synthetic accounts load")
      var chips = namedChildren(widget, "barChip-", [])
      check(chips.length > 0 && chips.length <= 4, "chips per account stay within the four-chip cap, got " + chips.length)
      check(namedChild(widget, "barOverflowChip").visible, "the provider that does not fit folds into +N")
      widget.settings = Object.assign({}, widget.settings, { barMaxChips: 0 })
      return true
    },
    function () {
      // One chip per account with used-up accounts hidden: a used-up Claude login between Personal and
      // the login in use leaves, and the chips left must point at the two logins the bar still has.
      root.savedPayload = widget.usageBackend.payload
      var copy = JSON.parse(JSON.stringify(savedPayload))
      var claude = copy.providers.filter(function (provider) { return provider.id === "claude" })[0]
      var inUse = claude.accounts[0]
      var personal = claude.accounts[1]
      var spent = JSON.parse(JSON.stringify(personal))
      spent.accountId = "spent"
      spent.label = "Spent"
      spent.windows[1].used = 100
      spent.windows[1].remaining = 0
      claude.accounts = [personal, spent, inUse]
      widget.usageBackend.payload = copy
      widget.settings = Object.assign({}, widget.settings, { hideExhaustedProviders: true })
      return true
    },
    function () {
      var chips = namedChildren(widget, "barChip-claude@", [])
      var keys = chips.map(function (chip) { return chip.objectName }).sort()
      check(JSON.stringify(keys) === JSON.stringify(["barChip-claude@main", "barChip-claude@personal"]),
        "hiding a used-up login keeps a chip for each of the others: " + JSON.stringify(keys))
      var underlined = chips.filter(function (chip) {
        var line = namedChild(chip, "barAccountUnderline")
        return line && line.visible
      })
      check(underlined.length === 1 && underlined[0].objectName === "barChip-claude@main",
        "and the login in use is still the one underlined")
      // The login in use is used up too: only Personal is left on the bar.
      var copy = JSON.parse(JSON.stringify(savedPayload))
      var claude = copy.providers.filter(function (provider) { return provider.id === "claude" })[0]
      claude.accounts[0].windows[1].used = 100
      claude.accounts[0].windows[1].remaining = 0
      root.onePersonalLeft = copy
      widget.usageBackend.payload = copy
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      if (chip === null) {
        // A synthetic refresh can land after the step above and replace its payload.
        if (widget.usageBackend.payload !== onePersonalLeft) widget.usageBackend.payload = onePersonalLeft
        return waited < 150 ? false : check(false, "with only Personal left, Claude has one provider chip")
      }
      check(!chip.accountChip, "with only Personal left, Claude's chip is the provider's")
      widget.handleProviderChipPress("claude", Qt.LeftButton, chip.shownAccountId, chip.accountChip)
      check(widget.opened && widget.selectedAccount && widget.selectedAccount.accountId === "personal",
        "it opens Limits on Personal, the account it shows, not the used-up login in use")
      widget.close()
      widget.usageBackend.payload = savedPayload
      widget.settings = Object.assign({}, widget.settings, { hideExhaustedProviders: false })
      return true
    },
    function () {
      var chips = namedChildren(widget, "barChip-", [])
      check(chips.length === 6, "without a cap: 2 Claude logins and 4 of 5 Codex accounts, got " + chips.length)
      var underlined = chips.filter(function (chip) {
        var line = namedChild(chip, "barAccountUnderline")
        return chip.objectName.indexOf("barChip-claude@") === 0 && line && line.visible
      })
      check(underlined.length === 1 && underlined[0].objectName === "barChip-claude@main", "the login in use is underlined")
      check(namedChild(chips[0], "barAccountInitial").visible, "account chips carry the account's initial")
      var personalChip = namedChild(widget, "barChip-claude@personal")
      var mainChip = namedChild(widget, "barChip-claude@main")
      widget.handleProviderChipPress("claude", Qt.LeftButton, personalChip.shownAccountId, personalChip.accountChip)
      check(widget.opened && widget.selectedAccount && widget.selectedAccount.accountId === "personal",
        "an account chip opens Limits on its own account, not the login in use")
      widget.handleProviderChipPress("claude", Qt.LeftButton, mainChip.shownAccountId, mainChip.accountChip)
      check(widget.opened && widget.selectedAccount && widget.selectedAccount.accountId === "main",
        "another account's chip switches the open panel to it")
      widget.handleProviderChipPress("claude", Qt.LeftButton, mainChip.shownAccountId, mainChip.accountChip)
      check(!widget.opened, "the chip of the account on screen closes the panel")
      widget.settings = Object.assign({}, widget.settings, { barAccountMode: "dots" })
      widget.selectProviderId("claude")
      return true
    },
    function () {
      var chips = namedChildren(widget, "barChip-", [])
      check(chips.length === 2, "one chip per provider with dots, got " + chips.length)
      var claudeDots = namedChild(namedChild(widget, "barChip-claude"), "barAccountDots")
      var codexDots = namedChild(namedChild(widget, "barChip-codex"), "barAccountDots")
      check(claudeDots.visible && claudeDots.dotCount === 2, "Claude shows two dots")
      check(codexDots.visible && codexDots.dotCount === 3 && codexDots.extra === 2, "Codex shows three dots and +2")
      check(namedChild(namedChild(widget, "barChip-claude"), "barAccountRemaining").text === "72%", "value of the login in use")
      check(namedChild(widget, "barChip-claude").tooltipText === "", "the hover card replaces the tooltip")
      live.request({ type: "request", provider: "claude", accountId: "main", at: now })
      check(claudeDots.lastPingAt["0"] !== undefined, "a live request rings from the account's dot")
      // Tiles survive the clock and live requests (M1).
      var tile = namedChild(widget.providerTiles, "providerTile-claude")
      widget.nowMs = Date.now() + 1500
      live.recentByAccount = { "codex@omp-000000000001": Date.now() / 1000 }
      check(tile !== null && namedChild(widget.providerTiles, "providerTile-claude") === tile, "a tick and a live request keep the tile")
      // omp names Personal by its own id: the request reaches the native login (M2).
      live.recentByAccount = { "claude@omp-0123456789ab": Date.now() / 1000 }
      check(widget.accountStateOf(widget.providers[0]).spending[1] === true, "omp's request makes Personal spend now")
      live.request({ type: "request", provider: "claude", accountId: "omp-0123456789ab", at: Date.now() / 1000 })
      check(claudeDots.lastPingAt["1"] !== undefined, "and rings from Personal's dot")
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      check(chip.topParts.tag !== "" && namedChild(chip, "barAccountRemainingTag").visible,
        "a chip line carries its limit period by default: " + JSON.stringify(chip.topParts))
      widget.settings = Object.assign({}, widget.settings, { barShowPeriods: false })
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      check(chip.topParts.tag === "" && chip.bottomParts.tag === "", "Show limit period off drops the tags")
      check(!namedChild(chip, "barAccountRemainingTag").visible && !namedChild(chip, "barAccountRemainingTopTag").visible
        && !namedChild(chip, "barAccountRemainingBottomTag").visible, "and hides them, so the chip line keeps no room for one")
      widget.settings = Object.assign({}, widget.settings, { barShowPeriods: true })
      return true
    },
    function () {
      check(countedEverywhere("claude") === "[0] | [0] | [0]", "one at a time, chip, tile and rows count Work: " + countedEverywhere("claude"))
      check(widget.selectedAccount && widget.selectedAccount.accountId === "main", "the detail shows the counted login")
      // Flashes (M3): a rolling window shedding use stays quiet, a real reset flashes once.
      var chip = namedChild(widget, "barChip-claude")
      var flashes = chip.flashes
      changeWork(function (row) { row.used = 62; row.remaining = 38 })
      check(chip.flashes === flashes, "use falling while the reset is far off is no reset")
      changeWork(function (row) { row.resetsAt = Math.floor(Date.now() / 1000) - 30 })
      changeWork(function (row) { row.used = 2; row.remaining = 98; row.resetsAt = Math.floor(Date.now() / 1000) + 18000 })
      check(chip.flashes === flashes + 1 && chip.lastFlash === "reset", "a window that reset flashes once: " + chip.lastFlash)
      widget.settings = Object.assign({}, widget.settings, { accountModes: '{"claude":"together"}' })
      return true
    },
    function () {
      check(widget.accountMode === "together", "Claude is used together")
      check(countedEverywhere("claude") === "[1] | [1] | [1]", "together, chip, tile and rows count Personal: " + countedEverywhere("claude"))
      // The detail stays on the account it showed (M6), across readings too.
      check(widget.selectedAccount.accountId === "main", "the detail does not follow the counted account mid-view")
      widget.usageBackend.payload = JSON.parse(JSON.stringify(widget.usageBackend.payload))
      check(widget.selectedAccount.accountId === "main", "a new reading keeps the detail")
      widget.selectProviderId("codex")
      widget.selectProviderId("claude")
      return true
    },
    function () {
      check(widget.selectedAccount.accountId === "personal", "choosing the provider again shows the counted account")
      var ends = new Date(Date.now() + 20 * 86400000)
      var endsOn = [ends.getFullYear(), String(ends.getMonth() + 1).padStart(2, "0"), String(ends.getDate()).padStart(2, "0")].join("-")
      widget.settings = Object.assign({}, widget.settings, { subscriptionEnds: JSON.stringify({ claude: { personal: endsOn } }) })
      // The detail exists only while the panel is open: open it from the chip, on the account it shows.
      var chip = namedChild(widget, "barChip-claude")
      widget.handleProviderChipPress("claude", Qt.LeftButton, chip.shownAccountId, chip.accountChip)
      check(widget.opened && widget.selectedAccount.accountId === "personal", "the chip opens the panel on Personal")
      return true
    },
    function () {
      // The row says when the account ends, "D Mon" with the year only when it is not this year, and the detail
      // under it does not repeat it.
      var year = new Date().getFullYear()
      var endsOn = JSON.parse(widget.settings.subscriptionEnds).claude.personal.split("-").map(Number)
      var endDate = new Date(endsOn[0], endsOn[1] - 1, endsOn[2])
      var expected = endDate.getDate() + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][endDate.getMonth()]
        + (endDate.getFullYear() === year ? "" : " " + endDate.getFullYear())
      var row = namedChild(namedChild(panelRoot(), "accountRow-personal"), "accountStatus")
      var said = row ? String(row.text) : ""
      if (said.indexOf("Ends " + expected) !== 0 && waited < 150) return false
      check(said.indexOf("Ends " + expected) === 0 && listedEnd() === "", "a near end is on the row only: " + said + " | " + listedEnd())
      var later = new Date(new Date().getFullYear(), new Date().getMonth(), new Date().getDate() + 400)
      var laterOn = [later.getFullYear(), String(later.getMonth() + 1).padStart(2, "0"), String(later.getDate()).padStart(2, "0")].join("-")
      widget.settings = Object.assign({}, widget.settings, { subscriptionEnds: JSON.stringify({ claude: { personal: laterOn } }) })
      return true
    },
    function () {
      // 400 days out is always next year or later, so the detail must carry the year.
      var today = new Date()
      var target = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 400)
      var label = target.getDate() + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][target.getMonth()]
        + " " + target.getFullYear()
      if (listedEnd() !== label && waited < 150) return false
      check(listedEnd() === label, "the detail shows the year for an end date 400 days away: " + listedEnd())
      widget.close()
      widget.settings = Object.assign({}, widget.settings, { sources: JSON.stringify([{ id: "p-1a2b3c4d", kind: "proxy",
        url: "https://proxy.test/prefix", keyFile: "/private/proxy key", on: true }]) })
      return true
    },
    function () {
      var codex = widget.providers.filter(function (provider) { return provider.id === "codex" })[0]
      if (!codex || !codex.proxy || widget.providers.length < 2 || accountCount(widget, "codex") < 3)
        return waited < 150 ? false : check(false, "the proxy's accounts load")
      widget.selectProviderId("codex")
      return true
    },
    function () {
      check(countedEverywhere("codex") === "[0] | [0] | [0]", "through a proxy, chip, tile and rows count the same account: "
        + countedEverywhere("codex"))
      // One at a time, an ended subscription in use stays on the chip: "ended", highlighted, an error ring.
      root.endedPayload = endedClaude(null)
      widget.settings = Object.assign({}, widget.settings, { accountModes: '{"claude":"single"}' })
      widget.usageBackend.payload = endedPayload
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      if (!chip || !chip.ended || chip.moneyChip) {
        // A synthetic refresh can land after the step above and replace its payload.
        if (widget.usageBackend.payload !== endedPayload) widget.usageBackend.payload = endedPayload
        return waited < 150 ? false : check(false, "the ended login in use reaches the chip")
      }
      var tile = widget.providerOptions.filter(function (option) { return option.value === "claude" })[0]
      check(chip.topText === "ended" && chip.active, "the chip reads ended, highlighted: " + chip.topText)
      check(tile.figure === "ended" && tile.failed && tile.alert, "so does the tile, flagged: " + tile.figure)
      var counted = chip.strip.dots.filter(function (dot) { return dot.counted })[0]
      check(counted && counted.index === 0 && counted.state === "error", "its counted dot is an error ring: "
        + JSON.stringify(counted))
      // With money left, the chip shows that money, as for a pay-as-you-go account.
      root.endedPayload = endedClaude({ label: "Credits", currency: "USD", remaining: 50, total: 50, spendable: 50 })
      widget.usageBackend.payload = endedPayload
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      if (!chip || !chip.moneyChip) {
        if (widget.usageBackend.payload !== endedPayload) widget.usageBackend.payload = endedPayload
        return waited < 150 ? false : check(false, "the ended login's money reaches the chip")
      }
      var tile = widget.providerOptions.filter(function (option) { return option.value === "claude" })[0]
      check(!chip.failed && chip.topText === chip.moneyShown.text, "an ended login with money shows it: " + chip.topText)
      check(chip.plainTooltip.indexOf("Claude Code · Subscription ended") === 0, "and says it ended: " + chip.plainTooltip)
      check(tile.figure === chip.moneyShown.text && !tile.failed && !tile.alert, "so does the tile, unflagged: "
        + tile.figure)
      return true
    },
    function () {
      // A pool with no figure: Claude's top limit is monthly and no account reports one, so the chip shows "—", not an error.
      var copy = JSON.parse(JSON.stringify(savedPayload))
      copy.providers = copy.providers.map(function (item) {
        return item.id === "claude" ? provider([account("work", "Work", 40),
          account("personal", "Personal", 20)]) : item
      })
      root.noFigurePayload = copy
      widget.usageBackend.payload = copy
      widget.settings = Object.assign({}, widget.settings, { barAccountMode: "chips", barChipValues: '{"claude":"pool"}',
        barProviderLimits: '{"claude":{"top":"monthly"}}' })
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      if (!chip || !chip.poolChip || widget.usageBackend.payload !== noFigurePayload) {
        if (widget.usageBackend.payload !== noFigurePayload) widget.usageBackend.payload = noFigurePayload
        return waited < 150 ? false : check(false, "Claude's pool chip reads with no figure: " + (chip ? chip.topText : "no pool chip"))
      }
      check(chip.topText === "—", "a pool with no figure shows a dash, not an error: " + chip.topText)
      check(chip.plainTooltip.indexOf("error") < 0 && chip.plainTooltip.indexOf("no account reports this limit") >= 0,
        "and the tooltip says why: " + chip.plainTooltip)
      widget.settings = Object.assign({}, widget.settings, { barChipValues: "{}", barProviderLimits: "{}" })
      return true
    },
    function () {
      // Every account failed without a reading: the pool chip shows the failure, highlighted, not a dash.
      var copy = JSON.parse(JSON.stringify(savedPayload))
      copy.providers = copy.providers.map(function (item) {
        // As the reader sends it: with no healthy account, the provider's own reading is the failed one.
        return item.id === "claude" ? provider([account("work", "Work", 0, { status: "error", windows: [] }),
          account("personal", "Personal", 0, { status: "error", windows: [] })],
          { status: "error", errorKind: "expired", message: "Claude Code sign-in expired." }) : item
      })
      root.failedPoolPayload = copy
      widget.usageBackend.payload = copy
      // Dots mode: one chip per provider, so Codex's accounts cannot push Claude past the chip cap.
      widget.settings = Object.assign({}, widget.settings, { barChipValues: '{"claude":"pool"}', barProviderLimits: "{}",
        barAccountMode: "dots" })
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      if (!chip || !chip.poolChip || widget.usageBackend.payload !== failedPoolPayload || !chip.failed
          || widget.settings.barAccountMode !== "dots") {
        if (widget.usageBackend.payload !== failedPoolPayload) widget.usageBackend.payload = failedPoolPayload
        return waited < 150 ? false : check(false, "Claude's pool chip fails when every account failed: " + (chip
          ? chip.topText + ", pool " + chip.poolChip + ", failed " + chip.failed
          : "no chip; chips " + namedChildren(widget, "barChip-", []).map(function (c) { return c.objectName }).join(",")))
      }
      check(chip.topText !== "—" && chip.active, "a failed pool chip is highlighted, not a dash: " + chip.topText)
      widget.settings = Object.assign({}, widget.settings, { barChipValues: "{}" })
      return true
    },
    function () {
      // Auto pools each window and shows the tightest pool: weekly (50 left) beats the 5-hour pool (60 left), so the tag names weekly.
      var copy = JSON.parse(JSON.stringify(savedPayload))
      copy.providers = copy.providers.map(function (item) {
        return item.id === "claude" ? provider([
          account("work", "Work", 80, { windows: [win("session", "5-hour limit", 80, 7200, 18000), win("weekly", "Weekly limit", 10, 300000, 604800)] }),
          account("personal", "Personal", 0, { windows: [win("session", "5-hour limit", 0, 7200, 18000), win("weekly", "Weekly limit", 90, 300000, 604800)] })]) : item
      })
      root.autoPoolPayload = copy
      widget.usageBackend.payload = copy
      widget.settings = Object.assign({}, widget.settings, { barChipValues: '{"claude":"pool"}', barProviderLimits: "{}" })
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      if (!chip || !chip.poolChip || widget.usageBackend.payload !== autoPoolPayload || chip.remainingValue !== 50) {
        if (widget.usageBackend.payload !== autoPoolPayload) widget.usageBackend.payload = autoPoolPayload
        return waited < 150 ? false : check(false, "Claude's auto pool chip shows the weekly pool, 50: " + (chip ? chip.remainingValue : "no pool chip"))
      }
      check(chip.topTag !== "5h", "on auto the pool chip names the window it pooled, not the 5-hour one: " + chip.topTag)
      widget.settings = Object.assign({}, widget.settings, { barChipValues: "{}" })
      return true
    },
    function () {
      // The pool choice: the chip shows the pool total of the 5-hour limit, one chip for Claude in either bar mode.
      // Work and Personal have the limit; Account 1 has no reading, so it is left out and the tooltip says so.
      var copy = JSON.parse(JSON.stringify(savedPayload))
      copy.providers = copy.providers.map(function (item) {
        return item.id === "claude" ? provider([account("work", "Work", 40), account("personal", "Personal", 20),
          account("spare", "Account 1", 0, { status: "error", windows: [] })]) : item
      })
      root.poolPayload = copy
      widget.usageBackend.payload = copy
      widget.settings = Object.assign({}, widget.settings, { barAccountMode: "chips", barChipValues: '{"claude":"pool"}' })
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      // A synthetic refresh can replace the pool payload between steps: put it back and wait for the chip to read it.
      if (!chip || !chip.poolChip || widget.usageBackend.payload !== poolPayload || chip.remainingValue !== 70 || widget.settings.barAccountMode !== "chips") {
        if (widget.usageBackend.payload !== poolPayload) widget.usageBackend.payload = poolPayload
        return waited < 150 ? false : check(false, "Claude's pool chip shows 70 in chips mode: " + (chip ? chip.remainingValue : "no pool chip"))
      }
      check(namedChildren(widget, "barChip-claude", []).length === 1, "the pool choice makes one chip for Claude in chips mode")
      check(chip.remainingValue === 70, "the pool total is the counted accounts' average remaining, 70: " + chip.remainingValue)
      check(chip.plainTooltip.indexOf("Pool from 2 of 3 accounts") >= 0, "and the tooltip says how many count: " + chip.plainTooltip)
      widget.settings = Object.assign({}, widget.settings, { barAccountMode: "dots" })
      return true
    },
    function () {
      // Omp's pool with nothing spending: the idle chip counts omp's next account, not the one with the least headroom.
      var copy = JSON.parse(JSON.stringify(savedPayload))
      copy.providers = copy.providers.map(function (item) {
        return item.id === "claude" ? provider([account("omp-aaaaaaaaaaaa", "Work", 60, { origin: "omp", policy: { state: "inside-reserve" } }),
          account("omp-bbbbbbbbbbbb", "Personal", 10, { origin: "omp" })], { pool: { source: "omp", windows: [] } }) : item
      })
      root.ompIdlePayload = copy
      widget.usageBackend.payload = copy
      // The ended-account steps left Claude one at a time; omp's next account counts only when used together, and the
      // pool check after this one then runs in that mode too (the steps before it ran one at a time).
      widget.settings = Object.assign({}, widget.settings, { barChipValues: "{}", accountModes: '{"claude":"together"}', barAccountMode: "dots" })
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      var claudeState = widget.accountStates["claude"]
      if (!chip || widget.usageBackend.payload !== ompIdlePayload || !claudeState || claudeState.mode !== "together") {
        if (widget.usageBackend.payload !== ompIdlePayload) widget.usageBackend.payload = ompIdlePayload
        return waited < 150 ? false : check(false, "Claude's omp pool reads, used together, for the idle check: "
          + (claudeState ? claudeState.mode : "no state"))
      }
      var counted = countedEverywhere("claude").split(" | ")[0]
      check(counted === "[1]", "with nothing spending the idle chip counts omp's next account, Personal, not the one with the least headroom: " + counted)
      widget.selectProviderId("claude")
      widget.showLimits()
      return true
    },
    function () {
      // The open panel: omp's routing sits under the account rows and above the limits.
      var top = panelRoot()
      var block = namedChild(top, "ompRouting")
      var rows = namedChild(top, "accountList")
      var limits = namedChild(top, "limitsSection")
      // Opening the panel can start a synthetic refresh that replaces omp's payload: put it back and wait.
      if (widget.usageBackend.payload !== ompIdlePayload || !widget.opened || !block || !block.visible || block.height <= 0
          || !rows || !limits) {
        if (widget.usageBackend.payload !== ompIdlePayload) widget.usageBackend.payload = ompIdlePayload
        if (!widget.opened) widget.showLimits()
        return waited < 150 ? false : check(false, "Claude's open panel shows omp's routing: " + (block
          ? "visible " + block.visible + ", routing " + JSON.stringify(block.routing) + ", section " + block.parent.visible
            + ", view " + widget.viewMode + ", provider " + (widget.provider ? widget.provider.id : "none")
            + ", opened " + widget.opened + ", omp's payload " + (widget.usageBackend.payload === ompIdlePayload)
          : "no block"))
      }
      var blockTop = block.mapToItem(null, 0, 0).y
      check(blockTop >= rows.mapToItem(null, 0, rows.height).y, "omp's routing sits under the account rows")
      check(blockTop + block.height <= limits.mapToItem(null, 0, 0).y, "and above the limits")
      widget.close()
      widget.settings = Object.assign({}, widget.settings, { barChipValues: '{"claude":"pool"}', barAccountMode: "dots" })
      return true
    },
    function () {
      var chip = namedChild(widget, "barChip-claude")
      if (!chip || !chip.poolChip || widget.usageBackend.payload !== poolPayload || chip.remainingValue !== 70 || widget.settings.barAccountMode !== "dots") {
        if (widget.usageBackend.payload !== poolPayload) widget.usageBackend.payload = poolPayload
        return waited < 150 ? false : check(false, "Claude's pool chip shows 70 in dots mode: " + (chip ? chip.remainingValue : "no pool chip"))
      }
      check(namedChildren(widget, "barChip-claude", []).length === 1, "the pool choice makes one chip for Claude in dots mode")
      check(chip.remainingValue === 70, "the pool total holds in dots mode: " + chip.remainingValue)
      check(chip.plainTooltip.indexOf("Pool from 2 of 3 accounts") >= 0, "and the tooltip holds in dots mode: " + chip.plainTooltip)
      widget.settings = Object.assign({}, widget.settings, { barAccountMode: "chips", barChipValues: "{}" })
      console.log("Bar QML contract: passed (panel chips)")
      Qt.quit()
      return false
    }
  ]

  function accountCount(panel, providerId) {
    var reading = panel.providers.filter(function (provider) { return provider.id === providerId })[0]
    return reading && reading.accounts ? reading.accounts.length : 0
  }

  Timer {
    interval: 40
    running: true
    repeat: true
    onTriggered: {
      root.ticks++
      root.check(root.ticks < 400, "timed out at step " + root.step + " of " + root.phaseName)
      var steps = root.phaseName === "panel" ? root.panelSteps : root.componentSteps
      if (root.step >= steps.length) return
      if (steps[root.step]()) {
        root.step++
        root.waited = 0
      } else {
        root.waited++
      }
    }
  }
}
