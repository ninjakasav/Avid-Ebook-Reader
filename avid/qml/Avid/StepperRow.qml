import QtQuick

// A labelled value with − and + buttons (font size, line spacing, zoom).
Item {
    id: root

    property string label
    property string valueText
    property bool canDecrease: true
    property bool canIncrease: true

    signal decreased
    signal increased

    implicitWidth: 268
    implicitHeight: 28

    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: root.label
        font: Theme.fontUiBody
        color: Theme.textSecondary
        renderType: Text.NativeRendering
    }

    Row {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space1

        IconButton {
            iconName: "minus"
            toolTip: qsTr("Decrease %1").arg(root.label.toLowerCase())
            enabled: root.canDecrease
            onClicked: root.decreased()
        }

        Text {
            width: 56
            height: 28
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: root.valueText
            font: Theme.fontUiBody
            color: Theme.textPrimary
            renderType: Text.NativeRendering
        }

        IconButton {
            iconName: "plus"
            toolTip: qsTr("Increase %1").arg(root.label.toLowerCase())
            enabled: root.canIncrease
            onClicked: root.increased()
        }
    }
}
