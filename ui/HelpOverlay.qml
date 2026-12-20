import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: helpOverlayRoot
  property var app

  function maxScroll() {
    return Math.max(0, helpFlick.contentHeight - helpFlick.height)
  }
  function scrollTo(y) {
    helpFlick.contentY = Math.max(0, Math.min(maxScroll(), y))
  }
  function scrollBy(dir) {
    scrollTo(helpFlick.contentY + dir * Style.space(44))
  }
  function scrollPage(dir) {
    scrollTo(helpFlick.contentY + dir * Math.max(Style.space(60), helpFlick.height * 0.8))
  }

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
      textFormat: Text.PlainText
      text: "Hako — box types, keys & idea"
      color: app.foreground
      font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
    }
    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: "Hako runs AI agents and apps in separate Arch Linux machines inside Incus. Each box has root inside its own machine; only ~/Agents/<agent> is shared as /workspace (also linked at /root/workspace), the host home stays sealed, and Incus snapshots make mistakes reversible."
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }

    Flickable {
      id: helpFlick
      width: parent.width
      height: Math.max(0, parent.height - Style.space(108))
      contentWidth: width
      contentHeight: helpCol.implicitHeight
      clip: true
      boundsBehavior: Flickable.StopAtBounds

      Column {
        id: helpCol
        width: helpFlick.width
        spacing: Style.space(8)

        Text {
          textFormat: Text.PlainText
          text: "BOX TYPES"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
          font.bold: true; font.letterSpacing: 1.1
        }
        Repeater {
          model: [
            { badge: "Agent · TUI", desc: "AI agent that runs in a terminal inside its own box. Opens in a box terminal." },
            { badge: "Agent · Web UI", desc: "AI agent with a local web dashboard inside its own box. Opens the dashboard in your browser." },
            { badge: "GUI app", desc: "Desktop application in its own box. Opens as a normal window on your desktop through the box's Wayland/X11 proxy." },
            { badge: "TUI app", desc: "Terminal application in its own box. Opens in a box terminal." },
            { badge: "Empty box", desc: "Named Arch workbench with no agent: git, Node.js, Python and base-devel. Opens a root terminal in /workspace." }
          ]
          delegate: Row {
            required property var modelData
            width: helpFlick.width
            spacing: Style.space(9)
            Rectangle {
              width: Style.space(128); height: Style.space(21)
              radius: height / 2
              color: Util.alpha(app.selectedText, 0.10)
              border.width: 1; border.color: Util.alpha(app.selectedText, 0.30)
              Text {
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: modelData.badge
                color: app.selectedText
                font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1); font.bold: true
              }
            }
            Text {
              textFormat: Text.PlainText
              width: helpFlick.width - Style.space(137)
              text: modelData.desc
              color: app.foreground
              opacity: 0.86
              font.family: app.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
          }
        }

        PanelSeparator { foreground: app.foreground; strength: 0.10 }

        Text {
          textFormat: Text.PlainText
          text: "KEYS"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
          font.bold: true; font.letterSpacing: 1.1
        }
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
              { key: "← →  ↑ ↓", name: "Settings: switch sections / move controls" },
              { key: "PgUp  PgDn", name: "Scroll Settings and this Help" },
              { key: "q", name: "Hide (keep state)" },
              { key: "r  F5", name: "Refresh boxes" },
              { key: "?", name: "This help" },
              { key: "n", name: "New box: agent, empty box, or single app" },
              { key: "a", name: "New box → Single app package search" },
              { key: ",", name: "Settings: this box, defaults & Incus profiles" },
              { key: "e", name: "Edit box: icon, title, notes & command" },
              { key: "b", name: "Box the selected agent (install)" },
              { key: "s", name: "Run setup wizard in the box" },
              { key: "o", name: "Open the agent (TUI / dashboard / app)" },
              { key: "i", name: "Copy host agent settings & keys into box" },
              { key: "t", name: "Open box terminal (root)" },
              { key: "w", name: "Open workspace folder on host" },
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
                  textFormat: Text.PlainText
                  id: hk
                  anchors.centerIn: parent
                  text: modelData.key
                  color: app.selectedText
                  font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1); font.bold: true
                }
              }
              Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: modelData.name
                color: app.foreground
                font.family: app.fontFamily; font.pixelSize: Style.font.caption
              }
            }
          }
        }
      }
    }
    Text {
      textFormat: Text.PlainText
      text: "↑↓ PgUp PgDn scroll · Esc or ? to close"
      color: app.selectedText
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
    }
  }
}
