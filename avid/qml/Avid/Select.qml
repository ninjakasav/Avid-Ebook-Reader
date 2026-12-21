pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Templates as T

// Design component "Select": a muted label, the current value and a chevron.
T.ComboBox {
    id: control

    property string label: ""

    Accessible.name: label.length > 0 ? qsTr("%1: %2").arg(label).arg(displayText) : displayText

    implicitWidth: 200
    implicitHeight: 32
    leftPadding: Theme.space3
    rightPadding: Theme.space2
    font: Theme.fontUiBody
    opacity: enabled ? 1 : 0.4

    indicator: Icon {
        x: control.width - width - control.rightPadding
        anchors.verticalCenter: parent.verticalCenter
        name: "chevron-down"
        color: control.hovered || control.popup.visible ? Theme.textPrimary : Theme.textSecondary
    }

    contentItem: Row {
        spacing: Theme.space2
        rightPadding: 16 + Theme.space2

        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: control.label.length > 0
            text: control.label
            font: Theme.fontUiSmall
            color: Theme.textMuted
            renderType: Text.NativeRendering
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: control.availableWidth - x - parent.rightPadding
            text: control.displayText
            font: control.font
            color: Theme.textPrimary
            elide: Text.ElideRight
            renderType: Text.NativeRendering
        }
    }

    background: Rectangle {
        radius: Theme.radiusSmall
        color: Theme.bgWindow
        border.width: 1
        border.color: control.visualFocus || control.popup.visible ? Theme.accent : control.hovered ? Theme.borderMarker : Theme.borderStrong
    }

    delegate: T.ItemDelegate {
        id: option

        required property int index
        required property var modelData

        width: ListView.view ? ListView.view.width : implicitWidth
        implicitHeight: 28
        leftPadding: Theme.space3
        rightPadding: Theme.space3
        highlighted: control.highlightedIndex === index

        contentItem: Text {
            text: control.textRole ? option.modelData[control.textRole] : option.modelData
            font: control.currentIndex === option.index ? Theme.fontUiBodyStrong : Theme.fontUiBody
            color: control.currentIndex === option.index ? Theme.accent : Theme.textPrimary
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            renderType: Text.NativeRendering
        }

        background: Rectangle {
            color: option.highlighted ? Theme.bgSurfaceHover : "transparent"
        }
    }

    popup: T.Popup {
        y: control.height + Theme.space1
        width: control.width
        implicitHeight: Math.min(contentItem.implicitHeight + topPadding + bottomPadding, 320)
        padding: Theme.space1

        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: control.delegateModel
            currentIndex: control.highlightedIndex
            T.ScrollIndicator.vertical: T.ScrollIndicator {}
        }

        background: Rectangle {
            radius: Theme.radiusSmall
            color: Theme.bgSurface
            border.width: 1
            border.color: Theme.borderStrong
        }
    }
}
