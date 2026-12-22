pragma ComponentBehavior: Bound

import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui as Ui
import "UsageLogic.js" as UsageLogic

// The account's next dates in order (UsageLogic.comingUpItems), the day in its own column: a banked reset that
// expires, the limit's reset and the subscription's end. Hidden when there is nothing to list.
Column {
  id: root

  property var account: null
  property real nowSeconds: 0
  // The reading the list was built from: a reset that passes after it stays listed until the next reading.
  property real readingAt: 0
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  readonly property var items: UsageLogic.comingUpItems(root.account, root.nowSeconds, root.readingAt > 0 ? root.readingAt : root.nowSeconds)

  visible: items.length > 0
  spacing: Style.spacing.xs

  readonly property color dim: Qt.darker(foreground, 1.55)
  readonly property real dayWidth: {
    var widest = 0
    for (var i = 0; i < items.length; i++) widest = Math.max(widest, metrics.advanceWidth(items[i].day))
    return Math.ceil(widest)
  }

  FontMetrics {
    id: metrics
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  Ui.PanelSectionHeader {
    objectName: "comingUpHeading"
    text: "Coming up"
    foreground: root.foreground
    fontFamily: root.fontFamily
  }

  Repeater {
    model: root.items

    Item {
      id: item
      required property var modelData
      required property int index

      objectName: "comingUpItem-" + index
      readonly property string day: modelData.day
      readonly property string text: modelData.text
      width: root.width
      implicitHeight: event.implicitHeight

      PlainText {
        text: item.day
        color: root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
      }

      PlainText {
        id: event
        x: root.dayWidth + Style.spacing.xxl
        width: parent.width - x
        text: item.text
        color: root.foreground
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
    }
  }
}
