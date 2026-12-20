import QtQuick
import Quickshell
import Quickshell.Io
import qs.Ui
import qs.Commons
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

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  visible: true

  // Same bar geometry and slot sizing as Omarchy's built-in widgets. The
  // compact colored badge mark is held slightly under Style.bar.iconSize so
  // its bold tile sits comfortably beside neighboring bar icons.
  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    labelText: root.boxedCount > 0 ? String(root.boxedCount) : ""
    fontSize: Style.font.bodySmall
    tooltipText: "Hako: " + root.boxedCount + " boxed · " + root.runningCount + " running"

    iconComponent: Component {
      Item {
        width: Style.bar.iconCanvas
        height: Style.bar.iconCanvas

        // Transparent optical anchor keeps the 16px image at ~10px inside
        // BarIconContent's standard 12px visual icon target.
        Rectangle {
          anchors.centerIn: parent
          width: 19
          height: 19
          color: "transparent"
        }

        Image {
          anchors.centerIn: parent
          width: Style.bar.iconCanvas
          height: Style.bar.iconCanvas
          fillMode: Image.PreserveAspectFit
          sourceSize.width: Math.max(1, Math.round(width * Screen.devicePixelRatio))
          sourceSize.height: Math.max(1, Math.round(height * Screen.devicePixelRatio))
          smooth: true
          source: root.pluginDir + "/assets/bar-mark.svg"
        }
      }
    }

    onPressed: function(buttonCode) {
      if (!root.bar) return
      root.bar.run("omarchy-shell shell toggle io.github.0-minus-0.hako")
    }
  }
}
