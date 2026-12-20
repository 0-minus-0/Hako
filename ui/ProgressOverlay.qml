import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  property var app
  visible: app.overlayOpen
  anchors.fill: parent
  anchors.margins: Style.space(10)
  radius: app.cornerRadius
  color: app.background
  border.width: 2
  border.color: app.job.success === false ? app.urgentColor : app.selectedText
  z: 10

  Column {
    anchors.fill: parent
    anchors.margins: Style.space(22)
    spacing: Style.space(10)

    Row {
      width: parent.width
      spacing: Style.space(10)
      Text {
        textFormat: Text.PlainText
        text: app.jobRunning
          ? ("Boxing " + (app.job.name || "agent") + "…")
          : (app.job.success === true ? "Boxed ✓" : "Could not finish")
        color: app.job.success === false ? app.urgentColor : app.foreground
        font.family: app.fontFamily
        font.pixelSize: Style.font.title
        font.bold: true
      }
      Item { width: parent.width - stateRight.width - Style.space(10); height: 1 }
      Text {
        textFormat: Text.PlainText
        id: stateRight
        text: app.jobRunning
          ? Math.floor((app.job.progress || 0) * 100) + "%  ·  " + app.elapsed + "s"
          : ((app.job.finished && app.job.started) ? Math.max(0, app.job.finished - app.job.started) + "s" : "")
        color: app.job.success === false ? app.urgentColor : app.selectedText
        font.family: app.fontFamily
        font.pixelSize: Style.font.body
        anchors.verticalCenter: parent.verticalCenter
      }
    }

    // progress track: solid fill for measured work + a continuously moving
    // highlight so container creation / first boot never looks frozen.
    Rectangle {
      id: progressTrack
      visible: app.jobRunning
      width: parent.width; height: Style.space(9); radius: height / 2
      color: Util.alpha(app.foreground, 0.10)
      border.width: 1; border.color: Util.alpha(app.foreground, 0.08)
      clip: true

      Rectangle {
        width: Math.max(0, Math.min(parent.width, parent.width * (app.job.progress || 0)))
        height: parent.height; radius: height / 2
        color: Util.alpha(app.selectedText, 0.46)
        Behavior on width { NumberAnimation { duration: Style.duration(180); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut } }
      }
      Rectangle {
        id: progressRunner
        width: Math.max(Style.space(92), progressTrack.width * 0.32)
        height: parent.height; radius: height / 2
        x: -width
        gradient: Gradient {
          orientation: Gradient.Horizontal
          GradientStop { position: 0.0; color: "transparent" }
          GradientStop { position: 0.5; color: app.selectedText }
          GradientStop { position: 1.0; color: "transparent" }
        }
        SequentialAnimation on x {
          running: app.jobRunning && !Style.reduceMotion
          loops: Animation.Infinite
          NumberAnimation {
            from: -progressRunner.width
            to: progressTrack.width
            duration: Style.duration(1250)
            easing.type: Easing.Linear
          }
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      visible: !app.jobRunning && String(app.job.message || "") !== ""
      width: parent.width
      text: String(app.job.message || "")
      color: app.job.success === false ? app.urgentColor : app.foreground
      font.family: app.fontFamily
      font.pixelSize: Style.font.body
      wrapMode: Text.WordWrap
    }

    Column {
      visible: app.jobRunning
      width: parent.width
      spacing: Style.space(5)
      Repeater {
        model: app.jobSteps
        delegate: Row {
          required property var modelData
          width: parent.width
          spacing: Style.space(9)
          Text {
            textFormat: Text.PlainText
            text: modelData.state === "done" ? "󰄬" : (modelData.state === "active" ? "󰔟" : (modelData.state === "failed" ? "󰅚" : "󰄱"))
            color: modelData.state === "done" ? app.selectedText
              : (modelData.state === "failed" ? app.urgentColor : (modelData.state === "active" ? app.selectedText : app.dim))
            font.family: app.fontFamily; font.pixelSize: Style.font.body
            anchors.verticalCenter: parent.verticalCenter
          }
          Text {
            textFormat: Text.PlainText
            width: parent.width - Style.space(28)
            text: modelData.name
            color: modelData.state === "active" ? app.selectedText : app.foreground
            opacity: modelData.state === "pending" ? 0.5 : 1
            font.family: app.fontFamily; font.pixelSize: Style.font.body
            font.bold: modelData.state === "active"
            elide: Text.ElideRight
            anchors.verticalCenter: parent.verticalCenter
          }
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      visible: app.jobRunning && String(app.job.detail || "") !== ""
      width: parent.width
      text: String(app.job.detail || "")
      color: app.foreground; opacity: 0.6
      elide: Text.ElideRight
      font.family: "monospace"; font.pixelSize: Style.font.caption
    }

    Rectangle {
      visible: app.showLog && app.overlayOpen
      width: parent.width
      height: Math.max(Style.space(120), parent.height - (app.jobRunning ? app.jobSteps.length * Style.space(26) : 0) - Style.space(140))
      radius: Style.space(8)
      color: Util.alpha(app.foreground, 0.055)
      border.width: 1; border.color: app.stroke
      Flickable {
        id: logFlick
        anchors.fill: parent; anchors.margins: Style.space(10)
        contentWidth: width; contentHeight: logLabel.implicitHeight; clip: true
        boundsBehavior: Flickable.StopAtBounds
        onContentHeightChanged: contentY = Math.max(0, contentHeight - height)
        Text {
          textFormat: Text.PlainText
          id: logLabel
          width: logFlick.width
          text: app.logText === "" ? "Waiting for output…" : app.logText
          color: app.logText === "" ? app.dim : app.foreground
          wrapMode: Text.WrapAnywhere
          font.family: "monospace"; font.pixelSize: Style.font.caption
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      text: app.jobRunning
        ? (app.showLog ? "Working…   [d] hide log   [q] background" : "Working…   [d] show log   [q] background")
        : "[" + (app.job.success === true ? "Enter" : "Enter") + "] close   [" + (app.showLog ? "d" : "d") + "] " + (app.showLog ? "hide" : "show") + " log   [c] copy log"
      color: app.job.success === false ? app.urgentColor : app.foreground
      opacity: 0.82
      font.family: app.fontFamily; font.pixelSize: Style.font.caption
    }
  }
}
