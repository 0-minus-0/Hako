import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BorderSurface {
  id: detailCard
  property var app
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

  anchors.right: parent.right
  anchors.top: parent.top
  anchors.bottom: parent.bottom
  width: app.detailWidth
  radius: Style.cornerRadius
  color: Util.alpha(app.foreground, 0.03)
  borderSpec: app.focusSection === "detail"
    ? Border.flat(app.selectedText, Math.max(1, Style.space(2)))
    : Border.flat(app.stroke, Math.max(1, Style.space(1)))
  padding: Style.space(14)

  MouseArea { anchors.fill: parent; onClicked: app.focusMain() }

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
          text: app.detailTitle()
          textFormat: Text.PlainText
          color: app.foreground
          font.family: app.fontFamily
          font.pixelSize: Style.font.title
          font.bold: true
          elide: Text.ElideRight
        }
        Rectangle {
          id: detailHeadPill
          visible: app.currentAgent() !== null && app.currentAgent().newBox !== true
          height: Style.space(20); radius: height / 2
          width: dhRow.implicitWidth + Style.space(14)
          color: Util.alpha(app.foreground, 0.045)
          border.width: 1; border.color: Util.alpha(app.foreground, 0.13)
          anchors.verticalCenter: parent.verticalCenter
          Row {
            id: dhRow
            anchors.centerIn: parent
            spacing: 5
            Rectangle {
              width: 6; height: 6; radius: 3
              anchors.verticalCenter: parent.verticalCenter
              color: app.currentAgent() ? app.statusColor(app.currentAgent()) : app.dim
            }
            Text {
              textFormat: Text.PlainText
              anchors.verticalCenter: parent.verticalCenter
              text: app.currentAgent() ? app.statusLabel(app.currentAgent()) : ""
              color: app.dim
              font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
            }
          }
        }
      }
      Text {
        textFormat: Text.PlainText
        visible: app.currentAgent() !== null && app.currentAgent().newBox !== true && String(app.currentAgent().vendor || "") !== ""
        text: app.currentAgent() ? String(app.currentAgent().vendor || "") + (app.currentAgent().status === "running" && app.currentAgent().mem_anon > 0 ? "  ·  " + app.fmtBytes(app.currentAgent().mem_anon) + " used" : "") : ""
        color: app.dim
        font.family: app.fontFamily
        font.pixelSize: Style.font.caption
      }
    }

    PanelSeparator { foreground: app.foreground; strength: 0.10 }

    Flickable {
      id: detailFlick
      width: parent.width
      height: parent.height - Style.space(52) - app.contentSpacing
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
          visible: app.currentAgent() !== null && app.currentAgent().newBox === true
          width: parent.width
          spacing: Style.space(8)
          Text {
            textFormat: Text.PlainText
            width: parent.width
            text: "Create a new box"
            color: app.foreground
            font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
          }
          Text {
            textFormat: Text.PlainText
            width: parent.width
            text: "Pick what goes inside — Hako builds a dedicated Arch machine for it, sealed from your home, with a shared workspace and reversible checkpoints."
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }
          Column {
            width: parent.width
            spacing: Style.space(5)
            topPadding: Style.space(2)
            Text {
              textFormat: Text.PlainText
              width: parent.width
              text: "1   Agent box  ·  Hermes or OpenClaw in its own machine"
              color: app.foreground; opacity: 0.86
              font.family: app.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
            Text {
              textFormat: Text.PlainText
              width: parent.width
              text: "2   Empty box  ·  named Arch workbench with git, Node.js, Python, base-devel and yay"
              color: app.foreground; opacity: 0.86
              font.family: app.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
            Text {
              textFormat: Text.PlainText
              width: parent.width
              text: "3   Single app  ·  search Arch and Omarchy packages and get a badged launcher"
              color: app.foreground; opacity: 0.86
              font.family: app.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
          }
          Text {
            textFormat: Text.PlainText
            width: parent.width
            text: "Press Enter or n to open the chooser."
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Style.font.caption
          }
        }

        // ---- description
        Text {
          visible: app.currentAgent() !== null && app.currentAgent().newBox !== true
          width: parent.width
          text: app.currentAgent() ? String(app.currentAgent().description || app.currentAgent().tagline || "") : ""
          color: app.foreground
          opacity: 0.86
          font.family: app.fontFamily
          font.pixelSize: Style.font.caption
          wrapMode: Text.WordWrap
          textFormat: Text.PlainText
          lineHeight: 1.15
        }

        // ---- facts
        Column {
          visible: app.currentAgent() !== null && app.currentAgent().newBox !== true && app.currentAgent().boxed === true
          width: parent.width
          spacing: Style.space(5)

          Text {
            textFormat: Text.PlainText
            text: "INSIDE THE BOX"
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
            font.bold: true; font.letterSpacing: 1.1
            topPadding: Style.space(2)
          }
          FactRow {
            app: detailCard.app
            label: "kind"
            value: app.badgeLabel(app.currentAgent())
            valueColor: app.kindColor(app.currentAgent())
          }
          Text {
            textFormat: Text.PlainText
            visible: app.currentAgent() !== null && app.currentAgent().newBox !== true
            width: parent.width
            text: app.currentAgent() ? String(app.currentAgent().kind_description || "") : ""
            color: app.dim
            font.family: app.fontFamily
            font.pixelSize: Math.max(9, Style.font.caption - 1)
            wrapMode: Text.WordWrap
            lineHeight: 1.1
            bottomPadding: Style.space(3)
          }
          FactRow {
            app: detailCard.app
            label: "machine"
            value: app.currentAgent() ? app.currentAgent().container + (app.currentAgent().ipv4 ? "  ·  " + app.currentAgent().ipv4 : "") : ""
          }
          FactRow {
            app: detailCard.app
            label: "user"
            value: "root (inside only)"
          }
          FactRow {
            app: detailCard.app
            label: "workspace"
            value: app.currentAgent() ? app.workspaceLabel(app.currentAgent()) : ""
          }
          FactRow {
            app: detailCard.app
            label: "desktop access"
            value: app.currentAgent() && app.currentAgent().desktop_access === true
              ? "enabled · Wayland/X11/audio/GPU" : "off · opt-in in Settings"
            valueColor: app.currentAgent() && app.currentAgent().desktop_access === true
              ? app.warningColor : app.dim
          }
          FactRow {
            app: detailCard.app
            visible: app.currentAgent() !== null && app.currentAgent().newBox !== true
              && app.currentAgent().type !== "empty" && String(app.currentAgent().package || "") !== ""
            label: "package"
            value: app.currentAgent() ? String(app.currentAgent().package || "") : ""
          }
          FactRow {
            app: detailCard.app
            visible: app.currentAgent() !== null && app.currentAgent().status === "running" && (app.currentAgent().mem_current || 0) > 0
            label: "memory"
            value: app.currentAgent() ? app.fmtBytes(app.currentAgent().mem_anon) + " used  ·  " + app.fmtBytes(app.currentAgent().mem_file) + " cache" : ""
          }
          FactRow {
            app: detailCard.app
            visible: app.currentAgent() !== null && app.currentAgent().newBox !== true && app.currentAgent().type === "empty"
            label: "tools"
            value: "git · node · npm · python · base-devel · yay"
          }
          FactRow {
            app: detailCard.app
            visible: app.currentAgent() !== null && app.currentAgent().id === "openclaw" && app.currentAgent().status === "running"
            label: "gateway"
            value: app.currentAgent() && app.currentAgent().gateway ? "● running on 127.0.0.1" : "○ stopped"
            valueColor: app.currentAgent() && app.currentAgent().gateway ? app.accent : app.dim
          }
          FactRow {
            app: detailCard.app
            visible: app.currentAgent() !== null && Array.isArray(app.currentAgent().snapshots) && app.currentAgent().snapshots.length > 0
            label: "checkpoints"
            value: (app.currentAgent() && Array.isArray(app.currentAgent().snapshots) && app.currentAgent().snapshots.length > 0)
              ? app.currentAgent().snapshots.length + "  ·  latest " + app.fmtDate(app.currentAgent().snapshots[0].created) : ""
          }

          // isolation chips
          Flow {
            width: parent.width
            topPadding: Style.space(4)
            spacing: Style.space(5)
            Repeater {
              model: app.limitChips
              delegate: Rectangle {
                required property string modelData
                height: Style.space(19); radius: height / 2
                width: chipLabel.implicitWidth + Style.space(14)
                color: Util.alpha(app.selectedText, 0.07)
                border.width: 1; border.color: Util.alpha(app.selectedText, 0.22)
                Text {
                  textFormat: Text.PlainText
                  id: chipLabel
                  anchors.centerIn: parent
                  text: modelData
                  color: app.dim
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
            visible: app.currentAgent() !== null
            text: app.focusSection === "detail" ? "Actions · j/k + Enter" : "Actions · Tab to focus"
            foreground: app.foreground
            fontFamily: app.fontFamily
            opacity: 0.9
          }

          Repeater {
            model: app.currentActions
            delegate: ActionRow {
              app: detailCard.app
              required property var modelData
              actionId: modelData.id
              label: modelData.label
              keyText: modelData.key || ""
              sub: modelData.sub || ""
              destructive: modelData.destructive === true
              primary: modelData.primary === true
              onTriggered: app.runAction(modelData.id)
            }
          }
        }

        // ---- checkpoints list
        Column {
          visible: app.currentAgent() !== null && app.currentAgent().newBox !== true &&
                   Array.isArray(app.currentAgent().snapshots) && app.currentAgent().snapshots.length > 0
          width: parent.width
          spacing: Style.space(4)
          topPadding: Style.space(4)

          Text {
            textFormat: Text.PlainText
            text: "CHECKPOINTS"
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
            font.bold: true; font.letterSpacing: 1.1
          }
          Repeater {
            model: app.currentAgent() && Array.isArray(app.currentAgent().snapshots) ? app.currentAgent().snapshots.slice(0, 4) : []
            delegate: Rectangle {
              required property var modelData
              width: parent.width
              height: Style.space(26)
              radius: Style.space(6)
              color: Util.alpha(app.foreground, 0.04)
              Row {
                anchors.fill: parent
                anchors.leftMargin: Style.space(8)
                anchors.rightMargin: Style.space(4)
                spacing: Style.space(6)
                Text {
                  textFormat: Text.PlainText
                  anchors.verticalCenter: parent.verticalCenter
                  width: parent.width - restoreBtn.width - delBtn.width - Style.space(16)
                  text: String(modelData.name) + "   " + app.fmtDate(modelData.created)
                  color: app.dim
                  elide: Text.ElideMiddle
                  font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
                }
                Button {
                  id: restoreBtn
                  anchors.verticalCenter: parent.verticalCenter
                  text: "Restore"
                  fontFamily: app.fontFamily
                  fontSize: Math.max(9, Style.font.caption - 1)
                  horizontalPadding: Style.space(7)
                  verticalPadding: Style.space(2)
                  foreground: app.foreground
                  bordered: true
                  onClicked: app.restoreCheckpoint(app.currentAgent(), String(modelData.name))
                }
                Button {
                  id: delBtn
                  anchors.verticalCenter: parent.verticalCenter
                  text: "󰆴"
                  fontFamily: app.fontFamily
                  fontSize: Math.max(9, Style.font.caption - 1)
                  horizontalPadding: Style.space(7)
                  verticalPadding: Style.space(2)
                  foreground: app.urgentColor
                  bordered: true
                  onClicked: app.deleteCheckpoint(app.currentAgent(), String(modelData.name))
                }
              }
            }
          }
        }
      }
    }
  }
}
