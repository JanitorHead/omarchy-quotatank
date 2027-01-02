import QtQuick
import Quickshell

// Settings for omp (Oh My Pi) and the sources page end to end with synthetic processes: what the
// form shows for each omp state, the proxy source the form saves and the flags the backends receive
// for it, and omp's live feed (one helper shared by every panel, requests named by account).
ShellRoot {
  id: root
  property var form: null
  property var laidOutWindow: null
  property var laidOut: null
  property var usage: null
  property var activity: null
  property var twin: null
  property var saved: ({})
  property int formPhase: 0
  property int usagePhase: 0
  property int livePhase: 0
  property string connection: ""
  property var events: []
  property int twinEvents: 0
  property int ticks: 0
  readonly property string fakeLive: Quickshell.env("QUOTATANK_FAKE_OMP_LIVE")

  function check(condition, message) {
    if (!condition) throw new Error("SETTINGS TEST FAILED: " + message)
  }
  function create(name, values) {
    var component = Qt.createComponent(Quickshell.env("QUOTATANK_REPO_URL") + "/" + name)
    check(component.status === Component.Ready, component.errorString())
    var object = component.createObject(root, values || {})
    check(object !== null, component.errorString())
    return object
  }
  function find(item, name) {
    if (item.objectName === name) return item
    var children = item.children || []
    for (var i = 0; i < children.length; i++) {
      var child = find(children[i], name)
      if (child) return child
    }
    return null
  }
  function shown(name) {
    var item = find(form, name)
    check(item !== null, "exists: " + name)
    return item
  }
  // Word joiners keep hyphenated commands whole at a line break; they are not part of what is said.
  function text(name) { return String(shown(name).text).replace(/\u2060/g, "") }
  function edit(name, value, done) {
    var field = shown(name)
    field.text = value
    field.textEdited()
    if (done) field.editingFinished()
  }
  // Editable TextInputs (what TextField is built on) fetch the clipboard on every change in Qt 6.11
  // and 6.12.0; a TextEdit or a read-only TextInput does not.
  function editableTextInputs(item) {
    var count = item.echoMode !== undefined && item.readOnly === false ? 1 : 0
    var children = item.children || []
    for (var i = 0; i < children.length; i++) count += editableTextInputs(children[i])
    return count
  }
  function host(values) {
    saved = Object.assign({}, form.settings, values)
    form.settings = saved
    form.finishSave(true)
  }
  function argv(backend) {
    var request = backend.payload ? backend.payload.testRequest : null
    return request ? Array.prototype.slice.call(request.argv) : null
  }
  function hasPair(list, flag, value) {
    for (var i = 0; i + 1 < list.length; i++) if (list[i] === flag && list[i + 1] === value) return true
    return false
  }
  function payload(omp, providers) {
    return { generatedAt: "2030-01-15T12:00:00Z", detected: [], installed: ["claude", "codex"], omp: omp,
      providers: providers || [{ id: "claude", status: "ok", plan: "Max" }, { id: "codex", status: "ok" }] }
  }
  readonly property var ompFound: ({ local: "ok", localAccounts: 3, signedOut: 1, accounts: 3, installed: true })

  Component.onCompleted: {
    form = create("UsageSettings.qml", { width: 420,
      settings: { enabledProviders: ["claude", "codex"], barProviders: ["claude", "codex"] } })
    form.changeRequested.connect(host)
    form.begin("sources")
    form.usagePayload = payload(ompFound)

    // Layout polish runs only in a window: tests/run fails the contract on a polish loop logged here.
    laidOutWindow = Qt.createQmlObject('import QtQuick; import Quickshell; FloatingWindow { visible: true; '
      + 'implicitWidth: 420; implicitHeight: 900 }', root, "laidOutWindow")
    var laidOutComponent = Qt.createComponent(Quickshell.env("QUOTATANK_REPO_URL") + "/UsageSettings.qml")
    laidOut = laidOutComponent.createObject(laidOutWindow.contentItem, { width: 420,
      settings: { enabledProviders: ["claude", "codex"], barProviders: ["claude", "codex"] } })
    check(laidOut !== null, laidOutComponent.errorString())
    laidOut.begin("providers")
    laidOut.usagePayload = payload(ompFound)
    // A sign-in started from Settings shows its "Finish in the terminal" hint beside the setup action.
    check(laidOut.moreSignIns.length > 0, "the Providers page lists sign-ins to set up")
    laidOut.pendingSetup = laidOut.moreSignIns[0].id

    usage = create("UsageBackend.qml", { settings: { enabledProviders: ["claude"], ompLocal: false, refreshIntervalSec: 3600 } })

    activity = create("OmpActivity.qml", { scriptPath: fakeLive, settings: { ompLocal: true }, status: { local: "ok" } })
    twin = create("OmpActivity.qml", { scriptPath: fakeLive, settings: { ompLocal: true }, status: { local: "ok" } })
    check(activity.connection !== null && activity.connection === twin.connection, "panels following the same omp setup share one helper")
    check(JSON.stringify(activity.flags) === '["--local","--accounts"]', "omp found here is followed: " + JSON.stringify(activity.flags))
    activity.request.connect(function(event) { root.events = root.events.concat([event]) })
    twin.request.connect(function() { root.twinEvents++ })
    var idle = create("OmpActivity.qml", { scriptPath: fakeLive, settings: {}, status: { local: "missing" } })
    check(idle.connection === null && idle.state === "off", "without omp here nothing runs")
    idle.destroy()
    var unused = create("OmpActivity.qml", { scriptPath: fakeLive, settings: {}, status: { local: "unused", installed: true } })
    check(unused.connection === null && unused.state === "off", "omp installed but not signed in: nothing to follow")
    unused.destroy()
  }

  Timer {
    interval: 50
    running: true
    repeat: true
    onTriggered: {
      root.ticks++
      root.formStep()
      root.usageStep()
      root.liveStep()
      if (root.formPhase === 99 && root.usagePhase === 99 && root.livePhase === 99) {
        root.formPhase = 100
        root.activity.destroy()
        root.twin.destroy()
        quit.start()
      }
    }
  }
  Timer { id: quit; interval: 600; onTriggered: { console.log("Settings QML contract: passed"); Qt.quit() } }
  Timer {
    interval: 25000
    running: true
    onTriggered: {
      root.check(false, "timed out: form " + root.formPhase + ", usage " + root.usagePhase
        + ", live " + root.livePhase + ", events " + JSON.stringify(root.events) + ", live state " + (root.activity ? root.activity.state : "-"))
      Qt.quit()
    }
  }

  function formStep() {
    if (formPhase === 0) {
      check(form.page === "sources", "Settings opens on Sources")
      check(shown("sourceThisComputer").visible && text("ompLocalNote") === "3 accounts · 1 signed out",
        "omp here says how many accounts it has: " + text("ompLocalNote"))
      check(shown("ompLocalSwitch").checked, "Read omp is on by default")
      shown("ompLocalSwitch").toggled()
      check(saved.ompLocal === false, "the switch saves ompLocal")
      form.usagePayload = payload({ local: "off", installed: true })
      check(shown("ompLocal").visible && text("ompLocalNote") === "", "switched off, it stays to be switched on, without more words")
      host({ ompLocal: true })
      form.usagePayload = payload({ local: "missing", accounts: 0 })
      form.lastPayload = null
      form.page = ""
      form.page = "sources"
      check(shown("sourceThisComputer").visible && text("ompLocalNote") === "looking for it…", "before the first read, omp's row holds its place")
      form.usagePayload = payload({ local: "missing", accounts: 0 })
      check(shown("sourceThisComputer").visible && text("ompLocalNote") === "not installed", "and keeps it when there is no omp")
      form.page = ""
      form.page = "sources"
      check(!shown("sourceThisComputer").visible, "the next visit does without it: there is nothing to choose")
      form.usagePayload = payload({ local: "unused", installed: true, message: "omp is installed but not set up on this computer." })
      check(text("ompLocalNote") === "not signed in to anything" && !shown("ompLocalProblem").visible, "omp without its own state: " + text("ompLocalNote"))
      form.usagePayload = payload({ local: "error", message: "omp usage did not finish in time." })
      check(Qt.colorEqual(shown("ompLocalProblem").color, form.urgent) && text("ompLocalProblem") === "omp usage did not finish in time.",
        "a failing omp is in the alert colour, with the backend's reason")
      form.usagePayload = payload(ompFound)
      formPhase = 1
    } else if (formPhase === 1) {
      form.page = "sources"
      shown("addProxy").clicked()
      var added = JSON.parse(saved.sources || "[]")
      check(added.length === 1 && added[0].kind === "proxy" && added[0].on === true, "Add proxy creates one switched-on proxy: " + saved.sources)
      edit("proxyUrlField", "https://proxy.example", true)
      check(JSON.parse(saved.sources)[0].url === "https://proxy.example", "the proxy URL saves on its entry")
      shown("proxyOn").toggled()
      check(JSON.parse(saved.sources)[0].on === false, "the switch turns the proxy off")
      shown("proxyOn").toggled()
      check(JSON.parse(saved.sources)[0].on === true, "and back on")
      check(editableTextInputs(form) === 0, "no source field is an editable TextInput")
      var proxy = JSON.parse(saved.sources)[0]
      form.settings = Object.assign({}, form.settings, { sources: JSON.stringify([Object.assign({}, proxy, { keyFile: "/tmp/none/key" })]) })
      shown("removeProxyButton").clicked()
      check(shown("removeProxy").confirming && JSON.parse(form.settings.sources).length === 1, "removing a proxy with a saved key asks first")
      shown("removeProxyCancel").clicked()
      check(!shown("removeProxy").confirming && JSON.parse(form.settings.sources).length === 1, "Cancel keeps it")
      shown("removeProxyButton").clicked()
      form.settings = Object.assign({}, form.settings, { sources: JSON.stringify([proxy]) })
      check(!shown("removeProxy").confirming, "the question closes when the key it names is gone")
      shown("removeProxyButton").clicked()
      check(JSON.parse(saved.sources).length === 0, "Remove proxy leaves no proxy source")
      formPhase = 10
    } else if (formPhase === 10) {
      if (form.computerMachines.length === 0) return
      shown("computersSection").expanded = true
      edit("computerHostField", "-oProxyCommand=x", true)
      check(form.newComputerHost === "" && !shown("computerAddTestButton").enabled,
        "an option-like destination is refused: " + form.newComputerHost)
      check(JSON.stringify(form.freshMachines.map(function(machine) { return machine.name })) === '["devbox","buildbox"]',
        "each computer is offered once, without option-like names: " + JSON.stringify(form.freshMachines))
      check(shown("computerWay-devbox").text === "as dev" && shown("computerWay-devbox-root").text === "as root"
        && shown("computerWay-buildbox").text === "buildbox", "a button per user ssh connects as, or the name when unknown")
      shown("computerWay-devbox-root").clicked()
      check(form.newComputerHost === "devbox-root", "picking a user fills the destination and tests it")
      formPhase = 14
    } else if (formPhase === 14) {
      if (form.computerTested !== "devbox-root" || form.computerTesting !== "") return
      check(text("computerAddTestLine-0Text") === "devbox-root did not accept this computer's SSH key.", "the refusal shows")
      check(shown("computerOtherWays").visible && shown("computerOtherWay-devbox").text === "Test as dev",
        "a refused key offers the same computer's other users")
      check(!shown("computerAdd").visible, "a computer that refused cannot be added")
      shown("computerOtherWay-devbox").clicked()
      formPhase = 11
    } else if (formPhase === 11) {
      if (form.computerTested !== "devbox" || form.computerTesting !== "") return
      check(text("computerAddTestLine-4Text") === "Agent history: Oh My Pi (12 transcripts)", "the test says what Costs will read")
      check(!shown("computerOtherWays").visible, "a computer that answered offers no other user")
      check(text("computerAddTestLine-0Text") === "Connected to devbox", "the test shows its steps: " + text("computerAddTestLine-0Text"))
      check(shown("computerAdd").visible && shown("computerAdd").text === "Add devbox", "a computer that answered can be added")
      shown("computerAdd").clicked()
      var computers = JSON.parse(saved.sources || "[]")
      check(computers.length === 1 && computers[0].kind === "computer" && computers[0].host === "devbox" && computers[0].on === true
        && /^c-[0-9a-f]{8}$/.test(computers[0].id), "Add saves a switched-on computer: " + saved.sources)
      check(form.newComputerHost === "" && text("computerStatus-0Text") === "Read with the next refresh", "until the next refresh reads it")
      check(JSON.stringify(form.freshMachines.map(function(machine) {
        return machine.name + ":" + machine.ways.map(function(way) { return way.host }).join("+") })) === '["devbox:devbox-root","buildbox:buildbox"]',
        "an added user leaves the computer's other users on offer: " + JSON.stringify(form.freshMachines))
      check(form.sourcesSummary() === "This computer, devbox", "the index names the computer: " + form.sourcesSummary())
      var refused = payload(ompFound)
      refused.computers = [{ id: computers[0].id, host: "devbox", status: "error", message: "devbox did not accept this computer's SSH key.",
        fix: "ssh-copy-id devbox" }]
      form.usagePayload = refused
      check(text("computerStatus-0Text") === "devbox did not accept this computer's SSH key." && shown("computerFix-0").visible
        && shown("computerFix-0").command === "ssh-copy-id devbox", "a computer that does not answer says why, with the fix")
      check(form.computersSummary() === "devbox not answering", "and the section says so: " + form.computersSummary())
      check(!shown("computerOmp-0").visible, "omp was not found there: no switch for it")
      var there = payload(ompFound)
      there.computers = [{ id: computers[0].id, host: "devbox", status: "ok", omp: { local: "ok", installed: true, localAccounts: 1 } }]
      form.usagePayload = there
      check(shown("computerOmp-0").visible && text("computerOmp-0Note") === "1 account" && shown("computerOmp-0Switch").checked,
        "omp there has its own switch: " + text("computerOmp-0Note"))
      host({ ompLocal: true })
      shown("ompLocalSwitch").toggled()
      check(saved.ompLocal === false && shown("computerOmp-0Switch").checked, "omp off here leaves devbox's on")
      shown("computerOmp-0Switch").toggled()
      check(JSON.parse(saved.sources)[0].omp === false && JSON.parse(saved.sources)[0].on === true, "omp off there still reads devbox")
      shown("ompLocalSwitch").toggled()
      check(saved.ompLocal === true && !shown("computerOmp-0Switch").checked, "and on here leaves devbox's off")
      check(shown("mainComputer").visible, "with a computer switched on, the main computer can be chosen")
      shown("mainComputerSelect").changed(computers[0].id)
      check(saved.mainComputer === computers[0].id, "the choice saves mainComputer")
      shown("computerOn-0").toggled()
      check(JSON.parse(saved.sources)[0].on === false && !shown("mainComputer").visible, "the switch turns the computer off")
      shown("computerRemove-0").clicked()
      check(JSON.parse(saved.sources).length === 0 && saved.mainComputer === "", "Remove forgets the computer and the main-computer choice")
      form.usagePayload = payload(ompFound)
      formPhase = 2
    } else if (formPhase === 2) {
      form.page = "costs"
      check(text("costLocalOmpState") === "Not yet read", "omp's local sessions wait for the first scan")
      form.costSources = [{ id: "local-claude", name: "Local Claude", status: "ok" }, { id: "local-omp", name: "Local Oh My Pi", status: "ok" }]
      check(text("costLocalOmpState") === "On", "omp's local sessions are counted with the providers above")
      check(text("costSource-local-omp") === "omp sessions on this computer", "the last scan names omp's sources")
      formPhase = 3
    } else if (formPhase === 3) {
      form.page = "bar"
      shown("barAccountModeControl").changed("chips")
      check(saved.barAccountMode === "chips" && form.menuBarSummary().indexOf("a chip per account") >= 0, "Accounts: one chip per account")
      form.page = "display"
      shown("motionControl").changed("reduced")
      check(saved.motion === "reduced" && form.reducedMotion && form.rowMs === 0 && form.displaySummary().indexOf("Reduced motion") >= 0,
        "Motion: reduced turns the settings' own motion off")
      shown("meterStyleControl").changed("rings")
      check(saved.meterStyle === "rings" && form.displaySummary().indexOf("Rings meters") >= 0, "Meter style: saved and summarised")
      check(shown("meterStylePreview").styleId === "rings" && shown("meterStylePreview").group, "Meter style: the preview shows it at once")
      shown("meterStyleNext").clicked()
      shown("meterStyleNext").clicked()
      check(saved.meterStyle === "projection" && shown("meterStylePreview").styleId === "projection",
        "Meter style: the preview's arrows step through the styles and wrap past the last")
      shown("meterStylePrevious").clicked()
      check(saved.meterStyle === "compact", "Meter style: the previous arrow wraps back to the last style")

      // Claude Code: the card shows the status line setting to paste until Claude Code runs the hook.
      form.page = "providers"
      var hookPath = String(form.claudeStatusHookPath)
      check(/\/scripts\/claude-statusline\.py$/.test(hookPath) && hookPath.indexOf("file:") < 0, "the hook is this widget's script: " + hookPath)
      form.usagePayload = payload(ompFound, [{ id: "claude", status: "error", errorKind: "statusline", plan: "Claude Max",
        statusLine: { present: false, command: "", added: false, extra: {}, reportedAt: null } }, { id: "codex", status: "ok" }])
      shown("providerList").forceLayout()
      check(text("statusLine-claudeText") === "Not in Claude Code's status line", "the card says the hook is not set: " + text("statusLine-claudeText"))
      check(text("statusLineHint-claude").indexOf("Save this as ~/.claude/settings.json.") > 0, "and where the setting goes: " + text("statusLineHint-claude"))
      var pasted = JSON.parse(shown("statusLineSetting-claude").command)
      check(pasted.statusLine.command === "python3 '" + hookPath + "'", "the setting runs the hook: " + pasted.statusLine.command)
      check(shown("statusLineSetting-claude").visible && shown("statusLineSetting-claudeCopy").visible, "with a Copy button")
      check(!shown("statusLine-codex").visible && !shown("statusLineSetting-codex").visible, "only Claude Code's card has it")
      form.usagePayload = payload(ompFound, [{ id: "claude", status: "ok", plan: "Claude Max", statusLine: { present: true,
        command: "python3 '" + hookPath + "'", added: true, extra: {}, reportedAt: null } }, { id: "codex", status: "ok" }])
      check(text("statusLine-claudeText") === "Waiting for Claude Code: open it and send a message.",
        "once the hook is in, the card waits for a session: " + text("statusLine-claudeText"))
      check(!shown("statusLineSetting-claude").visible && !shown("statusLineHint-claude").visible, "nothing is left to paste")

      form.page = "providers"
      form.usagePayload = payload(ompFound, [
        { id: "claude", status: "ok", accounts: [{ accountId: "main", origin: "omarchy" }, { accountId: "omp-0123456789ab", origin: "omp" }] },
        { id: "codex", status: "ok", origin: "omarchy" }])
      shown("providerList").forceLayout()
      shown("customize-claude").checked = true
      shown("customize-codex").checked = true
      check(shown("accountMode-claude").visible && !shown("accountMode-codex").visible, "the account mode is offered for a provider with several accounts")
      shown("accountMode-claude").changed("together")
      check(saved.accountModes === '{"claude":"together"}' && form.overrideSummary("claude") === "Together", "Accounts are used: Together")
      shown("accountMode-claude").changed("auto")
      check(saved.accountModes === "{}", "Automatically forgets the override")
      var codexChip = find(form, "barChipValue-codex")
      check(shown("barChipValue-claude").visible && (!codexChip || !codexChip.visible), "the menu bar choice is offered for a provider with several accounts only")
      shown("barChipValue-claude").changed("pool")
      check(saved.barChipValues === '{"claude":"pool"}' && form.overrideSummary("claude") === "Pool in menu bar", "Menu bar shows: Pool is saved for that provider only: " + saved.barChipValues)
      shown("barChipValue-claude").changed("account")
      check(saved.barChipValues === "{}", "Menu bar shows: Account forgets the override")
      // The same choice is offered in dots mode, where the summary names no per-account chips.
      shown("barAccountModeControl").changed("dots")
      check(saved.barAccountMode === "dots" && form.menuBarSummary().indexOf("a chip per account") < 0 && shown("barChipValue-claude").visible,
        "Menu bar shows: offered in dots mode too, and the summary says no chip per account")
      check(shown("showAccount-claude-1").label === "Account 2 · omp", "each account says where it is read from: " + shown("showAccount-claude-1").label)
      shown("showAccount-claude-1Switch").toggled()
      check(saved.hiddenAccounts === '{"claude":["omp-0123456789ab"]}' && form.overrideSummary("claude") === "1 hidden",
        "Accounts shown: turning one off hides it")
      check(!shown("showAccount-claude-0").enabled, "the last account shown cannot be hidden")
      shown("showAccount-claude-1Switch").toggled()
      check(saved.hiddenAccounts === "{}" && shown("showAccount-claude-0").enabled, "turning it back on forgets it")
      // Subscription ends: a date is saved per provider and account, an impossible date is refused, and clearing removes it.
      edit("subscriptionEnd-claude-1Field", "2030-06-10", true)
      check(saved.subscriptionEnds === '{"claude":{"omp-0123456789ab":"2030-06-10"}}', "Subscription ends: the date is saved for that account: " + saved.subscriptionEnds)
      edit("subscriptionEnd-claude-1Field", "2030-02-31", true)
      check(saved.subscriptionEnds === '{"claude":{"omp-0123456789ab":"2030-06-10"}}', "Subscription ends: an impossible date is refused")
      edit("subscriptionEnd-claude-1Field", "", true)
      check(saved.subscriptionEnds === "{}", "Subscription ends: clearing the date removes it: " + saved.subscriptionEnds)
      // A single account gets the date field too, with no "Accounts shown" switch.
      edit("subscriptionEnd-codex-0Field", "2030-07-01", true)
      check(saved.subscriptionEnds === '{"codex":{"main":"2030-07-01"}}', "Subscription ends: a single sign-in has the date field, saved under main: " + saved.subscriptionEnds)
      edit("subscriptionEnd-codex-0Field", "", true)
      var codexSwitch = find(form, "showAccount-codex-0")
      check(saved.subscriptionEnds === "{}" && (!codexSwitch || !codexSwitch.visible), "Subscription ends: a single sign-in has no show switch")
      // Custom account names: an omp account takes a name saved per provider; Omarchy logins take none.
      edit("accountName-claude-1Field", "Personal", true)
      check(saved.accountNames === '{"claude":{"omp-0123456789ab":"Personal"}}', "Account names: the name is saved for that account: " + saved.accountNames)
      check(shown("showAccount-claude-1").label === "Personal · omp", "Account names: the row names the account by its custom name: " + shown("showAccount-claude-1").label)
      check(shown("accountName-claude-1").accessibleName === "Name for Personal · omp"
        && shown("subscriptionEnd-claude-1").accessibleName === "Subscription ends for Personal · omp",
        "Account names: its fields say whose they are to a screen reader")
      edit("accountName-claude-1Field", "", true)
      check(saved.accountNames === "{}", "Account names: clearing the name removes it: " + saved.accountNames)
      var omarchyName = find(form, "accountName-claude-0")
      check(!omarchyName || !omarchyName.visible, "Account names: an Omarchy login has no name field")
      var singleName = find(form, "accountName-codex-0")
      check(!singleName || !singleName.visible, "Account names: a single Omarchy login has no name field")
      // An API key is the primary account: a date typed for a single key saves under primary.
      form.usagePayload = payload(ompFound, [{ id: "codex", status: "ok", origin: "key" }])
      shown("providerList").forceLayout()
      shown("customize-codex").checked = true
      edit("subscriptionEnd-codex-0Field", "2030-08-01", true)
      check(saved.subscriptionEnds === '{"codex":{"primary":"2030-08-01"}}', "Subscription ends: a single API key saves under primary: " + saved.subscriptionEnds)
      edit("subscriptionEnd-codex-0Field", "", true)
      check(saved.subscriptionEnds === "{}", "Subscription ends: clearing a single key's date removes it")
      // Codex reports its own end: the manual date field gives way to the provider's date, read only.
      form.usagePayload = payload(ompFound, [
        { id: "codex", status: "ok", origin: "omarchy", subscription: { source: "provider", ended: false, endsAt: 1909094400 } }])
      shown("providerList").forceLayout()
      shown("customize-codex").checked = true
      check(!shown("subscriptionEnd-codex-0").visible && text("subscriptionReported-codex-0") === "OpenAI Codex reports it ends 1 Jul 2030",
        "Codex's own end date replaces the manual field: " + text("subscriptionReported-codex-0"))
      // A prepaid balance has no end to ask for, but a date saved before can be cleared, and a plan beside it has one.
      var before = form.settings
      function prepaidEnd(ends, windows) {
        form.settings = Object.assign({}, before, { enabledProviders: ["mimo"], subscriptionEnds: ends })
        form.usagePayload = payload(ompFound, [{ id: "mimo", status: "ok", origin: "key", windows: windows, credits: { remaining: 5 } }])
        shown("providerList").forceLayout()
        shown("customize-mimo").checked = true
        return shown("subscriptionEnd-mimo-0").visible
      }
      check(!prepaidEnd("{}", []), "Subscription ends: not asked for a prepaid balance")
      check(prepaidEnd('{"mimo":{"primary":"2030-08-01"}}', []), "Subscription ends: a saved date stays within reach")
      check(prepaidEnd("{}", [{ id: "monthly", label: "Monthly", usedPercent: 10 }]), "Subscription ends: asked for a plan with limits")
      form.settings = before
      formPhase = 7
    } else if (formPhase === 7) {
      form.page = "bar"
      check(shown("barShowPeriodsToggle").checked, "chips show their limit period by default")
      shown("barShowPeriodsToggleSwitch").toggled()
      check(saved.barShowPeriods === false && !shown("barShowPeriodsToggle").checked, "Show limit period turns the tag off")
      shown("barShowPeriodsToggleSwitch").toggled()
      check(saved.barShowPeriods === true, "and back on")
      form.page = "providers"
      formPhase = 12
    } else if (formPhase === 12) {
      // Setup walks Sources, Providers and Menu bar, then saves setupDone; Run setup again starts it over.
      var finished = 0
      form.setupFinished.connect(function() { finished++ })
      form.beginSetup()
      check(form.page === "sources" && form.pageTitle === "Setup · 1 of 3", "setup starts on Sources: " + form.pageTitle)
      check(shown("setupIntro").visible && !shown("settingsBackButton").visible, "the first step explains itself and has no Back")
      check(shown("setupNext").text === "Next", "Next moves on")
      shown("setupNext").clicked()
      check(form.page === "providers" && shown("settingsBackButton").visible, "step 2 is Providers, with Back")
      form.back()
      check(form.page === "sources" && form.setupStep === 1, "Back (or Escape) returns a step")
      form.back()
      check(form.setupStep === 1, "Escape on the first step stays in setup")
      shown("setupNext").clicked()
      shown("setupNext").clicked()
      check(form.page === "bar" && shown("setupNext").text === "Done", "the last step is Menu bar, with Done")
      shown("setupNext").clicked()
      check(finished === 1 && form.setupStep === 0 && saved.setupDone === true, "Done saves setupDone and lands on Limits")
      check(!shown("setupIntro").visible && !shown("setupFooter").visible, "setup chrome is gone afterwards")
      form.page = "advanced"
      shown("runSetupAgain").clicked()
      check(saved.setupDone === false && form.page === "sources" && form.setupStep === 1, "Run setup again restarts setup")
      shown("settingsCloseButton").clicked()
      check(finished === 2 && saved.setupDone === true, "closing setup skips the rest of it")
      form.page = "providers"
      formPhase = 99
    }
  }

  function usageStep() {
    var args = argv(usage)
    if (usagePhase === 0 && args) {
      check(args.indexOf("--omp") < 0, "with omp turned off the backend gets no omp flag: " + JSON.stringify(args))
      connection = usage.connectionId
      usage.settings = Object.assign({}, usage.settings, { ompLocal: true })
      check(usage.connectionId !== connection, "turning omp on is a new connection")
      usagePhase = 1
    } else if (usagePhase === 1 && args && args.indexOf("--omp") >= 0) {
      check(hasPair(args, "--omp", "local"), "omp here is read with --omp local")
      check(usage.ompStatus && usage.ompStatus.local === "ok", "the backend's omp status reaches Settings")
      connection = usage.connectionId
      usage.settings = Object.assign({}, usage.settings, { sources: JSON.stringify([{ id: "p-1a2b3c4d", kind: "proxy", url: "https://proxy.example",
        keyFile: "/private/cliproxy.key", keeperUrl: "", keeperPasswordFile: "", on: true }]) })
      check(usage.connectionId !== connection, "a switched-on proxy source is a new connection")
      usagePhase = 2
    } else if (usagePhase === 2 && args && args.indexOf("--proxy") >= 0) {
      check(hasPair(args, "--proxy", "p-1a2b3c4d=https://proxy.example") && hasPair(args, "--proxy-key-file", "p-1a2b3c4d=/private/cliproxy.key")
        && hasPair(args, "--omp", "local"), "a proxy is read with this computer and its omp: " + JSON.stringify(args))
      usagePhase = 99
    }
  }

  function liveStep() {
    if (livePhase === 0 && events.length >= 3 && activity.state === "live") {
      check(events[0].accountId === "omp-0123456789ab" && events[0].accountKey === "claude@omp-0123456789ab",
        "a request names the account behind a known credential: " + JSON.stringify(events[0]))
      check(events[1].accountId === undefined && events[1].provider === "codex", "an unknown credential stays unattributed")
      check(events[2].credentialId === null && events[2].costUsd === null, "background spend arrives without a credential")
      check(twinEvents === 3, "every panel hears each request once")
      var recent = activity.recentByAccount
      check(Object.keys(recent).length === 1 && recent["claude@omp-0123456789ab"] > 0, "recentByAccount keys are provider@account")
      var log = activity.requestLog
      check(activity.requestRevision === 3 && log.length === 3, "every request lands in the log once: " + activity.requestRevision)
      check(Math.abs(log[0][2] + log[1][2] - 0.52) < 1e-9 && log[2][2] === null, "priced requests keep their cost; background spend has none")
      check(Math.abs(log[0][0] - Date.now() / 1000) < 30, "log times are epoch seconds")
      check(activity.requestLog === twin.requestLog, "panels share one log")
      livePhase = 1
    } else if (livePhase === 1) {
      activity.settings = { ompLocal: false }
      check(activity.connection === null && activity.state === "off" && twin.connection !== null,
        "a panel that stops following omp lets go; the other keeps the helper")
      livePhase = 99
    }
  }
}
