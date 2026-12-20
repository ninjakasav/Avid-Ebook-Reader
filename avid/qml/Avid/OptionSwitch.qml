import QtQuick

// A switch with a label and a muted note under it (frame 07).
Item {
    id: root

    property alias checked: toggle.checked
    property string text
    property string note

    implicitWidth: 472
    implicitHeight: noteText.y + noteText.implicitHeight

    Switch {
        id: toggle

        y: 2
    }

    Text {
        x: 40
        text: root.text
        font: Theme.fontUiBody
        color: Theme.textPrimary
        renderType: Text.NativeRendering

        MouseArea {
            anchors.fill: parent
            onClicked: toggle.toggle()
        }
    }

    Text {
        id: noteText

        x: 40
        y: 20
        width: root.width - x
        text: root.note
        font: Theme.fontUiSmall
        color: Theme.textMuted
        wrapMode: Text.Wrap
        renderType: Text.NativeRendering
    }
}
