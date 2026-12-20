import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Rectangle {
  property var app
  visible: app.working !== ""
  anchors.fill: parent
  anchors.margins: Style.space(10)
  radius: app.cornerRadius
  color: Util.alpha(app.background, 0.86)
  z: 25
  Column {
    anchors.centerIn: parent
    spacing: Style.space(10)
    Image {
      anchors.horizontalCenter: parent.horizontalCenter
      width: Style.space(46); height: width
      fillMode: Image.PreserveAspectFit
      sourceSize.width: 92; sourceSize.height: 92
      smooth: true
      source: String(Qt.resolvedUrl("../assets/badge.png"))
    }
    Text {
      textFormat: Text.PlainText
      anchors.horizontalCenter: parent.horizontalCenter
      text: app.working
      color: app.foreground
      font.family: app.fontFamily
      font.pixelSize: Style.font.body
    }
  }
}
