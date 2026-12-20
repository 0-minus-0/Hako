import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  property var app
  visible: app.helpOpen
  anchors.fill: parent
  anchors.margins: Style.space(10)
  radius: app.cornerRadius
  color: app.background
  border.width: 1; border.color: app.selectedText
  z: 30
  MouseArea { anchors.fill: parent; onClicked: app.helpOpen = false }
  Column {
    anchors.fill: parent
    anchors.margins: Style.space(24)
    spacing: Style.space(8)

    Text {
      text: "Hako — keys & idea"
      color: app.foreground
      font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
    }
    Text {
      width: parent.width
      text: "Every agent gets its own full Arch Linux machine inside Incus. The agent is root inside its box; only ~/Agents/<agent> is shared as /workspace, and the host home stays sealed. Incus snapshots make mistakes reversible. Press n on New box to choose an Agent box (Hermes or OpenClaw), a named Empty box (git, Node, Python, base-devel, yay) or Single app (one GUI or terminal package)."
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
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
              color: Util.alpha(app.foreground, 0.07)
              Text {
                id: hk
                anchors.centerIn: parent
                text: modelData.key
                color: app.selectedText
                font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1); font.bold: true
              }
            }
            Text {
              anchors.verticalCenter: parent.verticalCenter
              text: modelData.name
              color: app.foreground
              font.family: app.fontFamily; font.pixelSize: Style.font.caption
            }
          }
        }
      }
    }
    Text {
      text: "Esc or ? to close"
      color: app.selectedText
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
    }
  }
}
