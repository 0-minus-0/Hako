import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Io
import qs.Ui
import qs.Commons
import qs.Commons as Commons
import "lib/rpc.js" as Rpc

BarWidget {
  id: root
  moduleName: "io.github.0-minus-0.hako"

  readonly property string pluginDir: decodeURIComponent(String(Qt.resolvedUrl(".")).replace(/^file:\/\//, "")).replace(/\/$/, "")
  readonly property int refreshSec: Math.max(3, root.setting("refreshIntervalSec", 10))

  property var agents: []

  readonly property int boxedCount: {
    var n = 0
    for (var i = 0; i < agents.length; i++) if (agents[i].boxed) n++
    return n
  }
  readonly property int runningCount: {
    var n = 0
    for (var i = 0; i < agents.length; i++) if (agents[i].status === "running") n++
    return n
  }
  readonly property color tint: root.bar ? root.bar.barForeground : Commons.Color.foreground

  function refresh() {
    Rpc.call("agents.list", {}, function(err, res) {
      if (err) return
      root.agents = res || []
    })
  }

  Timer {
    interval: root.refreshSec * 1000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: root.refresh()
  }

  Component.onCompleted: {
    Rpc.configure(["/usr/bin/python3", root.pluginDir + "/hako.py"])
    Rpc.attach(bridgeProc)
  }

  Process {
    id: bridgeProc
    stdout: SplitParser { onRead: function(line) { Rpc.handleLine(line) } }
    stderr: SplitParser {
      onRead: function(line) {
        var t = String(line).trim()
        if (t !== "") console.warn("[hako]", t)
      }
    }
    onStarted: Rpc.onStarted()
    onExited: function(code, status) { Rpc.onExited(code) }
  }

  implicitWidth: row.implicitWidth + Style.space(12)
  implicitHeight: root.barSize
  visible: true

  Row {
    id: row
    anchors.centerIn: parent
    spacing: 4

    Item {
      width: Math.round(Style.font.body * 1.2)
      height: width
      anchors.verticalCenter: parent.verticalCenter

      Image {
        id: logoImage
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        sourceSize.width: Math.round(width * Screen.devicePixelRatio)
        sourceSize.height: Math.round(height * Screen.devicePixelRatio)
        source: String(Qt.resolvedUrl("assets/logo.png"))
        visible: false
        layer.enabled: true
      }
      MultiEffect {
        anchors.fill: logoImage
        source: logoImage
        colorization: 1.0
        colorizationColor: root.tint
      }
      Rectangle {
        visible: root.runningCount > 0
        width: 5; height: 5; radius: 2.5
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: -1
        anchors.bottomMargin: -1
        color: root.bar ? root.bar.barForeground : Commons.Color.accent
        SequentialAnimation on opacity {
          running: root.runningCount > 0
          loops: Animation.Infinite
          NumberAnimation { to: 0.3; duration: 1000; easing.type: Easing.InOutSine }
          NumberAnimation { to: 1.0; duration: 1000; easing.type: Easing.InOutSine }
        }
      }
    }

    Text {
      text: String(root.boxedCount)
      color: root.tint
      font.family: root.bar ? root.bar.fontFamily : Style.font.family
      font.pixelSize: Style.font.caption
      font.bold: true
      anchors.verticalCenter: parent.verticalCenter
      visible: root.boxedCount > 0
    }
  }

  MouseArea {
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: {
      if (root.bar) root.bar.run("omarchy-shell shell toggle io.github.0-minus-0.hako")
    }
    onEntered: {
      if (root.bar) root.bar.showTooltip(root, "Hako: " + root.boxedCount + " boxed · " + root.runningCount + " running")
    }
    onExited: if (root.bar) root.bar.hideTooltip(root)
  }
}
