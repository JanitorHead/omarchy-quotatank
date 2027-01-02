import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui as Ui
import "UsageLogic.js" as UsageLogic

// Something could not be read: what failed, why, and the button that fixes it or tries again.
Ui.BorderSurface {
  id: root

  property string title: ""
  property string message: ""
  // No button without a label.
  property string actionText: ""
  property string actionTooltip: ""
  property bool actionEnabled: true
  property color foreground: Commons.Color.foreground
  property color urgent: Commons.Color.urgent
  property string fontFamily: Style.font.family
  signal acted()

  implicitHeight: content.implicitHeight + contentTopInset + contentBottomInset
  color: Qt.rgba(urgent.r, urgent.g, urgent.b, 0.09)
  borderSpec: Border.flat(Qt.rgba(urgent.r, urgent.g, urgent.b, 0.4), Style.spacing.hairline)
  padding: Style.spacing.xxl

  Column {
    id: content
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.top: parent.top
    anchors.leftMargin: root.contentLeftInset
    anchors.rightMargin: root.contentRightInset
    anchors.topMargin: root.contentTopInset
    spacing: Style.spacing.labelGap

    PlainText {
      objectName: "failureTitle"
      width: parent.width
      text: root.title
      color: root.urgent
      font.family: root.fontFamily
      font.pixelSize: Style.font.body
      font.bold: true
      wrapMode: Text.WordWrap
    }

    PlainText {
      objectName: "failureMessage"
      visible: text !== ""
      width: parent.width
      text: root.message
      color: UsageLogic.quiet(root.foreground, Commons.Color.popups.background)
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
      wrapMode: Text.WordWrap
    }

    Ui.Button {
      objectName: "failureAction"
      visible: root.actionText !== ""
      enabled: root.actionEnabled
      text: root.actionText
      bordered: true
      foreground: root.foreground
      fontFamily: root.fontFamily
      fontSize: Style.font.bodySmall
      focusable: true
      tooltipText: root.actionTooltip
      onClicked: root.acted()
    }
  }
}
