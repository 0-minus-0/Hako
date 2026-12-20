import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

CursorSurface {
  id: ar
  property var app
  property string actionId: ""
  property string label: ""
  property string keyText: ""
  property string sub: ""
  property bool destructive: false
  property bool primary: false
  signal triggered()

  width: parent ? parent.width : implicitWidth
  height: Style.space(36)
  foreground: app.foreground
  accent: app.selectedText
  hasCursor: app.focusSection === "detail" && app.detailIndex === app.actionIndex(ar.actionId)
  onHasCursorChanged: if (hasCursor) Qt.callLater(function() {
    if (ar && app && typeof app.ensureActionVisible === "function") app.ensureActionVisible(ar)
  })

  Button {
    anchors.fill: parent
    leftAlign: true
    text: ar.sub !== "" ? (ar.label + "  ·  " + ar.sub) : ar.label
    iconText: ar.keyText
    fontFamily: app.fontFamily
    fontSize: Style.font.caption
    foreground: ar.destructive ? app.urgentColor : (ar.primary ? app.selectedText : app.foreground)
    bordered: true
    selected: ar.hasCursor
    onClicked: {
      app.focusAction(ar.actionId)
      ar.triggered()
    }
  }
}
