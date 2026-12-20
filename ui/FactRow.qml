import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Item {
  id: fr
  property var app
  property string label: ""
  property string value: ""
  property color valueColor: app.foreground
  width: parent ? parent.width : 0
  height: Math.max(Style.space(20), valueText.implicitHeight)
  Text {
    textFormat: Text.PlainText
    anchors.left: parent.left; anchors.top: parent.top
    width: Style.space(86)
    text: fr.label
    color: app.dim
    font.family: app.fontFamily; font.pixelSize: Style.font.caption; font.bold: true
  }
  Text {
    textFormat: Text.PlainText
    id: valueText
    anchors.left: parent.left; anchors.leftMargin: Style.space(90)
    anchors.right: parent.right
    text: fr.value
    color: fr.valueColor
    font.family: "monospace"; font.pixelSize: Style.font.caption
    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
  }
}
