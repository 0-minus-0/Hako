import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Item {
  property var app
  visible: !app.systemReady
  width: parent.width
  height: parent.height - app.headerHeight - Style.space(28) - app.contentSpacing * 2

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
      source: String(Qt.resolvedUrl("../assets/badge.png"))
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      text: "Give your agents their own computer."
      color: app.foreground
      font.family: app.fontFamily
      font.pixelSize: Style.font.title
      font.bold: true
      wrapMode: Text.WordWrap
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      text: "Hako builds each agent its own full Arch Linux machine with Incus — root inside, your home sealed. Incus is the engine; Hako sets it up once."
      color: app.dim
      font.family: app.fontFamily
      font.pixelSize: Style.font.body
      wrapMode: Text.WordWrap
    }

    Column {
      width: parent.width
      spacing: Style.space(7)

      Repeater {
        model: [
          { label: "Incus installed", ok: app.system.incus_present === true,
            detail: app.system.incus_present === true ? "" : "The container engine — installed once by the setup script" },
          { label: "Incus reachable", ok: app.system.incus_ok === true,
            detail: app.system.incus_ok === true ? "" : String(app.system.incus_error || "") },
          { label: "Machine profile ready", ok: app.system.profile_ok === true,
            detail: app.system.profile_ok === true ? "Arch + Omarchy repo, systemd, GUI proxies" : String(app.system.profile_error || "Imported automatically when Incus is reachable") },
          { label: "Host tools", ok: app.hostToolsMissing.length === 0,
            detail: app.hostToolsMissing.length === 0 ? "" : "Missing: " + app.hostToolsMissing.join(", ") }
        ]
        delegate: Row {
          required property var modelData
          width: parent.width
          spacing: Style.space(10)
          Rectangle {
            width: Style.space(22); height: width; radius: width / 2
            anchors.top: parent.top
            color: modelData.ok ? Util.alpha(app.selectedText, 0.16) : Util.alpha(app.foreground, 0.06)
            border.width: 1
            border.color: modelData.ok ? Util.alpha(app.selectedText, 0.5) : app.stroke
            Text {
              textFormat: Text.PlainText
              anchors.centerIn: parent
              text: modelData.ok ? "󰄬" : "󰄱"
              color: modelData.ok ? app.selectedText : app.dim
              font.family: app.fontFamily; font.pixelSize: Style.font.caption
            }
          }
          Column {
            width: parent.width - Style.space(32)
            spacing: 1
            Text {
              textFormat: Text.PlainText
              text: modelData.label
              color: modelData.ok ? app.foreground : app.foreground
              font.family: app.fontFamily; font.pixelSize: Style.font.body
              font.bold: !modelData.ok
            }
            Text {
              textFormat: Text.PlainText
              visible: String(modelData.detail || "") !== ""
              width: parent.width
              text: String(modelData.detail || "")
              color: app.dim
              font.family: app.fontFamily; font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
            }
          }
        }
      }
    }

    Rectangle {
      width: parent.width
      height: adminNotice.implicitHeight + Style.space(18)
      radius: Style.space(8)
      color: Util.alpha(app.warningColor, 0.08)
      border.width: 1
      border.color: Util.alpha(app.warningColor, 0.38)

      Text {
        id: adminNotice
        textFormat: Text.PlainText
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: Style.space(10)
        anchors.rightMargin: Style.space(10)
        anchors.topMargin: Style.space(9)
        text: "If your account is not already in incus-admin, setup asks before adding it. incus-admin gives your desktop account full administrative control over the local Incus daemon — equivalent to root for its containers, profiles, storage and devices. Hako adds no passwordless sudo rules. You can decline and ask an administrator to prepare Incus access instead."
        color: app.foreground
        font.family: app.fontFamily
        font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
    }

    Row {
      anchors.horizontalCenter: parent.horizontalCenter
      spacing: Style.space(10)
      Button {
        text: "Set up Hako"
        iconText: "s"
        fontFamily: app.fontFamily
        fontSize: Style.font.body
        foreground: app.selectedText
        selected: true
        bordered: true
        onClicked: app.runHostSetup()
      }
      Button {
        text: "Recheck"
        iconText: "r"
        fontFamily: app.fontFamily
        fontSize: Style.font.body
        foreground: app.foreground
        bordered: true
        onClicked: app.refreshAll()
      }
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      text: "Setup uses Omarchy's supported omarchy-pkg-add workflow for missing host tools, enables the Incus socket, initializes Incus if needed and imports Hako's profile automatically. If it asks before joining incus-admin, nothing is changed until you confirm; after a fresh group add, log out and back in once."
      color: app.dim
      opacity: 0.8
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }
  }
}
