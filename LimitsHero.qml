import QtQuick
import qs.Commons
import qs.Commons as Commons

// The answer at the top of Limits: one figure large ("7h 35m"), and what it means under it ("until the weekly
// limit runs out"). Laid out like the total in Costs. The panel decides the words (Panel.headlineFor).
Column {
  id: root

  property var headline: null
  property color foreground: Commons.Color.foreground
  property color urgent: Commons.Color.urgent
  property color dim: Qt.darker(foreground, 1.55)
  property string fontFamily: Style.font.family
  readonly property string figure: headline ? String(headline.figure || "") : ""
  readonly property string caption: headline ? String(headline.caption || "") : ""

  visible: figure !== ""
  spacing: Style.spacing.xxs

  Accessible.role: Accessible.StaticText
  Accessible.name: figure + (caption !== "" ? " " + caption : "")

  PlainText {
    objectName: "limitsHeroFigure"
    width: parent.width
    text: root.figure
    color: root.headline && root.headline.urgent ? root.urgent : root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.display
    font.weight: Font.DemiBold
    elide: Text.ElideRight
  }

  PlainText {
    objectName: "limitsHeroCaption"
    visible: text !== ""
    width: parent.width
    text: root.caption
    color: root.dim
    font.family: root.fontFamily
    font.pixelSize: Style.font.bodySmall
    wrapMode: Text.WordWrap
  }
}
