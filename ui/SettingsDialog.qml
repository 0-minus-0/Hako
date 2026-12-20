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
  function focusFirstField() {
    if (!app.settingsOpen) return
    if (app.settingsTab === "defaults") profileMemoryField.forceActiveFocus()
    else if (app.settingsTab === "box" && boxInfo !== null) boxMemoryField.forceActiveFocus()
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
    if (event.modifiers & Qt.ControlModifier) {
      if (event.key === Qt.Key_1) { app.selectSettingsTab("box"); event.accepted = true }
      else if (event.key === Qt.Key_2) { app.selectSettingsTab("defaults"); event.accepted = true }
      else if (event.key === Qt.Key_3) { app.selectSettingsTab("profiles"); event.accepted = true }
    }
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
          text: "Settings"
          color: app.foreground
          font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
        }
        Text {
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
      Repeater {
        model: [
          { key: "box", title: "This box", sub: "Individual overrides" },
          { key: "defaults", title: "All Hako boxes", sub: "hako-agent defaults" },
          { key: "profiles", title: "Incus profiles", sub: "All profiles & context" }
        ]
        delegate: Column {
          required property var modelData
          readonly property bool active: app.settingsTab === modelData.key
          width: (tabsRow.width - Style.space(14)) / 3
          spacing: 3
          Button {
            focusable: true
            width: parent.width
            text: modelData.title
            fontFamily: app.fontFamily; fontSize: Style.font.caption
            foreground: active ? app.selectedText : app.foreground
            bordered: true
            selected: active
            onClicked: app.selectSettingsTab(modelData.key)
          }
          Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: modelData.sub
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
          }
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
                  text: boxInfo ? (String(boxInfo.name) + "  ·  " + String(boxInfo.container)) : ""
                  color: app.foreground
                  font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
                }
                Text {
                  width: parent.width
                  text: "Incus applies a box's profiles in order, then its own local config overrides them. Edit a field below to create a box override; Reset returns that field to the profile value. Applies live where Incus supports it."
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Style.font.caption
                  wrapMode: Text.WordWrap
                }
                Text {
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
                    id: ramTitle
                    anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                    text: "RAM limit per box (MiB)"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Text {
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
                    onClicked: app.resetSettingsBoxField("memory_mib")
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
                    Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                    Keys.onReturnPressed: function(event) { app.submitSettingsBox(); event.accepted = true }
                  }
                  Text {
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
                    id: cpuTitle
                    anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                    text: "CPU cores per box"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Text {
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
                    onClicked: app.resetSettingsBoxField("cpu_cores")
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
                    Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                    Keys.onReturnPressed: function(event) { app.submitSettingsBox(); event.accepted = true }
                  }
                  Text {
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
                    id: procTitle
                    anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                    text: "Max processes per box"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Text {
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
                    onClicked: app.resetSettingsBoxField("max_processes")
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
                    Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                    Keys.onReturnPressed: function(event) { app.submitSettingsBox(); event.accepted = true }
                  }
                  Text {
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
                    text: "Allow swap"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Row {
                    width: parent.width; spacing: Style.space(7)
                    Button {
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
                      anchors.verticalCenter: parent.verticalCenter
                      width: Math.max(0, parent.width - Style.space(110))
                      text: app.settingsBoxOvSwap ? "Box override" : "Inherited from " + app.settingsBoxInheritSource("swap")
                      color: app.settingsBoxOvSwap ? app.selectedText : app.dim
                      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      elide: Text.ElideRight
                    }
                    Button {
                      focusable: true
                      visible: app.settingsBoxOvSwap
                      text: "Reset"
                      fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 2)
                      foreground: app.foreground; bordered: true
                      horizontalPadding: Style.space(7); verticalPadding: Style.space(1)
                      onClicked: app.resetSettingsBoxField("swap")
                    }
                  }
                }
                Column {
                  width: (parent.width - Style.space(12)) / 2
                  spacing: 5
                  Text {
                    text: "Start on boot"
                    color: app.foreground
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
                  }
                  Row {
                    width: parent.width; spacing: Style.space(7)
                    Button {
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
                      anchors.verticalCenter: parent.verticalCenter
                      width: Math.max(0, parent.width - Style.space(110))
                      text: app.settingsBoxOvAutostart ? "Box override" : "Inherited from " + app.settingsBoxInheritSource("autostart")
                      color: app.settingsBoxOvAutostart ? app.selectedText : app.dim
                      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      elide: Text.ElideRight
                    }
                    Button {
                      focusable: true
                      visible: app.settingsBoxOvAutostart
                      text: "Reset"
                      fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 2)
                      foreground: app.foreground; bordered: true
                      horizontalPadding: Style.space(7); verticalPadding: Style.space(1)
                      onClicked: app.resetSettingsBoxField("autostart")
                    }
                  }
                }
              }
            }

            Row {
              width: parent.width
              spacing: Style.space(8)
              Button {
                focusable: true
                text: "Reset all box overrides"
                fontFamily: app.fontFamily; fontSize: Style.font.caption
                foreground: app.foreground; bordered: true
                enabled: app.settingsBusy === "" && !!(boxInfo && (boxInfo.any_override || app.settingsBoxOvMemory || app.settingsBoxOvCpu || app.settingsBoxOvProcesses || app.settingsBoxOvSwap || app.settingsBoxOvAutostart))
                onClicked: app.resetSettingsBoxAll()
              }
              Text {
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
                text: "hako-agent  ·  Hako's default Incus profile"
                color: app.foreground
                font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
              }
              Text {
                width: parent.width
                text: "An Incus profile is a reusable bundle of config and devices assigned to instances. These are the default limits for all Hako boxes; a box's local override always wins and is never erased here."
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Style.font.caption
                wrapMode: Text.WordWrap
              }
              Text {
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
                Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                Keys.onReturnPressed: function(event) { app.submitSettingsProfile(); event.accepted = true }
              }
            }
            Column {
              width: (parent.width - Style.space(10)) / 2
              spacing: 4
              Text {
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
                Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
                Keys.onReturnPressed: function(event) { app.submitSettingsProfile(); event.accepted = true }
              }
            }
          }

          Row {
            width: parent.width
            spacing: Style.space(8)
            Button {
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
              focusable: true
              text: "Reset defaults"
              fontFamily: app.fontFamily; fontSize: Style.font.caption
              foreground: app.foreground; bordered: true
              enabled: app.settingsBusy === ""
              onClicked: app.resetSettingsDefaults()
            }
            Text {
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
                text: "How Incus profiles work"
                color: app.foreground
                font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
              }
              Text {
                width: parent.width
                text: "A profile is a named, reusable bundle of settings and devices. An instance applies its profiles in order, then its own local config overrides them. 'default' is Incus' system profile; 'hako-agent' is Hako's managed profile. Every profile on this Incus host is listed below."
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Style.font.caption
                wrapMode: Text.WordWrap
              }
              Text {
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
              width: Style.space(292)
              spacing: Style.space(5)
              Text {
                text: "ALL INCUS PROFILES  ·  " + String(app.resourceProfiles.length) + " found"
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                font.bold: true; font.letterSpacing: 1.1
              }
              Repeater {
                model: app.resourceProfiles
                delegate: Rectangle {
                  id: profileRow
                  required property var modelData
                  readonly property bool picked: app.settingsProfileSel === modelData.name
                  readonly property bool usedByBox: app.settingsBoxUsesProfile(modelData.name)
                  width: parent.width
                  height: Style.space(58)
                  radius: Style.space(7)
                  color: picked ? Util.alpha(app.selectedText, 0.13)
                    : (profileHover.hovered ? Util.alpha(app.foreground, 0.055) : Util.alpha(app.foreground, 0.025))
                  border.width: picked ? 2 : 1
                  border.color: picked ? Util.alpha(app.selectedText, 0.65) : app.stroke
                  HoverHandler { id: profileHover }
                  MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: app.selectSettingsProfile(profileRow.modelData.name)
                  }
                  Column {
                    anchors.fill: parent
                    anchors.leftMargin: Style.space(8); anchors.rightMargin: Style.space(8)
                    anchors.topMargin: Style.space(5); anchors.bottomMargin: Style.space(4)
                    spacing: 1
                    Row {
                      width: parent.width; spacing: Style.space(5)
                      Text {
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
                          id: roleText
                          anchors.centerIn: parent
                          text: String(profileRow.modelData.role)
                          color: profileRow.modelData.is_hako ? app.selectedText : app.dim
                          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                        }
                      }
                    }
                    Text {
                      width: parent.width
                      text: String(profileRow.modelData.description || "No description")
                      color: app.dim
                      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      elide: Text.ElideRight
                    }
                    Row {
                      width: parent.width; spacing: Style.space(6)
                      Text {
                        text: String(profileRow.modelData.used_by_count) + " instance" + (Number(profileRow.modelData.used_by_count) === 1 ? "" : "s")
                        color: app.dim
                        font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                      }
                      Text {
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
                    width: parent.width - detailRole.width - Style.space(8)
                    text: selectedProfile ? String(selectedProfile.name) : ""
                    color: app.foreground
                    font.family: "monospace"; font.pixelSize: Style.font.body; font.bold: true
                    elide: Text.ElideRight
                  }
                  Text {
                    id: detailRole
                    anchors.verticalCenter: parent.verticalCenter
                    text: selectedProfile ? String(selectedProfile.role) : ""
                    color: selectedProfile && selectedProfile.is_hako ? app.selectedText : app.dim
                    font.family: app.fontFamily; font.pixelSize: Style.font.caption
                  }
                }
                Text {
                  width: parent.width
                  text: selectedProfile ? String(selectedProfile.description || "No description") : ""
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Style.font.caption
                  wrapMode: Text.WordWrap
                }
                Text {
                  width: parent.width
                  text: selectedProfile ? ("Used by: " + (selectedProfile.used_by && selectedProfile.used_by.length > 0
                    ? selectedProfile.used_by.join(", ") : "no instances")) : ""
                  color: app.selectedText
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
                  wrapMode: Text.WordWrap
                }
                Text {
                  text: "CONFIG"
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
                  font.bold: true; font.letterSpacing: 1.0
                  topPadding: 2
                }
                Text {
                  visible: !selectedProfile || !selectedProfile.config_items || selectedProfile.config_items.length === 0
                  text: "No config keys set."
                  color: app.dim
                  font.family: app.fontFamily; font.pixelSize: Style.font.caption
                }
                Repeater {
                  model: selectedProfile && selectedProfile.config_items ? selectedProfile.config_items : []
                  delegate: Text {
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
          visible: app.settingsBusy !== ""
          width: parent.width
          text: app.settingsBusy
          color: app.selectedText
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
          wrapMode: Text.WordWrap
        }
        Text {
          visible: app.settingsError !== ""
          width: parent.width
          text: app.settingsError
          color: app.urgentColor
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
          wrapMode: Text.WordWrap
        }
        Text {
          visible: app.settingsBusy === "" && app.settingsError === ""
          width: parent.width
          text: app.settingsTab === "box" ? "Per-box overrides win over profile defaults · Enter save"
            : (app.settingsTab === "defaults" ? "Defaults affect boxes without overrides · Enter save"
              : "All profiles are read-only except Hako-managed defaults and box overrides")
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
          focusable: true
          visible: app.settingsTab !== "profiles"
          text: "Cancel"
          iconText: "Esc"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeSettingsDialog()
        }
        Button {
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
