pragma ComponentBehavior: Bound

import QtQuick

// A row of mutually exclusive text options (e.g. the reader's layouts).
Row {
    id: root

    property var choices: []          // [{ value, text }]
    property string value

    signal chosen(string value)

    spacing: -1   // neighbouring borders overlap

    Repeater {
        model: root.choices

        delegate: Rectangle {
            id: option

            required property var modelData
            required property int index

            readonly property bool selected: modelData.value === root.value

            width: (root.width + root.choices.length - 1) / root.choices.length
            height: 32
            color: selected ? Theme.bgSurfaceHover : mouse.containsMouse ? Theme.bgSurfaceHover : Theme.bgWindow
            border.width: 1
            border.color: selected ? Theme.accent : Theme.borderStrong
            z: selected ? 1 : 0
            Accessible.role: Accessible.RadioButton
            Accessible.name: modelData.text
            Accessible.checked: selected

            Text {
                anchors.centerIn: parent
                text: option.modelData.text
                font: Theme.fontUiSmall
                color: option.selected ? Theme.accent : Theme.textSecondary
                renderType: Text.NativeRendering
            }

            MouseArea {
                id: mouse

                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.chosen(option.modelData.value)
            }
        }
    }
}
