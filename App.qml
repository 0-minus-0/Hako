import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "ui" as HakoUi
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
  property var resourceBoxes: []
  property var resourceProfiles: []
  property string resourceProfilesError: ""
  readonly property var hostToolsMissing: (system && system.tools_missing ? system.tools_missing : []).filter(function(t) { return t !== "incus" })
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
  property bool editOpen: false
  property string editBoxId: ""
  property string editBoxName: ""
  property string editKindLabel: ""
  property string editKindDescription: ""
  property string editTagline: ""
  property string editDescription: ""
  property string editCommand: ""
  property bool editCanCommand: false
  property string editIconMode: "keep"      // keep | file | url | reset
  property string editIconPreview: ""
  property string editIconDefault: ""
  property string editIconPath: ""
  property string editIconUrl: ""
  property bool editIconHasCustom: false
  property string editError: ""
  property string editBusy: ""
  property int editSeq: 0
  property bool settingsOpen: false
  property string settingsTab: "box"        // box | defaults | profiles
  property string settingsBoxId: ""
  property string settingsProfileSel: "hako-agent"
  property string settingsMemory: ""
  property string settingsCpu: ""
  property string settingsProcesses: ""
  property bool settingsSwap: true
  property bool settingsAutostart: false
  property string settingsBoxMemory: ""
  property string settingsBoxCpu: ""
  property string settingsBoxProcesses: ""
  property bool settingsBoxSwap: true
  property bool settingsBoxAutostart: false
  property bool settingsBoxOvMemory: false
  property bool settingsBoxOvCpu: false
  property bool settingsBoxOvProcesses: false
  property bool settingsBoxOvSwap: false
  property bool settingsBoxOvAutostart: false
  property string settingsError: ""
  property string settingsBusy: ""
  property int settingsSeq: 0
  readonly property string editPreviewIcon: {
    if (root.editIconMode === "reset") return root.editIconDefault
    if (root.editIconMode === "file" && root.editIconPath !== "") return root.editIconPath
    return root.editIconPreview
  }
  property string pendingSelectId: ""
  property var pkgResults: []
  property bool pkgSearching: false
  property string pkgSearchError: ""
  property bool pkgNavigated: false
  property int pkgSel: -1
  property string pkgQuery: ""
  readonly property bool addSuggestOpen: root.createOpen && root.createMode === "app" && newBoxDialog.addFieldFocused && root.addPackage.trim().length >= 2 && root.pkgQuery !== ""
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
  readonly property bool modalOpen: helpOpen || createOpen || editOpen || settingsOpen || confirmOpen || overlayOpen || working !== ""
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
    var a = root.currentAgent()
    var r = (a && a.boxed && a.resource) ? a.resource : null
    if (r && r.effective) {
      var eff = r.effective
      var disp = r.display || ({})
      if (disp.memory_mib) out.push(disp.memory_mib + " cap")
      if (Number(eff.cpu_cores || 0) > 0) out.push(Number(eff.cpu_cores) + (Number(eff.cpu_cores) === 1 ? " core" : " cores"))
      if (Number(eff.max_processes || 0) > 0) out.push(Number(eff.max_processes) + " processes")
      return out
    }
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
    root.resetEditDialogState()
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
    root.resetEditDialogState()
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

  function applyResourcePayload(res) {
    if (!res) return
    root.settings = res.settings ? res.settings : ({})
    root.settingsDefaults = res.defaults ? res.defaults : ({})
    root.hostResources = res.host ? res.host : ({})
    root.profile = res.profile ? res.profile : ({})
    root.resourceBoxes = res.boxes ? res.boxes : []
    root.resourceProfiles = res.profiles ? res.profiles : []
    root.resourceProfilesError = res.profiles_error ? String(res.profiles_error) : ""
  }

  function refreshAll() {
    Rpc.call("system.status", {}, function(err, res) {
      if (err) { root.banner = String(err); return }
      root.system = res || ({})
      root.applyResourcePayload(res)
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
    out.push({ id: "edit", label: "Edit box — icon, title & notes…", key: "e" })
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
    if (detailDrawer) detailDrawer.ensureActionVisible(item)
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

  function doOpenAgent(a) {
    root.banner = ""
    root.working = a.id === "openclaw" && !a.gateway ? "Waking OpenClaw gateway…" : "Opening " + a.name + "…"
    Rpc.call("agent.open", { id: a.id }, function(err, res) {
      root.working = ""
      if (err) { root.banner = String(err); return }
      root.backgroundWindow()
    })
  }

  function openAgent(a) {
    if (!a || a.newBox === true) return
    if (a.type === "gui" && a.id !== "openclaw" && a.desktop_access !== true) {
      root.askConfirm("Desktop session access is off for " + a.name + ".\nOpening this GUI app requires enabling desktop access for this box. Apps inside will then connect to your Wayland/X11 displays, shared clipboard, audio devices and GPU as your user — they can see and control windows and screen contents. Only continue for apps you trust.",
        "Enable and open", function() {
          root.working = "Enabling desktop access for " + a.name + "…"
          Rpc.call("agent.desktop_access", { id: a.id, enabled: true }, function(err, res) {
            root.working = ""
            if (err) { root.banner = String(err); return }
            root.refreshAll()
            root.refreshAgents()
            root.doOpenAgent(a)
          })
        })
      return
    }
    root.doOpenAgent(a)
  }

  function requestSettingsDesktopAccess() {
    var b = root.settingsBox()
    if (!b) { root.settingsError = "Select a boxed card first"; return }
    if (b.desktop_access === true) {
      root.applySettingsDesktopAccess(b.id, false)
      return
    }
    root.askConfirm("Enable desktop session access for " + b.name + "?\nApps in this box will connect to your Wayland and X11 displays, shared clipboard, audio devices and GPU as your user — they can see and control windows and screen contents. Only enable this for boxes that need a GUI or audio.\n\nYou can turn it off again in Settings.",
      "Enable desktop access", function() { root.applySettingsDesktopAccess(b.id, true) })
  }

  function applySettingsDesktopAccess(id, enabled) {
    root.settingsError = ""
    root.settingsBusy = enabled ? "Enabling desktop access…" : "Disabling desktop access…"
    Rpc.call("agent.desktop_access", { id: id, enabled: enabled }, function(err, res) {
      root.settingsBusy = ""
      if (err) { root.settingsError = String(err); root.banner = String(err); return }
      root.refreshAll()
      root.refreshAgents()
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

  function resetEditDialogState() {
    root.editSeq += 1
    root.editOpen = false
    root.editBoxId = ""
    root.editBoxName = ""
    root.editKindLabel = ""
    root.editKindDescription = ""
    root.editTagline = ""
    root.editDescription = ""
    root.editCommand = ""
    root.editCanCommand = false
    root.editIconMode = "keep"
    root.editIconPreview = ""
    root.editIconDefault = ""
    root.editIconPath = ""
    root.editIconUrl = ""
    root.editIconHasCustom = false
    root.editError = ""
    root.editBusy = ""
  }

  function openEditDialog(a) {
    if (!a || a.newBox === true || !a.boxed) return
    root.resetEditDialogState()
    root.editBoxId = a.id
    root.editBoxName = String(a.name || a.id)
    root.editKindLabel = String(a.badge_label || a.kind_label || "")
    root.editKindDescription = String(a.kind_description || "")
    root.editTagline = String(a.tagline || "")
    root.editDescription = String(a.description || "")
    root.editCommand = String(a.command || "")
    root.editCanCommand = !a.builtin && a.type !== "empty" && String(a.package || "") !== ""
    root.editIconPreview = String(a.icon || "")
    root.editIconDefault = String(a.icon_default || a.icon || "")
    root.editIconHasCustom = a.custom_icon === true
    root.editOpen = true
    root.banner = ""
    Qt.callLater(function() { if (root.editOpen) editDialog.focusFirstField() })
  }

  function closeEditDialog() {
    root.resetEditDialogState()
    Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  function setEditIconMode(mode) {
    if (root.editBusy !== "") return
    if (mode !== "keep" && mode !== "file" && mode !== "url" && mode !== "reset") return
    root.editIconMode = mode
    root.editError = ""
    if (mode === "reset" || mode === "keep") {
      root.editIconPath = ""
      root.editIconUrl = ""
    }
  }

  function pickEditIconFile() {
    if (root.editBusy !== "" || root.editBoxId === "") return
    var id = root.editBoxId
    root.editError = ""
    root.banner = ""
    root.backgroundWindow()
    Rpc.call("agent.pick_icon_file", { id: id }, function(err, res) {
      root.opened = true
      root.refreshAll()
      if (err) {
        root.editError = String(err)
      } else if (res && !res.canceled && res.path) {
        root.editIconMode = "file"
        root.editIconPath = String(res.path)
        root.editIconUrl = ""
        root.editError = ""
      }
      Qt.callLater(function() { if (root.opened && root.editOpen) editDialog.focusFirstField() })
    })
  }

  function submitEdit() {
    if (root.editBusy !== "") return
    var id = root.editBoxId
    if (id === "") return
    var name = root.editNameClean()
    if (name === "") { root.editError = "Name cannot be empty"; return }
    var params = {
      id: id,
      name: name,
      tagline: root.editTagline.trim(),
      description: root.editDescription.trim()
    }
    if (root.editCanCommand) {
      var cmd = root.editCommand.trim()
      if (cmd === "") { root.editError = "Launch command cannot be empty"; return }
      params.command = cmd
    }
    if (root.editIconMode === "file") {
      if (root.editIconPath === "") { root.editError = "Choose an image file"; return }
      params.icon_action = "file"
      params.icon_path = root.editIconPath
    } else if (root.editIconMode === "url") {
      var url = root.editIconUrl.trim()
      if (url === "") { root.editError = "Paste an icon URL or a website URL"; return }
      params.icon_action = "url"
      params.icon_url = url
    } else if (root.editIconMode === "reset") {
      params.icon_action = "reset"
    }
    var seq = root.editSeq + 1
    root.editSeq = seq
    root.editError = ""
    root.editBusy = root.editIconMode === "url" ? "Fetching icon & saving…" : "Saving…"
    Rpc.call("agent.update_box", params, function(err, res) {
      if (seq !== root.editSeq) return
      root.editBusy = ""
      if (err) { root.editError = String(err); return }
      root.resetEditDialogState()
      root.pendingSelectId = id
      root.refreshAgents()
      Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
    })
  }

  function editNameClean() {
    return String(root.editBoxName || "").trim()
  }

  function resetSettingsDialogState() {
    root.settingsSeq += 1
    root.settingsOpen = false
    root.settingsTab = "box"
    root.settingsBoxId = ""
    root.settingsProfileSel = "hako-agent"
    root.settingsMemory = ""
    root.settingsCpu = ""
    root.settingsProcesses = ""
    root.settingsSwap = true
    root.settingsAutostart = false
    root.settingsBoxMemory = ""
    root.settingsBoxCpu = ""
    root.settingsBoxProcesses = ""
    root.settingsBoxSwap = true
    root.settingsBoxAutostart = false
    root.settingsBoxOvMemory = false
    root.settingsBoxOvCpu = false
    root.settingsBoxOvProcesses = false
    root.settingsBoxOvSwap = false
    root.settingsBoxOvAutostart = false
    root.settingsError = ""
    root.settingsBusy = ""
  }

  function settingString(value, fallback) {
    if (value === undefined || value === null) return String(fallback === undefined ? "" : fallback)
    return String(value)
  }

  function settingsBoxById(id) {
    for (var i = 0; i < root.resourceBoxes.length; i++) {
      if (root.resourceBoxes[i] && root.resourceBoxes[i].id === id) return root.resourceBoxes[i]
    }
    return null
  }

  function settingsBox() {
    return root.settingsBoxById(root.settingsBoxId)
  }

  function settingsProfile() {
    for (var i = 0; i < root.resourceProfiles.length; i++) {
      if (root.resourceProfiles[i] && root.resourceProfiles[i].name === root.settingsProfileSel)
        return root.resourceProfiles[i]
    }
    return root.resourceProfiles.length > 0 ? root.resourceProfiles[0] : null
  }

  function settingsBoxInheritSource(field) {
    var b = root.settingsBox()
    if (!b || !b.inherit_sources) return "profile default"
    var src = b.inherit_sources[field] || ({})
    return String(src.label || "profile default")
  }

  function settingsBoxChain() {
    var b = root.settingsBox()
    if (!b || !b.profiles || b.profiles.length === 0) return ""
    return b.profiles.join("  →  ")
  }

  function settingsBoxUsesProfile(name) {
    var b = root.settingsBox()
    if (!b || !b.profiles) return false
    return b.profiles.indexOf(String(name || "")) >= 0
  }

  function populateSettingsProfileForm() {
    var s = root.settings || ({})
    root.settingsMemory = settingString(s.memory_mib, 4096)
    root.settingsCpu = settingString(s.cpu_cores, 0)
    root.settingsProcesses = settingString(s.max_processes, 0)
    root.settingsSwap = s.swap !== false
    root.settingsAutostart = s.autostart === true
  }

  function populateSettingsBoxForm(box) {
    if (!box) {
      root.settingsBoxMemory = ""
      root.settingsBoxCpu = ""
      root.settingsBoxProcesses = ""
      root.settingsBoxSwap = true
      root.settingsBoxAutostart = false
      root.settingsBoxOvMemory = false
      root.settingsBoxOvCpu = false
      root.settingsBoxOvProcesses = false
      root.settingsBoxOvSwap = false
      root.settingsBoxOvAutostart = false
      return
    }
    var inh = box.inherited || ({})
    var ov = box.overrides || ({})
    var has = box.has_override || ({})
    root.settingsBoxOvMemory = has.memory_mib === true
    root.settingsBoxMemory = settingString(root.settingsBoxOvMemory ? ov.memory_mib : inh.memory_mib, "")
    root.settingsBoxOvCpu = has.cpu_cores === true
    root.settingsBoxCpu = settingString(root.settingsBoxOvCpu ? ov.cpu_cores : inh.cpu_cores, "")
    root.settingsBoxOvProcesses = has.max_processes === true
    root.settingsBoxProcesses = settingString(root.settingsBoxOvProcesses ? ov.max_processes : inh.max_processes, "")
    root.settingsBoxOvSwap = has.swap === true
    root.settingsBoxSwap = root.settingsBoxOvSwap ? (ov.swap === true) : (inh.swap !== false)
    root.settingsBoxOvAutostart = has.autostart === true
    root.settingsBoxAutostart = root.settingsBoxOvAutostart ? (ov.autostart === true) : (inh.autostart === true)
  }

  function initSettingsForms() {
    var box = root.settingsBox()
    if (!box && root.resourceBoxes.length > 0) {
      root.settingsBoxId = root.resourceBoxes[0].id
      box = root.settingsBox()
    }
    populateSettingsProfileForm()
    populateSettingsBoxForm(box)
    var found = false
    for (var i = 0; i < root.resourceProfiles.length; i++) {
      if (root.resourceProfiles[i].name === root.settingsProfileSel) { found = true; break }
    }
    if (!found) {
      if (box && box.profiles && box.profiles.length > 0)
        root.settingsProfileSel = box.profiles[box.profiles.length - 1]
      else if (root.profile && root.profile.name)
        root.settingsProfileSel = String(root.profile.name)
      else if (root.resourceProfiles.length > 0)
        root.settingsProfileSel = String(root.resourceProfiles[0].name)
    }
  }

  function openSettingsDialog() {
    root.settingsError = ""
    Rpc.call("settings.get", {}, function(err, res) {
      if (err) { root.banner = String(err); return }
      root.applyResourcePayload(res)
      root.resetSettingsDialogState()
      var a = root.currentAgent()
      var pick = ""
      if (a && a.boxed === true && root.settingsBoxById(a.id)) pick = a.id
      else if (root.resourceBoxes.length > 0) pick = root.resourceBoxes[0].id
      root.settingsBoxId = pick
      root.settingsTab = "box"
      root.settingsProfileSel = (root.profile && root.profile.name) ? String(root.profile.name) : "hako-agent"
      root.initSettingsForms()
      root.settingsOpen = true
      root.banner = ""
      Qt.callLater(function() { if (root.settingsOpen) settingsDialog.focusInitial() })
    })
  }

  function closeSettingsDialog() {
    root.resetSettingsDialogState()
    Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
  }

  function selectSettingsTab(tab) {
    if (tab !== "box" && tab !== "defaults" && tab !== "profiles") return
    root.settingsTab = tab
    root.settingsError = ""
    Qt.callLater(function() { if (root.settingsOpen) settingsDialog.focusInitial() })
  }

  function selectSettingsProfile(name) {
    root.settingsProfileSel = String(name || "")
    root.settingsError = ""
  }

  function resetSettingsDefaults() {
    var d = root.settingsDefaults || ({})
    root.settingsMemory = settingString(d.memory_mib, 4096)
    root.settingsCpu = settingString(d.cpu_cores, 0)
    root.settingsProcesses = settingString(d.max_processes, 0)
    root.settingsSwap = d.swap !== false
    root.settingsAutostart = d.autostart === true
    root.settingsError = ""
  }

  function resetSettingsBoxAll() {
    var b = root.settingsBox()
    if (!b) return
    var inh = b.inherited || ({})
    root.settingsBoxOvMemory = false
    root.settingsBoxOvCpu = false
    root.settingsBoxOvProcesses = false
    root.settingsBoxOvSwap = false
    root.settingsBoxOvAutostart = false
    root.settingsBoxMemory = settingString(inh.memory_mib, "")
    root.settingsBoxCpu = settingString(inh.cpu_cores, "")
    root.settingsBoxProcesses = settingString(inh.max_processes, "")
    root.settingsBoxSwap = inh.swap !== false
    root.settingsBoxAutostart = inh.autostart === true
    root.settingsError = ""
  }

  function resetSettingsBoxField(field) {
    var b = root.settingsBox()
    if (!b) return
    var inh = b.inherited || ({})
    if (field === "memory_mib") {
      root.settingsBoxOvMemory = false
      root.settingsBoxMemory = settingString(inh.memory_mib, "")
    } else if (field === "cpu_cores") {
      root.settingsBoxOvCpu = false
      root.settingsBoxCpu = settingString(inh.cpu_cores, "")
    } else if (field === "max_processes") {
      root.settingsBoxOvProcesses = false
      root.settingsBoxProcesses = settingString(inh.max_processes, "")
    } else if (field === "swap") {
      root.settingsBoxOvSwap = false
      root.settingsBoxSwap = inh.swap !== false
    } else if (field === "autostart") {
      root.settingsBoxOvAutostart = false
      root.settingsBoxAutostart = inh.autostart === true
    }
    root.settingsError = ""
  }

  function submitSettingsProfile() {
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
    Rpc.call("settings.update_profile", {
      memory_mib: mem,
      cpu_cores: cpu,
      max_processes: procs,
      swap: root.settingsSwap,
      autostart: root.settingsAutostart
    }, function(err, res) {
      if (seq !== root.settingsSeq) return
      root.settingsBusy = ""
      if (err) { root.settingsError = String(err); return }
      root.applyResourcePayload(res)
      root.refreshAgents()
      root.resetSettingsDialogState()
      Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
    })
  }

  function submitSettingsBox() {
    if (root.settingsBusy !== "") return
    var b = root.settingsBox()
    if (!b) { root.settingsError = "Select a boxed card first"; return }
    function parseOverride(enabled, value, label) {
      if (!enabled) return null
      var t = String(value || "").trim()
      if (!/^[0-9]+$/.test(t)) {
        root.settingsError = label + " must be a whole number (or Reset to inherit)"
        return undefined
      }
      return parseInt(t, 10)
    }
    root.settingsError = ""
    var mem = parseOverride(root.settingsBoxOvMemory, root.settingsBoxMemory, "RAM limit per box")
    if (mem === undefined) return
    var cpu = parseOverride(root.settingsBoxOvCpu, root.settingsBoxCpu, "CPU cores per box")
    if (cpu === undefined) return
    var procs = parseOverride(root.settingsBoxOvProcesses, root.settingsBoxProcesses, "Max processes per box")
    if (procs === undefined) return
    var seq = root.settingsSeq + 1
    root.settingsSeq = seq
    root.settingsBusy = "Saving box overrides…"
    Rpc.call("settings.update_box", {
      id: b.id,
      overrides: {
        memory_mib: mem,
        cpu_cores: cpu,
        max_processes: procs,
        swap: root.settingsBoxOvSwap ? root.settingsBoxSwap : null,
        autostart: root.settingsBoxOvAutostart ? root.settingsBoxAutostart : null
      }
    }, function(err, res) {
      if (seq !== root.settingsSeq) return
      root.settingsBusy = ""
      if (err) { root.settingsError = String(err); return }
      root.applyResourcePayload(res)
      root.refreshAgents()
      root.resetSettingsDialogState()
      Qt.callLater(function() { if (root.opened && !root.modalOpen) keyCatcher.forceActiveFocus() })
    })
  }

  function submitSettingsActive() {
    if (root.settingsTab === "box") root.submitSettingsBox()
    else if (root.settingsTab === "defaults") root.submitSettingsProfile()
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
    Qt.callLater(function() { if (root.createOpen && root.createMode === "app") newBoxDialog.focusAdd() })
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
    Qt.callLater(function() { if (root.createOpen && root.createMode === "app") newBoxDialog.focusAdd() })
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
      if (root.createMode === "empty") newBoxDialog.focusEmpty()
      else if (root.createMode === "app") newBoxDialog.focusAdd()
      else keyCatcher.forceActiveFocus()
    })
  }

  function focusMain() {
    if (keyCatcher) keyCatcher.forceActiveFocus()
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
    if (id === "edit") { root.openEditDialog(a); return }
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
      if (k === Qt.Key_Up || ch === "k") { helpOverlay.scrollBy(-1); return true }
      if (k === Qt.Key_Down || ch === "j") { helpOverlay.scrollBy(1); return true }
      if (k === Qt.Key_PageUp) { helpOverlay.scrollPage(-1); return true }
      if (k === Qt.Key_PageDown) { helpOverlay.scrollPage(1); return true }
      if (k === Qt.Key_Home) { helpOverlay.scrollTo(0); return true }
      if (k === Qt.Key_End) { helpOverlay.scrollTo(helpOverlay.maxScroll()); return true }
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
    if (root.editOpen) {
      if (k === Qt.Key_Escape) { root.closeEditDialog(); return true }
      if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.submitEdit(); return true }
      return true
    }
    if (root.settingsOpen) {
      settingsDialog.handleSettingsKey(event)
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
        Keys.enabled: !newBoxDialog.editingText && !editDialog.editingText
          && !settingsDialog.editingText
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
                textFormat: Text.PlainText
                text: "Hako"
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.title
                font.bold: true
              }
              Text {
                textFormat: Text.PlainText
                text: "Agents & apps, each in its own Incus box · TUI, Web UI or GUI"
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
                  running: root.systemReady && root.anyRunning && !Style.reduceMotion
                  loops: Animation.Infinite
                  NumberAnimation { to: 0.3; duration: Style.duration(900); easing.type: Easing.InOutSine }
                  NumberAnimation { to: 1.0; duration: Style.duration(900); easing.type: Easing.InOutSine }
                }
              }
              Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: root.systemReady
                  ? ("incus ready  ·  " + root.boxedCount + (root.boxedCount === 1 ? " box" : " boxes"))
                  : "setup needed"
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
          textFormat: Text.PlainText
          visible: root.banner !== ""
          width: parent.width
          text: root.banner
          color: root.urgentColor
          wrapMode: Text.WordWrap
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }

        // ======== setup screen (Incus not ready) ========
        HakoUi.SetupScreen {
          app: root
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
                    textFormat: Text.PlainText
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
                      textFormat: Text.PlainText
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

                delegate: HakoUi.BoxCard {
                  required property int index
                  required property var modelData
                  app: root
                  boxIndex: index
                  box: modelData
                  hasCursor: root.focusSection === "grid" && index === root.selectedIndex
                  width: gridView.cellWidth
                  height: gridView.cellHeight
                }
              }

              Text {
                textFormat: Text.PlainText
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
          HakoUi.DetailDrawer {
            id: detailDrawer
            app: root
          }
        }

        // -------- footer hint
        Text {
          textFormat: Text.PlainText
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
      HakoUi.ProgressOverlay {
        app: root
      }

      // -------- create box dialog: agent box / empty box / single app
      HakoUi.NewBoxDialog {
        id: newBoxDialog
        app: root
      }

      // -------- working overlay
      HakoUi.WorkingOverlay {
        app: root
      }

      // -------- help overlay
      HakoUi.HelpOverlay {
        id: helpOverlay
        app: root
      }

      // -------- edit box dialog: icon, title, notes & launch command
      HakoUi.EditBoxDialog {
        id: editDialog
        app: root
      }

      // -------- settings dialog: this box / defaults / Incus profiles
      HakoUi.SettingsDialog {
        id: settingsDialog
        app: root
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
