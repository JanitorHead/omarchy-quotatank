pragma ComponentBehavior: Bound

import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui as Ui
import "UsageLogic.js" as UsageLogic

// The account's banked resets, one row per kind (UsageLogic.accountResetKinds): its coin and how many there are,
// what it refills and whether it can be used now, and on the right how long it lasts and the day it is lost.
// Hidden without any.
Column {
  id: root

  property var account: null
  property real nowSeconds: 0
  // Whether Quotatank can apply one from here (the button), and whether it may right now.
  property bool actionable: false
  property bool applyEnabled: true
  property color foreground: Commons.Color.foreground
  property color urgent: Commons.Color.urgent
  property string fontFamily: Style.font.family

  signal applyRequested()

  readonly property var kinds: UsageLogic.accountResetKinds(account, nowSeconds)
  readonly property string note: UsageLogic.accountResetNote(account)
  readonly property color dim: UsageLogic.quiet(foreground, Commons.Color.popups.background)
  // The names line up whatever each row counts.
  readonly property real countWidth: {
    var widest = 0
    for (var i = 0; i < kinds.length; i++) widest = Math.max(widest, countMetrics.advanceWidth("×" + (kinds[i].ready + kinds[i].later)))
    return Math.ceil(widest)
  }

  visible: kinds.length > 0
  spacing: Style.spacing.xl

  FontMetrics {
    id: countMetrics
    font.family: root.fontFamily
    font.pixelSize: Style.font.heading
    font.bold: true
  }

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
      readonly property string countText: kindCount.text
      readonly property string stateText: kindState.text
      readonly property string leftText: kindLeft.text
      readonly property string dayText: kindDay.text
      objectName: "bankedResetKind-" + index
      width: root.width
      implicitHeight: Math.max(coin.implicitHeight, words.implicitHeight, expiry.implicitHeight)
      Accessible.role: Accessible.StaticText
      Accessible.name: [count + " " + name, stateText, kindRefills.text, leftText, dayText].filter(function(part) { return part !== "" }).join(", ")

      ResetCoin {
        id: coin
        objectName: "bankedResetCoin"
        anchors.verticalCenter: parent.verticalCenter
        ready: kind.modelData.ready > 0
        full: kind.modelData.full
        soon: kind.modelData.soon
        label: kind.modelData.label
        foreground: root.foreground
        urgent: root.urgent
        fontFamily: root.fontFamily
      }

      PlainText {
        id: kindCount
        anchors.left: coin.right
        anchors.leftMargin: Style.spacing.lg
        anchors.verticalCenter: parent.verticalCenter
        width: root.countWidth
        text: "×" + kind.count
        color: kind.modelData.ready > 0 ? root.foreground : root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.heading
        font.bold: true
      }

      Column {
        id: words
        anchors.left: kindCount.right
        anchors.leftMargin: Style.spacing.xxl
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
            text: kind.modelData.name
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
