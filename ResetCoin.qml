import QtQuick
import QtQuick.Shapes
import qs.Commons
import qs.Commons as Commons

// One banked reset as a coin whose rim is the refresh arrow. A full reset has a solid core; a reset for one
// limit is hollow and names it ("F", "5h"). Bright when it can be used now, dim while it waits, urgent when it is
// about to be lost.
Item {
  id: root

  property bool ready: true
  property bool full: false
  property bool soon: false
  property string label: ""
  property real size: Style.space(30)
  property color foreground: Commons.Color.foreground
  property color accent: Commons.Color.accent
  property color urgent: Commons.Color.urgent
  // Painted under the coin, so coins that overlap cover each other.
  property color surface: Commons.Color.popups.background
  property string fontFamily: Style.font.family

  readonly property color tone: soon ? urgent : ready ? accent : Qt.rgba(foreground.r, foreground.g, foreground.b, 0.42)
  readonly property real rim: Math.max(1, size / 15)
  readonly property real arcRadius: size / 2 - rim * 1.6
  // The rim ends at the top, where the arrowhead closes the turn.
  readonly property real tipAngle: 262 * Math.PI / 180
  readonly property real tipX: size / 2 + arcRadius * Math.cos(tipAngle)
  readonly property real tipY: size / 2 + arcRadius * Math.sin(tipAngle)
  readonly property real head: Math.max(2.5, size * 0.13)

  implicitWidth: size
  implicitHeight: size

  Rectangle {
    anchors.fill: parent
    radius: width / 2
    color: root.surface
  }

  // The core: solid for a full reset, a faint tint otherwise.
  Rectangle {
    anchors.centerIn: parent
    width: root.full ? (root.arcRadius - root.rim * 1.7) * 2 : root.size
    height: width
    radius: width / 2
    color: root.full ? root.tone : Qt.rgba(root.tone.r, root.tone.g, root.tone.b, root.ready ? 0.14 : 0.06)
  }

  Shape {
    anchors.fill: parent
    preferredRendererType: Shape.CurveRenderer

    ShapePath {
      strokeColor: root.tone
      strokeWidth: root.rim
      capStyle: ShapePath.RoundCap
      fillColor: "transparent"

      PathAngleArc {
        centerX: root.size / 2
        centerY: root.size / 2
        radiusX: root.arcRadius
        radiusY: root.arcRadius
        startAngle: -34
        sweepAngle: 296
      }
    }

    ShapePath {
      strokeColor: "transparent"
      strokeWidth: 0
      fillColor: root.tone
      startX: root.tipX
      startY: root.tipY - root.head

      PathLine { x: root.tipX + root.head * 1.5; y: root.tipY }
      PathLine { x: root.tipX; y: root.tipY + root.head }
      PathLine { x: root.tipX; y: root.tipY - root.head }
    }
  }

  PlainText {
    anchors.centerIn: parent
    visible: text !== ""
    text: root.label
    color: root.full ? root.surface : root.ready ? root.foreground : root.tone
    font.family: root.fontFamily
    font.pixelSize: Math.max(6, Math.round(root.size * 0.32))
    font.bold: true
  }
}
