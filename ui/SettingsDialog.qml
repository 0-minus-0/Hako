import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: settingsDialogRoot
  property var app
  readonly property var boxInfo: app.settingsBox()
  readonly property var selectedProfile: app.settingsProfile()
  readonly property int gapSize: Style.space(9)
  readonly property bool editingText: boxMemoryField.activeFocus || boxCpuField.activeFocus
    || boxProcessesField.activeFocus || profileMemoryField.activeFocus
    || profileCpuField.activeFocus || profileProcessesField.activeFocus
  readonly property var tabOrder: ["box", "defaults", "profiles"]

  function tabButtonFor(tab) {
    if (tab === "defaults") return defaultsTabButton
    if (tab === "profiles") return profilesTabButton
    return boxTabButton
  }

  function itemFor(id) {
    switch (id) {
    case "boxMemory": return boxMemoryField
    case "boxMemoryReset": return ramReset
    case "boxCpu": return boxCpuField
    case "boxCpuReset": return cpuReset
    case "boxProcesses": return boxProcessesField
    case "boxProcessesReset": return procReset
    case "boxSwap": return boxSwapButton
    case "boxSwapReset": return swapReset
    case "boxAutostart": return boxAutostartButton
    case "boxAutostartReset": return autostartReset
    case "boxDesktopAccess": return desktopAccessButton
    case "boxResetAll": return boxResetAllButton
    case "profileMemory": return profileMemoryField
    case "profileCpu": return profileCpuField
    case "profileProcesses": return profileProcessesField
    case "profileSwap": return profileSwapButton
    case "profileAutostart": return profileAutostartButton
    case "profileResetDefaults": return profileResetButton
    case "profiles": return profileListCol
    case "cancel": return cancelButton
    case "boxSave": return boxSaveButton
    case "defaultsSave": return defaultsSaveButton
    case "profilesClose": return profilesCloseButton
    }
    return null
  }

  function allControlIds() {
    return [
      "boxMemory", "boxMemoryReset", "boxCpu", "boxCpuReset",
      "boxProcesses", "boxProcessesReset", "boxSwap", "boxSwapReset",
      "boxAutostart", "boxAutostartReset", "boxDesktopAccess", "boxResetAll",
      "profileMemory", "profileCpu", "profileProcesses",
      "profileSwap", "profileAutostart", "profileResetDefaults",
      "profiles", "cancel", "boxSave",
      "defaultsSave", "profilesClose"
    ]
  }

  function activeFocusId() {
    if (boxTabButton.activeFocus || defaultsTabButton.activeFocus || profilesTabButton.activeFocus)
      return "tab"
    var ids = allControlIds()
    for (var i = 0; i < ids.length; i++) {
      var it = itemFor(ids[i])
      if (it && it.activeFocus) return ids[i]
    }
    return ""
  }

  function usableControl(id) {
    var it = itemFor(id)
    return !!(it && it.visible !== false && it.enabled !== false)
  }

  function contentOrder() {
    var raw = []
    if (app.settingsTab === "box" && boxInfo !== null) {
      raw = [
        "boxMemory", "boxMemoryReset", "boxCpu", "boxCpuReset",
        "boxProcesses", "boxProcessesReset", "boxSwap", "boxSwapReset",
        "boxAutostart", "boxAutostartReset", "boxDesktopAccess", "boxResetAll"
      ]
    } else if (app.settingsTab === "defaults") {
      raw = [
        "profileMemory", "profileCpu", "profileProcesses",
        "profileSwap", "profileAutostart", "profileResetDefaults"
      ]
    } else if (app.settingsTab === "profiles") {
      raw = ["profiles"]
    }
    var out = []
    for (var i = 0; i < raw.length; i++) {
      if (usableControl(raw[i])) out.push(raw[i])
    }
    return out
  }

  function footerOrder() {
    var raw = []
    if (app.settingsTab === "box") raw = ["cancel", "boxSave"]
    else if (app.settingsTab === "defaults") raw = ["cancel", "defaultsSave"]
    else raw = ["profilesClose"]
    var out = []
    for (var i = 0; i < raw.length; i++) {
      if (usableControl(raw[i])) out.push(raw[i])
    }
    return out
  }

  function maxSettingsScroll() {
    return Math.max(0, settingsFlick.contentHeight - settingsFlick.height)
  }

  function scrollSettingsTo(y) {
    settingsFlick.contentY = Math.max(0, Math.min(maxSettingsScroll(), y))
  }

  function scrollSettings(delta) {
    scrollSettingsTo(settingsFlick.contentY + delta)
  }

  function ensureSettingsVisible(item) {
    if (!item || !settingsFlick || !settingsFlick.contentItem) return
    var p = item.mapToItem(settingsFlick.contentItem, 0, 0)
    var margin = Style.space(12)
    var top = p.y - margin
    var bottom = p.y + item.height + margin
    var viewTop = settingsFlick.contentY
    var viewBottom = viewTop + settingsFlick.height
    if (top < viewTop) scrollSettingsTo(top)
    else if (bottom > viewBottom) scrollSettingsTo(bottom - settingsFlick.height)
  }

  function selectedProfileIndex() {
    var list = app.resourceProfiles || []
    for (var i = 0; i < list.length; i++) {
      if (list[i] && list[i].name === app.settingsProfileSel) return i
    }
    return list.length > 0 ? 0 : -1
  }

  function ensureSelectedProfileVisible() {
    var idx = selectedProfileIndex()
    if (idx >= 0 && profileRepeater) ensureSettingsVisible(profileRepeater.itemAt(idx))
  }

  function ensureControlVisible(id) {
    if (id === "profiles") { ensureSelectedProfileVisible(); return }
    if (contentOrder().indexOf(id) >= 0) ensureSettingsVisible(itemFor(id))
  }

  function focusTabButton(tab) {
    var btn = tabButtonFor(tab || app.settingsTab)
    if (btn) btn.forceActiveFocus()
  }

  function focusInitial() {
    if (!app.settingsOpen) return
    settingsFlick.contentY = 0
    focusTabButton(app.settingsTab)
  }

  function focusControl(id) {
    var it = itemFor(id)
    if (!it) return false
    it.forceActiveFocus()
    Qt.callLater(function() { if (app.settingsOpen) ensureControlVisible(id) })
    return true
  }

  function focusRelative(fromId, dir) {
    var content = contentOrder()
    var footer = footerOrder()
    var id = fromId || ""
    if (id === "" || id === "tab") {
      if (dir > 0) {
        if (content.length > 0) { focusControl(content[0]); return }
        if (footer.length > 0) { focusControl(footer[0]); return }
      } else {
        if (footer.length > 0) { focusControl(footer[footer.length - 1]); return }
        if (content.length > 0) { focusControl(content[content.length - 1]); return }
      }
      focusTabButton(app.settingsTab)
      return
    }
    var ci = content.indexOf(id)
    if (ci >= 0) {
      if (dir > 0) {
        if (ci + 1 < content.length) { focusControl(content[ci + 1]); return }
        if (footer.length > 0) { focusControl(footer[0]); return }
        focusTabButton(app.settingsTab)
        return
      }
      if (ci > 0) { focusControl(content[ci - 1]); return }
      focusTabButton(app.settingsTab)
      return
    }
    var fi = footer.indexOf(id)
    if (fi >= 0) {
      if (dir > 0) {
        if (fi + 1 < footer.length) { focusControl(footer[fi + 1]); return }
        focusTabButton(app.settingsTab)
        return
      }
      if (fi > 0) { focusControl(footer[fi - 1]); return }
      if (content.length > 0) { focusControl(content[content.length - 1]); return }
      focusTabButton(app.settingsTab)
      return
    }
    focusTabButton(app.settingsTab)
  }

  function cycleSettingsTab(dir) {
    var i = tabOrder.indexOf(app.settingsTab)
    if (i < 0) i = 0
    app.selectSettingsTab(tabOrder[(i + dir + tabOrder.length) % tabOrder.length])
  }

  function fieldHorizontalNav(field, dir, event) {
    if (!field || !event) return
    var selected = field.selectedText ? String(field.selectedText) : ""
    if (selected.length > 0) { event.accepted = false; return }
    var pos = Number(field.cursorPosition)
    var len = String(field.text || "").length
    if (dir < 0) {
      if (pos > 0) { event.accepted = false; return }
      event.accepted = true
      cycleSettingsTab(-1)
    } else {
      if (pos < len) { event.accepted = false; return }
      event.accepted = true
      cycleSettingsTab(1)
    }
  }

  function moveProfile(dir) {
    var list = app.resourceProfiles || []
    if (list.length === 0) return
    var idx = selectedProfileIndex()
    idx = Math.max(0, Math.min(list.length - 1, idx + dir))
    var name = String(list[idx].name || "")
    if (name !== "") app.selectSettingsProfile(name)
    Qt.callLater(function() { if (app.settingsOpen) ensureSelectedProfileVisible() })
  }

  function selectProfileEdge(last) {
    var list = app.resourceProfiles || []
    if (list.length === 0) return
    var idx = last ? list.length - 1 : 0
    var name = String(list[idx].name || "")
    if (name !== "") app.selectSettingsProfile(name)
    Qt.callLater(function() { if (app.settingsOpen) ensureSelectedProfileVisible() })
  }

  function handleTabKey(fromId, event) {
    var dir = (event.modifiers & Qt.ShiftModifier) ? -1 : 1
    focusRelative(fromId, dir)
    event.accepted = true
  }

  function handleSettingsKey(event) {
    var k = event.key
    var mods = event.modifiers || 0
    if (k === Qt.Key_Escape) { app.closeSettingsDialog(); return true }
    if (mods & Qt.ControlModifier) {
      if (k === Qt.Key_1) { app.selectSettingsTab("box"); return true }
      if (k === Qt.Key_2) { app.selectSettingsTab("defaults"); return true }
      if (k === Qt.Key_3) { app.selectSettingsTab("profiles"); return true }
    }
    if (mods & (Qt.AltModifier | Qt.MetaModifier)) return false
    var id = activeFocusId()
    if (k === Qt.Key_Left) { cycleSettingsTab(-1); return true }
    if (k === Qt.Key_Right) { cycleSettingsTab(1); return true }
    if (k === Qt.Key_Up) {
      if (id === "profiles") moveProfile(-1)
      else focusRelative(id, -1)
      return true
    }
    if (k === Qt.Key_Down) {
      if (id === "profiles") moveProfile(1)
      else focusRelative(id, 1)
      return true
    }
    if (k === Qt.Key_PageUp) {
      scrollSettings(-Math.max(Style.space(60), settingsFlick.height * 0.8))
      return true
    }
    if (k === Qt.Key_PageDown) {
      scrollSettings(Math.max(Style.space(60), settingsFlick.height * 0.8))
      return true
    }
    if (k === Qt.Key_Home) {
      if (editingText) return false
      if (id === "profiles") { selectProfileEdge(false); return true }
      scrollSettingsTo(0)
      return true
    }
    if (k === Qt.Key_End) {
      if (editingText) return false
      if (id === "profiles") { selectProfileEdge(true); return true }
      scrollSettingsTo(maxSettingsScroll())
      return true
    }
    return false
  }

  Component.onCompleted: {
    var btns = [boxTabButton, defaultsTabButton, profilesTabButton]
    for (var b = 0; b < btns.length; b++) btns[b].activeFocusOnTab = false
    var ids = allControlIds()
    for (var i = 0; i < ids.length; i++) {
      var it = itemFor(ids[i])
      if (it) it.activeFocusOnTab = false
    }
  }

  visible: app.settingsOpen
  anchors.fill: parent
  anchors.margins: Style.space(10)
  radius: app.cornerRadius
  color: app.background
  border.width: 2
  border.color: app.selectedText
  z: 35

  MouseArea { anchors.fill: parent; onClicked: {} }
  Keys.onPressed: function(event) {
    if (settingsDialogRoot.handleSettingsKey(event)) event.accepted = true
  }
  Keys.onTabPressed: function(event) {
    var id = settingsDialogRoot.activeFocusId()
    settingsDialogRoot.handleTabKey(id === "" ? "tab" : id, event)
  }
  Keys.onBacktabPressed: function(event) {
    var id = settingsDialogRoot.activeFocusId()
    settingsDialogRoot.focusRelative(id === "" ? "tab" : id, -1)
    event.accepted = true
  }

  Column {
    anchors.centerIn: parent
    width: Math.min(parent.width - Style.space(36), Style.space(820))
    height: Math.min(parent.height - Style.space(24), Style.space(700))
    spacing: gapSize

    // header
    Row {
      id: headerRow
      width: parent.width
      spacing: Style.space(11)
      Rectangle {
        width: Style.space(40); height: width
        radius: Style.space(10)
        anchors.verticalCenter: parent.verticalCenter
        color: Util.alpha(app.selectedText, 0.14)
        border.width: 1
        border.color: Util.alpha(app.selectedText, 0.35)
        Text {
          textFormat: Text.PlainText
          anchors.centerIn: parent
          text: "⚙"
          color: app.selectedText
          font.family: app.fontFamily; font.pixelSize: Style.font.title
        }
      }
      Column {
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1
        Text {
          textFormat: Text.PlainText
          text: "Settings"
          color: app.foreground
          font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
        }
        Text {
          textFormat: Text.PlainText
          text: app.settingsTab === "box" ? "This box · per-box overrides & Incus precedence"
            : (app.settingsTab === "defaults" ? "All Hako boxes · hako-agent default profile"
              : "Incus profiles · every profile and how they layer")
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
        }
      }
    }

    // tabs
    Row {
      id: tabsRow
      width: parent.width
      spacing: Style.space(7)

      Column {
        width: (tabsRow.width - Style.space(14)) / 3
        spacing: 3
        Button {
          id: boxTabButton
          focusable: true
          width: parent.width
          text: "This box"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.settingsTab === "box" ? app.selectedText : app.foreground
          bordered: true
          selected: app.settingsTab === "box"
          onClicked: app.selectSettingsTab("box")
        }
        Text {
          textFormat: Text.PlainText
          anchors.horizontalCenter: parent.horizontalCenter
          text: "Individual overrides"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
        }
      }

      Column {
        width: (tabsRow.width - Style.space(14)) / 3
        spacing: 3
        Button {
          id: defaultsTabButton
          focusable: true
          width: parent.width
          text: "All Hako boxes"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.settingsTab === "defaults" ? app.selectedText : app.foreground
          bordered: true
          selected: app.settingsTab === "defaults"
          onClicked: app.selectSettingsTab("defaults")
        }
        Text {
          textFormat: Text.PlainText
          anchors.horizontalCenter: parent.horizontalCenter
          text: "hako-agent defaults"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
        }
      }

      Column {
        width: (tabsRow.width - Style.space(14)) / 3
        spacing: 3
        Button {
          id: profilesTabButton
          focusable: true
          width: parent.width
          text: "Incus profiles"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.settingsTab === "profiles" ? app.selectedText : app.foreground
          bordered: true
          selected: app.settingsTab === "profiles"
          onClicked: app.selectSettingsTab("profiles")
        }
        Text {
          textFormat: Text.PlainText
          anchors.horizontalCenter: parent.horizontalCenter
          text: "All profiles & context"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
        }
      }
    }

    // scrollable tab content
    Flickable {
      id: settingsFlick
      width: parent.width
      height: Math.max(0, parent.height - headerRow.height - tabsRow.height - footerRow.height - gapSize * 3)
      contentWidth: width
      contentHeight: settingsCol.implicitHeight
      clip: true
      boundsBehavior: Flickable.StopAtBounds

      Column {
        id: settingsCol
        width: settingsFlick.width
        spacing: Style.space(8)

        // ================================================= THIS BOX
        Column {
          visible: app.settingsTab === "box"
          width: parent.width
          spacing: Style.space(7)

          Text {
            textFormat: Text.PlainText
            visible: boxInfo === null
            width: parent.width
            text: "No boxed card is available. Select or create a box first; then open Settings to set per-box resource overrides."
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }

          Column {
            visible: boxInfo !== null
            width: parent.width
            spacing: Style.space(7)

            Rectangle {
              width: parent.width
              height: boxIntroCol.implicitHeight + Style.space(16)
              radius: Style.space(8)
              color: Util.alpha(app.foreground, 0.035)
              border.width: 1; border.color: app.stroke
              Column {
                id: boxIntroCol
                anchors.left: parent.left; anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: Style.space(11); anchors.rightMargin: Style.space(11)
                spacing: 3
                Text {
                  textFormat: Text.PlainText
                  text: boxInfo ? (String(boxInfo.name) + "  ·  " + String(boxInfo.container)) : ""
                  color: app.foreground
                  font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
                }
                Text {
                  textFormat: Text.PlainText
                  width: parent.width
                  text: "Incus applies a box's profiles in order, then its own local config overrides them. Edit a field below to create a box override; Reset returns that field to the profile value. Applies live where Incus supports it."
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Style.font.caption
                  wrapMode: Text.WordWrap
                }
                Text {
                  textFormat: Text.PlainText
                  width: parent.width
                  text: "Profiles: " + app.settingsBoxChain()
                    + (boxInfo && boxInfo.any_override ? "   ·   this box has local overrides" : "   ·   inherits all defaults")
                  color: app.selectedText
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                  wrapMode: Text.WordWrap
                }
              }
            }

            // RAM
            Rectangle {
              width: parent.width
              height: Style.space(76)
              radius: Style.space(8)
              color: Util.alpha(app.foreground, 0.028)
              border.width: 1; border.color: app.stroke
              Column {
                anchors.fill: parent
                anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(10)
                anchors.topMargin: Style.space(7); anchors.bottomMargin: Style.space(7)
                spacing: 4
                Item {
                  width: parent.width; height: Style.space(21)
                  Text {
                    textFormat: Text.PlainText
                    id: ramTitle
                    anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                    text: "RAM limit per box (MiB)"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Text {
                    textFormat: Text.PlainText
                    anchors.left: ramTitle.right; anchors.leftMargin: Style.space(8)
                    anchors.right: ramReset.left; anchors.rightMargin: Style.space(8)
                    anchors.verticalCenter: parent.verticalCenter
                    text: app.settingsBoxOvMemory ? "Box override" : "Inherited from " + app.settingsBoxInheritSource("memory_mib")
                    color: app.settingsBoxOvMemory ? app.selectedText : app.dim
                    font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    elide: Text.ElideRight
                  }
                  Button {
                    focusable: true
                    id: ramReset
                    visible: app.settingsBoxOvMemory
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    text: "Reset"
                    fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 2)
                    foreground: app.foreground; bordered: true
                    horizontalPadding: Style.space(7); verticalPadding: Style.space(1)
                    enabled: app.settingsBusy === ""
                    onClicked: {
                      app.resetSettingsBoxField("memory_mib")
                      Qt.callLater(function() { if (app.settingsOpen) settingsDialogRoot.focusControl("boxMemory") })
                    }
                  }
                }
                Row {
                  width: parent.width
                  spacing: Style.space(8)
                  TextField {
                    id: boxMemoryField
                    width: Style.space(190)
                    foreground: app.foreground
                    placeholderText: "512…"
                    font.pixelSize: Style.font.caption
                    text: app.settingsBoxMemory
                    hasCursor: true
                    enabled: app.settingsBusy === ""
                    onTextEdited: {
                      app.settingsBoxMemory = text
                      app.settingsBoxOvMemory = true
                      app.settingsError = ""
                    }
                    Keys.onLeftPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(boxMemoryField, -1, event) }
                    Keys.onRightPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(boxMemoryField, 1, event) }
                    Keys.onUpPressed: function(event) { settingsDialogRoot.focusRelative("boxMemory", -1); event.accepted = true }
                    Keys.onDownPressed: function(event) { settingsDialogRoot.focusRelative("boxMemory", 1); event.accepted = true }
                    Keys.onTabPressed: function(event) { settingsDialogRoot.handleTabKey("boxMemory", event) }
                    Keys.onBacktabPressed: function(event) { settingsDialogRoot.focusRelative("boxMemory", -1); event.accepted = true }
                    Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                    Keys.onReturnPressed: function(event) { app.submitSettingsBox(); event.accepted = true }
                  }
                  Text {
                    textFormat: Text.PlainText
                    width: parent.width - Style.space(198)
                    anchors.verticalCenter: parent.verticalCenter
                    text: "512–" + String(app.hostResources.memory_mib || 4096) + " MiB. Profile default: "
                      + String(app.settings.memory_mib !== undefined ? app.settings.memory_mib : 4096) + " MiB"
                    color: app.dim
                    font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    wrapMode: Text.WordWrap
                  }
                }
              }
            }

            // CPU
            Rectangle {
              width: parent.width
              height: Style.space(76)
              radius: Style.space(8)
              color: Util.alpha(app.foreground, 0.028)
              border.width: 1; border.color: app.stroke
              Column {
                anchors.fill: parent
                anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(10)
                anchors.topMargin: Style.space(7); anchors.bottomMargin: Style.space(7)
                spacing: 4
                Item {
                  width: parent.width; height: Style.space(21)
                  Text {
                    textFormat: Text.PlainText
                    id: cpuTitle
                    anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                    text: "CPU cores per box"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Text {
                    textFormat: Text.PlainText
                    anchors.left: cpuTitle.right; anchors.leftMargin: Style.space(8)
                    anchors.right: cpuReset.left; anchors.rightMargin: Style.space(8)
                    anchors.verticalCenter: parent.verticalCenter
                    text: app.settingsBoxOvCpu ? "Box override" : "Inherited from " + app.settingsBoxInheritSource("cpu_cores")
                    color: app.settingsBoxOvCpu ? app.selectedText : app.dim
                    font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    elide: Text.ElideRight
                  }
                  Button {
                    focusable: true
                    id: cpuReset
                    visible: app.settingsBoxOvCpu
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    text: "Reset"
                    fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 2)
                    foreground: app.foreground; bordered: true
                    horizontalPadding: Style.space(7); verticalPadding: Style.space(1)
                    enabled: app.settingsBusy === ""
                    onClicked: {
                      app.resetSettingsBoxField("cpu_cores")
                      Qt.callLater(function() { if (app.settingsOpen) settingsDialogRoot.focusControl("boxCpu") })
                    }
                  }
                }
                Row {
                  width: parent.width
                  spacing: Style.space(8)
                  TextField {
                    id: boxCpuField
                    width: Style.space(190)
                    foreground: app.foreground
                    placeholderText: "1…"
                    font.pixelSize: Style.font.caption
                    text: app.settingsBoxCpu
                    hasCursor: false
                    enabled: app.settingsBusy === ""
                    onTextEdited: {
                      app.settingsBoxCpu = text
                      app.settingsBoxOvCpu = true
                      app.settingsError = ""
                    }
                    Keys.onLeftPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(boxCpuField, -1, event) }
                    Keys.onRightPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(boxCpuField, 1, event) }
                    Keys.onUpPressed: function(event) { settingsDialogRoot.focusRelative("boxCpu", -1); event.accepted = true }
                    Keys.onDownPressed: function(event) { settingsDialogRoot.focusRelative("boxCpu", 1); event.accepted = true }
                    Keys.onTabPressed: function(event) { settingsDialogRoot.handleTabKey("boxCpu", event) }
                    Keys.onBacktabPressed: function(event) { settingsDialogRoot.focusRelative("boxCpu", -1); event.accepted = true }
                    Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                    Keys.onReturnPressed: function(event) { app.submitSettingsBox(); event.accepted = true }
                  }
                  Text {
                    textFormat: Text.PlainText
                    width: parent.width - Style.space(198)
                    anchors.verticalCenter: parent.verticalCenter
                    text: "1–" + String(app.hostResources.cpus || 1) + " cores. Reset to inherit the profile default ("
                      + (Number(app.settings.cpu_cores || 0) > 0 ? String(app.settings.cpu_cores) + " cores" : "unlimited") + ")."
                    color: app.dim
                    font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    wrapMode: Text.WordWrap
                  }
                }
              }
            }

            // max processes
            Rectangle {
              width: parent.width
              height: Style.space(76)
              radius: Style.space(8)
              color: Util.alpha(app.foreground, 0.028)
              border.width: 1; border.color: app.stroke
              Column {
                anchors.fill: parent
                anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(10)
                anchors.topMargin: Style.space(7); anchors.bottomMargin: Style.space(7)
                spacing: 4
                Item {
                  width: parent.width; height: Style.space(21)
                  Text {
                    textFormat: Text.PlainText
                    id: procTitle
                    anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                    text: "Max processes per box"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Text {
                    textFormat: Text.PlainText
                    anchors.left: procTitle.right; anchors.leftMargin: Style.space(8)
                    anchors.right: procReset.left; anchors.rightMargin: Style.space(8)
                    anchors.verticalCenter: parent.verticalCenter
                    text: app.settingsBoxOvProcesses ? "Box override" : "Inherited from " + app.settingsBoxInheritSource("max_processes")
                    color: app.settingsBoxOvProcesses ? app.selectedText : app.dim
                    font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    elide: Text.ElideRight
                  }
                  Button {
                    focusable: true
                    id: procReset
                    visible: app.settingsBoxOvProcesses
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    text: "Reset"
                    fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 2)
                    foreground: app.foreground; bordered: true
                    horizontalPadding: Style.space(7); verticalPadding: Style.space(1)
                    enabled: app.settingsBusy === ""
                    onClicked: {
                      app.resetSettingsBoxField("max_processes")
                      Qt.callLater(function() { if (app.settingsOpen) settingsDialogRoot.focusControl("boxProcesses") })
                    }
                  }
                }
                Row {
                  width: parent.width
                  spacing: Style.space(8)
                  TextField {
                    id: boxProcessesField
                    width: Style.space(190)
                    foreground: app.foreground
                    placeholderText: "64…"
                    font.pixelSize: Style.font.caption
                    text: app.settingsBoxProcesses
                    hasCursor: false
                    enabled: app.settingsBusy === ""
                    onTextEdited: {
                      app.settingsBoxProcesses = text
                      app.settingsBoxOvProcesses = true
                      app.settingsError = ""
                    }
                    Keys.onLeftPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(boxProcessesField, -1, event) }
                    Keys.onRightPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(boxProcessesField, 1, event) }
                    Keys.onUpPressed: function(event) { settingsDialogRoot.focusRelative("boxProcesses", -1); event.accepted = true }
                    Keys.onDownPressed: function(event) { settingsDialogRoot.focusRelative("boxProcesses", 1); event.accepted = true }
                    Keys.onTabPressed: function(event) { settingsDialogRoot.handleTabKey("boxProcesses", event) }
                    Keys.onBacktabPressed: function(event) { settingsDialogRoot.focusRelative("boxProcesses", -1); event.accepted = true }
                    Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                    Keys.onReturnPressed: function(event) { app.submitSettingsBox(); event.accepted = true }
                  }
                  Text {
                    textFormat: Text.PlainText
                    width: parent.width - Style.space(198)
                    anchors.verticalCenter: parent.verticalCenter
                    text: "64–65536 processes. Reset to inherit the profile default ("
                      + (Number(app.settings.max_processes || 0) > 0 ? String(app.settings.max_processes) : "unlimited") + "). Use 65536 for no practical cap."
                    color: app.dim
                    font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    wrapMode: Text.WordWrap
                  }
                }
              }
            }

            // swap + autostart
            Rectangle {
              width: parent.width
              height: Style.space(76)
              radius: Style.space(8)
              color: Util.alpha(app.foreground, 0.028)
              border.width: 1; border.color: app.stroke
              Row {
                anchors.fill: parent
                anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(10)
                anchors.topMargin: Style.space(7); anchors.bottomMargin: Style.space(7)
                spacing: Style.space(12)
                Column {
                  width: (parent.width - Style.space(12)) / 2
                  spacing: 5
                  Text {
                    textFormat: Text.PlainText
                    text: "Allow swap"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Row {
                    width: parent.width; spacing: Style.space(7)
                    Button {
                      id: boxSwapButton
                      focusable: true
                      text: app.settingsBoxSwap ? "On" : "Off"
                      fontFamily: app.fontFamily; fontSize: Style.font.caption
                      foreground: app.settingsBoxSwap ? app.selectedText : app.foreground
                      bordered: true; selected: app.settingsBoxSwap
                      enabled: app.settingsBusy === ""
                      onClicked: {
                        app.settingsBoxSwap = !app.settingsBoxSwap
                        app.settingsBoxOvSwap = true
                        app.settingsError = ""
                      }
                    }
                    Text {
                      textFormat: Text.PlainText
                      anchors.verticalCenter: parent.verticalCenter
                      width: Math.max(0, parent.width - Style.space(110))
                      text: app.settingsBoxOvSwap ? "Box override" : "Inherited from " + app.settingsBoxInheritSource("swap")
                      color: app.settingsBoxOvSwap ? app.selectedText : app.dim
                      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      elide: Text.ElideRight
                    }
                    Button {
                      id: swapReset
                      focusable: true
                      visible: app.settingsBoxOvSwap
                      text: "Reset"
                      fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 2)
                      foreground: app.foreground; bordered: true
                      horizontalPadding: Style.space(7); verticalPadding: Style.space(1)
                      onClicked: {
                        app.resetSettingsBoxField("swap")
                        Qt.callLater(function() { if (app.settingsOpen) settingsDialogRoot.focusControl("boxSwap") })
                      }
                    }
                  }
                }
                Column {
                  width: (parent.width - Style.space(12)) / 2
                  spacing: 5
                  Text {
                    textFormat: Text.PlainText
                    text: "Start on boot"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Row {
                    width: parent.width; spacing: Style.space(7)
                    Button {
                      id: boxAutostartButton
                      focusable: true
                      text: app.settingsBoxAutostart ? "On" : "Off"
                      fontFamily: app.fontFamily; fontSize: Style.font.caption
                      foreground: app.settingsBoxAutostart ? app.selectedText : app.foreground
                      bordered: true; selected: app.settingsBoxAutostart
                      enabled: app.settingsBusy === ""
                      onClicked: {
                        app.settingsBoxAutostart = !app.settingsBoxAutostart
                        app.settingsBoxOvAutostart = true
                        app.settingsError = ""
                      }
                    }
                    Text {
                      textFormat: Text.PlainText
                      anchors.verticalCenter: parent.verticalCenter
                      width: Math.max(0, parent.width - Style.space(110))
                      text: app.settingsBoxOvAutostart ? "Box override" : "Inherited from " + app.settingsBoxInheritSource("autostart")
                      color: app.settingsBoxOvAutostart ? app.selectedText : app.dim
                      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      elide: Text.ElideRight
                    }
                    Button {
                      id: autostartReset
                      focusable: true
                      visible: app.settingsBoxOvAutostart
                      text: "Reset"
                      fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 2)
                      foreground: app.foreground; bordered: true
                      horizontalPadding: Style.space(7); verticalPadding: Style.space(1)
                      onClicked: {
                        app.resetSettingsBoxField("autostart")
                        Qt.callLater(function() { if (app.settingsOpen) settingsDialogRoot.focusControl("boxAutostart") })
                      }
                    }
                  }
                }
              }
            }

            // Desktop session access (opt-in)
            Rectangle {
              width: parent.width
              height: desktopAccessCol.implicitHeight + Style.space(16)
              radius: Style.space(8)
              color: Util.alpha(app.foreground, 0.028)
              border.width: 1; border.color: app.stroke
              Column {
                id: desktopAccessCol
                anchors.left: parent.left; anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(10)
                spacing: 5
                Text {
                  textFormat: Text.PlainText
                  text: "Desktop session access — opt-in"
                  color: app.foreground
                  font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                }
                Text {
                  textFormat: Text.PlainText
                  width: parent.width
                  text: "Off by default. If enabled for this box, apps inside connect to your Wayland/X11 displays, shared clipboard, audio devices and GPU as your user — they can see and control windows and screen contents. Only enable this for boxes that need a GUI or audio."
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                  wrapMode: Text.WordWrap
                }
                Row {
                  width: parent.width; spacing: Style.space(8)
                  Button {
                    id: desktopAccessButton
                    focusable: true
                    text: (boxInfo && boxInfo.desktop_access === true)
                      ? "Disable desktop access…" : "Enable desktop access…"
                    fontFamily: app.fontFamily; fontSize: Style.font.caption
                    foreground: (boxInfo && boxInfo.desktop_access === true) ? app.urgentColor : app.foreground
                    bordered: true
                    enabled: app.settingsBusy === "" && boxInfo !== null
                    onClicked: app.requestSettingsDesktopAccess()
                  }
                  Text {
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(0, parent.width - Style.space(230))
                    text: (boxInfo && boxInfo.desktop_access === true)
                      ? "Enabled for this box" : "Off (default)"
                    color: (boxInfo && boxInfo.desktop_access === true) ? app.warningColor : app.dim
                    font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    wrapMode: Text.WordWrap
                  }
                }
              }
            }

            Row {
              width: parent.width
              spacing: Style.space(8)
              Button {
                id: boxResetAllButton
                focusable: true
                text: "Reset all box overrides"
                fontFamily: app.fontFamily; fontSize: Style.font.caption
                foreground: app.foreground; bordered: true
                enabled: app.settingsBusy === "" && !!(boxInfo && (boxInfo.any_override || app.settingsBoxOvMemory || app.settingsBoxOvCpu || app.settingsBoxOvProcesses || app.settingsBoxOvSwap || app.settingsBoxOvAutostart))
                onClicked: {
                  app.resetSettingsBoxAll()
                  Qt.callLater(function() { if (app.settingsOpen) settingsDialogRoot.focusControl("boxMemory") })
                }
              }
              Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - Style.space(210)
                text: "Saved effective: " + (boxInfo ? String(boxInfo.display.memory_mib) + " RAM · " + String(boxInfo.display.cpu_cores)
                  + " · " + String(boxInfo.display.max_processes) + " · swap " + String(boxInfo.display.swap)
                  + " · boot " + String(boxInfo.display.autostart) : "")
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                wrapMode: Text.WordWrap
              }
            }
          }
        }

        // ================================================= ALL HAKO BOXES
        Column {
          visible: app.settingsTab === "defaults"
          width: parent.width
          spacing: Style.space(8)

          Rectangle {
            width: parent.width
            height: defaultsIntroCol.implicitHeight + Style.space(16)
            radius: Style.space(8)
            color: Util.alpha(app.foreground, 0.035)
            border.width: 1; border.color: app.stroke
            Column {
              id: defaultsIntroCol
              anchors.left: parent.left; anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              anchors.leftMargin: Style.space(11); anchors.rightMargin: Style.space(11)
              spacing: 3
              Text {
                textFormat: Text.PlainText
                text: "hako-agent  ·  Hako's default Incus profile"
                color: app.foreground
                font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
              }
              Text {
                textFormat: Text.PlainText
                width: parent.width
                text: "An Incus profile is a reusable bundle of config and devices assigned to instances. These are the default limits for all Hako boxes; a box's local override always wins and is never erased here."
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Style.font.caption
                wrapMode: Text.WordWrap
              }
              Text {
                textFormat: Text.PlainText
                width: parent.width
                text: String(app.profile.boxes || 0) + " Hako boxes · " + String(app.profile.inherited || 0)
                  + " inherit all defaults · " + String(app.profile.overridden || 0) + " have box overrides"
                  + (app.profile.running ? " · " + String(app.profile.running) + " running" : "")
                color: app.selectedText
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
              }
            }
          }

          Text {
            textFormat: Text.PlainText
            width: parent.width
            text: "RAM limit per box (MiB) · 512–" + String(app.hostResources.memory_mib || 4096)
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
          }
          TextField {
            id: profileMemoryField
            width: parent.width
            foreground: app.foreground
            placeholderText: "4096"
            font.pixelSize: Style.font.body
            text: app.settingsMemory
            hasCursor: true
            enabled: app.settingsBusy === ""
            onTextEdited: { app.settingsMemory = text; app.settingsError = "" }
            Keys.onLeftPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(profileMemoryField, -1, event) }
            Keys.onRightPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(profileMemoryField, 1, event) }
            Keys.onUpPressed: function(event) { settingsDialogRoot.focusRelative("profileMemory", -1); event.accepted = true }
            Keys.onDownPressed: function(event) { settingsDialogRoot.focusRelative("profileMemory", 1); event.accepted = true }
            Keys.onTabPressed: function(event) { settingsDialogRoot.handleTabKey("profileMemory", event) }
            Keys.onBacktabPressed: function(event) { settingsDialogRoot.focusRelative("profileMemory", -1); event.accepted = true }
            Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
            Keys.onReturnPressed: function(event) { app.submitSettingsProfile(); event.accepted = true }
          }

          Row {
            width: parent.width
            spacing: Style.space(10)
            Column {
              width: (parent.width - Style.space(10)) / 2
              spacing: 4
              Text {
                textFormat: Text.PlainText
                text: "CPU cores per box (0 = unlimited) · up to " + String(app.hostResources.cpus || 1)
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
              }
              TextField {
                id: profileCpuField
                width: parent.width
                foreground: app.foreground
                placeholderText: "0"
                font.pixelSize: Style.font.body
                text: app.settingsCpu
                hasCursor: false
                enabled: app.settingsBusy === ""
                onTextEdited: { app.settingsCpu = text; app.settingsError = "" }
                Keys.onLeftPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(profileCpuField, -1, event) }
                Keys.onRightPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(profileCpuField, 1, event) }
                Keys.onUpPressed: function(event) { settingsDialogRoot.focusRelative("profileCpu", -1); event.accepted = true }
                Keys.onDownPressed: function(event) { settingsDialogRoot.focusRelative("profileCpu", 1); event.accepted = true }
                Keys.onTabPressed: function(event) { settingsDialogRoot.handleTabKey("profileCpu", event) }
                Keys.onBacktabPressed: function(event) { settingsDialogRoot.focusRelative("profileCpu", -1); event.accepted = true }
                Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                Keys.onReturnPressed: function(event) { app.submitSettingsProfile(); event.accepted = true }
              }
            }
            Column {
              width: (parent.width - Style.space(10)) / 2
              spacing: 4
              Text {
                textFormat: Text.PlainText
                text: "Max processes per box (0 = unlimited) · 64–65536"
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
              }
              TextField {
                id: profileProcessesField
                width: parent.width
                foreground: app.foreground
                placeholderText: "0"
                font.pixelSize: Style.font.body
                text: app.settingsProcesses
                hasCursor: false
                enabled: app.settingsBusy === ""
                onTextEdited: { app.settingsProcesses = text; app.settingsError = "" }
                Keys.onLeftPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(profileProcessesField, -1, event) }
                Keys.onRightPressed: function(event) { settingsDialogRoot.fieldHorizontalNav(profileProcessesField, 1, event) }
                Keys.onUpPressed: function(event) { settingsDialogRoot.focusRelative("profileProcesses", -1); event.accepted = true }
                Keys.onDownPressed: function(event) { settingsDialogRoot.focusRelative("profileProcesses", 1); event.accepted = true }
                Keys.onTabPressed: function(event) { settingsDialogRoot.handleTabKey("profileProcesses", event) }
                Keys.onBacktabPressed: function(event) { settingsDialogRoot.focusRelative("profileProcesses", -1); event.accepted = true }
                Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                Keys.onReturnPressed: function(event) { app.submitSettingsProfile(); event.accepted = true }
              }
            }
          }

          Row {
            width: parent.width
            spacing: Style.space(8)
            Button {
              id: profileSwapButton
              focusable: true
              width: (parent.width - Style.space(8)) / 2
              text: "Allow swap: " + (app.settingsSwap ? "On" : "Off")
              fontFamily: app.fontFamily; fontSize: Style.font.caption
              foreground: app.settingsSwap ? app.selectedText : app.foreground
              bordered: true; selected: app.settingsSwap
              enabled: app.settingsBusy === ""
              onClicked: app.settingsSwap = !app.settingsSwap
            }
            Button {
              id: profileAutostartButton
              focusable: true
              width: (parent.width - Style.space(8)) / 2
              text: "Start on boot: " + (app.settingsAutostart ? "On" : "Off")
              fontFamily: app.fontFamily; fontSize: Style.font.caption
              foreground: app.settingsAutostart ? app.selectedText : app.foreground
              bordered: true; selected: app.settingsAutostart
              enabled: app.settingsBusy === ""
              onClicked: app.settingsAutostart = !app.settingsAutostart
            }
          }

          Row {
            width: parent.width
            spacing: Style.space(8)
            Button {
              id: profileResetButton
              focusable: true
              text: "Reset defaults"
              fontFamily: app.fontFamily; fontSize: Style.font.caption
              foreground: app.foreground; bordered: true
              enabled: app.settingsBusy === ""
              onClicked: app.resetSettingsDefaults()
            }
            Text {
              textFormat: Text.PlainText
              anchors.verticalCenter: parent.verticalCenter
              width: parent.width - Style.space(130)
              text: "Defaults: 4 GiB RAM · unlimited CPU/processes · swap on · boot off. Host capacity: "
                + String(app.hostResources.cpus || 1) + " cores · "
                + app.formatMemory(app.hostResources.memory_mib || 4096)
              color: app.dim
              font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
              wrapMode: Text.WordWrap
            }
          }
          Text {
            textFormat: Text.PlainText
            width: parent.width
            text: "Command: " + String((app.profile && app.profile.command) || "incus profile show hako-agent")
              + "  ·  security and isolation keys remain fixed."
            color: app.dim
            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
            wrapMode: Text.WordWrap
          }
        }

        // ================================================= INCUS PROFILES
        Column {
          visible: app.settingsTab === "profiles"
          width: parent.width
          spacing: Style.space(7)

          Rectangle {
            width: parent.width
            height: profilesIntroCol.implicitHeight + Style.space(16)
            radius: Style.space(8)
            color: Util.alpha(app.foreground, 0.035)
            border.width: 1; border.color: app.stroke
            Column {
              id: profilesIntroCol
              anchors.left: parent.left; anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              anchors.leftMargin: Style.space(11); anchors.rightMargin: Style.space(11)
              spacing: 3
              Text {
                textFormat: Text.PlainText
                text: "How Incus profiles work"
                color: app.foreground
                font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
              }
              Text {
                textFormat: Text.PlainText
                width: parent.width
                text: "A profile is a named, reusable bundle of settings and devices. An instance applies its profiles in order, then its own local config overrides them. 'default' is Incus' system profile; 'hako-agent' is Hako's managed profile. Every profile on this Incus host is listed below."
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Style.font.caption
                wrapMode: Text.WordWrap
              }
              Text {
                textFormat: Text.PlainText
                width: parent.width
                text: boxInfo
                  ? "This box: " + String(boxInfo.name) + "  ·  " + app.settingsBoxChain()
                    + "  ·  " + (boxInfo.any_override ? "local overrides apply last" : "no local overrides")
                  : "Select a boxed card to see its profile chain."
                color: app.selectedText
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                wrapMode: Text.WordWrap
              }
              Text {
                textFormat: Text.PlainText
                visible: String(app.resourceProfilesError || "") !== ""
                width: parent.width
                text: "Profile list error: " + String(app.resourceProfilesError || "")
                color: app.urgentColor
                font.family: app.fontFamily; font.pixelSize: Style.font.caption
                wrapMode: Text.WordWrap
              }
            }
          }

          Row {
            width: parent.width
            spacing: Style.space(10)

            // profile list
            Column {
              id: profileListCol
              width: Style.space(292)
              spacing: Style.space(5)
              Text {
                textFormat: Text.PlainText
                text: "ALL INCUS PROFILES  ·  " + String(app.resourceProfiles.length) + " found"
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                font.bold: true; font.letterSpacing: 1.1
              }
              Repeater {
                id: profileRepeater
                model: app.resourceProfiles
                delegate: Rectangle {
                  id: profileRow
                  required property var modelData
                  readonly property bool picked: app.settingsProfileSel === modelData.name
                  readonly property bool usedByBox: app.settingsBoxUsesProfile(modelData.name)
                  readonly property bool keyFocus: picked && profileListCol.activeFocus
                  width: parent.width
                  height: Style.space(58)
                  radius: Style.space(7)
                  color: picked ? Util.alpha(app.selectedText, keyFocus ? 0.18 : 0.13)
                    : (profileHover.hovered ? Util.alpha(app.foreground, 0.055) : Util.alpha(app.foreground, 0.025))
                  border.width: picked ? (keyFocus ? Math.max(3, Style.space(1)) : 2) : 1
                  border.color: picked ? (keyFocus ? app.selectedText : Util.alpha(app.selectedText, 0.65)) : app.stroke
                  HoverHandler { id: profileHover }
                  MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                      app.selectSettingsProfile(profileRow.modelData.name)
                      profileListCol.forceActiveFocus()
                    }
                  }
                  Column {
                    anchors.fill: parent
                    anchors.leftMargin: Style.space(8); anchors.rightMargin: Style.space(8)
                    anchors.topMargin: Style.space(5); anchors.bottomMargin: Style.space(4)
                    spacing: 1
                    Row {
                      width: parent.width; spacing: Style.space(5)
                      Text {
                        textFormat: Text.PlainText
                        width: Math.max(0, parent.width - rolePill.width - Style.space(5))
                        text: String(profileRow.modelData.name)
                        color: profileRow.picked ? app.selectedText : app.foreground
                        font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1); font.bold: true
                        elide: Text.ElideRight
                        anchors.verticalCenter: parent.verticalCenter
                      }
                      Rectangle {
                        id: rolePill
                        anchors.verticalCenter: parent.verticalCenter
                        height: Style.space(16); radius: height / 2
                        width: roleText.implicitWidth + Style.space(10)
                        color: Util.alpha(profileRow.modelData.is_hako ? app.selectedText : app.foreground, 0.10)
                        border.width: 1
                        border.color: Util.alpha(profileRow.modelData.is_hako ? app.selectedText : app.foreground, 0.25)
                        Text {
                          textFormat: Text.PlainText
                          id: roleText
                          anchors.centerIn: parent
                          text: String(profileRow.modelData.role)
                          color: profileRow.modelData.is_hako ? app.selectedText : app.dim
                          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                        }
                      }
                    }
                    Text {
                      textFormat: Text.PlainText
                      width: parent.width
                      text: String(profileRow.modelData.description || "No description")
                      color: app.dim
                      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      elide: Text.ElideRight
                    }
                    Row {
                      width: parent.width; spacing: Style.space(6)
                      Text {
                        textFormat: Text.PlainText
                        text: String(profileRow.modelData.used_by_count) + " instance" + (Number(profileRow.modelData.used_by_count) === 1 ? "" : "s")
                        color: app.dim
                        font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      }
                      Text {
                        textFormat: Text.PlainText
                        visible: profileRow.usedByBox
                        text: "· used by this box"
                        color: app.selectedText
                        font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      }
                    }
                  }
                }
              }
            }

            // selected profile detail
            Rectangle {
              visible: selectedProfile !== null
              width: parent.width - Style.space(302)
              height: Math.max(Style.space(220), profileDetailCol.implicitHeight + Style.space(16))
              radius: Style.space(8)
              color: Util.alpha(app.foreground, 0.045)
              border.width: 1; border.color: app.stroke
              Column {
                id: profileDetailCol
                anchors.left: parent.left; anchors.right: parent.right
                anchors.top: parent.top; anchors.topMargin: Style.space(8)
                anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(10)
                spacing: 4
                Row {
                  width: parent.width; spacing: Style.space(8)
                  Text {
                    textFormat: Text.PlainText
                    width: parent.width - detailRole.width - Style.space(8)
                    text: selectedProfile ? String(selectedProfile.name) : ""
                    color: app.foreground
                    font.family: "monospace"; font.pixelSize: Style.font.body; font.bold: true
                    elide: Text.ElideRight
                  }
                  Text {
                    textFormat: Text.PlainText
                    id: detailRole
                    anchors.verticalCenter: parent.verticalCenter
                    text: selectedProfile ? String(selectedProfile.role) : ""
                    color: selectedProfile && selectedProfile.is_hako ? app.selectedText : app.dim
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption
                  }
                }
                Text {
                  textFormat: Text.PlainText
                  width: parent.width
                  text: selectedProfile ? String(selectedProfile.description || "No description") : ""
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Style.font.caption
                  wrapMode: Text.WordWrap
                }
                Text {
                  textFormat: Text.PlainText
                  width: parent.width
                  text: selectedProfile ? ("Used by: " + (selectedProfile.used_by && selectedProfile.used_by.length > 0
                    ? selectedProfile.used_by.join(", ") : "no instances")) : ""
                  color: app.selectedText
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                  wrapMode: Text.WordWrap
                }
                Text {
                  textFormat: Text.PlainText
                  text: "CONFIG"
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                  font.bold: true; font.letterSpacing: 1.0
                  topPadding: 2
                }
                Text {
                  textFormat: Text.PlainText
                  visible: !selectedProfile || !selectedProfile.config_items || selectedProfile.config_items.length === 0
                  text: "No config keys set."
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Style.font.caption
                }
                Repeater {
                  model: selectedProfile && selectedProfile.config_items ? selectedProfile.config_items : []
                  delegate: Text {
                    textFormat: Text.PlainText
                    required property var modelData
                    width: parent.width
                    text: String(modelData.key) + ": " + String(modelData.value)
                    color: app.foreground
                    opacity: 0.88
                    font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                  }
                }
                Text {
                  textFormat: Text.PlainText
                  visible: !!selectedProfile && selectedProfile.devices && selectedProfile.devices.length > 0
                  text: "DEVICES"
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                  font.bold: true; font.letterSpacing: 1.0
                  topPadding: 3
                }
                Repeater {
                  model: selectedProfile && selectedProfile.devices ? selectedProfile.devices : []
                  delegate: Text {
                    textFormat: Text.PlainText
                    required property var modelData
                    width: parent.width
                    text: String(modelData.name) + "  ·  " + String(modelData.type)
                      + (String(modelData.summary || "") !== "" ? "  ·  " + String(modelData.summary) : "")
                    color: app.foreground
                    opacity: 0.82
                    font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
                    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                  }
                }
                Text {
                  textFormat: Text.PlainText
                  width: parent.width
                  topPadding: 3
                  text: selectedProfile ? "Inspect: " + String(selectedProfile.command) : ""
                  color: app.dim
                  font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
                  wrapMode: Text.WordWrap
                }
              }
            }
          }
        }
      }
    }

    // footer
    Item {
      id: footerRow
      width: parent.width
      height: Math.max(Style.space(34), footerLeft.implicitHeight)
      Column {
        id: footerLeft
        anchors.left: parent.left
        anchors.right: footerButtons.left
        anchors.rightMargin: Style.space(10)
        anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        Text {
          textFormat: Text.PlainText
          visible: app.settingsBusy !== ""
          width: parent.width
          text: app.settingsBusy
          color: app.selectedText
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
          wrapMode: Text.WordWrap
        }
        Text {
          textFormat: Text.PlainText
          visible: app.settingsError !== ""
          width: parent.width
          text: app.settingsError
          color: app.urgentColor
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
          wrapMode: Text.WordWrap
        }
        Text {
          textFormat: Text.PlainText
          visible: app.settingsBusy === "" && app.settingsError === ""
          width: parent.width
          text: app.settingsTab === "profiles"
            ? "←→ sections · ↑↓ profiles · PgUp/PgDn scroll · Esc close"
            : ("←→ sections · ↑↓/Tab controls · Enter save · Esc " + (app.settingsTab === "box" ? "cancel" : "close"))
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
          elide: Text.ElideRight
        }
      }
      Row {
        id: footerButtons
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(8)
        Button {
          id: cancelButton
          focusable: true
          visible: app.settingsTab !== "profiles"
          text: "Cancel"
          iconText: "Esc"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeSettingsDialog()
        }
        Button {
          id: boxSaveButton
          focusable: true
          visible: app.settingsTab === "box"
          text: app.settingsBusy !== "" ? "Saving…" : "Save box"
          iconText: "Enter"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.selectedText; bordered: true
          selected: true
          enabled: app.settingsBusy === "" && boxInfo !== null
          onClicked: app.submitSettingsBox()
        }
        Button {
          id: defaultsSaveButton
          focusable: true
          visible: app.settingsTab === "defaults"
          text: app.settingsBusy !== "" ? "Applying…" : "Save defaults"
          iconText: "Enter"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.selectedText; bordered: true
          selected: true
          enabled: app.settingsBusy === ""
          onClicked: app.submitSettingsProfile()
        }
        Button {
          id: profilesCloseButton
          focusable: true
          visible: app.settingsTab === "profiles"
          text: "Close"
          iconText: "Esc"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeSettingsDialog()
        }
      }
    }
  }
}
