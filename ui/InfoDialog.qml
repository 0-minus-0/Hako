import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: infoDialogRoot
  property var app
  readonly property bool editingText: infoNameField.activeFocus || infoTaglineField.activeFocus || infoDescriptionField.activeFocus || infoCommandField.activeFocus
  function focusFirstField() { infoNameField.forceActiveFocus() }
  visible: app.infoOpen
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
          source: String(Qt.resolvedUrl("../assets/badge.png"))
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
          color: app.foreground
          font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
        }
        Text {
          text: "Rename & notes"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
        }
      }
    }

    Text {
      width: parent.width
      text: "Rename this box and add your own tagline or notes. The container and workspace folder keep their internal names."
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }

    TextField {
      id: infoNameField
      width: parent.width
      foreground: app.foreground
      placeholderText: "Box name"
      font.pixelSize: Style.font.body
      text: app.infoName
      hasCursor: true
      enabled: app.infoBusy === ""
      onTextEdited: { app.infoName = text; app.infoError = "" }
      Keys.onEscapePressed: function(event) { app.closeInfoDialog(); event.accepted = true }
      Keys.onReturnPressed: function(event) { app.submitInfo(); event.accepted = true }
    }

    TextField {
      id: infoTaglineField
      width: parent.width
      foreground: app.foreground
      placeholderText: "Tagline (optional)"
      font.pixelSize: Style.font.body
      text: app.infoTagline
      hasCursor: false
      enabled: app.infoBusy === ""
      onTextEdited: { app.infoTagline = text; app.infoError = "" }
      Keys.onEscapePressed: function(event) { app.closeInfoDialog(); event.accepted = true }
      Keys.onReturnPressed: function(event) { app.submitInfo(); event.accepted = true }
    }

    Text {
      width: parent.width
      text: "Description / notes (optional)"
      color: app.dim
      font.family: app.fontFamily
      font.pixelSize: Math.max(9, Style.font.caption - 1)
    }

    Rectangle {
      width: parent.width
      height: Style.space(96)
      radius: app.cornerRadius
      color: Util.alpha(app.foreground, infoDescriptionField.activeFocus ? 0.06 : 0.035)
      border.width: infoDescriptionField.activeFocus ? Math.max(2, Style.space(1)) : 1
      border.color: infoDescriptionField.activeFocus ? app.selectedText : app.stroke
      TextEdit {
        id: infoDescriptionField
        anchors.fill: parent
        anchors.margins: Style.space(8)
        clip: true
        activeFocusOnTab: true
        color: app.foreground
        selectByMouse: true
        selectionColor: Util.alpha(app.selectedText, 0.35)
        selectedTextColor: app.foreground
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: TextEdit.Wrap
        text: app.infoDescription
        enabled: app.infoBusy === ""
        onTextChanged: if (app.infoOpen) { app.infoDescription = text; app.infoError = "" }
        Keys.onEscapePressed: function(event) { app.closeInfoDialog(); event.accepted = true }
        Keys.onPressed: function(event) {
          if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
              && (event.modifiers & Qt.ControlModifier)) {
            app.submitInfo(); event.accepted = true
          }
        }
      }
      Text {
        anchors.left: parent.left; anchors.leftMargin: Style.space(10)
        anchors.top: parent.top; anchors.topMargin: Style.space(8)
        visible: app.infoDescription === ""
        enabled: false
        text: "Add notes about what this box is for…"
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
      }
    }

    TextField {
      id: infoCommandField
      visible: app.infoCanCommand
      width: parent.width
      foreground: app.foreground
      placeholderText: "Launch command inside the box"
      font.pixelSize: Style.font.caption
      text: app.infoCommand
      hasCursor: false
      enabled: app.infoBusy === ""
      onTextEdited: { app.infoCommand = text; app.infoError = "" }
      Keys.onEscapePressed: function(event) { app.closeInfoDialog(); event.accepted = true }
      Keys.onReturnPressed: function(event) { app.submitInfo(); event.accepted = true }
    }

    Text {
      visible: app.infoBusy !== ""
      width: parent.width
      text: app.infoBusy
      color: app.selectedText
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
    }

    Text {
      visible: app.infoError !== ""
      width: parent.width
      text: app.infoError
      color: app.urgentColor
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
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
        text: app.infoCanCommand ? "Enter save · Ctrl+Enter in notes · Esc cancel" : "Enter save · Esc cancel"
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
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
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeInfoDialog()
        }
        Button {
          text: app.infoBusy === "Saving…" ? "Saving…" : "Save"
          iconText: "Enter"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.selectedText; bordered: true
          selected: true
          enabled: app.infoBusy === "" && app.infoName.trim() !== ""
          onClicked: app.submitInfo()
        }
      }
    }
  }
}
