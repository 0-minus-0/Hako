import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: settingsDialogRoot
  property var app
  readonly property bool editingText: settingsMemoryField.activeFocus || settingsCpuField.activeFocus || settingsProcessesField.activeFocus
  function focusFirstField() { settingsMemoryField.forceActiveFocus() }
  visible: app.settingsOpen
  anchors.fill: parent
  anchors.margins: Style.space(10)
  radius: app.cornerRadius
  color: app.background
  border.width: 2
  border.color: app.selectedText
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
          text: "Shared profile & resources"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
        }
      }
    }

    Text {
      width: parent.width
      text: "These limits come from the shared " + (app.profile.name || "hako-agent")
        + " Incus profile. Every Hako box gets the same per-box limits — changing RAM here changes the cap for every box, not only the selected one. Hako has no per-box resource overrides."
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }

    Rectangle {
      width: parent.width
      height: profileCardCol.implicitHeight + Style.space(18)
      radius: Style.space(8)
      color: Util.alpha(app.foreground, 0.045)
      border.width: 1
      border.color: app.stroke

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
            color: app.dim
            font.family: app.fontFamily
            font.pixelSize: Math.max(9, Style.font.caption - 1)
            font.bold: true
            font.letterSpacing: 1.1
          }
          Rectangle {
            id: profileNamePill
            anchors.verticalCenter: parent.verticalCenter
            height: Style.space(19); radius: height / 2
            width: profileNameText.implicitWidth + Style.space(14)
            color: Util.alpha(app.selectedText, 0.13)
            border.width: 1; border.color: Util.alpha(app.selectedText, 0.34)
            Text {
              id: profileNameText
              anchors.centerIn: parent
              text: app.profile.name || "hako-agent"
              color: app.selectedText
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
            text: app.settingsShowProfile ? "Hide profile" : "Show profile"
            fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 1)
            foreground: app.foreground; bordered: true
            horizontalPadding: Style.space(8); verticalPadding: Style.space(1)
            onClicked: app.settingsShowProfile = !app.settingsShowProfile
          }
        }

        Text {
          width: parent.width
          text: "Used by " + String(app.profile.boxes || 0)
            + (app.profile.boxes === 1 ? " box" : " boxes")
            + (Number(app.profile.running || 0) > 0 ? " (" + app.profile.running + " running)" : "")
            + " · same limits on every box · " + (app.profile.command || ("incus profile show " + (app.profile.name || "hako-agent")))
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
          wrapMode: Text.WordWrap
        }

        Column {
          visible: app.settingsShowProfile
          width: parent.width
          spacing: 2
          Rectangle { width: parent.width; height: 1; color: app.stroke }
          Repeater {
            model: app.profile.limits || []
            delegate: Text {
              required property string modelData
              width: parent.width
              text: modelData
              color: app.foreground
              opacity: 0.88
              font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 2)
            }
          }
          Text {
            width: parent.width
            text: "Security, device and mount keys stay fixed."
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
          }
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
      id: settingsMemoryField
      width: parent.width
      foreground: app.foreground
      placeholderText: "4096"
      font.pixelSize: Style.font.body
      text: app.settingsMemory
      hasCursor: true
      enabled: app.settingsBusy === ""
      onTextEdited: { app.settingsMemory = text; app.settingsError = "" }
      Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
      Keys.onReturnPressed: function(event) { app.submitSettings(); event.accepted = true }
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
          id: settingsCpuField
          width: parent.width
          foreground: app.foreground
          placeholderText: "0"
          font.pixelSize: Style.font.body
          text: app.settingsCpu
          hasCursor: false
          enabled: app.settingsBusy === ""
          onTextEdited: { app.settingsCpu = text; app.settingsError = "" }
          Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
          Keys.onReturnPressed: function(event) { app.submitSettings(); event.accepted = true }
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
          id: settingsProcessesField
          width: parent.width
          foreground: app.foreground
          placeholderText: "0"
          font.pixelSize: Style.font.body
          text: app.settingsProcesses
          hasCursor: false
          enabled: app.settingsBusy === ""
          onTextEdited: { app.settingsProcesses = text; app.settingsError = "" }
          Keys.onEscapePressed: function(event) { app.closeSettingsDialog(); event.accepted = true }
          Keys.onReturnPressed: function(event) { app.submitSettings(); event.accepted = true }
        }
      }
    }

    Row {
      width: parent.width
      spacing: Style.space(8)
      Button {
        width: (parent.width - Style.space(8)) / 2
        text: "Allow swap: " + (app.settingsSwap ? "On" : "Off")
        fontFamily: app.fontFamily; fontSize: Style.font.caption
        foreground: app.settingsSwap ? app.selectedText : app.foreground
        bordered: true
        selected: app.settingsSwap
        enabled: app.settingsBusy === ""
        onClicked: app.settingsSwap = !app.settingsSwap
      }
      Button {
        width: (parent.width - Style.space(8)) / 2
        text: "Start on boot: " + (app.settingsAutostart ? "On" : "Off")
        fontFamily: app.fontFamily; fontSize: Style.font.caption
        foreground: app.settingsAutostart ? app.selectedText : app.foreground
        bordered: true
        selected: app.settingsAutostart
        enabled: app.settingsBusy === ""
        onClicked: app.settingsAutostart = !app.settingsAutostart
      }
    }

    Text {
      width: parent.width
      text: "Host capacity: " + String(app.hostResources.cpus || 1) + " CPU cores · "
        + app.formatMemory(app.hostResources.memory_mib || 4096) + " RAM. Each box gets its own limit. Changes apply live where Incus allows, otherwise on the next box start."
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
      wrapMode: Text.WordWrap
    }

    Text {
      visible: app.settingsBusy !== ""
      width: parent.width
      text: app.settingsBusy
      color: app.selectedText
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
    }

    Text {
      visible: app.settingsError !== ""
      width: parent.width
      text: app.settingsError
      color: app.urgentColor
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }

    Item {
      width: parent.width
      height: Style.space(32)
      Button {
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        text: "Reset defaults"
        fontFamily: app.fontFamily; fontSize: Style.font.caption
        foreground: app.foreground; bordered: true
        enabled: app.settingsBusy === ""
        onClicked: app.resetSettingsDefaults()
      }
      Row {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(8)
        Button {
          text: "Cancel"
          iconText: "Esc"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeSettingsDialog()
        }
        Button {
          text: app.settingsBusy !== "" ? "Applying…" : "Save"
          iconText: "Enter"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.selectedText; bordered: true
          selected: true
          enabled: app.settingsBusy === ""
          onClicked: app.submitSettings()
        }
      }
    }
  }
}
