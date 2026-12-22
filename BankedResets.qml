pragma ComponentBehavior: Bound

import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui as Ui
import "UsageLogic.js" as UsageLogic

// The account's banked resets, one row per kind (UsageLogic.accountResetKinds): its coins, what it refills and
// whether it can be used now, and on the right how long it lasts and the day it is lost. Hidden without any.
Column {
  id: root

  property var account: null
  property real nowSeconds: 0
  // Whether Quotatank can apply one from here (the button), and whether it may right now.
  property bool actionable: false
  property bool applyEnabled: true
  property color foreground: Commons.Color.foreground
  property color urgent: Commons.Color.urgent
  property color surface: Commons.Color.popups.background
  property string fontFamily: Style.font.family

  signal applyRequested()

  readonly property var kinds: UsageLogic.accountResetKinds(account, nowSeconds)
  readonly property string note: UsageLogic.accountResetNote(account)
  readonly property color dim: Qt.darker(foreground, 1.55)
  // More coins than this in one row become one coin and a count.
  readonly property int maxCoins: 3
  // The names line up whatever each row holds.
  readonly property real coinSize: Style.space(30)
  readonly property real coinStep: Style.space(20)
  readonly property int widestStack: {
    var widest = 1
    for (var i = 0; i < kinds.length; i++) widest = Math.max(widest, coinsShown(kinds[i]))
    return widest
  }

  function coinsShown(kind) {
    var count = kind.ready + kind.later
    return count > maxCoins ? 1 : count
  }

  visible: kinds.length > 0
  spacing: Style.spacing.xl

  Item {
    width: parent.width
    implicitHeight: Math.max(title.implicitHeight, noteText.implicitHeight)

    Ui.PanelSectionHeader {
      id: title
      text: "Banked resets"
      foreground: root.foreground
      fontFamily: root.fontFamily
    }

    PlainText {
      id: noteText
      objectName: "bankedResetNote"
      anchors.left: title.right
      anchors.leftMargin: Style.spacing.controlGap
      anchors.right: parent.right
      anchors.baseline: title.baseline
      horizontalAlignment: Text.AlignRight
      text: root.note
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      elide: Text.ElideRight
    }
  }

  Repeater {
    model: root.kinds

    Item {
      id: kind
      required property var modelData
      required property int index
      readonly property int count: modelData.ready + modelData.later
      readonly property string name: kindName.text
      readonly property string stateText: kindState.text
      readonly property string leftText: kindLeft.text
      readonly property string dayText: kindDay.text
      objectName: "bankedResetKind-" + index
      width: root.width
      implicitHeight: Math.max(root.coinSize, words.implicitHeight, expiry.implicitHeight)
      Accessible.role: Accessible.StaticText
      Accessible.name: [count + " " + modelData.name, stateText, kindRefills.text, leftText, dayText].filter(function(part) { return part !== "" }).join(", ")

      Item {
        id: coins
        anchors.verticalCenter: parent.verticalCenter
        width: root.coinSize + (root.widestStack - 1) * root.coinStep
        height: root.coinSize

        Repeater {
          model: root.coinsShown(kind.modelData)

          ResetCoin {
            required property int index
            objectName: "bankedResetCoin-" + index
            x: index * root.coinStep
            // The first coin lies on top, so the ones ready now stay whole.
            z: -index
            size: root.coinSize
            ready: index < kind.modelData.ready
            full: kind.modelData.full
            soon: kind.modelData.soon
            label: kind.modelData.label
            foreground: root.foreground
            urgent: root.urgent
            surface: root.surface
            fontFamily: root.fontFamily
          }
        }
      }

      Column {
        id: words
        anchors.left: coins.right
        anchors.leftMargin: Style.spacing.xl
        anchors.right: expiry.left
        anchors.rightMargin: Style.spacing.controlGap
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.spacing.xxs

        Item {
          width: parent.width
          implicitHeight: kindName.implicitHeight

          PlainText {
            id: kindName
            width: Math.min(implicitWidth, parent.width - kindState.implicitWidth - Style.spacing.md)
            text: (kind.count > root.maxCoins ? kind.count + " × " : "") + kind.modelData.name
            color: kind.modelData.ready > 0 ? root.foreground : root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            font.bold: true
            elide: Text.ElideRight
          }

          PlainText {
            id: kindState
            anchors.left: kindName.right
            anchors.leftMargin: Style.spacing.md
            anchors.baseline: kindName.baseline
            text: kind.modelData.ready > 0 && kind.modelData.later > 0
              ? kind.modelData.ready + " ready, " + kind.modelData.later + " later"
              : kind.modelData.ready > 0 ? "ready" : "later"
            color: kind.modelData.ready > 0 ? Commons.Color.accent : root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
          }
        }

        PlainText {
          id: kindRefills
          visible: text !== ""
          width: parent.width
          text: kind.modelData.refills !== "" ? "refills " + kind.modelData.refills : ""
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
          elide: Text.ElideRight
        }
      }

      Column {
        id: expiry
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.spacing.xxs

        PlainText {
          id: kindLeft
          visible: text !== ""
          anchors.right: parent.right
          text: kind.modelData.left
          color: kind.modelData.soon ? root.urgent : kind.modelData.ready > 0 ? root.foreground : root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.body
          font.bold: true
        }

        PlainText {
          id: kindDay
          visible: text !== ""
          anchors.right: parent.right
          text: kind.modelData.day !== "" ? "expires " + kind.modelData.day : ""
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }
      }
    }
  }

  Ui.Button {
    objectName: "bankedResetApply"
    visible: root.actionable
    text: "Apply…"
    bordered: true
    focusable: true
    enabled: root.applyEnabled
    foreground: root.foreground
    fontFamily: root.fontFamily
    onClicked: root.applyRequested()
  }
}
