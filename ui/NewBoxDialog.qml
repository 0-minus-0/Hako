import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: newBoxDialogRoot
  property var app
  readonly property bool editingText: emptyField.activeFocus || addField.activeFocus || addCmdField.activeFocus
  readonly property bool addFieldFocused: addField.activeFocus
  function focusEmpty() { emptyField.forceActiveFocus() }
  function focusAdd() { addField.forceActiveFocus() }
  visible: app.createOpen
  anchors.fill: parent
  anchors.margins: Style.space(10)
  radius: app.cornerRadius
  color: app.background
  border.width: 2
  border.color: app.selectedText
  z: 20

  MouseArea { anchors.fill: parent; onClicked: {} }

  Column {
    anchors.centerIn: parent
    width: Math.min(parent.width - Style.space(56), Style.space(620))
    spacing: Style.space(11)

    // header
    Row {
      width: parent.width
      spacing: Style.space(11)
      Item {
        width: Style.space(46); height: width
        anchors.verticalCenter: parent.verticalCenter
        Image {
          anchors.fill: parent
          source: String(Qt.resolvedUrl("../assets/badge.png"))
          fillMode: Image.PreserveAspectFit
          sourceSize.width: 92; sourceSize.height: 92
          smooth: true
        }
      }
      Column {
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1
        Text {
          textFormat: Text.PlainText
          text: "Create a new box"
          color: app.foreground
          font.family: app.fontFamily; font.pixelSize: Style.font.title; font.bold: true
        }
        Text {
          textFormat: Text.PlainText
          text: "Pick what goes inside — Hako builds a dedicated Arch machine, sealed from your home."
          color: app.dim
          font.family: app.fontFamily; font.pixelSize: Style.font.caption
        }
      }
    }

    // three ways to create a box
    Row {
      width: parent.width
      spacing: Style.space(8)
      Repeater {
        model: [
          { mode: "agent", num: "1", title: "Agent box", sub: "Hermes TUI · OpenClaw Web UI" },
          { mode: "empty", num: "2", title: "Empty box", sub: "Named TUI workbench" },
          { mode: "app", num: "3", title: "Single app", sub: "One GUI or TUI app" }
        ]
        delegate: Rectangle {
          required property var modelData
          readonly property bool active: app.createMode === modelData.mode
          width: (parent.width - Style.space(16)) / 3
          height: Style.space(60)
          radius: Style.space(10)
          color: active ? Util.alpha(app.selectedText, 0.14)
            : (tabHover.hovered ? Util.alpha(app.foreground, 0.06) : Util.alpha(app.foreground, 0.028))
          border.width: active ? Math.max(2, Style.space(1)) : 1
          border.color: active ? app.selectedText : app.stroke
          Behavior on color { ColorAnimation { duration: Style.duration(100); easing.type: Easing.OutCubic } }

          HoverHandler { id: tabHover }
          MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: app.setCreateMode(modelData.mode)
          }
          Column {
            anchors.left: parent.left; anchors.right: parent.right
            anchors.leftMargin: Style.space(10); anchors.rightMargin: Style.space(8)
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Row {
              spacing: Style.space(6)
              Rectangle {
                width: Style.space(18); height: width; radius: width / 2
                anchors.verticalCenter: parent.verticalCenter
                color: active ? app.selectedText : Util.alpha(app.foreground, 0.09)
                Text {
                  textFormat: Text.PlainText
                  anchors.centerIn: parent
                  text: modelData.num
                  color: active ? app.background : app.dim
                  font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1); font.bold: true
                }
              }
              Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: modelData.title
                color: active ? app.selectedText : app.foreground
                font.family: app.fontFamily; font.pixelSize: Style.font.body; font.bold: true
                elide: Text.ElideRight
              }
            }
            Text {
              textFormat: Text.PlainText
              width: parent.width
              text: modelData.sub
              color: app.dim
              font.family: app.fontFamily; font.pixelSize: Math.max(9, Style.font.caption - 1)
              elide: Text.ElideRight
            }
          }
        }
      }
    }

    PanelSeparator { foreground: app.foreground; strength: 0.10 }

    // -------- 1) agent box
    Column {
      visible: app.createMode === "agent"
      width: parent.width
      spacing: Style.space(8)

      Text {
        textFormat: Text.PlainText
        width: parent.width
        text: "Choose an agent to box. Hermes runs in a terminal (Agent · TUI); OpenClaw opens a local dashboard (Agent · Web UI). Each gets its own Arch machine, settings and memory — only ~/Agents/<agent> is shared as /workspace."
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }

      Repeater {
        model: app.agentChoices
        delegate: Rectangle {
          id: agentRow
          required property var modelData
          required property int index
          readonly property bool boxed: modelData.boxed === true
          readonly property bool picked: app.createAgentSel === index && !boxed
          width: parent.width
          height: Style.space(64)
          radius: Style.space(10)
          color: picked ? Util.alpha(app.selectedText, 0.12)
            : (agentHover.hovered && !boxed ? Util.alpha(app.foreground, 0.055) : Util.alpha(app.foreground, 0.028))
          border.width: picked ? Math.max(2, Style.space(1)) : 1
          border.color: picked ? Util.alpha(app.selectedText, 0.65) : app.stroke
          opacity: boxed ? 0.62 : 1.0

          MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton
            cursorShape: agentRow.boxed ? Qt.ArrowCursor : Qt.PointingHandCursor
            onClicked: {
              if (agentRow.boxed) return
              app.createAgentSel = agentRow.index
              app.createAgentError = ""
              app.focusMain()
            }
            onDoubleClicked: {
              if (agentRow.boxed) return
              app.createAgentSel = agentRow.index
              app.installAgent(String(agentRow.modelData.id), false)
            }
          }
          Row {
            anchors.fill: parent
            anchors.leftMargin: Style.space(11); anchors.rightMargin: Style.space(11)
            spacing: Style.space(10)
            Rectangle {
              width: Style.space(40); height: width; radius: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              color: Util.alpha(app.selectedText, 0.10)
              border.width: 1; border.color: Util.alpha(app.selectedText, agentRow.picked ? 0.45 : 0.18)
              Image {
                anchors.fill: parent; anchors.margins: Style.space(5)
                source: app.iconSource(agentRow.modelData.icon)
                fillMode: Image.PreserveAspectFit
                sourceSize.width: 80; sourceSize.height: 80
                smooth: true
              }
            }
            Column {
              width: parent.width - Style.space(40) - boxAgentBtn.width - Style.space(30)
              anchors.verticalCenter: parent.verticalCenter
              spacing: 1
              Text {
                width: parent.width
                text: String(agentRow.modelData.name || "")
                color: agentRow.picked ? app.selectedText : app.foreground
                font.family: app.fontFamily; font.pixelSize: Math.round(Style.font.body * 1.04); font.bold: true
                textFormat: Text.PlainText
                elide: Text.ElideRight
              }
              Text {
                width: parent.width
                text: String(agentRow.modelData.tagline || agentRow.modelData.vendor || "")
                textFormat: Text.PlainText
                color: app.dim
                font.family: app.fontFamily; font.pixelSize: Style.font.caption
                elide: Text.ElideRight
              }
            }
            Button {
              id: boxAgentBtn
              anchors.verticalCenter: parent.verticalCenter
              text: agentRow.boxed ? "Already boxed" : ("Box " + String(agentRow.modelData.name || "agent"))
              fontFamily: app.fontFamily; fontSize: Style.font.caption
              foreground: agentRow.boxed ? app.dim : app.selectedText
              bordered: true; selected: agentRow.picked && !agentRow.boxed
              onClicked: {
                app.createAgentSel = agentRow.index
                app.installAgent(String(agentRow.modelData.id), false)
              }
            }
          }
          HoverHandler { id: agentHover; enabled: !agentRow.boxed }
        }
      }

      Text {
        textFormat: Text.PlainText
        visible: !app.hasBoxableAgent
        width: parent.width
        text: "Hermes and OpenClaw already have boxes — choose Empty box or Single app for something new."
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
      Text {
        textFormat: Text.PlainText
        visible: app.createAgentError !== ""
        width: parent.width
        text: app.createAgentError
        color: app.urgentColor
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
    }

    // -------- 2) empty box
    Column {
      visible: app.createMode === "empty"
      width: parent.width
      spacing: Style.space(9)

      Text {
        textFormat: Text.PlainText
        width: parent.width
        text: "A clean Arch workbench with no agent — name it, and Hako builds a machine with git, Node.js, npm, Python, pip, base-devel, yay, OpenSSH and ripgrep. It opens straight into a root terminal at /workspace; checkpoints undo mistakes."
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
      TextField {
        id: emptyField
        width: parent.width
        foreground: app.foreground
        placeholderText: "Box name (e.g. scratch, tool-test, build-env)"
        font.pixelSize: Style.font.body
        text: app.emptyName
        hasCursor: true
        onTextEdited: { app.emptyName = text; app.emptyError = "" }
        Keys.onLeftPressed: function(event) { app.fieldArrowNav(emptyField, -1, event) }
        Keys.onRightPressed: function(event) { app.fieldArrowNav(emptyField, 1, event) }
        Keys.onEscapePressed: function(event) { app.closeCreate(); event.accepted = true }
        Keys.onReturnPressed: function(event) { app.submitEmpty(); event.accepted = true }
        Keys.onTabPressed: function(event) {
          app.cycleCreateMode((event.modifiers & Qt.ShiftModifier) ? -1 : 1)
          event.accepted = true
        }
        Keys.onBacktabPressed: function(event) { app.cycleCreateMode(-1); event.accepted = true }
      }
      Text {
        textFormat: Text.PlainText
        width: parent.width
        text: app.emptyPreview()
        color: app.dim
        font.family: "monospace"
        font.pixelSize: Math.max(9, Style.font.caption - 1)
        elide: Text.ElideRight
      }
      Text {
        textFormat: Text.PlainText
        visible: app.emptyError !== ""
        width: parent.width
        text: app.emptyError
        color: app.urgentColor
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
    }

    // -------- 3) single app (package search)
    Column {
      visible: app.createMode === "app"
      width: parent.width
      spacing: Style.space(9)

      Text {
        textFormat: Text.PlainText
        width: parent.width
        text: "Search Arch and Omarchy packages by name or description. Hako builds a dedicated Arch machine, installs just that one package and adds a badged launcher — GUI apps open on your desktop through the box's Wayland/X11 proxy; TUI apps open in a box terminal."
        color: app.dim
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
      TextField {
        id: addField
        width: parent.width
        foreground: app.foreground
        placeholderText: "Search packages… (e.g. btop, browser, editor)"
        font.pixelSize: Style.font.body
        text: app.addPackage
        hasCursor: true
        onTextEdited: { app.addPackage = text; app.schedulePackageSearch() }
        Keys.onLeftPressed: function(event) { app.fieldArrowNav(addField, -1, event) }
        Keys.onRightPressed: function(event) { app.fieldArrowNav(addField, 1, event) }
        Keys.onBacktabPressed: function(event) { app.cycleCreateMode(-1); event.accepted = true }
        Keys.onEscapePressed: function(event) { app.closeCreate(); event.accepted = true }
        Keys.onUpPressed: function(event) {
          if (app.pkgResults.length > 0) { app.movePkgSel(-1); event.accepted = true }
        }
        Keys.onDownPressed: function(event) {
          if (app.pkgResults.length > 0) { app.movePkgSel(1); event.accepted = true }
        }
        Keys.onTabPressed: function(event) {
          if (event.modifiers & Qt.ShiftModifier) {
            app.cycleCreateMode(-1)
            event.accepted = true
            return
          }
          if (app.pkgResults.length > 0 && app.pkgSel >= 0) app.pickSuggestion(app.pkgSel, false)
          else addCmdField.forceActiveFocus()
          event.accepted = true
        }
        Keys.onReturnPressed: function(event) { app.submitAdd(); event.accepted = true }
      }

      // package search results (debounced, keyboard + mouse)
      Rectangle {
        visible: app.addSuggestOpen
        width: parent.width
        height: visible ? sugCol.implicitHeight + Style.space(10) : 0
        radius: Style.space(10)
        color: Util.alpha(app.foreground, 0.035)
        border.width: 1
        border.color: app.stroke
        clip: true

        Column {
          id: sugCol
          x: Style.space(6)
          y: Style.space(5)
          width: parent.width - Style.space(12)
          spacing: 2

          Text {
            textFormat: Text.PlainText
            visible: app.pkgSearching && app.pkgResults.length === 0
            width: parent.width
            leftPadding: Style.space(6)
            topPadding: Style.space(5)
            bottomPadding: Style.space(5)
            text: "Searching packages…"
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Style.font.caption
          }
          Text {
            textFormat: Text.PlainText
            visible: !app.pkgSearching && app.pkgSearchError !== "" && app.pkgResults.length === 0
            width: parent.width
            leftPadding: Style.space(6)
            topPadding: Style.space(5)
            bottomPadding: Style.space(5)
            text: app.pkgSearchError
            color: app.urgentColor
            font.family: app.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }
          Text {
            textFormat: Text.PlainText
            visible: !app.pkgSearching && app.pkgSearchError === "" && app.pkgResults.length === 0
            width: parent.width
            leftPadding: Style.space(6)
            topPadding: Style.space(5)
            bottomPadding: Style.space(5)
            text: "No package found — try another word, or press Enter to try this exact name."
            color: app.dim
            font.family: app.fontFamily; font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
          }
          Repeater {
            model: app.pkgResults
            delegate: Rectangle {
              id: sugRow
              required property var modelData
              required property int index
              readonly property bool picked: app.pkgSel === index
              width: sugCol.width
              height: Style.space(42)
              radius: Style.space(7)
              color: picked ? Util.alpha(app.selectedText, 0.16)
                : (sugHover.hovered ? Util.alpha(app.foreground, 0.05) : "transparent")
              border.width: picked ? 1 : 0
              border.color: Util.alpha(app.selectedText, 0.45)

              Column {
                anchors.fill: parent
                anchors.leftMargin: Style.space(9)
                anchors.rightMargin: Style.space(9)
                anchors.topMargin: Style.space(4)
                spacing: 0
                Row {
                  width: parent.width
                  spacing: Style.space(7)
                  Text {
                    textFormat: Text.PlainText
                    text: String(sugRow.modelData.name || "")
                    color: sugRow.picked ? app.selectedText : app.foreground
                    font.family: "monospace"
                    font.pixelSize: Style.font.caption
                    font.bold: true
                    elide: Text.ElideRight
                    width: Math.min(implicitWidth, parent.width - sugMeta.implicitWidth - Style.space(8))
                  }
                  Text {
                    textFormat: Text.PlainText
                    id: sugMeta
                    text: String(sugRow.modelData.repo || "") + "  " + String(sugRow.modelData.version || "")
                      + (sugRow.modelData.installed ? "  · installed" : "")
                    color: app.dim
                    font.family: app.fontFamily
                    font.pixelSize: Math.max(9, Style.font.caption - 1)
                    elide: Text.ElideRight
                    anchors.verticalCenter: parent.verticalCenter
                  }
                }
                Text {
                  textFormat: Text.PlainText
                  width: parent.width
                  text: String(sugRow.modelData.description || "")
                  color: app.dim
                  font.family: app.fontFamily
                  font.pixelSize: Math.max(9, Style.font.caption - 2)
                  elide: Text.ElideRight
                }
              }

              HoverHandler { id: sugHover }
              MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton
                cursorShape: Qt.PointingHandCursor
                onClicked: app.chooseSuggestion(sugRow.index)
                onDoubleClicked: { app.chooseSuggestion(sugRow.index); app.submitAdd() }
              }
            }
          }
        }
      }

      TextField {
        id: addCmdField
        width: parent.width
        foreground: app.foreground
        placeholderText: "Launch command override (optional)"
        font.pixelSize: Style.font.caption
        text: app.addCommand
        hasCursor: false
        onTextEdited: app.addCommand = text
        Keys.onLeftPressed: function(event) { app.fieldArrowNav(addCmdField, -1, event) }
        Keys.onRightPressed: function(event) { app.fieldArrowNav(addCmdField, 1, event) }
        Keys.onEscapePressed: function(event) { app.closeCreate(); event.accepted = true }
        Keys.onTabPressed: function(event) { addField.forceActiveFocus(); event.accepted = true }
        Keys.onBacktabPressed: function(event) { addField.forceActiveFocus(); event.accepted = true }
        Keys.onReturnPressed: function(event) { app.submitAdd(); event.accepted = true }
      }
      Text {
        textFormat: Text.PlainText
        visible: app.addError !== ""
        width: parent.width
        text: app.addError
        color: app.urgentColor
        font.family: app.fontFamily; font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
    }

    // footer: keyboard hint + cancel / primary action
    Item {
      width: parent.width
      height: Math.max(createButtons.height, Style.space(26))

      Text {
        textFormat: Text.PlainText
        anchors.left: parent.left
        anchors.right: createButtons.left
        anchors.rightMargin: Style.space(10)
        anchors.verticalCenter: parent.verticalCenter
        text: app.createMode === "agent"
          ? "↑↓ pick agent   ←→ tabs   Enter box   Esc cancel"
          : (app.createMode === "empty"
            ? (app.emptyError !== "" ? "Enter retry   ←→ tabs   Esc cancel" : "Enter create   ←→ tabs   Esc cancel")
            : (app.addSuggestOpen && app.pkgResults.length > 0
              ? "↑↓ choose   ←→ tabs   Tab fill   Enter box app"
              : "Type to search   ←→ tabs   Tab command   Enter box app   Esc cancel"))
        color: app.dim
        font.family: app.fontFamily
        font.pixelSize: Math.max(9, Style.font.caption - 1)
        elide: Text.ElideRight
      }
      Row {
        id: createButtons
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(8)
        Button {
          text: "Cancel"
          iconText: "Esc"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.foreground; bordered: true
          onClicked: app.closeCreate()
        }
        Button {
          text: app.createMode === "agent"
            ? (app.selectedCreateAgent()
              ? ("Box " + String(app.selectedCreateAgent().name || "agent"))
              : "Box agent")
            : (app.createMode === "empty" ? "Create empty box" : "Box app")
          iconText: "Enter"
          fontFamily: app.fontFamily; fontSize: Style.font.caption
          foreground: app.hasBoxableAgent || app.createMode !== "agent" ? app.selectedText : app.dim
          bordered: true
          selected: app.createMode !== "agent" || app.hasBoxableAgent
          enabled: app.createMode !== "agent" || app.hasBoxableAgent
          onClicked: app.submitCreate()
        }
      }
    }
  }
}
