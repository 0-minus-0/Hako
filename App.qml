import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "lib/rpc.js" as Rpc

Item {
  id: root

  readonly property string pluginId: "io.github.0-minus-0.hako"
  readonly property string pluginDir: decodeURIComponent(String(Qt.resolvedUrl(".")).replace(/^file:\/\//, "")).replace(/\/$/, "")
  property var shell: null
  property var manifest: null

  property bool opened: false
  property string banner: ""

  // ---------------------------------------------------------------- state
  property var system: ({})
  property var settings: ({})
  property var settingsDefaults: ({})
  property var hostResources: ({})
  property var profile: ({})
  property var agents: []
  property var cards: []
  property var currentActions: []
  property int selectedIndex: 0
  property string focusSection: "grid"      // grid | detail
  property int detailIndex: 0
  property var job: ({})
  property string logText: ""
  property bool showResult: false
  property double dismissedFinished: 0
  property int elapsed: 0
  property string working: ""
  property string lastSelectedId: ""

  property bool helpOpen: false
  property bool createOpen: false
  property string createMode: "agent"      // agent | empty | app
  property int createAgentSel: 0
  property string createAgentError: ""
  property string addPackage: ""
  property string addCommand: ""
  property string addError: ""
  property string emptyName: ""
  property string emptyError: ""
  property bool iconOpen: false
  property string iconBoxId: ""
  property string iconBoxName: ""
  property string iconPreview: ""
  property string iconUrl: ""
  property string iconError: ""
  property string iconBusy: ""
  property bool iconHasCustom: false
  property int iconSeq: 0
  property bool infoOpen: false
  property string infoBoxId: ""
  property string infoName: ""
  property string infoTagline: ""
  property string infoDescription: ""
  property string infoCommand: ""
  property bool infoCanCommand: false
  property string infoError: ""
  property string infoBusy: ""
  property int infoSeq: 0
  property bool settingsOpen: false
  property string settingsMemory: ""
  property string settingsCpu: ""
  property string settingsProcesses: ""
  property bool settingsSwap: true
  property bool settingsAutostart: false
  property string settingsError: ""
  property string settingsBusy: ""
  property int settingsSeq: 0
  property bool settingsShowProfile: false
  property string pendingSelectId: ""
  property var pkgResults: []
  property bool pkgSearching: false
  property string pkgSearchError: ""
  property bool pkgNavigated: false
  property int pkgSel: -1
  property string pkgQuery: ""
  readonly property bool addSuggestOpen: root.createOpen && root.createMode === "app" && addField.activeFocus && root.addPackage.trim().length >= 2 && root.pkgQuery !== ""
  readonly property var agentChoices: {
    var out = []
    for (var i = 0; i < root.agents.length; i++) {
      var a = root.agents[i]
      if (a && a.builtin === true) out.push(a)
    }
    return out
  }
  readonly property bool hasBoxableAgent: {
    for (var i = 0; i < root.agentChoices.length; i++) {
      if (root.agentChoices[i].boxed !== true) return true
    }
    return false
  }

  property string confirmMessage: ""
  property string confirmOkText: "Confirm"
  property var confirmAction: null

  readonly property bool confirmOpen: confirmMessage !== ""
  readonly property bool jobRunning: job && job.running === true
  readonly property bool overlayOpen: jobRunning || showResult
  readonly property bool systemReady: system && system.ready === true
  readonly property bool modalOpen: helpOpen || createOpen || iconOpen || infoOpen || settingsOpen || confirmOpen || overlayOpen || working !== ""
  readonly property var jobSteps: (job && job.steps) ? job.steps : []

  // theme tokens (Omarchy 4.6: qualified qs.Commons palette)
  property color background: Commons.Color.menu.background
  property color foreground: Commons.Color.menu.text
  property color borderColor: Commons.Color.menu.border
  property color scrim: Commons.Color.menu.scrim
  property color selectedBackground: Commons.Color.menu.selectedBackground
  property color selectedText: Commons.Color.menu.selectedText
  property color urgentColor: Commons.Color.urgent
  property color warningColor: Commons.Color.warning
  readonly property color accent: root.selectedText
  readonly property color dim: Util.alpha(root.foreground, 0.56)
  readonly property color faint: Util.alpha(root.foreground, 0.06)
  readonly property color stroke: Util.alpha(root.foreground, 0.10)
  readonly property var limitChips: {
    var out = ["host home sealed", "root inside", "network on"]
    var s = root.settings || ({})
    var mem = Number(s.memory_mib || 0)
    out.push(root.formatMemory(mem > 0 ? mem : 4096) + " cap")
    var cpu = Number(s.cpu_cores || 0)
    if (cpu > 0) out.push(cpu + (cpu === 1 ? " core" : " cores"))
    var procs = Number(s.max_processes || 0)
    if (procs > 0) out.push(procs + " processes")
    return out
  }
  readonly property bool anyRunning: {
    for (var i = 0; i < root.agents.length; i++)
      if (root.agents[i].status === "running") return true
    return false
  }
  readonly property int boxedCount: {
    var n = 0
    for (var i = 0; i < root.agents.length; i++) if (root.agents[i].boxed) n++
    return n
  }

  property var borderSpec: Border.surfaceSpec("menu", "border", root.borderColor, Math.max(1, Style.space(2)))
  readonly property int cornerRadius: Style.cornerRadius
  property string fontFamily: Style.font.menuFamily
  property int contentMargin: Style.spacing.panelPadding
  property int headerHeight: Math.max(Style.space(40), Style.font.title + Style.spacing.controlPaddingY * 2)
  property int contentSpacing: Style.spacing.md
  property int panelGap: Style.spacing.panelGap
  property int cardWidth: Math.min(Style.space(1140), panel.width - Style.gapsOut * 2)
  property int cardHeight: Math.min(Style.space(720), panel.height * 0.88)
  property int detailWidth: Math.min(Style.space(392), Math.round(root.cardWidth * 0.37))
  property int cardHPad: Style.space(22)
  property int cardVPad: Style.space(16)

  // ------------------------------------------------------------- lifecycle

  function open(payloadJson) {
    var payload = ({})
    try { payload = JSON.parse(payloadJson || "{}") } catch (err) {}
    root.opened = true
    root.banner = ""
    root.helpOpen = false
    root.createOpen = false
    root.createMode = "agent"
    root.createAgentError = ""
    root.emptyError = ""
    root.emptyName = ""
    root.addError = ""
    root.addPackage = ""
    root.addCommand = ""
    root.confirmMessage = ""
    root.resetIconDialogState()
    root.resetInfoDialogState()
    root.resetSettingsDialogState()
    root.working = ""
    root.refreshAll()
    armFocus.restart()
  }

  function close() {
    root.opened = false
    root.helpOpen = false
    root.createOpen = false
    root.createAgentError = ""
    root.addError = ""
    root.emptyError = ""
    root.emptyName = ""
    root.addPackage = ""
    root.addCommand = ""
    root.confirmMessage = ""
    root.confirmAction = null
    root.resetIconDialogState()
    root.resetInfoDialogState()
    root.resetSettingsDialogState()
  }

  function dismiss() {
    root.close()
    if (root.shell && typeof root.shell.hide === "function")
      root.shell.hide(root.pluginId)
  }

  function backgroundWindow() { root.opened = false }

  function toggle() { if (root.opened) root.dismiss(); else root.open("{}") }

  // ------------------------------------------------------------- data

  function refreshAll() {
    Rpc.call("system.status", {}, function(err, res) {
      if (err) { root.banner = String(err); return }
      root.system = res || ({})
      root.settings = (res && res.settings) ? res.settings : ({})
      root.settingsDefaults = (res && res.defaults) ? res.defaults : ({})
      root.hostResources = (res && res.host) ? res.host : ({})
      root.profile = (res && res.profile) ? res.profile : ({})
      var j = (root.system && root.system.job) || ({})
      if (j.running) {
        root.job = j
        pollTimer.start()
        elapsedTimer.start()
      }
      if (root.systemReady) root.refreshAgents()
      else { root.cards = []; root.currentActions = [] }
    })
  }

  function refreshAgents() {
    Rpc.call("agents.list", {}, function(err, res) {
      if (err) { root.banner = String(err); return }
      var keepId = ""
      var cur = root.currentAgent()
      if (cur && cur.newBox !== true) keepId = cur.id
      root.agents = res || []
      root.rebuildCards(keepId)
      var j = root.job || ({})
      if (!j.running && j.finished > 0 && j.finished !== root.dismissedFinished &&
          j.success !== null && (Date.now() / 1000 - j.finished) < 25) {
        root.showResult = true
        root.fetchLog()
      }
    })
  }

  function rebuildCards(keepId) {
    var out = []
    for (var i = 0; i < root.agents.length; i++) out.push(root.agents[i])
    root.cards = out
    var idx = root.selectedIndex
    if (root.pendingSelectId !== "") {
      for (var p = 0; p < out.length; p++) {
        if (out[p].id === root.pendingSelectId) {
          idx = p
          root.pendingSelectId = ""
          break
        }
      }
    } else if (keepId) {
      for (var k = 0; k < out.length; k++) if (out[k].id === keepId) { idx = k; break }
    }
    if (out.length === 0) idx = 0
    else {
      if (idx >= out.length) idx = out.length - 1
      if (idx < 0) idx = 0
    }
    root.selectedIndex = idx
    root.updateActions()
  }

  function currentAgent() {
    if (!root.cards || root.cards.length === 0) return null
    if (root.selectedIndex < 0 || root.selectedIndex >= root.cards.length) return null
    return root.cards[root.selectedIndex]
  }

  function columns() {
    return gridArea.width >= Style.space(620) ? 2 : 1
  }

  function selectIndex(i) {
    if (!root.cards || root.cards.length === 0) return
    var n = root.cards.length
    var next = Math.max(0, Math.min(n - 1, i))
    if (next === root.selectedIndex) return
    root.selectedIndex = next
    root.detailIndex = 0
    root.focusSection = "grid"
    root.updateActions()
    if (gridView) gridView.positionViewAtIndex(root.selectedIndex, GridView.Contain)
  }

  function moveGrid(dx, dy) {
    if (!root.cards || root.cards.length === 0) return
    var n = root.cards.length
    var cols = root.columns()
    var cur = root.selectedIndex
    if (dx !== 0) {
      var col = cur % cols
      var nextCol = col + dx
      if (nextCol < 0 || nextCol >= cols) return
      var cand = cur + dx
      if (cand >= 0 && cand < n) root.selectIndex(cand)
    } else if (dy !== 0) {
      var candY = cur + dy * cols
      if (candY >= 0 && candY < n) root.selectIndex(candY)
      else if (dy > 0) root.selectIndex(n - 1)
    }
  }

  function actionsFor(a) {
    if (!a) return []
    if (a.newBox === true) return [{ id: "create", label: "Create a new box — agent, empty workbench or single app", key: "n", primary: true }]
    var out = []
    if (!a.boxed) {
      var boxLabel = a.type === "empty"
        ? "Rebuild " + a.name + " — Arch with git, Node, Python, base-devel"
        : "Box " + a.name + " — install its own machine"
      out.push({ id: "install", label: boxLabel, key: "b", primary: true })
      return out
    }
    if (a.type === "empty") {
      out.push({ id: "shell", label: "Open box terminal (root)", key: "t", primary: true })
      out.push({ id: "workspace", label: "Open workspace folder", key: "w" })
    } else {
      if ((a.id === "hermes" || a.id === "openclaw") && !a.configured) {
        out.push({ id: "setup", label: "Run setup wizard", key: "s", primary: true })
        out.push({ id: "open", label: a.id === "openclaw" ? "Open dashboard anyway" : "Open " + a.name + " anyway", key: "o" })
      } else {
        var openLabel = a.id === "openclaw" ? "Open dashboard"
          : (a.type === "gui" ? "Open " + a.name : "Open " + a.name + " in terminal")
        out.push({ id: "open", label: openLabel, key: "o", primary: true })
        if (a.builtin) out.push({ id: "setup", label: "Re-run setup wizard", key: "s" })
      }
      if (a.has_host_config && (a.id === "hermes" || a.id === "openclaw"))
        out.push({ id: "import", label: "Copy host " + a.name + " settings & keys", key: "i" })
      out.push({ id: "shell", label: "Open box terminal (root)", key: "t" })
      out.push({ id: "workspace", label: "Open workspace folder", key: "w" })
    }
    out.push({ id: "icon", label: "Change icon…", key: "e" })
    out.push({ id: "info", label: "Edit box info…", key: "m" })
    if (a.type !== "empty" && a.id === "openclaw" && a.status === "running")
      out.push({ id: "gateway", label: a.gateway ? "Gateway running — stop" : "Gateway stopped — start", key: "g" })
    out.push({ id: "checkpoint", label: "Checkpoint now", key: "c" })
    if (a.snapshots && a.snapshots.length > 0)
      out.push({ id: "restore", label: "Restore last checkpoint", key: "R", sub: a.snapshots[0].name })
    out.push({ id: "remove", label: "Remove box (keeps workspace)", key: "d", destructive: true })
    return out
  }

  function updateActions() {
    var list = root.actionsFor(root.currentAgent())
    root.currentActions = list
    if (list.length === 0) { root.detailIndex = 0; return }
    if (root.detailIndex < 0) root.detailIndex = 0
    if (root.detailIndex >= list.length) root.detailIndex = list.length - 1
  }

  function actionIndex(id) {
    for (var i = 0; i < root.currentActions.length; i++)
      if (root.currentActions[i].id === id) return i
    return -1
  }

  function moveDetail(dy) {
    var n = root.currentActions.length
    if (n === 0) return
    root.detailIndex = (root.detailIndex + dy + n) % n
  }

  function detailEnter() {
    if (root.currentActions.length === 0) return
    var act = root.currentActions[Math.max(0, Math.min(root.detailIndex, root.currentActions.length - 1))]
    if (act) root.runAction(act.id)
  }

  function ensureActionVisible(item) {
    if (!detailFlick || !detailCol || !item) return
    var y = item.mapToItem(detailCol, 0, 0).y
    var top = detailFlick.contentY
    var bottom = top + detailFlick.height
    var maxY = Math.max(0, detailFlick.contentHeight - detailFlick.height)
    if (y < top + Style.space(8))
      detailFlick.contentY = Math.max(0, y - Style.space(8))
    else if (y + item.height > bottom - Style.space(8))
      detailFlick.contentY = Math.min(maxY, y + item.height - detailFlick.height + Style.space(8))
  }

  // ------------------------------------------------------------- actions

  function agentNameById(id) {
    for (var i = 0; i < root.agents.length; i++)
      if (root.agents[i] && root.agents[i].id === id) return String(root.agents[i].name || id)
    return String(id || "box")
  }

  function installAgent(id, custom, emptyName) {
    if (root.jobRunning) { root.banner = "A box job is already running"; return }
    root.banner = ""
    var params = custom ? { id: "custom", package: root.addPackage.trim(), command: root.addCommand.trim() }
                        : (id === "empty" ? { id: "empty", name: String(emptyName || "") } : { id: id })
    var label = id === "empty" ? String(emptyName || "Empty box")
              : (custom ? root.addPackage.trim() : root.agentNameById(id))
    root.showResult = false
    root.working = "Warming up the box…"
    Rpc.call("agent.install", params, function(err, res) {
      root.working = ""
      if (err) {
        root.banner = String(err)
        if (custom) root.addError = String(err)
        else if (id === "empty") root.emptyError = String(err)
        else root.createAgentError = String(err)
        return
      }
      var newId = (res && res.id) ? String(res.id) : id
      root.pendingSelectId = newId
      if (root.createOpen) root.closeCreate()
      root.job = { running: true, agent: newId, name: label,
                   steps: [], progress: 0, started: Math.floor(Date.now() / 1000) }
      root.showResult = false
      root.elapsed = 0
      root.refreshJob()
      pollTimer.start()
      elapsedTimer.start()
    })
  }

  function refreshJob() {
    Rpc.call("install.status", {}, function(err, res) {
      if (err) return
      root.job = res || ({})
      if (root.job.running) root.fetchLog()
    })
  }

  function fetchLog() {
    Rpc.call("log.tail", { lines: 400 }, function(err, res) {
      if (!err && res) root.logText = res.text || ""
    })
  }

  function pollJob() {
    Rpc.call("install.status", {}, function(err, res) {
      if (err) return
      var wasRunning = root.jobRunning
      root.job = res || ({})
      root.fetchLog()
      if (!root.job.running) {
        pollTimer.stop()
        elapsedTimer.stop()
        if (root.job.success !== null && root.job.finished > 0) {
          root.showResult = true
          root.dismissedFinished = 0
        }
        if (root.job.success === false) root.pendingSelectId = ""
        root.refreshAll()
      } else {
        root.showResult = false
      }
    })
  }

  function closeResult() {
    root.showResult = false
    root.dismissedFinished = root.job.finished || 0
  }

  function openAgent(a) {
    if (!a || a.newBox === true) return
    root.banner = ""
    root.working = a.id === "openclaw" && !a.gateway ? "Waking OpenClaw gateway…" : "Opening " + a.name + "…"
    Rpc.call("agent.open", { id: a.id }, function(err, res) {
      root.working = ""
      if (err) { root.banner = String(err); return }
      root.backgroundWindow()
    })
  }

  function setupAgent(id) {
    root.banner = ""
    Rpc.call("agent.setup", { id: id }, function(err, res) {
      if (err) { root.banner = String(err); return }
      root.backgroundWindow()
    })
  }

  function openShell(a) {
    if (!a || a.newBox === true) return
    root.banner = ""
    Rpc.call("agent.shell", { id: a.id }, function(err, res) {
      if (err) { root.banner = String(err); return }
      root.backgroundWindow()
    })
  }

  function openWorkspace(a) {
    if (!a || a.newBox === true) return
    root.banner = ""
    Rpc.call("agent.workspace", { id: a.id }, function(err, res) {
      if (err) { root.banner = String(err); return }
      root.backgroundWindow()
    })
  }

  function resetIconDialogState() {
    root.iconSeq += 1
    root.iconOpen = false
    root.iconBoxId = ""
    root.iconBoxName = ""
    root.iconPreview = ""
    root.iconUrl = ""
    root.iconError = ""
    root.iconBusy = ""
    root.iconHasCustom = false
  }

  function openIconDialog(a) {
    if (!a || a.newBox === true || !a.boxed) return
    root.resetIconDialogState()
    root.iconBoxId = a.id
    root.iconBoxName = String(a.name || a.id)
    root.iconPreview = String(a.icon || "")
    root.iconHasCustom = a.custom_icon === true
    root.iconOpen = true
    root.banner = ""
    Qt.callLater(function() { if (root.iconOpen) iconField.forceActiveFocus() })
  }

  function closeIconDialog() {
    root.resetIconDialogState()
    Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  function finishedIconUpdate(id) {
    root.resetIconDialogState()
    root.pendingSelectId = id
    root.refreshAgents()
    Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  function submitIconUrl() {
    if (root.iconBusy !== "") return
    var value = root.iconUrl.trim()
    if (value === "") { root.iconError = "Paste an icon URL or a website URL"; return }
    var id = root.iconBoxId
    if (id === "") return
    var seq = root.iconSeq + 1
    root.iconSeq = seq
    root.iconError = ""
    root.iconBusy = "Fetching icon…"
    Rpc.call("agent.set_icon_url", { id: id, url: value }, function(err, res) {
      if (seq !== root.iconSeq) return
      root.iconBusy = ""
      if (err) { root.iconError = String(err); return }
      root.finishedIconUpdate(id)
    })
  }

  function pickIconFile() {
    if (root.iconBusy !== "" || root.iconBoxId === "") return
    var id = root.iconBoxId
    root.resetIconDialogState()
    root.banner = ""
    root.backgroundWindow()
    Rpc.call("agent.pick_icon", { id: id }, function(err, res) {
      root.open("{}")
      root.pendingSelectId = id
      if (err) root.banner = String(err)
    })
  }

  function resetIconFromDialog() {
    if (root.iconBusy !== "" || root.iconBoxId === "") return
    var id = root.iconBoxId
    var seq = root.iconSeq + 1
    root.iconSeq = seq
    root.iconError = ""
    root.iconBusy = "Resetting icon…"
    Rpc.call("agent.reset_icon", { id: id }, function(err, res) {
      if (seq !== root.iconSeq) return
      root.iconBusy = ""
      if (err) { root.iconError = String(err); return }
      root.finishedIconUpdate(id)
    })
  }

  function resetInfoDialogState() {
    root.infoSeq += 1
    root.infoOpen = false
    root.infoBoxId = ""
    root.infoName = ""
    root.infoTagline = ""
    root.infoDescription = ""
    root.infoCommand = ""
    root.infoCanCommand = false
    root.infoError = ""
    root.infoBusy = ""
  }

  function openInfoDialog(a) {
    if (!a || a.newBox === true || !a.boxed) return
    root.resetInfoDialogState()
    root.infoBoxId = a.id
    root.infoName = String(a.name || a.id)
    root.infoTagline = String(a.tagline || "")
    root.infoDescription = String(a.description || "")
    root.infoCommand = String(a.command || "")
    root.infoCanCommand = !a.builtin && a.type !== "empty" && String(a.package || "") !== ""
    root.infoOpen = true
    root.banner = ""
    Qt.callLater(function() { if (root.infoOpen) infoNameField.forceActiveFocus() })
  }

  function closeInfoDialog() {
    root.resetInfoDialogState()
    Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  function submitInfo() {
    if (root.infoBusy !== "") return
    var id = root.infoBoxId
    if (id === "") return
    var name = root.infoName.trim()
    if (name === "") { root.infoError = "Name cannot be empty"; return }
    var seq = root.infoSeq + 1
    root.infoSeq = seq
    root.infoError = ""
    root.infoBusy = "Saving…"
    var params = {
      id: id,
      name: name,
      tagline: root.infoTagline.trim(),
      description: root.infoDescription.trim()
    }
    if (root.infoCanCommand) params.command = root.infoCommand.trim()
    Rpc.call("agent.update_info", params, function(err, res) {
      if (seq !== root.infoSeq) return
      root.infoBusy = ""
      if (err) { root.infoError = String(err); return }
      root.resetInfoDialogState()
      root.pendingSelectId = id
      root.refreshAgents()
      Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
    })
  }

  function resetSettingsDialogState() {
    root.settingsSeq += 1
    root.settingsOpen = false
    root.settingsMemory = ""
    root.settingsCpu = ""
    root.settingsProcesses = ""
    root.settingsSwap = true
    root.settingsAutostart = false
    root.settingsError = ""
    root.settingsBusy = ""
    root.settingsShowProfile = false
  }

  function openSettingsDialog() {
    root.resetSettingsDialogState()
    var s = root.settings || ({})
    root.settingsMemory = String(s.memory_mib !== undefined ? s.memory_mib : 4096)
    root.settingsCpu = String(s.cpu_cores !== undefined ? s.cpu_cores : 0)
    root.settingsProcesses = String(s.max_processes !== undefined ? s.max_processes : 0)
    root.settingsSwap = s.swap !== false
    root.settingsAutostart = s.autostart === true
    root.settingsOpen = true
    root.banner = ""
    Qt.callLater(function() { if (root.settingsOpen) settingsMemoryField.forceActiveFocus() })
  }

  function closeSettingsDialog() {
    root.resetSettingsDialogState()
    Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  function resetSettingsDefaults() {
    var d = root.settingsDefaults || ({})
    root.settingsMemory = String(d.memory_mib !== undefined ? d.memory_mib : 4096)
    root.settingsCpu = String(d.cpu_cores !== undefined ? d.cpu_cores : 0)
    root.settingsProcesses = String(d.max_processes !== undefined ? d.max_processes : 0)
    root.settingsSwap = d.swap !== false
    root.settingsAutostart = d.autostart === true
    root.settingsError = ""
  }

  function submitSettings() {
    if (root.settingsBusy !== "") return
    function parseField(value, fallback, label) {
      var t = String(value || "").trim()
      if (t === "") return fallback
      if (!/^[0-9]+$/.test(t)) {
        root.settingsError = label + " must be a whole number"
        return null
      }
      return parseInt(t, 10)
    }
    root.settingsError = ""
    var mem = parseField(root.settingsMemory, 4096, "RAM limit")
    if (mem === null) return
    var cpu = parseField(root.settingsCpu, 0, "CPU cores")
    if (cpu === null) return
    var procs = parseField(root.settingsProcesses, 0, "Max processes")
    if (procs === null) return
    var seq = root.settingsSeq + 1
    root.settingsSeq = seq
    root.settingsBusy = "Applying to " + (root.profile.name || "hako-agent") + " profile…"
    Rpc.call("settings.update", {
      memory_mib: mem,
      cpu_cores: cpu,
      max_processes: procs,
      swap: root.settingsSwap,
      autostart: root.settingsAutostart
    }, function(err, res) {
      if (seq !== root.settingsSeq) return
      root.settingsBusy = ""
      if (err) { root.settingsError = String(err); return }
      if (res && res.settings) root.settings = res.settings
      if (res && res.defaults) root.settingsDefaults = res.defaults
      if (res && res.host) root.hostResources = res.host
      if (res && res.profile) root.profile = res.profile
      root.resetSettingsDialogState()
      Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
    })
  }

  function toggleGateway(a) {
    if (!a || a.newBox === true) return
    root.working = a.gateway ? "Stopping gateway…" : "Starting gateway…"
    root.banner = ""
    Rpc.call("agent.gateway", { id: a.id, action: a.gateway ? "stop" : "start" }, function(err, res) {
      root.working = ""
      if (err) { root.banner = String(err); return }
      root.refreshAgents()
    })
  }

  function createCheckpoint(a) {
    if (!a || a.newBox === true) return
    root.working = "Saving checkpoint…"
    root.banner = ""
    Rpc.call("agent.snapshot", { id: a.id, action: "create" }, function(err, res) {
      root.working = ""
      if (err) { root.banner = String(err); return }
      root.refreshAgents()
    })
  }

  function restoreCheckpoint(a, snapName) {
    if (!a || a.newBox === true) return
    var snap = snapName || (a.snapshots && a.snapshots.length > 0 ? a.snapshots[0].name : "")
    if (!snap) return
    root.askConfirm("Restore checkpoint \"" + snap + "\" in " + a.name + "?\nEverything inside the box since then is lost. Your workspace folder is not touched.",
      "Restore", function() {
        root.working = "Restoring checkpoint…"
        Rpc.call("agent.snapshot", { id: a.id, action: "restore", name: snap }, function(err, res) {
          root.working = ""
          if (err) { root.banner = String(err); return }
          root.refreshAgents()
        })
      })
  }

  function deleteCheckpoint(a, snapName) {
    if (!a || a.newBox === true || !snapName) return
    root.working = "Deleting checkpoint…"
    Rpc.call("agent.snapshot", { id: a.id, action: "delete", name: snapName }, function(err, res) {
      root.working = ""
      if (err) { root.banner = String(err); return }
      root.refreshAgents()
    })
  }

  function importHost(a) {
    if (!a || a.newBox === true) return
    root.askConfirm("Copy your host " + a.name + " settings and keys into the box?\nFiles with the same name inside the box are replaced.",
      "Copy into box", function() {
        root.working = "Importing host settings…"
        Rpc.call("agent.import_host", { id: a.id }, function(err, res) {
          root.working = ""
          if (err) { root.banner = String(err); return }
          root.refreshAgents()
        })
      })
  }

  function askRemove(a) {
    if (!a || a.newBox === true) return
    root.askConfirm("Remove " + a.name + "'s box?\nContainer " + a.container + " and its launchers are deleted. Your workspace " + a.workspace + " is kept.",
      "Remove box", function() { doRemove(a) })
  }

  function doRemove(a) {
    root.working = "Removing " + a.name + "'s box…"
    Rpc.call("agent.remove", { id: a.id }, function(err, res) {
      root.working = ""
      if (err) { root.banner = String(err); return }
      root.refreshAll()
    })
  }

  function resetPkgSearch() {
    pkgSearchTimer.stop()
    root.pkgResults = []
    root.pkgSearching = false
    root.pkgSearchError = ""
    root.pkgNavigated = false
    root.pkgSel = -1
    root.pkgQuery = ""
  }

  function schedulePackageSearch() {
    pkgSearchTimer.stop()
    var q = root.addPackage.trim().toLowerCase()
    root.addError = ""
    root.pkgNavigated = false
    if (q.length < 2) {
      root.pkgResults = []
      root.pkgSearching = false
      root.pkgSearchError = ""
      root.pkgSel = -1
      root.pkgQuery = ""
      return
    }
    root.pkgQuery = q
    root.pkgSearching = true
    root.pkgSearchError = ""
    root.pkgResults = []
    root.pkgSel = -1
    pkgSearchTimer.restart()
  }

  function runPackageSearch() {
    var q = root.addPackage.trim().toLowerCase()
    if (q.length < 2 || q !== root.pkgQuery) return
    root.pkgSearching = true
    Rpc.call("packages.search", { query: q, limit: 6 }, function(err, res) {
      if (!root.createOpen || root.createMode !== "app" || root.addPackage.trim().toLowerCase() !== q) return
      root.pkgSearching = false
      if (err) {
        root.pkgSearchError = String(err)
        root.pkgResults = []
        root.pkgSel = -1
        return
      }
      root.pkgResults = (res && res.results) ? res.results : []
      root.pkgSel = root.pkgResults.length > 0 ? 0 : -1
      root.pkgNavigated = false
    })
  }

  function movePkgSel(d) {
    if (root.pkgResults.length === 0) return
    var n = root.pkgResults.length
    if (root.pkgSel < 0) root.pkgSel = d > 0 ? 0 : n - 1
    else root.pkgSel = (root.pkgSel + d + n) % n
    root.pkgNavigated = true
  }

  function chooseSuggestion(i) {
    if (i < 0 || i >= root.pkgResults.length) return
    var picked = String(root.pkgResults[i].name || "")
    if (!picked) return
    root.addPackage = picked
    root.pkgSel = i
    root.pkgNavigated = true
    root.addError = ""
    Qt.callLater(function() { if (root.createOpen && root.createMode === "app") addField.forceActiveFocus() })
  }

  function pickSuggestion(i, installNow) {
    if (i < 0 || i >= root.pkgResults.length) return
    var picked = String(root.pkgResults[i].name || "")
    if (!picked) return
    pkgSearchTimer.stop()
    root.addPackage = picked
    root.pkgResults = []
    root.pkgSel = -1
    root.pkgNavigated = false
    root.pkgSearching = false
    root.pkgSearchError = ""
    root.pkgQuery = ""
    root.addError = ""
    if (installNow) { root.submitAdd(); return }
    Qt.callLater(function() { if (root.createOpen && root.createMode === "app") addField.forceActiveFocus() })
  }

  function nextBoxableAgent(from, dir) {
    var list = root.agentChoices
    if (!list || list.length === 0) return -1
    var start = (typeof from === "number" && from >= 0) ? from : 0
    var d = dir < 0 ? -1 : 1
    for (var step = 0; step < list.length; step++) {
      var i = (start + d * step + list.length * 100) % list.length
      if (list[i] && list[i].boxed !== true) return i
    }
    return -1
  }

  function selectedCreateAgent() {
    var list = root.agentChoices
    if (!list || root.createAgentSel < 0 || root.createAgentSel >= list.length) return null
    return list[root.createAgentSel]
  }

  function focusCreateMode() {
    Qt.callLater(function() {
      if (!root.createOpen) return
      if (root.createMode === "empty") emptyField.forceActiveFocus()
      else if (root.createMode === "app") addField.forceActiveFocus()
      else keyCatcher.forceActiveFocus()
    })
  }

  function openCreate(mode) {
    var m = (mode === "empty" || mode === "app" || mode === "agent") ? mode : "agent"
    root.createOpen = true
    root.createMode = m
    root.createAgentError = ""
    root.addError = ""
    root.emptyError = ""
    root.addPackage = ""
    root.addCommand = ""
    root.emptyName = ""
    root.resetPkgSearch()
    var first = root.nextBoxableAgent(0, 1)
    root.createAgentSel = first >= 0 ? first : 0
    root.focusCreateMode()
  }

  function closeCreate() {
    root.createOpen = false
    root.createAgentError = ""
    root.addError = ""
    root.emptyError = ""
    root.addPackage = ""
    root.addCommand = ""
    root.emptyName = ""
    root.resetPkgSearch()
    Qt.callLater(function() { if (!root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  function setCreateMode(mode) {
    if (mode !== "agent" && mode !== "empty" && mode !== "app") return
    if (root.createMode === mode) { root.focusCreateMode(); return }
    root.createMode = mode
    root.createAgentError = ""
    root.addError = ""
    root.emptyError = ""
    if (mode !== "app") root.resetPkgSearch()
    if (mode === "agent") {
      var first = root.nextBoxableAgent(root.createAgentSel, 1)
      if (first >= 0) root.createAgentSel = first
    }
    root.focusCreateMode()
  }

  function cycleCreateMode(dir) {
    var modes = ["agent", "empty", "app"]
    var i = modes.indexOf(root.createMode)
    if (i < 0) i = 0
    root.setCreateMode(modes[(i + dir + modes.length) % modes.length])
  }

  function moveCreateAgent(dir) {
    var list = root.agentChoices
    if (!list || list.length === 0) return
    for (var step = 1; step <= list.length; step++) {
      var i = (root.createAgentSel + dir * step + list.length * 100) % list.length
      if (list[i] && list[i].boxed !== true) {
        root.createAgentSel = i
        root.createAgentError = ""
        return
      }
    }
  }

  // Left/Right in a single-line field edits the caret first; at the field's
  // start/end (or when empty) they move between the three New box tabs.
  function fieldArrowNav(field, dir, event) {
    if (!field || !event) return
    var selected = field.selectedText ? String(field.selectedText) : ""
    if (selected.length > 0) { event.accepted = false; return }
    var pos = Number(field.cursorPosition)
    var len = String(field.text || "").length
    if (dir < 0) {
      if (pos > 0) { event.accepted = false; return }
      root.cycleCreateMode(-1)
      event.accepted = true
    } else {
      if (pos < len) { event.accepted = false; return }
      root.cycleCreateMode(1)
      event.accepted = true
    }
  }

  function submitCreate() {
    if (root.createMode === "empty") { root.submitEmpty(); return }
    if (root.createMode === "app") { root.submitAdd(); return }
    var list = root.agentChoices
    var a = root.selectedCreateAgent()
    if (!a) { root.createAgentError = "No built-in agent is available to box"; return }
    if (a.boxed === true) {
      var next = root.nextBoxableAgent(root.createAgentSel, 1)
      if (next >= 0) { root.createAgentSel = next; a = list[next] }
      else {
        root.createAgentError = "Hermes and OpenClaw already have boxes — choose Empty box or Single app."
        return
      }
    }
    root.createAgentError = ""
    root.installAgent(String(a.id), false)
  }

  function emptyPreview() {
    var name = root.emptyName.trim()
    if (name.length === 0) return "Container and workspace are named after the box."
    var slug = name.toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40)
    if (slug === "") return "Container and workspace are named after the box."
    return "hako-empty-" + slug + "   ·   ~/Agents/empty-" + slug
  }

  function submitEmpty() {
    var name = root.emptyName.trim()
    if (name.length === 0) { root.emptyError = "Choose a name for the empty box"; return }
    if (!/^[A-Za-z0-9][A-Za-z0-9 ._-]{0,31}$/.test(name) || name.indexOf("..") >= 0) {
      root.emptyError = "Use 1–32 letters, numbers, spaces or . _ - (start with a letter or number)"
      return
    }
    root.emptyError = ""
    root.emptyName = name
    root.installAgent("empty", false, name)
  }

  function submitAdd() {
    pkgSearchTimer.stop()
    var typed = root.addPackage.trim().toLowerCase()
    if (typed.length === 0) { root.addError = "Enter a package name"; return }
    var pkg = typed
    if (root.pkgResults.length > 0 && root.pkgSel >= 0 && root.pkgSel < root.pkgResults.length) {
      var cand = String(root.pkgResults[root.pkgSel].name || "")
      if (cand !== "" && (root.pkgNavigated || (cand.toLowerCase().indexOf(typed) === 0 && typed.length >= 2)))
        pkg = cand
    }
    if (!/^[a-z0-9@_+][a-z0-9@_+.-]*$/.test(pkg)) {
      root.addError = "Package names are lowercase letters, digits, . _ + -"
      return
    }
    root.addError = ""
    root.addPackage = pkg
    root.installAgent("custom", true)
  }

  function runAction(id) {
    var a = root.currentAgent()
    if (!a) return
    if (id === "create") { root.openCreate("agent"); return }
    if (a.newBox === true) return
    if (id === "install") { root.installAgent(a.id, false); return }
    if (id === "open") { root.openAgent(a); return }
    if (id === "setup") { root.setupAgent(a.id); return }
    if (id === "import") { root.importHost(a); return }
    if (id === "shell") { root.openShell(a); return }
    if (id === "workspace") { root.openWorkspace(a); return }
    if (id === "icon") { root.openIconDialog(a); return }
    if (id === "info") { root.openInfoDialog(a); return }
    if (id === "gateway") { root.toggleGateway(a); return }
    if (id === "checkpoint") { root.createCheckpoint(a); return }
    if (id === "restore") { root.restoreCheckpoint(a); return }
    if (id === "remove") { root.askRemove(a); return }
  }

  function focusAction(id) {
    var i = root.actionIndex(id)
    if (i >= 0) { root.focusSection = "detail"; root.detailIndex = i }
  }

  function primaryAction() {
    var a = root.currentAgent()
    if (!a) return
    var list = root.actionsFor(a)
    if (list.length === 0) return
    root.runAction(list[0].id)
  }

  function runHostSetup() {
    Rpc.call("system.host_setup", {}, function(err, res) {
      if (err) { root.banner = String(err); return }
      root.backgroundWindow()
    })
  }

  function copyLog() {
    if (root.logText === "") return
    Quickshell.execDetached(["wl-copy", root.logText])
  }

  // ------------------------------------------------------------- helpers

  function iconSource(path) {
    if (!path) return ""
    return path.charAt(0) === "/" ? Util.fileUrl(path) : Quickshell.iconPath(path, true)
  }

  function statusLabel(a) {
    if (!a || a.newBox === true) return ""
    if (!a.boxed) return "not boxed"
    if (a.status === "running") return a.configured ? "running" : "needs setup"
    if (a.status === "stopped") return "sleeping"
    return a.status || "boxed"
  }

  function statusColor(a) {
    if (!a || a.newBox === true) return root.dim
    if (!a.boxed) return root.dim
    if (a.status === "running") return a.configured ? root.accent : root.warningColor
    return root.dim
  }

  function kindColor(a) {
    if (!a) return root.dim
    if (a.kind === "empty") return root.warningColor
    if (a.kind === "agent" || a.kind === "gui_app") return root.accent
    return root.foreground
  }

  function badgeLabel(a) {
    if (!a) return ""
    return String(a.badge_label || a.kind_label || "")
  }

  function formatMemory(mib) {
    var m = Number(mib || 0)
    if (!isFinite(m) || m <= 0) return "4 GiB"
    if (m >= 1024) {
      var g = Math.round((m / 1024) * 10) / 10
      return g + " GiB"
    }
    return Math.round(m) + " MiB"
  }

  function fmtBytes(n) {
    n = Number(n) || 0
    if (n >= 1073741824) return (Math.round(n / 1073741824 * 10) / 10) + " GB"
    if (n >= 1048576) return Math.round(n / 1048576) + " MB"
    if (n >= 1024) return Math.round(n / 1024) + " KB"
    return n + " B"
  }

  function fmtDate(iso) {
    var s = String(iso || "")
    if (s.length < 16) return s
    return s.substring(5, 16).replace("T", " ")
  }

  function shortPath(path) {
    var home = Quickshell.env("HOME")
    var p = String(path || "")
    if (home && p.indexOf(home) === 0) return "~" + p.substring(home.length)
    return p
  }

  function workspaceLabel(a) {
    return root.shortPath(a.workspace || "") + "  →  /workspace"
  }

  function detailTitle() {
    var a = root.currentAgent()
    return a ? String(a.name || "") : ""
  }

  // ------------------------------------------------------------- keyboard

  function handleKey(event) {
    var k = event.key
    var ch = event.text || ""

    if (root.helpOpen) {
      if (k === Qt.Key_Escape || ch === "?" || ch === "q") { root.helpOpen = false; return true }
      return true
    }
    if (root.overlayOpen) {
      if (ch === "d") { root.showLog = !root.showLog; return true }
      if (ch === "c" || ch === "C") { root.copyLog(); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter) {
        if (!root.jobRunning) { root.closeResult(); return true }
      }
      if (k === Qt.Key_Escape || ch === "q") {
        if (root.jobRunning) { root.backgroundWindow(); return true }
        root.closeResult(); return true
      }
      return true
    }
    if (root.confirmOpen) {
      if (k === Qt.Key_Escape) { root.clearConfirm(); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter || ch === "y" || ch === "Y") {
        var act = root.confirmAction
        root.clearConfirm()
        if (typeof act === "function") act()
        return true
      }
      return true
    }
    if (root.iconOpen) {
      if (k === Qt.Key_Escape) { root.closeIconDialog(); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.submitIconUrl(); return true }
      return true
    }
    if (root.infoOpen) {
      if (k === Qt.Key_Escape) { root.closeInfoDialog(); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.submitInfo(); return true }
      return true
    }
    if (root.settingsOpen) {
      if (k === Qt.Key_Escape) { root.closeSettingsDialog(); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.submitSettings(); return true }
      return true
    }
    if (root.createOpen) {
      if (k === Qt.Key_Escape) { root.closeCreate(); return true }
      if (ch === "1") { root.setCreateMode("agent"); return true }
      if (ch === "2") { root.setCreateMode("empty"); return true }
      if (ch === "3") { root.setCreateMode("app"); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.submitCreate(); return true }
      if (root.createMode === "agent") {
        if (k === Qt.Key_Up || ch === "k") { root.moveCreateAgent(-1); return true }
        if (k === Qt.Key_Down || ch === "j") { root.moveCreateAgent(1); return true }
      }
      if (k === Qt.Key_Left) { root.cycleCreateMode(-1); return true }
      if (k === Qt.Key_Right) { root.cycleCreateMode(1); return true }
      return true
    }
    if (root.working !== "") return false

    if (!root.systemReady) {
      if (k === Qt.Key_F5 || ch === "r") { root.refreshAll(); return true }
      if (ch === "q") { root.backgroundWindow(); return true }
      if (k === Qt.Key_Escape) { root.dismiss(); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter || ch === "s") { root.runHostSetup(); return true }
      return false
    }

    if (k === Qt.Key_Escape) {
      if (root.focusSection === "detail") { root.focusSection = "grid"; return true }
      root.dismiss(); return true
    }
    if (k === Qt.Key_Tab || k === Qt.Key_Backtab) {
      if (root.currentActions.length > 0) {
        root.focusSection = root.focusSection === "detail" ? "grid" : "detail"
        if (root.focusSection === "detail" && root.detailIndex >= root.currentActions.length) root.detailIndex = 0
      }
      return true
    }
    if (k === Qt.Key_F5 || ch === "r") { root.refreshAll(); return true }
    if (ch === "q") { root.backgroundWindow(); return true }
    if (ch === "?") { root.helpOpen = true; return true }
    if (ch === "/") { root.helpOpen = true; return true }
    if (ch === ",") { root.openSettingsDialog(); return true }

    var inDetail = root.focusSection === "detail"
    if (k === Qt.Key_Up) { if (inDetail) root.moveDetail(-1); else root.moveGrid(0, -1); return true }
    if (k === Qt.Key_Down) { if (inDetail) root.moveDetail(1); else root.moveGrid(0, 1); return true }
    if (k === Qt.Key_Left) { if (!inDetail) root.moveGrid(-1, 0); return true }
    if (k === Qt.Key_Right) { if (!inDetail) root.moveGrid(1, 0); return true }
    if (ch === "j") { if (inDetail) root.moveDetail(1); else root.moveGrid(0, 1); return true }
    if (ch === "k") { if (inDetail) root.moveDetail(-1); else root.moveGrid(0, -1); return true }
    if (ch === "h") { if (!inDetail) root.moveGrid(-1, 0); return true }
    if (ch === "l") { if (!inDetail) root.moveGrid(1, 0); return true }
    if (k === Qt.Key_Return || k === Qt.Key_Enter) {
      if (inDetail) root.detailEnter(); else root.primaryAction()
      return true
    }
    if (event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) return false

    if (ch.length === 1) {
      if (ch === "a") { root.openCreate("app"); return true }
      if (ch === "n") { root.openCreate("agent"); return true }
      var list = root.currentActions
      for (var i = 0; i < list.length; i++) {
        if (list[i].key === ch) {
          root.focusAction(list[i].id)
          root.runAction(list[i].id)
          return true
        }
      }
    }
    return false
  }

  function askConfirm(message, okText, action) {
    root.confirmMessage = message
    root.confirmOkText = okText || "Confirm"
    root.confirmAction = action
  }

  function clearConfirm() {
    root.confirmMessage = ""
    root.confirmAction = null
    Qt.callLater(function() { if (!root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  property bool showLog: true

  // ------------------------------------------------------------- timers

  Timer { id: pollTimer; interval: 900; repeat: true; onTriggered: root.pollJob() }
  Timer { id: pkgSearchTimer; interval: 180; repeat: false; onTriggered: root.runPackageSearch() }
  Timer {
    id: elapsedTimer; interval: 1000; repeat: true
    onTriggered: root.elapsed = Math.max(0, Math.floor(Date.now() / 1000) - (root.job.started || Math.floor(Date.now() / 1000)))
  }
  Timer {
    id: armFocus; interval: 90; repeat: false
    onTriggered: if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus()
  }
  onModalOpenChanged: if (!root.modalOpen) Qt.callLater(function() { keyCatcher.forceActiveFocus() })

  // ------------------------------------------------------------- ipc

  IpcHandler {
    target: "io.github.0-minus-0.hako"
    function open(payloadJson: string): string { root.open(payloadJson || ""); return "ok" }
    function close(): string { root.close(); return "ok" }
    function toggle(): string { if (root.opened) root.dismiss(); else root.open("{}"); return "ok" }
    function state(): string { return root.opened ? "open" : "closed" }
    function ping(): string { return "ok" }
  }

  // ------------------------------------------------------------- components

  component ActionRow: CursorSurface {
    id: ar
    property string actionId: ""
    property string label: ""
    property string keyText: ""
    property string sub: ""
    property bool destructive: false
    property bool primary: false
    signal triggered()

    width: parent ? parent.width : implicitWidth
    height: Style.space(36)
    foreground: root.foreground
    accent: root.selectedText
    hasCursor: root.focusSection === "detail" && root.detailIndex === root.actionIndex(ar.actionId)
    onHasCursorChanged: if (hasCursor) Qt.callLater(function() {
      if (ar && root && typeof root.ensureActionVisible === "function") root.ensureActionVisible(ar)
    })

    Button {
      anchors.fill: parent
      leftAlign: true
      text: ar.sub !== "" ? (ar.label + "  ·  " + ar.sub) : ar.label
      iconText: ar.keyText
      fontFamily: root.fontFamily
      fontSize: Style.font.caption
      foreground: ar.destructive ? root.urgentColor : (ar.primary ? root.selectedText : root.foreground)
      bordered: true
      selected: ar.hasCursor
      onClicked: {
        root.focusAction(ar.actionId)
        ar.triggered()
      }
    }
  }

  component FactRow: Item {
    id: fr
    property string label: ""
    property string value: ""
    property color valueColor: root.foreground
    width: parent ? parent.width : 0
    height: Math.max(Style.space(20), valueText.implicitHeight)
    Text {
      anchors.left: parent.left; anchors.top: parent.top
      width: Style.space(86)
      text: fr.label
      color: root.dim
      font.family: root.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
    }
    Text {
      id: valueText
      anchors.left: parent.left; anchors.leftMargin: Style.space(90)
      anchors.right: parent.right
      text: fr.value
      color: fr.valueColor
      font.family: "monospace"; font.pixelSize: Style.font.caption
      wrapMode: Text.WrapAtWordBoundaryOrAnywhere
    }
  }

  PanelWindow {
    id: panel
    visible: root.opened
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    WlrLayershell.namespace: "hako"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    exclusionMode: ExclusionMode.Ignore

    Rectangle { anchors.fill: parent; color: root.scrim }
    MouseArea { anchors.fill: parent; onClicked: root.dismiss() }

    BorderSurface {
      id: card
      width: root.cardWidth
      height: root.cardHeight
      radius: root.cornerRadius
      anchors.centerIn: parent
      color: root.background
      borderSpec: root.borderSpec
      padding: root.contentMargin

      MouseArea { anchors.fill: parent; onClicked: {} }

      Item {
        id: keyCatcher
        anchors.fill: parent
        focus: true
        Keys.priority: Keys.BeforeItem
        Keys.enabled: !addField.activeFocus && !addCmdField.activeFocus && !emptyField.activeFocus && !iconField.activeFocus
          && !infoNameField.activeFocus && !infoTaglineField.activeFocus && !infoDescriptionField.activeFocus && !infoCommandField.activeFocus
          && !settingsMemoryField.activeFocus && !settingsCpuField.activeFocus && !settingsProcessesField.activeFocus
        Keys.onPressed: function(event) { if (root.handleKey(event)) event.accepted = true }
      }

      Column {
        anchors.fill: parent
        anchors.topMargin: card.contentTopInset
        anchors.rightMargin: card.contentRightInset
        anchors.bottomMargin: card.contentBottomInset
        anchors.leftMargin: card.contentLeftInset
        spacing: root.contentSpacing

        // -------- header
        Item {
          width: parent.width
          height: root.headerHeight

          Row {
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(11)

            Image {
              width: Math.round(root.headerHeight * 0.78)
              height: width
              anchors.verticalCenter: parent.verticalCenter
              fillMode: Image.PreserveAspectFit
              sourceSize.width: 128
              sourceSize.height: 128
              smooth: true
              source: String(Qt.resolvedUrl("assets/badge.png"))
            }

            Column {
              anchors.verticalCenter: parent.verticalCenter
              spacing: 1
              Text {
                text: "Hako"
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.title
                font.bold: true
              }
              Text {
                text: "Your agents, in a box"
                color: root.dim
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
              }
            }
          }

          // right status pill
          Rectangle {
            id: headStatus
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            radius: height / 2
            height: Style.space(24)
            width: headPill.implicitWidth + Style.space(20)
            color: Util.alpha(root.foreground, 0.04)
            border.width: 1
            border.color: root.stroke
            Row {
              id: headPill
              anchors.centerIn: parent
              spacing: 6
              Rectangle {
                width: 7; height: 7; radius: 4
                anchors.verticalCenter: parent.verticalCenter
                color: root.systemReady ? root.accent : root.warningColor
                SequentialAnimation on opacity {
                  running: root.systemReady && root.anyRunning
                  loops: Animation.Infinite
                  NumberAnimation { to: 0.3; duration: 900; easing.type: Easing.InOutSine }
                  NumberAnimation { to: 1.0; duration: 900; easing.type: Easing.InOutSine }
                }
              }
              Text {
                anchors.verticalCenter: parent.verticalCenter
                text: root.systemReady
                  ? ("incus ready  ·  " + root.boxedCount + (root.boxedCount === 1 ? " box" : " boxes"))
                  : "incus needs setup"
                color: root.systemReady ? root.foreground : root.warningColor
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
              }
            }
          }

          Button {
            anchors.right: headStatus.left
            anchors.rightMargin: Style.space(8)
            anchors.verticalCenter: parent.verticalCenter
            text: "Settings"
            iconText: ","
            fontFamily: root.fontFamily
            fontSize: Style.font.caption
            foreground: root.foreground
            bordered: true
            horizontalPadding: Style.space(10)
            verticalPadding: Style.space(2)
            onClicked: root.openSettingsDialog()
          }
        }

        PanelSeparator { foreground: root.foreground; strength: 0.12 }

        Text {
          visible: root.banner !== ""
          width: parent.width
          text: root.banner
          color: root.urgentColor
          wrapMode: Text.WordWrap
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }

        // ======== setup screen (Incus not ready) ========
        Item {
          visible: !root.systemReady
          width: parent.width
          height: parent.height - root.headerHeight - Style.space(28) - root.contentSpacing * 2

          Column {
            anchors.centerIn: parent
            width: Math.min(parent.width, Style.space(560))
            spacing: Style.space(14)

            Image {
              width: Style.space(70); height: width
              anchors.horizontalCenter: parent.horizontalCenter
              fillMode: Image.PreserveAspectFit
              sourceSize.width: 140; sourceSize.height: 140
              smooth: true
              source: String(Qt.resolvedUrl("assets/badge.png"))
            }

            Text {
              width: parent.width
              horizontalAlignment: Text.AlignHCenter
              text: "Give your agents their own computer."
              color: root.foreground
              font.family: root.fontFamily
              font.pixelSize: Style.font.title
              font.bold: true
              wrapMode: Text.WordWrap
            }

            Text {
              width: parent.width
              horizontalAlignment: Text.AlignHCenter
              text: "Hako builds each agent its own full Arch Linux machine with Incus — root inside, your home sealed. Incus is the engine; Hako sets it up once."
              color: root.dim
              font.family: root.fontFamily
              font.pixelSize: Style.font.body
              wrapMode: Text.WordWrap
            }

            Column {
              width: parent.width
              spacing: Style.space(7)

              Repeater {
                model: [
                  { label: "Incus installed", ok: root.system.incus_present === true,
                    detail: root.system.incus_present === true ? "" : "The container engine — installed once by the setup script" },
                  { label: "Incus reachable", ok: root.system.incus_ok === true,
                    detail: root.system.incus_ok === true ? "" : String(root.system.incus_error || "") },
                  { label: "Machine profile ready", ok: root.system.profile_ok === true,
                    detail: root.system.profile_ok === true ? "Arch + Omarchy repo, systemd, GUI proxies" : String(root.system.profile_error || "Imported automatically when Incus is reachable") },
                  { label: "Host tools", ok: (root.system.tools_missing || []).length === 0,
                    detail: (root.system.tools_missing || []).length === 0 ? "" : "Missing: " + (root.system.tools_missing || []).join(", ") }
                ]
                delegate: Row {
                  required property var modelData
                  width: parent.width
                  spacing: Style.space(10)
                  Rectangle {
                    width: Style.space(22); height: width; radius: width / 2
                    anchors.top: parent.top
                    color: modelData.ok ? Util.alpha(root.selectedText, 0.16) : Util.alpha(root.foreground, 0.06)
                    border.width: 1
                    border.color: modelData.ok ? Util.alpha(root.selectedText, 0.5) : root.stroke
                    Text {
                      anchors.centerIn: parent
                      text: modelData.ok ? "󰄬" : "󰄱"
                      color: modelData.ok ? root.selectedText : root.dim
                      font.family: root.fontFamily; font.pixelSize: Style.font.caption
                    }
                  }
                  Column {
                    width: parent.width - Style.space(32)
                    spacing: 1
                    Text {
                      text: modelData.label
                      color: modelData.ok ? root.foreground : root.foreground
                      font.family: root.fontFamily; font.pixelSize: Style.font.body
                      font.bold: !modelData.ok
                    }
                    Text {
                      visible: String(modelData.detail || "") !== ""
                      width: parent.width
                      text: String(modelData.detail || "")
                      color: root.dim
                      font.family: root.fontFamily; font.pixelSize: Style.font.caption
                      wrapMode: Text.WordWrap
                    }
                  }
                }
              }
            }

            Row {
              anchors.horizontalCenter: parent.horizontalCenter
              spacing: Style.space(10)
              Button {
                text: "Set up Hako"
                iconText: "s"
                fontFamily: root.fontFamily
                fontSize: Style.font.body
                foreground: root.selectedText
                selected: true
                bordered: true
                onClicked: root.runHostSetup()
              }
              Button {
                text: "Recheck"
                iconText: "r"
                fontFamily: root.fontFamily
                fontSize: Style.font.body
                foreground: root.foreground
                bordered: true
                onClicked: root.refreshAll()
              }
            }

            Text {
              width: parent.width
              horizontalAlignment: Text.AlignHCenter
              text: "The setup script installs or initializes Incus, adds you to incus-admin, then Hako imports its profile automatically. After a fresh group add, log out and back in once."
              color: root.dim
              opacity: 0.8
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
          }
        }

        // ======== main: agent grid + detail drawer ========
        Item {
          id: mainArea
          visible: root.systemReady
          width: parent.width
          height: parent.height - root.headerHeight - Style.space(28) - root.contentSpacing * 2
          clip: true

          // ---------- left: card grid ----------
          Item {
            id: gridArea
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: mainArea.width - root.detailWidth - root.panelGap

            Column {
              anchors.fill: parent
              spacing: Style.space(10)

              Item {
                id: gridHeader
                width: parent.width
                height: Math.max(Style.space(32), newBoxButton.height)

                Row {
                  anchors.left: parent.left
                  anchors.verticalCenter: parent.verticalCenter
                  spacing: Style.space(8)
                  Text {
                    text: "YOUR BOXES"
                    color: root.dim
                    font.family: root.fontFamily
                    font.pixelSize: Style.font.caption
                    font.bold: true
                    font.letterSpacing: 1.2
                    anchors.verticalCenter: parent.verticalCenter
                  }
                  Rectangle {
                    visible: root.boxedCount > 0
                    height: Style.space(18)
                    width: boxCountLabel.width + Style.space(12)
                    radius: height / 2
                    color: Util.alpha(root.selectedText, 0.14)
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                      id: boxCountLabel
                      anchors.centerIn: parent
                      text: String(root.boxedCount)
                      color: root.selectedText
                      font.family: root.fontFamily
                      font.pixelSize: Style.font.caption
                      font.bold: true
                    }
                  }
                }

                Button {
                  id: newBoxButton
                  anchors.right: parent.right
                  anchors.verticalCenter: parent.verticalCenter
                  text: "New box"
                  iconText: "n"
                  fontFamily: root.fontFamily
                  fontSize: Style.font.caption
                  foreground: root.selectedText
                  bordered: true
                  horizontalPadding: Style.space(10)
                  verticalPadding: Style.space(2)
                  onClicked: root.openCreate("agent")
                }
              }

              GridView {
                id: gridView
                width: parent.width
                height: Math.max(0, parent.height - gridHeader.height - Style.space(10))
                clip: true
                interactive: true
                boundsBehavior: Flickable.StopAtBounds
                cellWidth: Math.floor(width / root.columns())
                cellHeight: Style.space(158)
                model: root.cards
                currentIndex: root.selectedIndex
                onCountChanged: if (root.selectedIndex >= count) gridView.positionViewAtIndex(Math.max(0, count - 1), GridView.Contain)

                delegate: Item {
                  required property int index
                  required property var modelData
                  readonly property bool hasCursor: root.focusSection === "grid" && index === root.selectedIndex

                  width: gridView.cellWidth
                  height: gridView.cellHeight

                  Rectangle {
                    id: tile
                    anchors.fill: parent
                    anchors.rightMargin: Style.space(10)
                    anchors.bottomMargin: Style.space(10)
                    radius: Style.cornerRadius
                    color: hasCursor ? Util.alpha(root.foreground, 0.085) : Util.alpha(root.foreground, 0.035)
                    border.width: hasCursor ? Math.max(2, Style.space(2)) : 1
                    border.color: hasCursor ? root.selectedText : root.stroke
                    Behavior on color { ColorAnimation { duration: 120 } }

                    // soft accent wash in the top-left when selected
                    Rectangle {
                      visible: hasCursor
                      anchors.fill: parent
                      radius: tile.radius
                      opacity: 0.06
                      gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: root.selectedText }
                        GradientStop { position: 0.55; color: "transparent" }
                      }
                    }

                    MouseArea {
                      anchors.fill: parent
                      hoverEnabled: true
                      cursorShape: Qt.PointingHandCursor
                      onClicked: {
                        root.selectIndex(index)
                        keyCatcher.forceActiveFocus()
                      }
                      onDoubleClicked: {
                        root.selectIndex(index)
                        root.primaryAction()
                      }
                    }

                    Row {
                      anchors.fill: parent
                      anchors.topMargin: Style.space(16)
                      anchors.bottomMargin: Style.space(16)
                      anchors.leftMargin: Style.space(16)
                      anchors.rightMargin: Style.space(16)
                      spacing: Style.space(13)

                      // agent logo tile
                      Rectangle {
                        width: Style.space(48); height: width; radius: Style.space(12)
                        anchors.top: parent.top
                        color: Util.alpha(root.selectedText, 0.10)
                        border.width: 1
                        border.color: Util.alpha(root.selectedText, hasCursor ? 0.45 : 0.20)
                        Image {
                          anchors.fill: parent; anchors.margins: 7
                          source: root.iconSource(modelData.icon)
                          fillMode: Image.PreserveAspectFit
                          sourceSize.width: 72; sourceSize.height: 72
                          smooth: true
                        }
                      }

                      Column {
                        width: parent.width - Style.space(48) - Style.space(13)
                        spacing: Style.space(3)

                        Item {
                          width: parent.width
                          height: Style.space(24)
                          Text {
                            anchors.left: parent.left
                            anchors.right: statusPill.left
                            anchors.rightMargin: Style.space(8)
                            anchors.verticalCenter: parent.verticalCenter
                            text: String(modelData.name || "")
                            color: hasCursor ? root.selectedText : root.foreground
                            font.family: root.fontFamily
                            font.pixelSize: Math.round(Style.font.body * 1.08)
                            font.bold: true
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                          }
                          // status pill
                          Rectangle {
                            id: statusPill
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            height: Style.space(20)
                            radius: height / 2
                            width: statusRow.implicitWidth + Style.space(14)
                            color: Util.alpha(root.foreground, 0.045)
                            border.width: 1
                            border.color: Util.alpha(root.foreground, 0.13)
                            Row {
                              id: statusRow
                              anchors.centerIn: parent
                              spacing: 5
                              Rectangle {
                                width: 6; height: 6; radius: 3
                                anchors.verticalCenter: parent.verticalCenter
                                color: root.statusColor(modelData)
                                SequentialAnimation on opacity {
                                  running: modelData.status === "running"
                                  loops: Animation.Infinite
                                  NumberAnimation { to: 0.3; duration: 900; easing.type: Easing.InOutSine }
                                  NumberAnimation { to: 1.0; duration: 900; easing.type: Easing.InOutSine }
                                }
                              }
                              Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: root.statusLabel(modelData)
                                color: modelData.status === "running" && modelData.configured ? root.foreground : root.dim
                                font.family: root.fontFamily
                                font.pixelSize: Math.max(9, Style.font.caption - 1)
                              }
                            }
                          }
                        }

                        Text {
                          width: parent.width
                          text: String(modelData.tagline || "")
                          textFormat: Text.PlainText
                          color: root.dim
                          font.family: root.fontFamily
                          font.pixelSize: Style.font.caption
                          elide: Text.ElideRight
                        }

                        Rectangle {
                          height: Style.space(18)
                          width: cardKindText.implicitWidth + Style.space(14)
                          radius: height / 2
                          color: Util.alpha(root.kindColor(modelData), 0.10)
                          border.width: 1
                          border.color: Util.alpha(root.kindColor(modelData), 0.30)
                          Text {
                            id: cardKindText
                            anchors.centerIn: parent
                            text: root.badgeLabel(modelData)
                            color: root.kindColor(modelData)
                            font.family: root.fontFamily
                            font.pixelSize: Math.max(9, Style.font.caption - 1)
                            font.bold: true
                          }
                        }

                        Item { width: 1; height: Style.space(2) }

                        // bottom facts row
                        Row {
                          spacing: Style.space(10)
                          Text {
                            text: "root inside"
                            color: root.dim
                            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
                          }
                          Text {
                            text: "·"; color: root.dim; font.family: root.fontFamily; font.pixelSize: Style.font.caption
                          }
                          Text {
                            text: modelData.boxed ? (modelData.snapshots ? modelData.snapshots.length + (modelData.snapshots.length === 1 ? " checkpoint" : " checkpoints") : "0 checkpoints") : "sealed from host"
                            color: root.dim
                            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
                          }
                          Text {
                            visible: !!(modelData.boxed && modelData.id === "openclaw" && modelData.gateway)
                            text: "·"; color: root.dim; font.family: root.fontFamily; font.pixelSize: Style.font.caption
                          }
                          Text {
                            visible: !!(modelData.boxed && modelData.id === "openclaw" && modelData.gateway)
                            text: "gateway live"
                            color: root.accent
                            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
                          }
                        }
                      }
                    }

                  }
                }
              }

              Text {
                visible: root.cards.length === 0
                width: parent.width
                topPadding: Style.space(30)
                horizontalAlignment: Text.AlignHCenter
                text: "No boxes yet — press New box to create one."
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Style.font.body
              }
            }
          }

          // ---------- right: detail panel ----------
          BorderSurface {
            id: detailCard
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: root.detailWidth
            radius: Style.cornerRadius
            color: Util.alpha(root.foreground, 0.03)
            borderSpec: root.focusSection === "detail"
              ? Border.flat(root.selectedText, Math.max(1, Style.space(2)))
              : Border.flat(root.stroke, Math.max(1, Style.space(1)))
            padding: Style.space(14)

            MouseArea { anchors.fill: parent; onClicked: keyCatcher.forceActiveFocus() }

            Column {
              anchors.fill: parent
              anchors.topMargin: detailCard.contentTopInset
              anchors.rightMargin: detailCard.contentRightInset
              anchors.bottomMargin: detailCard.contentBottomInset
              anchors.leftMargin: detailCard.contentLeftInset
              spacing: Style.space(8)

              // ---- detail header
              Column {
                width: parent.width
                spacing: 2
                Row {
                  width: parent.width
                  spacing: Style.space(7)
                  Text {
                    id: detailName
                    width: parent.width - (detailHeadPill.visible ? detailHeadPill.width + Style.space(8) : 0)
                    text: root.detailTitle()
                    textFormat: Text.PlainText
                    color: root.foreground
                    font.family: root.fontFamily
                    font.pixelSize: Style.font.title
                    font.bold: true
                    elide: Text.ElideRight
                  }
                  Rectangle {
                    id: detailHeadPill
                    visible: root.currentAgent() !== null && root.currentAgent().newBox !== true
                    height: Style.space(20); radius: height / 2
                    width: dhRow.implicitWidth + Style.space(14)
                    color: Util.alpha(root.foreground, 0.045)
                    border.width: 1; border.color: Util.alpha(root.foreground, 0.13)
                    anchors.verticalCenter: parent.verticalCenter
                    Row {
                      id: dhRow
                      anchors.centerIn: parent
                      spacing: 5
                      Rectangle {
                        width: 6; height: 6; radius: 3
                        anchors.verticalCenter: parent.verticalCenter
                        color: root.currentAgent() ? root.statusColor(root.currentAgent()) : root.dim
                      }
                      Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.currentAgent() ? root.statusLabel(root.currentAgent()) : ""
                        color: root.dim
                        font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                      }
                    }
                  }
                }
                Text {
                  visible: root.currentAgent() !== null && root.currentAgent().newBox !== true && String(root.currentAgent().vendor || "") !== ""
                  text: root.currentAgent() ? String(root.currentAgent().vendor || "") + (root.currentAgent().status === "running" && root.currentAgent().mem_anon > 0 ? "  ·  " + root.fmtBytes(root.currentAgent().mem_anon) + " used" : "") : ""
                  color: root.dim
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.caption
                }
              }

              PanelSeparator { foreground: root.foreground; strength: 0.10 }

              Flickable {
                id: detailFlick
                width: parent.width
                height: parent.height - Style.space(52) - root.contentSpacing
                contentWidth: width
                contentHeight: detailCol.height
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                Column {
                  id: detailCol
                  width: detailFlick.width
                  spacing: Style.space(9)

                  // ---- placeholder (new box) card detail
                  Column {
                    visible: root.currentAgent() !== null && root.currentAgent().newBox === true
                    width: parent.width
                    spacing: Style.space(8)
                    Text {
                      width: parent.width
                      text: "Create a new box"
                      color: root.foreground
                      font.family: root.fontFamily; font.pixelSize: Style.font.body; font.bold: true
                    }
                    Text {
                      width: parent.width
                      text: "Pick what goes inside — Hako builds a dedicated Arch machine for it, sealed from your home, with a shared workspace and reversible checkpoints."
                      color: root.dim
                      font.family: root.fontFamily; font.pixelSize: Style.font.caption
                      wrapMode: Text.WordWrap
                    }
                    Column {
                      width: parent.width
                      spacing: Style.space(5)
                      topPadding: Style.space(2)
                      Text {
                        width: parent.width
                        text: "1   Agent box  ·  Hermes or OpenClaw in its own machine"
                        color: root.foreground; opacity: 0.86
                        font.family: root.fontFamily; font.pixelSize: Style.font.caption
                        wrapMode: Text.WordWrap
                      }
                      Text {
                        width: parent.width
                        text: "2   Empty box  ·  named Arch workbench with git, Node.js, Python, base-devel and yay"
                        color: root.foreground; opacity: 0.86
                        font.family: root.fontFamily; font.pixelSize: Style.font.caption
                        wrapMode: Text.WordWrap
                      }
                      Text {
                        width: parent.width
                        text: "3   Single app  ·  search Arch and Omarchy packages and get a badged launcher"
                        color: root.foreground; opacity: 0.86
                        font.family: root.fontFamily; font.pixelSize: Style.font.caption
                        wrapMode: Text.WordWrap
                      }
                    }
                    Text {
                      width: parent.width
                      text: "Press Enter or n to open the chooser."
                      color: root.dim
                      font.family: root.fontFamily; font.pixelSize: Style.font.caption
                    }
                  }

                  // ---- description
                  Text {
                    visible: root.currentAgent() !== null && root.currentAgent().newBox !== true
                    width: parent.width
                    text: root.currentAgent() ? String(root.currentAgent().description || root.currentAgent().tagline || "") : ""
                    color: root.foreground
                    opacity: 0.86
                    font.family: root.fontFamily
                    font.pixelSize: Style.font.caption
                    wrapMode: Text.WordWrap
                    textFormat: Text.PlainText
                    lineHeight: 1.15
                  }

                  // ---- facts
                  Column {
                    visible: root.currentAgent() !== null && root.currentAgent().newBox !== true && root.currentAgent().boxed === true
                    width: parent.width
                    spacing: Style.space(5)

                    Text {
                      text: "INSIDE THE BOX"
                      color: root.dim
                      font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                      font.bold: true; font.letterSpacing: 1.1
                      topPadding: Style.space(2)
                    }
                    FactRow {
                      label: "kind"
                      value: root.badgeLabel(root.currentAgent())
                      valueColor: root.kindColor(root.currentAgent())
                    }
                    FactRow {
                      label: "machine"
                      value: root.currentAgent() ? root.currentAgent().container + (root.currentAgent().ipv4 ? "  ·  " + root.currentAgent().ipv4 : "") : ""
                    }
                    FactRow {
                      label: "user"
                      value: "root (inside only)"
                    }
                    FactRow {
                      label: "workspace"
                      value: root.currentAgent() ? root.workspaceLabel(root.currentAgent()) : ""
                    }
                    FactRow {
                      visible: root.currentAgent() !== null && root.currentAgent().newBox !== true
                        && root.currentAgent().type !== "empty" && String(root.currentAgent().package || "") !== ""
                      label: "package"
                      value: root.currentAgent() ? String(root.currentAgent().package || "") : ""
                    }
                    FactRow {
                      visible: root.currentAgent() !== null && root.currentAgent().status === "running" && (root.currentAgent().mem_current || 0) > 0
                      label: "memory"
                      value: root.currentAgent() ? root.fmtBytes(root.currentAgent().mem_anon) + " used  ·  " + root.fmtBytes(root.currentAgent().mem_file) + " cache" : ""
                    }
                    FactRow {
                      visible: root.currentAgent() !== null && root.currentAgent().newBox !== true && root.currentAgent().type === "empty"
                      label: "tools"
                      value: "git · node · npm · python · base-devel · yay"
                    }
                    FactRow {
                      visible: root.currentAgent() !== null && root.currentAgent().id === "openclaw" && root.currentAgent().status === "running"
                      label: "gateway"
                      value: root.currentAgent() && root.currentAgent().gateway ? "● running on 127.0.0.1" : "○ stopped"
                      valueColor: root.currentAgent() && root.currentAgent().gateway ? root.accent : root.dim
                    }
                    FactRow {
                      visible: root.currentAgent() !== null && Array.isArray(root.currentAgent().snapshots) && root.currentAgent().snapshots.length > 0
                      label: "checkpoints"
                      value: (root.currentAgent() && Array.isArray(root.currentAgent().snapshots) && root.currentAgent().snapshots.length > 0)
                        ? root.currentAgent().snapshots.length + "  ·  latest " + root.fmtDate(root.currentAgent().snapshots[0].created) : ""
                    }

                    // isolation chips
                    Flow {
                      width: parent.width
                      topPadding: Style.space(4)
                      spacing: Style.space(5)
                      Repeater {
                        model: root.limitChips
                        delegate: Rectangle {
                          required property string modelData
                          height: Style.space(19); radius: height / 2
                          width: chipLabel.implicitWidth + Style.space(14)
                          color: Util.alpha(root.selectedText, 0.07)
                          border.width: 1; border.color: Util.alpha(root.selectedText, 0.22)
                          Text {
                            id: chipLabel
                            anchors.centerIn: parent
                            text: modelData
                            color: root.dim
                            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
                          }
                        }
                      }
                    }
                  }

                  // ---- actions
                  Column {
                    width: parent.width
                    spacing: Style.space(5)
                    topPadding: Style.space(3)

                    PanelSectionHeader {
                      visible: root.currentAgent() !== null
                      text: root.focusSection === "detail" ? "Actions · j/k + Enter" : "Actions · Tab to focus"
                      foreground: root.foreground
                      fontFamily: root.fontFamily
                      opacity: 0.9
                    }

                    Repeater {
                      model: root.currentActions
                      delegate: ActionRow {
                        required property var modelData
                        actionId: modelData.id
                        label: modelData.label
                        keyText: modelData.key || ""
                        sub: modelData.sub || ""
                        destructive: modelData.destructive === true
                        primary: modelData.primary === true
                        onTriggered: root.runAction(modelData.id)
                      }
                    }
                  }

                  // ---- checkpoints list
                  Column {
                    visible: root.currentAgent() !== null && root.currentAgent().newBox !== true &&
                             Array.isArray(root.currentAgent().snapshots) && root.currentAgent().snapshots.length > 0
                    width: parent.width
                    spacing: Style.space(4)
                    topPadding: Style.space(4)

                    Text {
                      text: "CHECKPOINTS"
                      color: root.dim
                      font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                      font.bold: true; font.letterSpacing: 1.1
                    }
                    Repeater {
                      model: root.currentAgent() && Array.isArray(root.currentAgent().snapshots) ? root.currentAgent().snapshots.slice(0, 4) : []
                      delegate: Rectangle {
                        required property var modelData
                        width: parent.width
                        height: Style.space(26)
                        radius: Style.space(6)
                        color: Util.alpha(root.foreground, 0.04)
                        Row {
                          anchors.fill: parent
                          anchors.leftMargin: Style.space(8)
                          anchors.rightMargin: Style.space(4)
                          spacing: Style.space(6)
                          Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - restoreBtn.width - delBtn.width - Style.space(16)
                            text: String(modelData.name) + "   " + root.fmtDate(modelData.created)
                            color: root.dim
                            elide: Text.ElideMiddle
                            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
                          }
                          Button {
                            id: restoreBtn
                            anchors.verticalCenter: parent.verticalCenter
                            text: "Restore"
                            fontFamily: root.fontFamily
                            fontSize: Math.max(9, Style.font.caption - 1)
                            horizontalPadding: Style.space(7)
                            verticalPadding: Style.space(2)
                            foreground: root.foreground
                            bordered: true
                            onClicked: root.restoreCheckpoint(root.currentAgent(), String(modelData.name))
                          }
                          Button {
                            id: delBtn
                            anchors.verticalCenter: parent.verticalCenter
                            text: "󰆴"
                            fontFamily: root.fontFamily
                            fontSize: Math.max(9, Style.font.caption - 1)
                            horizontalPadding: Style.space(7)
                            verticalPadding: Style.space(2)
                            foreground: root.urgentColor
                            bordered: true
                            onClicked: root.deleteCheckpoint(root.currentAgent(), String(modelData.name))
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }

        // -------- footer hint
        Text {
          width: parent.width
          text: root.systemReady
            ? (root.focusSection === "detail"
                ? "j/k choose action   Enter run   Esc/Tab back to boxes   ? help   q hide"
                : "←↑↓→ / hjkl move   Enter main action   Tab actions   b box   s setup   o open   t terminal   n new box   ? help   q hide")
            : "Enter set up Hako   r recheck   Esc close"
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
          elide: Text.ElideRight
        }
      }

      // -------- progress / result overlay
      Rectangle {
        visible: root.overlayOpen
        anchors.fill: parent
        anchors.margins: Style.space(10)
        radius: root.cornerRadius
        color: root.background
        border.width: 2
        border.color: root.job.success === false ? root.urgentColor : root.selectedText
        z: 10

        Column {
          anchors.fill: parent
          anchors.margins: Style.space(22)
          spacing: Style.space(10)

          Row {
            width: parent.width
            spacing: Style.space(10)
            Text {
              text: root.jobRunning
                ? ("Boxing " + (root.job.name || "agent") + "…")
                : (root.job.success === true ? "Boxed ✓" : "Could not finish")
              color: root.job.success === false ? root.urgentColor : root.foreground
              font.family: root.fontFamily
              font.pixelSize: Style.font.title
              font.bold: true
            }
            Item { width: parent.width - stateRight.width - Style.space(10); height: 1 }
            Text {
              id: stateRight
              text: root.jobRunning
                ? Math.floor((root.job.progress || 0) * 100) + "%  ·  " + root.elapsed + "s"
                : ((root.job.finished && root.job.started) ? Math.max(0, root.job.finished - root.job.started) + "s" : "")
              color: root.job.success === false ? root.urgentColor : root.selectedText
              font.family: root.fontFamily
              font.pixelSize: Style.font.body
              anchors.verticalCenter: parent.verticalCenter
            }
          }

          // progress track: solid fill for measured work + a continuously moving
          // highlight so container creation / first boot never looks frozen.
          Rectangle {
            id: progressTrack
            visible: root.jobRunning
            width: parent.width; height: Style.space(9); radius: height / 2
            color: Util.alpha(root.foreground, 0.10)
            border.width: 1; border.color: Util.alpha(root.foreground, 0.08)
            clip: true

            Rectangle {
              width: Math.max(0, Math.min(parent.width, parent.width * (root.job.progress || 0)))
              height: parent.height; radius: height / 2
              color: Util.alpha(root.selectedText, 0.46)
              Behavior on width { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }
            }
            Rectangle {
              id: progressRunner
              width: Math.max(Style.space(92), progressTrack.width * 0.32)
              height: parent.height; radius: height / 2
              x: -width
              gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "transparent" }
                GradientStop { position: 0.5; color: root.selectedText }
                GradientStop { position: 1.0; color: "transparent" }
              }
              SequentialAnimation on x {
                running: root.jobRunning
                loops: Animation.Infinite
                NumberAnimation {
                  from: -progressRunner.width
                  to: progressTrack.width
                  duration: 1250
                  easing.type: Easing.InOutSine
                }
              }
            }
          }

          Text {
            visible: !root.jobRunning && String(root.job.message || "") !== ""
            width: parent.width
            text: String(root.job.message || "")
            color: root.job.success === false ? root.urgentColor : root.foreground
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            wrapMode: Text.WordWrap
          }

          Column {
            visible: root.jobRunning
            width: parent.width
            spacing: Style.space(5)
            Repeater {
              model: root.jobSteps
              delegate: Row {
                required property var modelData
                width: parent.width
                spacing: Style.space(9)
                Text {
                  text: modelData.state === "done" ? "󰄬" : (modelData.state === "active" ? "󰔟" : (modelData.state === "failed" ? "󰅚" : "󰄱"))
                  color: modelData.state === "done" ? root.selectedText
                    : (modelData.state === "failed" ? root.urgentColor : (modelData.state === "active" ? root.selectedText : root.dim))
                  font.family: root.fontFamily; font.pixelSize: Style.font.body
                  anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                  width: parent.width - Style.space(28)
                  text: modelData.name
                  color: modelData.state === "active" ? root.selectedText : root.foreground
                  opacity: modelData.state === "pending" ? 0.5 : 1
                  font.family: root.fontFamily; font.pixelSize: Style.font.body
                  font.bold: modelData.state === "active"
                  elide: Text.ElideRight
                  anchors.verticalCenter: parent.verticalCenter
                }
              }
            }
          }

          Text {
            visible: root.jobRunning && String(root.job.detail || "") !== ""
            width: parent.width
            text: String(root.job.detail || "")
            color: root.foreground; opacity: 0.6
            elide: Text.ElideRight
            font.family: "monospace"; font.pixelSize: Style.font.caption
          }

          Rectangle {
            visible: root.showLog && root.overlayOpen
            width: parent.width
            height: Math.max(Style.space(120), parent.height - (root.jobRunning ? root.jobSteps.length * Style.space(26) : 0) - Style.space(140))
            radius: Style.space(8)
            color: Util.alpha(root.foreground, 0.055)
            border.width: 1; border.color: root.stroke
            Flickable {
              id: logFlick
              anchors.fill: parent; anchors.margins: Style.space(10)
              contentWidth: width; contentHeight: logLabel.implicitHeight; clip: true
              boundsBehavior: Flickable.StopAtBounds
              onContentHeightChanged: contentY = Math.max(0, contentHeight - height)
              Text {
                id: logLabel
                width: logFlick.width
                text: root.logText === "" ? "Waiting for output…" : root.logText
                color: root.logText === "" ? root.dim : root.foreground
                wrapMode: Text.WrapAnywhere
                font.family: "monospace"; font.pixelSize: Style.font.caption
              }
            }
          }

          Text {
            text: root.jobRunning
              ? (root.showLog ? "Working…   [d] hide log   [q] background" : "Working…   [d] show log   [q] background")
              : "[" + (root.job.success === true ? "Enter" : "Enter") + "] close   [" + (root.showLog ? "d" : "d") + "] " + (root.showLog ? "hide" : "show") + " log   [c] copy log"
            color: root.job.success === false ? root.urgentColor : root.foreground
            opacity: 0.82
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
          }
        }
      }

      // -------- create box dialog: agent box / empty box / single app
      Rectangle {
        visible: root.createOpen
        anchors.fill: parent
        anchors.margins: Style.space(10)
        radius: root.cornerRadius
        color: root.background
        border.width: 2
        border.color: root.selectedText
        z: 20

        MouseArea { anchors.fill: parent; onClicked: {} }

        Column {
          anchors.centerIn: parent
          width: Math.min(parent.width - Style.space(56), Style.space(620))
          spacing: Style.space(11)

          // header
          Row {
            width: parent.width
            spacing: Style.space(11)
            Item {
              width: Style.space(46); height: width
              anchors.verticalCenter: parent.verticalCenter
              Image {
                anchors.fill: parent
                source: String(Qt.resolvedUrl("assets/badge.png"))
                fillMode: Image.PreserveAspectFit
                sourceSize.width: 92; sourceSize.height: 92
                smooth: true
              }
            }
            Column {
              anchors.verticalCenter: parent.verticalCenter
              spacing: 1
              Text {
                text: "Create a new box"
                color: root.foreground
                font.family: root.fontFamily; font.pixelSize: Style.font.title; font.bold: true
              }
              Text {
                text: "Pick what goes inside — Hako builds a dedicated Arch machine, sealed from your home."
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Style.font.caption
              }
            }
          }

          // three ways to create a box
          Row {
            width: parent.width
            spacing: Style.space(8)
            Repeater {
              model: [
                { mode: "agent", num: "1", title: "Agent box", sub: "Hermes or OpenClaw" },
                { mode: "empty", num: "2", title: "Empty box", sub: "Named clean workbench" },
                { mode: "app", num: "3", title: "Single app", sub: "One GUI or terminal package" }
              ]
              delegate: Rectangle {
                required property var modelData
                readonly property bool active: root.createMode === modelData.mode
                width: (parent.width - Style.space(16)) / 3
                height: Style.space(60)
                radius: Style.space(10)
                color: active ? Util.alpha(root.selectedText, 0.14)
                  : (tabHover.hovered ? Util.alpha(root.foreground, 0.06) : Util.alpha(root.foreground, 0.028))
                border.width: active ? Math.max(2, Style.space(1)) : 1
                border.color: active ? root.selectedText : root.stroke
                Behavior on color { ColorAnimation { duration: 100 } }

                HoverHandler { id: tabHover }
                MouseArea {
                  anchors.fill: parent
                  cursorShape: Qt.PointingHandCursor
                  onClicked: root.setCreateMode(modelData.mode)
                }
                Column {
                  anchors.left: parent.left; anchors.right: parent.right
                  anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(8)
                  anchors.verticalCenter: parent.verticalCenter
                  spacing: 2
                  Row {
                    spacing: Style.space(6)
                    Rectangle {
                      width: Style.space(18); height: width; radius: width / 2
                      anchors.verticalCenter: parent.verticalCenter
                      color: active ? root.selectedText : Util.alpha(root.foreground, 0.09)
                      Text {
                        anchors.centerIn: parent
                        text: modelData.num
                        color: active ? root.background : root.dim
                        font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1); font.bold: true
                      }
                    }
                    Text {
                      anchors.verticalCenter: parent.verticalCenter
                      text: modelData.title
                      color: active ? root.selectedText : root.foreground
                      font.family: root.fontFamily; font.pixelSize: Style.font.body; font.bold: true
                      elide: Text.ElideRight
                    }
                  }
                  Text {
                    width: parent.width
                    text: modelData.sub
                    color: root.dim
                    font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                    elide: Text.ElideRight
                  }
                }
              }
            }
          }

          PanelSeparator { foreground: root.foreground; strength: 0.10 }

          // -------- 1) agent box
          Column {
            visible: root.createMode === "agent"
            width: parent.width
            spacing: Style.space(8)

            Text {
              width: parent.width
              text: "Choose an agent to box. Each gets its own Arch machine, settings and memory — only ~/Agents/<agent> is shared as /workspace."
              color: root.dim
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }

            Repeater {
              model: root.agentChoices
              delegate: Rectangle {
                id: agentRow
                required property var modelData
                required property int index
                readonly property bool boxed: modelData.boxed === true
                readonly property bool picked: root.createAgentSel === index && !boxed
                width: parent.width
                height: Style.space(64)
                radius: Style.space(10)
                color: picked ? Util.alpha(root.selectedText, 0.12)
                  : (agentHover.hovered && !boxed ? Util.alpha(root.foreground, 0.055) : Util.alpha(root.foreground, 0.028))
                border.width: picked ? Math.max(2, Style.space(1)) : 1
                border.color: picked ? Util.alpha(root.selectedText, 0.65) : root.stroke
                opacity: boxed ? 0.62 : 1.0

                MouseArea {
                  anchors.fill: parent
                  acceptedButtons: Qt.LeftButton
                  cursorShape: agentRow.boxed ? Qt.ArrowCursor : Qt.PointingHandCursor
                  onClicked: {
                    if (agentRow.boxed) return
                    root.createAgentSel = agentRow.index
                    root.createAgentError = ""
                    keyCatcher.forceActiveFocus()
                  }
                  onDoubleClicked: {
                    if (agentRow.boxed) return
                    root.createAgentSel = agentRow.index
                    root.installAgent(String(agentRow.modelData.id), false)
                  }
                }
                Row {
                  anchors.fill: parent
                  anchors.leftMargin: Style.space(11); anchors.rightMargin: Style.space(11)
                  spacing: Style.space(10)
                  Rectangle {
                    width: Style.space(40); height: width; radius: Style.space(10)
                    anchors.verticalCenter: parent.verticalCenter
                    color: Util.alpha(root.selectedText, 0.10)
                    border.width: 1; border.color: Util.alpha(root.selectedText, agentRow.picked ? 0.45 : 0.18)
                    Image {
                      anchors.fill: parent; anchors.margins: Style.space(5)
                      source: root.iconSource(agentRow.modelData.icon)
                      fillMode: Image.PreserveAspectFit
                      sourceSize.width: 80; sourceSize.height: 80
                      smooth: true
                    }
                  }
                  Column {
                    width: parent.width - Style.space(40) - boxAgentBtn.width - Style.space(30)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 1
                    Text {
                      width: parent.width
                      text: String(agentRow.modelData.name || "")
                      color: agentRow.picked ? root.selectedText : root.foreground
                      font.family: root.fontFamily; font.pixelSize: Math.round(Style.font.body * 1.04); font.bold: true
                      textFormat: Text.PlainText
                      elide: Text.ElideRight
                    }
                    Text {
                      width: parent.width
                      text: String(agentRow.modelData.tagline || agentRow.modelData.vendor || "")
                      textFormat: Text.PlainText
                      color: root.dim
                      font.family: root.fontFamily; font.pixelSize: Style.font.caption
                      elide: Text.ElideRight
                    }
                  }
                  Button {
                    id: boxAgentBtn
                    anchors.verticalCenter: parent.verticalCenter
                    text: agentRow.boxed ? "Already boxed" : ("Box " + String(agentRow.modelData.name || "agent"))
                    fontFamily: root.fontFamily; fontSize: Style.font.caption
                    foreground: agentRow.boxed ? root.dim : root.selectedText
                    bordered: true; selected: agentRow.picked && !agentRow.boxed
                    onClicked: {
                      root.createAgentSel = agentRow.index
                      root.installAgent(String(agentRow.modelData.id), false)
                    }
                  }
                }
                HoverHandler { id: agentHover; enabled: !agentRow.boxed }
              }
            }

            Text {
              visible: !root.hasBoxableAgent
              width: parent.width
              text: "Hermes and OpenClaw already have boxes — choose Empty box or Single app for something new."
              color: root.dim
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
            Text {
              visible: root.createAgentError !== ""
              width: parent.width
              text: root.createAgentError
              color: root.urgentColor
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
          }

          // -------- 2) empty box
          Column {
            visible: root.createMode === "empty"
            width: parent.width
            spacing: Style.space(9)

            Text {
              width: parent.width
              text: "A clean Arch workbench with no agent — name it, and Hako builds a machine with git, Node.js, npm, Python, pip, base-devel, yay, OpenSSH and ripgrep. It opens straight into a root terminal at /workspace; checkpoints undo mistakes."
              color: root.dim
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
            TextField {
              id: emptyField
              width: parent.width
              foreground: root.foreground
              placeholderText: "Box name (e.g. scratch, tool-test, build-env)"
              font.pixelSize: Style.font.body
              text: root.emptyName
              hasCursor: true
              onTextEdited: { root.emptyName = text; root.emptyError = "" }
              Keys.onLeftPressed: function(event) { root.fieldArrowNav(emptyField, -1, event) }
              Keys.onRightPressed: function(event) { root.fieldArrowNav(emptyField, 1, event) }
              Keys.onEscapePressed: function(event) { root.closeCreate(); event.accepted = true }
              Keys.onReturnPressed: function(event) { root.submitEmpty(); event.accepted = true }
              Keys.onTabPressed: function(event) { root.cycleCreateMode(1); event.accepted = true }
              Keys.onBacktabPressed: function(event) { root.cycleCreateMode(-1); event.accepted = true }
            }
            Text {
              width: parent.width
              text: root.emptyPreview()
              color: root.dim
              font.family: "monospace"
              font.pixelSize: Math.max(9, Style.font.caption - 1)
              elide: Text.ElideRight
            }
            Text {
              visible: root.emptyError !== ""
              width: parent.width
              text: root.emptyError
              color: root.urgentColor
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
          }

          // -------- 3) single app (package search)
          Column {
            visible: root.createMode === "app"
            width: parent.width
            spacing: Style.space(9)

            Text {
              width: parent.width
              text: "Search Arch and Omarchy packages by name or description. Hako builds a dedicated Arch machine, installs just that one package and adds a badged launcher — GUI apps open on your desktop through the box's Wayland/X11 proxy."
              color: root.dim
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
            TextField {
              id: addField
              width: parent.width
              foreground: root.foreground
              placeholderText: "Search packages… (e.g. btop, browser, editor)"
              font.pixelSize: Style.font.body
              text: root.addPackage
              hasCursor: true
              onTextEdited: { root.addPackage = text; root.schedulePackageSearch() }
              Keys.onLeftPressed: function(event) { root.fieldArrowNav(addField, -1, event) }
              Keys.onRightPressed: function(event) { root.fieldArrowNav(addField, 1, event) }
              Keys.onEscapePressed: function(event) { root.closeCreate(); event.accepted = true }
              Keys.onUpPressed: function(event) {
                if (root.pkgResults.length > 0) { root.movePkgSel(-1); event.accepted = true }
              }
              Keys.onDownPressed: function(event) {
                if (root.pkgResults.length > 0) { root.movePkgSel(1); event.accepted = true }
              }
              Keys.onTabPressed: function(event) {
                if (root.pkgResults.length > 0 && root.pkgSel >= 0) root.pickSuggestion(root.pkgSel, false)
                else addCmdField.forceActiveFocus()
                event.accepted = true
              }
              Keys.onReturnPressed: function(event) { root.submitAdd(); event.accepted = true }
            }

            // package search results (debounced, keyboard + mouse)
            Rectangle {
              visible: root.addSuggestOpen
              width: parent.width
              height: visible ? sugCol.implicitHeight + Style.space(10) : 0
              radius: Style.space(10)
              color: Util.alpha(root.foreground, 0.035)
              border.width: 1
              border.color: root.stroke
              clip: true

              Column {
                id: sugCol
                x: Style.space(6)
                y: Style.space(5)
                width: parent.width - Style.space(12)
                spacing: 2

                Text {
                  visible: root.pkgSearching && root.pkgResults.length === 0
                  width: parent.width
                  leftPadding: Style.space(6)
                  topPadding: Style.space(5)
                  bottomPadding: Style.space(5)
                  text: "Searching packages…"
                  color: root.dim
                  font.family: root.fontFamily; font.pixelSize: Style.font.caption
                }
                Text {
                  visible: !root.pkgSearching && root.pkgSearchError !== "" && root.pkgResults.length === 0
                  width: parent.width
                  leftPadding: Style.space(6)
                  topPadding: Style.space(5)
                  bottomPadding: Style.space(5)
                  text: root.pkgSearchError
                  color: root.urgentColor
                  font.family: root.fontFamily; font.pixelSize: Style.font.caption
                  wrapMode: Text.WordWrap
                }
                Text {
                  visible: !root.pkgSearching && root.pkgSearchError === "" && root.pkgResults.length === 0
                  width: parent.width
                  leftPadding: Style.space(6)
                  topPadding: Style.space(5)
                  bottomPadding: Style.space(5)
                  text: "No package found — try another word, or press Enter to try this exact name."
                  color: root.dim
                  font.family: root.fontFamily; font.pixelSize: Style.font.caption
                  wrapMode: Text.WordWrap
                }
                Repeater {
                  model: root.pkgResults
                  delegate: Rectangle {
                    id: sugRow
                    required property var modelData
                    required property int index
                    readonly property bool picked: root.pkgSel === index
                    width: sugCol.width
                    height: Style.space(42)
                    radius: Style.space(7)
                    color: picked ? Util.alpha(root.selectedText, 0.16)
                      : (sugHover.hovered ? Util.alpha(root.foreground, 0.05) : "transparent")
                    border.width: picked ? 1 : 0
                    border.color: Util.alpha(root.selectedText, 0.45)

                    Column {
                      anchors.fill: parent
                      anchors.leftMargin: Style.space(9)
                      anchors.rightMargin: Style.space(9)
                      anchors.topMargin: Style.space(4)
                      spacing: 0
                      Row {
                        width: parent.width
                        spacing: Style.space(7)
                        Text {
                          text: String(sugRow.modelData.name || "")
                          color: sugRow.picked ? root.selectedText : root.foreground
                          font.family: "monospace"
                          font.pixelSize: Style.font.caption
                          font.bold: true
                          elide: Text.ElideRight
                          width: Math.min(implicitWidth, parent.width - sugMeta.implicitWidth - Style.space(8))
                        }
                        Text {
                          id: sugMeta
                          text: String(sugRow.modelData.repo || "") + "  " + String(sugRow.modelData.version || "")
                            + (sugRow.modelData.installed ? "  · installed" : "")
                          color: root.dim
                          font.family: root.fontFamily
                          font.pixelSize: Math.max(9, Style.font.caption - 1)
                          elide: Text.ElideRight
                          anchors.verticalCenter: parent.verticalCenter
                        }
                      }
                      Text {
                        width: parent.width
                        text: String(sugRow.modelData.description || "")
                        color: root.dim
                        font.family: root.fontFamily
                        font.pixelSize: Math.max(9, Style.font.caption - 2)
                        elide: Text.ElideRight
                      }
                    }

                    HoverHandler { id: sugHover }
                    MouseArea {
                      anchors.fill: parent
                      acceptedButtons: Qt.LeftButton
                      cursorShape: Qt.PointingHandCursor
                      onClicked: root.chooseSuggestion(sugRow.index)
                      onDoubleClicked: { root.chooseSuggestion(sugRow.index); root.submitAdd() }
                    }
                  }
                }
              }
            }

            TextField {
              id: addCmdField
              width: parent.width
              foreground: root.foreground
              placeholderText: "Launch command override (optional)"
              font.pixelSize: Style.font.caption
              text: root.addCommand
              hasCursor: false
              onTextEdited: root.addCommand = text
              Keys.onLeftPressed: function(event) { root.fieldArrowNav(addCmdField, -1, event) }
              Keys.onRightPressed: function(event) { root.fieldArrowNav(addCmdField, 1, event) }
              Keys.onEscapePressed: function(event) { root.closeCreate(); event.accepted = true }
              Keys.onTabPressed: function(event) { addField.forceActiveFocus(); event.accepted = true }
              Keys.onReturnPressed: function(event) { root.submitAdd(); event.accepted = true }
            }
            Text {
              visible: root.addError !== ""
              width: parent.width
              text: root.addError
              color: root.urgentColor
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
          }

          // footer: keyboard hint + cancel / primary action
          Item {
            width: parent.width
            height: Math.max(createButtons.height, Style.space(26))

            Text {
              anchors.left: parent.left
              anchors.right: createButtons.left
              anchors.rightMargin: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              text: root.createMode === "agent"
                ? "↑↓ pick agent   ←→ tabs   Enter box   Esc cancel"
                : (root.createMode === "empty"
                  ? (root.emptyError !== "" ? "Enter retry   ←→ tabs   Esc cancel" : "Enter create   ←→ tabs   Esc cancel")
                  : (root.addSuggestOpen && root.pkgResults.length > 0
                    ? "↑↓ choose   ←→ tabs   Tab fill   Enter box app"
                    : "Type to search   ←→ tabs   Tab command   Enter box app   Esc cancel"))
              color: root.dim
              font.family: root.fontFamily
              font.pixelSize: Math.max(9, Style.font.caption - 1)
              elide: Text.ElideRight
            }
            Row {
              id: createButtons
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(8)
              Button {
                text: "Cancel"
                iconText: "Esc"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.foreground; bordered: true
                onClicked: root.closeCreate()
              }
              Button {
                text: root.createMode === "agent"
                  ? (root.selectedCreateAgent()
                    ? ("Box " + String(root.selectedCreateAgent().name || "agent"))
                    : "Box agent")
                  : (root.createMode === "empty" ? "Create empty box" : "Box app")
                iconText: "Enter"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.hasBoxableAgent || root.createMode !== "agent" ? root.selectedText : root.dim
                bordered: true
                selected: root.createMode !== "agent" || root.hasBoxableAgent
                enabled: root.createMode !== "agent" || root.hasBoxableAgent
                onClicked: root.submitCreate()
              }
            }
          }
        }
      }

      // -------- working overlay
      Rectangle {
        visible: root.working !== ""
        anchors.fill: parent
        anchors.margins: Style.space(10)
        radius: root.cornerRadius
        color: Util.alpha(root.background, 0.86)
        z: 25
        Column {
          anchors.centerIn: parent
          spacing: Style.space(10)
          Image {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Style.space(46); height: width
            fillMode: Image.PreserveAspectFit
            sourceSize.width: 92; sourceSize.height: 92
            smooth: true
            source: String(Qt.resolvedUrl("assets/badge.png"))
          }
          Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.working
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
          }
        }
      }

      // -------- help overlay
      Rectangle {
        visible: root.helpOpen
        anchors.fill: parent
        anchors.margins: Style.space(10)
        radius: root.cornerRadius
        color: root.background
        border.width: 1; border.color: root.selectedText
        z: 30
        MouseArea { anchors.fill: parent; onClicked: root.helpOpen = false }
        Column {
          anchors.fill: parent
          anchors.margins: Style.space(24)
          spacing: Style.space(8)

          Text {
            text: "Hako — keys & idea"
            color: root.foreground
            font.family: root.fontFamily; font.pixelSize: Style.font.title; font.bold: true
          }
          Text {
            width: parent.width
            text: "Every agent gets its own full Arch Linux machine inside Incus. The agent is root inside its box; only ~/Agents/<agent> is shared as /workspace, and the host home stays sealed. Incus snapshots make mistakes reversible. Press n on New box to choose an Agent box (Hermes or OpenClaw), a named Empty box (git, Node, Python, base-devel, yay) or Single app (one GUI or terminal package)."
            color: root.dim
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          Flickable {
            width: parent.width
            height: parent.height - Style.space(120)
            contentWidth: width; contentHeight: helpGrid.height; clip: true
            Flow {
              id: helpGrid
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: [
                  { key: "← ↑ ↓ →  h j k l", name: "Move between boxes / actions" },
                  { key: "Tab", name: "Switch boxes ↔ actions" },
                  { key: "Enter", name: "Run main action / run focused action" },
                  { key: "Esc", name: "Back, then close" },
                  { key: "q", name: "Hide (keep state)" },
                  { key: "r  F5", name: "Refresh boxes" },
                  { key: "?", name: "This help" },
                  { key: "n", name: "New box: agent, empty box, or single app" },
                  { key: "a", name: "New box → Single app package search" },
                  { key: ",", name: "Settings: profile resource limits" },
                  { key: "m", name: "Edit selected box name & info" },
                  { key: "b", name: "Box the selected agent (install)" },
                  { key: "s", name: "Run setup wizard in the box" },
                  { key: "o", name: "Open the agent (TUI / dashboard / app)" },
                  { key: "i", name: "Copy host agent settings & keys into box" },
                  { key: "t", name: "Open box terminal (root)" },
                  { key: "w", name: "Open workspace folder on host" },
                  { key: "e", name: "Change selected box icon" },
                  { key: "g", name: "Start / stop OpenClaw gateway" },
                  { key: "c", name: "Checkpoint now (Incus snapshot)" },
                  { key: "R", name: "Restore last checkpoint" },
                  { key: "d", name: "Remove box (keeps workspace)" },
                  { key: "d  c", name: "Job overlay: toggle log / copy log" }
                ]
                delegate: Row {
                  required property var modelData
                  width: Style.space(330)
                  spacing: Style.space(8)
                  Rectangle {
                    height: Style.space(20)
                    width: Math.max(Style.space(30), hk.implicitWidth + Style.space(12))
                    radius: Style.space(5)
                    color: Util.alpha(root.foreground, 0.07)
                    Text {
                      id: hk
                      anchors.centerIn: parent
                      text: modelData.key
                      color: root.selectedText
                      font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1); font.bold: true
                    }
                  }
                  Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: modelData.name
                    color: root.foreground
                    font.family: root.fontFamily; font.pixelSize: Style.font.caption
                  }
                }
              }
            }
          }
          Text {
            text: "Esc or ? to close"
            color: root.selectedText
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
          }
        }
      }

      // -------- change icon dialog
      Rectangle {
        visible: root.iconOpen
        anchors.fill: parent
        anchors.margins: Style.space(10)
        radius: root.cornerRadius
        color: root.background
        border.width: 2
        border.color: root.selectedText
        z: 35

        MouseArea { anchors.fill: parent; onClicked: {} }

        Column {
          anchors.centerIn: parent
          width: Math.min(parent.width - Style.space(56), Style.space(560))
          spacing: Style.space(10)

          Row {
            width: parent.width
            spacing: Style.space(11)
            Rectangle {
              width: Style.space(40); height: width
              radius: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              color: Util.alpha(root.selectedText, 0.14)
              border.width: 1
              border.color: Util.alpha(root.selectedText, 0.35)
              Image {
                anchors.fill: parent
                anchors.margins: Style.space(6)
                source: root.iconSource(root.iconPreview)
                fillMode: Image.PreserveAspectFit
                sourceSize.width: 80; sourceSize.height: 80
                smooth: true
              }
            }
            Column {
              anchors.verticalCenter: parent.verticalCenter
              spacing: 1
              Text {
                text: "Change icon"
                color: root.foreground
                font.family: root.fontFamily; font.pixelSize: Style.font.title; font.bold: true
              }
              Text {
                text: root.iconBoxName
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Style.font.caption
              }
            }
          }

          Text {
            width: parent.width
            text: "Choose an image from this PC, or paste a full image link or website URL. For a website Hako tries its apple-touch-icon, /apple-touch-icon.png, icon links and favicon automatically."
            color: root.dim
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          Text {
            width: parent.width
            textFormat: Text.StyledText
            text: "Find icons at <a href=\"https://dashboardicons.com/\">dashboardicons.com</a> — copy a PNG or SVG link and paste it below."
            color: root.dim
            linkColor: root.selectedText
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
            onLinkActivated: function(url) {
              if (url === "https://dashboardicons.com/") Qt.openUrlExternally(url)
            }
          }

          TextField {
            id: iconField
            width: parent.width
            foreground: root.foreground
            placeholderText: "https://notion.so or https://.../icon.png"
            font.pixelSize: Style.font.body
            text: root.iconUrl
            hasCursor: true
            enabled: root.iconBusy === ""
            onTextEdited: { root.iconUrl = text; root.iconError = "" }
            Keys.onEscapePressed: function(event) { root.closeIconDialog(); event.accepted = true }
            Keys.onReturnPressed: function(event) { root.submitIconUrl(); event.accepted = true }
          }

          Text {
            width: parent.width
            text: "PNG, SVG, JPG or WebP · max 4 MB · e.g. https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/notion.png"
            color: root.dim
            font.family: root.fontFamily
            font.pixelSize: Math.max(9, Style.font.caption - 1)
            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
          }

          Text {
            visible: root.iconBusy !== ""
            width: parent.width
            text: root.iconBusy
            color: root.selectedText
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
          }

          Text {
            visible: root.iconError !== ""
            width: parent.width
            text: root.iconError
            color: root.urgentColor
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          Item {
            width: parent.width
            height: Style.space(32)

            Button {
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              text: "Choose image file…"
              fontFamily: root.fontFamily; fontSize: Style.font.caption
              foreground: root.foreground; bordered: true
              enabled: root.iconBusy === ""
              onClicked: root.pickIconFile()
            }

            Row {
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(8)

              Button {
                visible: root.iconHasCustom
                text: "Reset to default"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.foreground; bordered: true
                enabled: root.iconBusy === ""
                onClicked: root.resetIconFromDialog()
              }
              Button {
                text: "Cancel"
                iconText: "Esc"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.foreground; bordered: true
                onClicked: root.closeIconDialog()
              }
              Button {
                text: root.iconBusy === "Fetching icon…" ? "Fetching…" : "Fetch icon"
                iconText: "Enter"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.selectedText; bordered: true
                selected: root.iconUrl.trim() !== ""
                enabled: root.iconBusy === "" && root.iconUrl.trim() !== ""
                onClicked: root.submitIconUrl()
              }
            }
          }
        }
      }

      // -------- edit box info dialog
      Rectangle {
        visible: root.infoOpen
        anchors.fill: parent
        anchors.margins: Style.space(10)
        radius: root.cornerRadius
        color: root.background
        border.width: 2
        border.color: root.selectedText
        z: 35

        MouseArea { anchors.fill: parent; onClicked: {} }

        Column {
          anchors.centerIn: parent
          width: Math.min(parent.width - Style.space(56), Style.space(560))
          spacing: Style.space(10)

          Row {
            width: parent.width
            spacing: Style.space(11)
            Rectangle {
              width: Style.space(40); height: width
              radius: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              color: Util.alpha(root.selectedText, 0.14)
              border.width: 1
              border.color: Util.alpha(root.selectedText, 0.35)
              Image {
                anchors.fill: parent
                anchors.margins: Style.space(6)
                source: String(Qt.resolvedUrl("assets/badge.png"))
                fillMode: Image.PreserveAspectFit
                sourceSize.width: 80; sourceSize.height: 80
                smooth: true
              }
            }
            Column {
              anchors.verticalCenter: parent.verticalCenter
              spacing: 1
              Text {
                text: "Edit box info"
                color: root.foreground
                font.family: root.fontFamily; font.pixelSize: Style.font.title; font.bold: true
              }
              Text {
                text: "Rename & notes"
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Style.font.caption
              }
            }
          }

          Text {
            width: parent.width
            text: "Rename this box and add your own tagline or notes. The container and workspace folder keep their internal names."
            color: root.dim
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          TextField {
            id: infoNameField
            width: parent.width
            foreground: root.foreground
            placeholderText: "Box name"
            font.pixelSize: Style.font.body
            text: root.infoName
            hasCursor: true
            enabled: root.infoBusy === ""
            onTextEdited: { root.infoName = text; root.infoError = "" }
            Keys.onEscapePressed: function(event) { root.closeInfoDialog(); event.accepted = true }
            Keys.onReturnPressed: function(event) { root.submitInfo(); event.accepted = true }
          }

          TextField {
            id: infoTaglineField
            width: parent.width
            foreground: root.foreground
            placeholderText: "Tagline (optional)"
            font.pixelSize: Style.font.body
            text: root.infoTagline
            hasCursor: false
            enabled: root.infoBusy === ""
            onTextEdited: { root.infoTagline = text; root.infoError = "" }
            Keys.onEscapePressed: function(event) { root.closeInfoDialog(); event.accepted = true }
            Keys.onReturnPressed: function(event) { root.submitInfo(); event.accepted = true }
          }

          Text {
            width: parent.width
            text: "Description / notes (optional)"
            color: root.dim
            font.family: root.fontFamily
            font.pixelSize: Math.max(9, Style.font.caption - 1)
          }

          Rectangle {
            width: parent.width
            height: Style.space(96)
            radius: root.cornerRadius
            color: Util.alpha(root.foreground, infoDescriptionField.activeFocus ? 0.06 : 0.035)
            border.width: infoDescriptionField.activeFocus ? Math.max(2, Style.space(1)) : 1
            border.color: infoDescriptionField.activeFocus ? root.selectedText : root.stroke
            TextEdit {
              id: infoDescriptionField
              anchors.fill: parent
              anchors.margins: Style.space(8)
              clip: true
              activeFocusOnTab: true
              color: root.foreground
              selectByMouse: true
              selectionColor: Util.alpha(root.selectedText, 0.35)
              selectedTextColor: root.foreground
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: TextEdit.Wrap
              text: root.infoDescription
              enabled: root.infoBusy === ""
              onTextChanged: if (root.infoOpen) { root.infoDescription = text; root.infoError = "" }
              Keys.onEscapePressed: function(event) { root.closeInfoDialog(); event.accepted = true }
              Keys.onPressed: function(event) {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                    && (event.modifiers & Qt.ControlModifier)) {
                  root.submitInfo(); event.accepted = true
                }
              }
            }
            Text {
              anchors.left: parent.left; anchors.leftMargin: Style.space(10)
              anchors.top: parent.top; anchors.topMargin: Style.space(8)
              visible: root.infoDescription === ""
              enabled: false
              text: "Add notes about what this box is for…"
              color: root.dim
              font.family: root.fontFamily; font.pixelSize: Style.font.caption
            }
          }

          TextField {
            id: infoCommandField
            visible: root.infoCanCommand
            width: parent.width
            foreground: root.foreground
            placeholderText: "Launch command inside the box"
            font.pixelSize: Style.font.caption
            text: root.infoCommand
            hasCursor: false
            enabled: root.infoBusy === ""
            onTextEdited: { root.infoCommand = text; root.infoError = "" }
            Keys.onEscapePressed: function(event) { root.closeInfoDialog(); event.accepted = true }
            Keys.onReturnPressed: function(event) { root.submitInfo(); event.accepted = true }
          }

          Text {
            visible: root.infoBusy !== ""
            width: parent.width
            text: root.infoBusy
            color: root.selectedText
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
          }

          Text {
            visible: root.infoError !== ""
            width: parent.width
            text: root.infoError
            color: root.urgentColor
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          Item {
            width: parent.width
            height: Style.space(32)
            Text {
              anchors.left: parent.left
              anchors.right: infoButtons.left
              anchors.rightMargin: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              text: root.infoCanCommand ? "Enter save · Ctrl+Enter in notes · Esc cancel" : "Enter save · Esc cancel"
              color: root.dim
              font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
              elide: Text.ElideRight
            }
            Row {
              id: infoButtons
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(8)
              Button {
                text: "Cancel"
                iconText: "Esc"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.foreground; bordered: true
                onClicked: root.closeInfoDialog()
              }
              Button {
                text: root.infoBusy === "Saving…" ? "Saving…" : "Save"
                iconText: "Enter"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.selectedText; bordered: true
                selected: true
                enabled: root.infoBusy === "" && root.infoName.trim() !== ""
                onClicked: root.submitInfo()
              }
            }
          }
        }
      }

      // -------- settings dialog: profile & resources
      Rectangle {
        visible: root.settingsOpen
        anchors.fill: parent
        anchors.margins: Style.space(10)
        radius: root.cornerRadius
        color: root.background
        border.width: 2
        border.color: root.selectedText
        z: 35

        MouseArea { anchors.fill: parent; onClicked: {} }

        Column {
          anchors.centerIn: parent
          width: Math.min(parent.width - Style.space(56), Style.space(560))
          spacing: Style.space(10)

          Row {
            width: parent.width
            spacing: Style.space(11)
            Rectangle {
              width: Style.space(40); height: width
              radius: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              color: Util.alpha(root.selectedText, 0.14)
              border.width: 1
              border.color: Util.alpha(root.selectedText, 0.35)
              Text {
                anchors.centerIn: parent
                text: "⚙"
                color: root.selectedText
                font.family: root.fontFamily; font.pixelSize: Style.font.title
              }
            }
            Column {
              anchors.verticalCenter: parent.verticalCenter
              spacing: 1
              Text {
                text: "Settings"
                color: root.foreground
                font.family: root.fontFamily; font.pixelSize: Style.font.title; font.bold: true
              }
              Text {
                text: "Shared profile & resources"
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Style.font.caption
              }
            }
          }

          Text {
            width: parent.width
            text: "These limits come from the shared " + (root.profile.name || "hako-agent")
              + " Incus profile. Every Hako box gets the same per-box limits — changing RAM here changes the cap for every box, not only the selected one. Hako has no per-box resource overrides."
            color: root.dim
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          Rectangle {
            width: parent.width
            height: profileCardCol.implicitHeight + Style.space(18)
            radius: Style.space(8)
            color: Util.alpha(root.foreground, 0.045)
            border.width: 1
            border.color: root.stroke

            Column {
              id: profileCardCol
              anchors.left: parent.left
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              anchors.leftMargin: Style.space(10)
              anchors.rightMargin: Style.space(10)
              spacing: Style.space(5)

              Row {
                width: parent.width
                spacing: Style.space(7)

                Text {
                  id: profileLabel
                  anchors.verticalCenter: parent.verticalCenter
                  text: "SHARED PROFILE"
                  color: root.dim
                  font.family: root.fontFamily
                  font.pixelSize: Math.max(9, Style.font.caption - 1)
                  font.bold: true
                  font.letterSpacing: 1.1
                }
                Rectangle {
                  id: profileNamePill
                  anchors.verticalCenter: parent.verticalCenter
                  height: Style.space(19); radius: height / 2
                  width: profileNameText.implicitWidth + Style.space(14)
                  color: Util.alpha(root.selectedText, 0.13)
                  border.width: 1; border.color: Util.alpha(root.selectedText, 0.34)
                  Text {
                    id: profileNameText
                    anchors.centerIn: parent
                    text: root.profile.name || "hako-agent"
                    color: root.selectedText
                    font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    font.bold: true
                  }
                }
                Item {
                  width: Math.max(0, parent.width - profileLabel.implicitWidth - profileNamePill.width
                    - profileToggle.width - Style.space(7) * 3)
                  height: 1
                }
                Button {
                  id: profileToggle
                  anchors.verticalCenter: parent.verticalCenter
                  text: root.settingsShowProfile ? "Hide profile" : "Show profile"
                  fontFamily: root.fontFamily; fontSize: Math.max(9, Style.font.caption - 1)
                  foreground: root.foreground; bordered: true
                  horizontalPadding: Style.space(8); verticalPadding: Style.space(1)
                  onClicked: root.settingsShowProfile = !root.settingsShowProfile
                }
              }

              Text {
                width: parent.width
                text: "Used by " + String(root.profile.boxes || 0)
                  + (root.profile.boxes === 1 ? " box" : " boxes")
                  + (Number(root.profile.running || 0) > 0 ? " (" + root.profile.running + " running)" : "")
                  + " · same limits on every box · " + (root.profile.command || ("incus profile show " + (root.profile.name || "hako-agent")))
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                wrapMode: Text.WordWrap
              }

              Column {
                visible: root.settingsShowProfile
                width: parent.width
                spacing: 2
                Rectangle { width: parent.width; height: 1; color: root.stroke }
                Repeater {
                  model: root.profile.limits || []
                  delegate: Text {
                    required property string modelData
                    width: parent.width
                    text: modelData
                    color: root.foreground
                    opacity: 0.88
                    font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
                  }
                }
                Text {
                  width: parent.width
                  text: "Security, device and mount keys stay fixed."
                  color: root.dim
                  font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                }
              }
            }
          }

          Text {
            width: parent.width
            text: "RAM limit per box (MiB) · 512–" + String(root.hostResources.memory_mib || 4096)
            color: root.dim
            font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
          }
          TextField {
            id: settingsMemoryField
            width: parent.width
            foreground: root.foreground
            placeholderText: "4096"
            font.pixelSize: Style.font.body
            text: root.settingsMemory
            hasCursor: true
            enabled: root.settingsBusy === ""
            onTextEdited: { root.settingsMemory = text; root.settingsError = "" }
            Keys.onEscapePressed: function(event) { root.closeSettingsDialog(); event.accepted = true }
            Keys.onReturnPressed: function(event) { root.submitSettings(); event.accepted = true }
          }

          Row {
            width: parent.width
            spacing: Style.space(10)
            Column {
              width: (parent.width - Style.space(10)) / 2
              spacing: 4
              Text {
                text: "CPU cores per box (0 = unlimited) · up to " + String(root.hostResources.cpus || 1)
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
              }
              TextField {
                id: settingsCpuField
                width: parent.width
                foreground: root.foreground
                placeholderText: "0"
                font.pixelSize: Style.font.body
                text: root.settingsCpu
                hasCursor: false
                enabled: root.settingsBusy === ""
                onTextEdited: { root.settingsCpu = text; root.settingsError = "" }
                Keys.onEscapePressed: function(event) { root.closeSettingsDialog(); event.accepted = true }
                Keys.onReturnPressed: function(event) { root.submitSettings(); event.accepted = true }
              }
            }
            Column {
              width: (parent.width - Style.space(10)) / 2
              spacing: 4
              Text {
                text: "Max processes per box (0 = unlimited) · 64–65536"
                color: root.dim
                font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
              }
              TextField {
                id: settingsProcessesField
                width: parent.width
                foreground: root.foreground
                placeholderText: "0"
                font.pixelSize: Style.font.body
                text: root.settingsProcesses
                hasCursor: false
                enabled: root.settingsBusy === ""
                onTextEdited: { root.settingsProcesses = text; root.settingsError = "" }
                Keys.onEscapePressed: function(event) { root.closeSettingsDialog(); event.accepted = true }
                Keys.onReturnPressed: function(event) { root.submitSettings(); event.accepted = true }
              }
            }
          }

          Row {
            width: parent.width
            spacing: Style.space(8)
            Button {
              width: (parent.width - Style.space(8)) / 2
              text: "Allow swap: " + (root.settingsSwap ? "On" : "Off")
              fontFamily: root.fontFamily; fontSize: Style.font.caption
              foreground: root.settingsSwap ? root.selectedText : root.foreground
              bordered: true
              selected: root.settingsSwap
              enabled: root.settingsBusy === ""
              onClicked: root.settingsSwap = !root.settingsSwap
            }
            Button {
              width: (parent.width - Style.space(8)) / 2
              text: "Start on boot: " + (root.settingsAutostart ? "On" : "Off")
              fontFamily: root.fontFamily; fontSize: Style.font.caption
              foreground: root.settingsAutostart ? root.selectedText : root.foreground
              bordered: true
              selected: root.settingsAutostart
              enabled: root.settingsBusy === ""
              onClicked: root.settingsAutostart = !root.settingsAutostart
            }
          }

          Text {
            width: parent.width
            text: "Host capacity: " + String(root.hostResources.cpus || 1) + " CPU cores · "
              + root.formatMemory(root.hostResources.memory_mib || 4096) + " RAM. Each box gets its own limit. Changes apply live where Incus allows, otherwise on the next box start."
            color: root.dim
            font.family: root.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
            wrapMode: Text.WordWrap
          }

          Text {
            visible: root.settingsBusy !== ""
            width: parent.width
            text: root.settingsBusy
            color: root.selectedText
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
          }

          Text {
            visible: root.settingsError !== ""
            width: parent.width
            text: root.settingsError
            color: root.urgentColor
            font.family: root.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          Item {
            width: parent.width
            height: Style.space(32)
            Button {
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              text: "Reset defaults"
              fontFamily: root.fontFamily; fontSize: Style.font.caption
              foreground: root.foreground; bordered: true
              enabled: root.settingsBusy === ""
              onClicked: root.resetSettingsDefaults()
            }
            Row {
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(8)
              Button {
                text: "Cancel"
                iconText: "Esc"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.foreground; bordered: true
                onClicked: root.closeSettingsDialog()
              }
              Button {
                text: root.settingsBusy !== "" ? "Applying…" : "Save"
                iconText: "Enter"
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                foreground: root.selectedText; bordered: true
                selected: true
                enabled: root.settingsBusy === ""
                onClicked: root.submitSettings()
              }
            }
          }
        }
      }

      // -------- confirm dialog
      ConfirmDialog {
        id: confirmDialog
        anchors.fill: parent
        opened: root.confirmOpen
        message: root.confirmMessage
        confirmText: root.confirmOkText
        cancelText: "Cancel"
        background: root.background
        foreground: root.foreground
        selectedText: root.selectedText
        selectedBackground: root.selectedBackground
        scrim: Util.alpha(root.background, 0.7)
        fontFamily: root.fontFamily
        onConfirmed: {
          var act = root.confirmAction
          root.clearConfirm()
          if (typeof act === "function") act()
        }
        onCanceled: root.clearConfirm()
      }
    }
  }

  Process {
    id: bridgeProc
    stdout: SplitParser { onRead: function(line) { Rpc.handleLine(line) } }
    stderr: SplitParser {
      onRead: function(line) {
        var t = String(line).trim()
        if (t !== "") console.warn("[hako]", t)
      }
    }
    onStarted: Rpc.onStarted()
    onExited: function(code, status) { Rpc.onExited(code) }
  }

  Component.onCompleted: {
    Rpc.configure(["/usr/bin/python3", root.pluginDir + "/hako.py"])
    Rpc.attach(bridgeProc)
  }
}
