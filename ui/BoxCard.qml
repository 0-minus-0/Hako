import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Item {
  property var app
  property int boxIndex: 0
  property var box: ({})
  width: 0
  height: 0
  property bool hasCursor: false


  Rectangle {
    id: tile
    anchors.fill: parent
    anchors.rightMargin: Style.space(10)
    anchors.bottomMargin: Style.space(10)
    radius: Style.cornerRadius
    color: hasCursor ? Util.alpha(app.foreground, 0.085) : Util.alpha(app.foreground, 0.035)
    border.width: hasCursor ? Math.max(2, Style.space(2)) : 1
    border.color: hasCursor ? app.selectedText : app.stroke
    Behavior on color { ColorAnimation { duration: Style.duration(120); easing.type: Easing.OutCubic } }

    // soft accent wash in the top-left when selected
    Rectangle {
      visible: hasCursor
      anchors.fill: parent
      radius: tile.radius
      opacity: 0.06
      gradient: Gradient {
        orientation: Gradient.Horizontal
        GradientStop { position: 0.0; color: app.selectedText }
        GradientStop { position: 0.55; color: "transparent" }
      }
    }

    MouseArea {
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onClicked: {
        app.selectIndex(boxIndex)
        app.focusMain()
      }
      onDoubleClicked: {
        app.selectIndex(boxIndex)
        app.primaryAction()
      }
    }

    Row {
      anchors.fill: parent
      anchors.topMargin: Style.space(16)
      anchors.bottomMargin: Style.space(16)
      anchors.leftMargin: Style.space(16)
      anchors.rightMargin: Style.space(16)
      spacing: Style.space(13)

      // agent logo tile
      Rectangle {
        width: Style.space(48); height: width; radius: Style.space(12)
        anchors.top: parent.top
        color: Util.alpha(app.selectedText, 0.10)
        border.width: 1
        border.color: Util.alpha(app.selectedText, hasCursor ? 0.45 : 0.20)
        Image {
          anchors.fill: parent; anchors.margins: 7
          source: app.iconSource(box.icon)
          fillMode: Image.PreserveAspectFit
          sourceSize.width: 72; sourceSize.height: 72
          smooth: true
        }
      }

      Column {
        width: parent.width - Style.space(48) - Style.space(13)
        spacing: Style.space(3)

        Item {
          width: parent.width
          height: Style.space(24)
          Text {
            anchors.left: parent.left
            anchors.right: statusPill.left
            anchors.rightMargin: Style.space(8)
            anchors.verticalCenter: parent.verticalCenter
            text: String(box.name || "")
            color: hasCursor ? app.selectedText : app.foreground
            font.family: app.fontFamily
            font.pixelSize: Math.round(Style.font.body * 1.08)
            font.bold: true
            textFormat: Text.PlainText
            elide: Text.ElideRight
          }
          // status pill
          Rectangle {
            id: statusPill
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: Style.space(20)
            radius: height / 2
            width: statusRow.implicitWidth + Style.space(14)
            color: Util.alpha(app.foreground, 0.045)
            border.width: 1
            border.color: Util.alpha(app.foreground, 0.13)
            Row {
              id: statusRow
              anchors.centerIn: parent
              spacing: 5
              Rectangle {
                width: 6; height: 6; radius: 3
                anchors.verticalCenter: parent.verticalCenter
                color: app.statusColor(box)
                SequentialAnimation on opacity {
                  running: box.status === "running" && !Style.reduceMotion
                  loops: Animation.Infinite
                  NumberAnimation { to: 0.3; duration: Style.duration(900); easing.type: Easing.InOutSine }
                  NumberAnimation { to: 1.0; duration: Style.duration(900); easing.type: Easing.InOutSine }
                }
              }
              Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: app.statusLabel(box)
                color: box.status === "running" && box.configured ? app.foreground : app.dim
                font.family: app.fontFamily
                font.pixelSize: Math.max(9, Style.font.caption - 1)
              }
            }
          }
        }

        Text {
          width: parent.width
          text: String(box.tagline || "")
          textFormat: Text.PlainText
          color: app.dim
          font.family: app.fontFamily
          font.pixelSize: Style.font.caption
          elide: Text.ElideRight
        }

        Rectangle {
          height: Style.space(18)
          width: cardKindText.implicitWidth + Style.space(14)
          radius: height / 2
          color: Util.alpha(app.kindColor(box), 0.10)
          border.width: 1
          border.color: Util.alpha(app.kindColor(box), 0.30)
          Text {
            textFormat: Text.PlainText
            id: cardKindText
            anchors.centerIn: parent
            text: app.badgeLabel(box)
            color: app.kindColor(box)
            font.family: app.fontFamily
            font.pixelSize: Math.max(9, Style.font.caption - 1)
            font.bold: true
          }
        }

        Item { width: 1; height: Style.space(2) }

        // bottom facts row
        Row {
          spacing: Style.space(10)
          Text {
            textFormat: Text.PlainText
            text: "root inside"
            color: app.dim
            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
          }
          Text {
            textFormat: Text.PlainText
            text: "·"; color: app.dim; font.family: app.fontFamily; font.pixelSize: Style.font.caption
          }
          Text {
            textFormat: Text.PlainText
            text: box.boxed ? (box.snapshots ? box.snapshots.length + (box.snapshots.length === 1 ? " checkpoint" : " checkpoints") : "0 checkpoints") : "sealed from host"
            color: app.dim
            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
          }
          Text {
            textFormat: Text.PlainText
            visible: !!(box.boxed && box.id === "openclaw" && box.gateway)
            text: "·"; color: app.dim; font.family: app.fontFamily; font.pixelSize: Style.font.caption
          }
          Text {
            textFormat: Text.PlainText
            visible: !!(box.boxed && box.id === "openclaw" && box.gateway)
            text: "gateway live"
            color: app.accent
            font.family: "monospace"; font.pixelSize: Math.max(9, Style.font.caption - 1)
          }
        }
      }
    }

  }
}
