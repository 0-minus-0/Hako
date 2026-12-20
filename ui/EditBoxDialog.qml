import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: editDialogRoot
  property var app
  readonly property bool editingText: editNameField.activeFocus || editTaglineField.activeFocus
    || editDescriptionField.activeFocus || editCommandField.activeFocus || editIconUrlField.activeFocus
  function itemFor(id) {
    switch (id) {
    case "name": return editNameField
    case "tagline": return editTaglineField
    case "description": return editDescriptionField
    case "command": return editCommandField
    case "url": return editIconUrlField
    case "choose": return editChooseButton
    case "resetIcon": return editResetButton
    case "undoIcon": return editUndoButton
    case "cancel": return editCancelButton
    case "save": return editSaveButton
    }
    return null
  }
  function editControlOrder() {
    var raw = ["name", "tagline", "description"]
    if (app.editCanCommand) raw.push("command")
    raw.push("url", "choose", "resetIcon", "undoIcon", "cancel", "save")
    var out = []
    for (var i = 0; i < raw.length; i++) {
      var it = itemFor(raw[i])
      if (it && it.visible !== false && it.enabled !== false) out.push(raw[i])
    }
    return out
  }
  function activeEditFocusId() {
    var ids = ["name", "tagline", "description", "command", "url", "choose", "resetIcon", "undoIcon", "cancel", "save"]
    for (var i = 0; i < ids.length; i++) {
      var it = itemFor(ids[i])
      if (it && it.activeFocus) return ids[i]
    }
    return ""
  }
  function moveEditFocus(fromId, dir) {
    var order = editControlOrder()
    if (order.length === 0) return
    var idx = order.indexOf(fromId)
    var next = idx < 0 ? (dir > 0 ? 0 : order.length - 1)
      : (idx + dir + order.length) % order.length
    var target = itemFor(order[next])
    if (target) target.forceActiveFocus()
  }
  function handleEditTab(fromId, event) {
    var dir = (event.modifiers & Qt.ShiftModifier) ? -1 : 1
    moveEditFocus(fromId, dir)
    event.accepted = true
  }
  function focusFirstField() { editNameField.forceActiveFocus() }
  Component.onCompleted: {
    var ids = ["name", "tagline", "description", "command", "url", "choose", "resetIcon", "undoIcon", "cancel", "save"]
    for (var i = 0; i < ids.length; i++) {
      var it = itemFor(ids[i])
      if (it) it.activeFocusOnTab = false
    }
  }
  visible: app.editOpen
  anchors.fill: parent
  anchors.margins: Style.space(10)
  radius: app.cornerRadius
  color: app.background
  border.width: 2
  border.color: app.selectedText
  z: 35

  MouseArea { anchors.fill: parent; onClicked: {} }
  Keys.onEscapePressed: function(event) { app.closeEditDialog(); event.accepted = true }
  Keys.onTabPressed: function(event) {
    editDialogRoot.handleEditTab(editDialogRoot.activeEditFocusId(), event)
  }
  Keys.onBacktabPressed: function(event) {
    editDialogRoot.moveEditFocus(editDialogRoot.activeEditFocusId(), -1)
    event.accepted = true
  }

  Column {
    anchors.centerIn: parent
    width: Math.min(parent.width - Style.space(48), Style.space(680))
    spacing: Style.space(8)

    // header
    Row {
      width: parent.width
      spacing: Style.space(11)
      Rectangle {
        width: Style.space(44); height: width
        radius: Style.space(10)
        anchors.verticalCenter: parent.verticalCenter
        color: Util.alpha(app.selectedText, 0.14)
        border.width: 1
        border.color: Util.alpha(app.selectedText, 0.35)
        Image {
          anchors.fill: parent
          anchors.margins: Style.space(5)
          source: app.iconSource(app.editPreviewIcon)
          fillMode: Image.PreserveAspectFit
          sourceSize.width: 96; sourceSize.height: 96
          smooth: true
        }
      }
      Column {
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1
        Text {
          textFormat: Text.PlainText
          text: "Edit box"
          color: app.foreground
          font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
        }
        Text {
          textFormat: Text.PlainText
          text: app.editBoxName + "  ·  " + app.editKindLabel
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: "Change the icon, title, tagline, notes and launch command in one save. The container, internal ID and workspace folder keep their names."
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }

    Rectangle {
      width: parent.width
      height: editKindCol.implicitHeight + Style.space(12)
      radius: Style.space(8)
      color: Util.alpha(app.foreground, 0.035)
      border.width: 1
      border.color: app.stroke
      Column {
        id: editKindCol
        anchors.left: parent.left; anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(10)
        spacing: 2
        Text {
          textFormat: Text.PlainText
          text: "WHAT THIS BOX IS"
          color: app.dim
          font.family: app.fontFamily
          font.pixelSize: Math.max(9, Style.font.caption - 1)
          font.bold: true; font.letterSpacing: 1.1
        }
        Text {
          textFormat: Text.PlainText
          width: parent.width
          text: app.editKindLabel + " — " + app.editKindDescription
          color: app.foreground
          opacity: 0.9
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
          wrapMode: Text.WordWrap
        }
      }
    }

    Row {
      width: parent.width
      spacing: Style.space(8)
      Column {
        width: (parent.width - Style.space(8)) * 0.44
        spacing: 3
        Text {
          textFormat: Text.PlainText
          text: "Title"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
        }
        TextField {
          id: editNameField
          width: parent.width
          foreground: app.foreground
          placeholderText: "Box title"
          font.pixelSize: Style.font.body
          text: app.editBoxName
          hasCursor: true
          enabled: app.editBusy === ""
          onTextEdited: { app.editBoxName = text; app.editError = "" }
          Keys.onTabPressed: function(event) { editDialogRoot.handleEditTab("name", event) }
          Keys.onBacktabPressed: function(event) { editDialogRoot.moveEditFocus("name", -1); event.accepted = true }
          Keys.onEscapePressed: function(event) { app.closeEditDialog(); event.accepted = true }
          Keys.onReturnPressed: function(event) { app.submitEdit(); event.accepted = true }
        }
      }
      Column {
        width: parent.width - ((parent.width - Style.space(8)) * 0.44) - Style.space(8)
        spacing: 3
        Text {
          textFormat: Text.PlainText
          text: "Tagline (optional)"
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
        }
        TextField {
          id: editTaglineField
          width: parent.width
          foreground: app.foreground
          placeholderText: "One-line summary on the card"
          font.pixelSize: Style.font.body
          text: app.editTagline
          hasCursor: false
          enabled: app.editBusy === ""
          onTextEdited: { app.editTagline = text; app.editError = "" }
          Keys.onTabPressed: function(event) { editDialogRoot.handleEditTab("tagline", event) }
          Keys.onBacktabPressed: function(event) { editDialogRoot.moveEditFocus("tagline", -1); event.accepted = true }
          Keys.onEscapePressed: function(event) { app.closeEditDialog(); event.accepted = true }
          Keys.onReturnPressed: function(event) { app.submitEdit(); event.accepted = true }
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: "Description / notes (optional)"
      color: app.dim
      font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
    }
    Rectangle {
      width: parent.width
      height: Style.space(76)
      radius: app.cornerRadius
      color: Util.alpha(app.foreground, editDescriptionField.activeFocus ? 0.06 : 0.035)
      border.width: editDescriptionField.activeFocus ? Math.max(2, Style.space(1)) : 1
      border.color: editDescriptionField.activeFocus ? app.selectedText : app.stroke
      TextEdit {
        id: editDescriptionField
        anchors.fill: parent
        anchors.margins: Style.space(8)
        clip: true
        activeFocusOnTab: true
        textFormat: TextEdit.PlainText
        color: app.foreground
        selectByMouse: true
        selectionColor: Util.alpha(app.selectedText, 0.35)
        selectedTextColor: app.foreground
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: TextEdit.Wrap
        text: app.editDescription
        enabled: app.editBusy === ""
        onTextChanged: if (app.editOpen) { app.editDescription = text; app.editError = "" }
        Keys.onEscapePressed: function(event) { app.closeEditDialog(); event.accepted = true }
        Keys.onTabPressed: function(event) { editDialogRoot.handleEditTab("description", event) }
        Keys.onBacktabPressed: function(event) { editDialogRoot.moveEditFocus("description", -1); event.accepted = true }
        Keys.onPressed: function(event) {
          if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
              && (event.modifiers & Qt.ControlModifier)) {
            app.submitEdit(); event.accepted = true
          }
        }
      }
      Text {
        textFormat: Text.PlainText
        anchors.left: parent.left; anchors.leftMargin: Style.space(10)
        anchors.top: parent.top; anchors.topMargin: Style.space(8)
        visible: app.editDescription === ""
        enabled: false
        text: "What is this box for? Anything you want to remember…"
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
      }
    }

    Column {
      visible: app.editCanCommand
      width: parent.width
      spacing: 3
      Text {
        textFormat: Text.PlainText
        text: "Launch command inside the box"
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
      }
      TextField {
        id: editCommandField
        width: parent.width
        foreground: app.foreground
        placeholderText: "e.g. zeditor --new"
        font.pixelSize: Style.font.caption
        text: app.editCommand
        hasCursor: false
        enabled: app.editBusy === ""
        onTextEdited: { app.editCommand = text; app.editError = "" }
        Keys.onTabPressed: function(event) { editDialogRoot.handleEditTab("command", event) }
        Keys.onBacktabPressed: function(event) { editDialogRoot.moveEditFocus("command", -1); event.accepted = true }
        Keys.onEscapePressed: function(event) { app.closeEditDialog(); event.accepted = true }
        Keys.onReturnPressed: function(event) { app.submitEdit(); event.accepted = true }
      }
    }

    // icon + URL
    Row {
      width: parent.width
      spacing: Style.space(10)
      Rectangle {
        width: Style.space(56); height: width
        radius: Style.space(11)
        anchors.verticalCenter: parent.verticalCenter
        color: Util.alpha(app.foreground, 0.035)
        border.width: 1
        border.color: app.stroke
        Image {
          anchors.fill: parent
          anchors.margins: Style.space(6)
          source: app.editPreviewIcon !== "" ? app.iconSource(app.editPreviewIcon) : ""
          fillMode: Image.PreserveAspectFit
          sourceSize.width: 112; sourceSize.height: 112
          smooth: true
        }
      }
      Column {
        width: parent.width - Style.space(56) - Style.space(10)
        spacing: Style.space(4)
        Row {
          width: parent.width
          spacing: Style.space(6)
          Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: "Icon"
            color: app.foreground
            font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
          }
          Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, parent.width - iconButtons.width - Style.space(8) - Style.space(60))
            text: app.editIconMode === "reset" ? "Will reset on save"
              : (app.editIconMode === "file" ? "Selected file"
                : (app.editIconMode === "url" ? "Fetched on save"
                  : (app.editIconHasCustom ? "Custom icon" : "Default icon")))
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
            elide: Text.ElideRight
          }
          Row {
            id: iconButtons
            spacing: Style.space(5)
            Button {
              focusable: true
              id: editChooseButton
              text: "Choose image…"
              fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 1)
              foreground: app.foreground; bordered: true
              enabled: app.editBusy === ""
              onClicked: app.pickEditIconFile()
            }
            Button {
              focusable: true
              id: editResetButton
              text: "Reset"
              fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 1)
              foreground: app.editIconMode === "reset" ? app.selectedText : app.foreground
              bordered: true
              selected: app.editIconMode === "reset"
              enabled: app.editBusy === "" && (app.editIconHasCustom || app.editIconMode !== "keep")
              onClicked: app.setEditIconMode("reset")
            }
            Button {
              focusable: true
              id: editUndoButton
              visible: app.editIconMode !== "keep"
              text: "Undo"
              fontFamily: app.fontFamily; fontSize: Math.max(9, Style.font.caption - 1)
              foreground: app.foreground; bordered: true
              enabled: app.editBusy === ""
              onClicked: app.setEditIconMode("keep")
            }
          }
        }
        TextField {
          id: editIconUrlField
          width: parent.width
          foreground: app.foreground
          placeholderText: "Icon or website URL (e.g. https://notion.so or a PNG/SVG link)"
          font.pixelSize: Style.font.caption
          text: app.editIconUrl
          hasCursor: false
          enabled: app.editBusy === ""
          onTextEdited: {
            app.editIconUrl = text
            app.editIconMode = text.trim() === "" ? "keep" : "url"
            app.editError = ""
          }
          Keys.onTabPressed: function(event) { editDialogRoot.handleEditTab("url", event) }
          Keys.onBacktabPressed: function(event) { editDialogRoot.moveEditFocus("url", -1); event.accepted = true }
          Keys.onEscapePressed: function(event) { app.closeEditDialog(); event.accepted = true }
          Keys.onReturnPressed: function(event) { app.submitEdit(); event.accepted = true }
        }
        Text {
          width: parent.width
          textFormat: Text.StyledText
          text: "PNG, SVG, JPG or WebP · max 4 MB · find icons at <a href=\"https://dashboardicons.com/\">dashboardicons.com</a>"
          color: app.dim
          linkColor: app.selectedText
          font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
          wrapMode: Text.WordWrap
          onLinkActivated: function(url) {
            if (url === "https://dashboardicons.com/") Qt.openUrlExternally(url)
          }
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      visible: app.editBusy !== ""
      width: parent.width
      text: app.editBusy
      color: app.selectedText
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
    }
    Text {
      textFormat: Text.PlainText
      visible: app.editError !== ""
      width: parent.width
      text: app.editError
      color: app.urgentColor
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
    }

    Item {
      width: parent.width
      height: Style.space(32)
      Text {
        textFormat: Text.PlainText
        anchors.left: parent.left
        anchors.right: buttonsRow.left
        anchors.rightMargin: Style.space(10)
        anchors.verticalCenter: parent.verticalCenter
        text: "Enter save · Ctrl+Enter in notes · Esc cancel"
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 2)
        elide: Text.ElideRight
      }
      Row {
        id: buttonsRow
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(8)
        Button {
          id: editCancelButton
          focusable: true
          text: "Cancel"
          iconText: "Esc"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeEditDialog()
        }
        Button {
          id: editSaveButton
          focusable: true
          text: app.editBusy !== "" ? "Saving…" : "Save changes"
          iconText: "Enter"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.selectedText; bordered: true
          selected: true
          enabled: app.editBusy === "" && app.editBoxName.trim() !== ""
          onClicked: app.submitEdit()
        }
      }
    }
  }
}
