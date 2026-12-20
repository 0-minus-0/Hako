import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: iconDialogRoot
  property var app
  readonly property bool editingText: iconField.activeFocus
  function focusFirstField() { iconField.forceActiveFocus() }
  visible: app.iconOpen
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
        Image {
          anchors.fill: parent
          anchors.margins: Style.space(6)
          source: app.iconSource(app.iconPreview)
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
          color: app.foreground
          font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
        }
        Text {
          text: app.iconBoxName
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
        }
      }
    }

    Text {
      width: parent.width
      text: "Choose an image from this PC, or paste a full image link or website URL. For a website Hako tries its apple-touch-icon, /apple-touch-icon.png, icon links and favicon automatically."
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }

    Text {
      width: parent.width
      textFormat: Text.StyledText
      text: "Find icons at <a href=\"https://dashboardicons.com/\">dashboardicons.com</a> — copy a PNG or SVG link and paste it below."
      color: app.dim
      linkColor: app.selectedText
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
      onLinkActivated: function(url) {
        if (url === "https://dashboardicons.com/") Qt.openUrlExternally(url)
      }
    }

    TextField {
      id: iconField
      width: parent.width
      foreground: app.foreground
      placeholderText: "https://notion.so or https://.../icon.png"
      font.pixelSize: Style.font.body
      text: app.iconUrl
      hasCursor: true
      enabled: app.iconBusy === ""
      onTextEdited: { app.iconUrl = text; app.iconError = "" }
      Keys.onEscapePressed: function(event) { app.closeIconDialog(); event.accepted = true }
      Keys.onReturnPressed: function(event) { app.submitIconUrl(); event.accepted = true }
    }

    Text {
      width: parent.width
      text: "PNG, SVG, JPG or WebP · max 4 MB · e.g. https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/notion.png"
      color: app.dim
      font.family: app.fontFamily
      font.pixelSize: Math.max(9, Style.font.caption - 1)
      wrapMode: Text.WrapAtWordBoundaryOrAnywhere
    }

    Text {
      visible: app.iconBusy !== ""
      width: parent.width
      text: app.iconBusy
      color: app.selectedText
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
    }

    Text {
      visible: app.iconError !== ""
      width: parent.width
      text: app.iconError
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
        text: "Choose image file…"
        fontFamily: app.fontFamily; fontSize: Style.font.caption
        foreground: app.foreground; bordered: true
        enabled: app.iconBusy === ""
        onClicked: app.pickIconFile()
      }

      Row {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(8)

        Button {
          visible: app.iconHasCustom
          text: "Reset to default"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          enabled: app.iconBusy === ""
          onClicked: app.resetIconFromDialog()
        }
        Button {
          text: "Cancel"
          iconText: "Esc"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeIconDialog()
        }
        Button {
          text: app.iconBusy === "Fetching icon…" ? "Fetching…" : "Fetch icon"
          iconText: "Enter"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.selectedText; bordered: true
          selected: app.iconUrl.trim() !== ""
          enabled: app.iconBusy === "" && app.iconUrl.trim() !== ""
          onClicked: app.submitIconUrl()
        }
      }
    }
  }
}
