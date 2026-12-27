import QtQuick

// A switch with a label and a muted note under it (frame 07).
Item {
    id: root

    property alias checked: toggle.checked
    property string text
    property string note

    signal toggled  // by the user, not by a binding

    implicitWidth: 472
    implicitHeight: noteText.y + noteText.implicitHeight

    Switch {
        id: toggle

        y: 2
        Accessible.name: root.text
        onToggled: root.toggled()
    }

    UiText {
        x: 40
        text: root.text

        MouseArea {
            anchors.fill: parent
            onClicked: {
                toggle.toggle()
                root.toggled()
            }
        }
    }

    UiText {
        id: noteText

        x: 40
        y: 20
        width: root.width - x
        text: root.note
        font: Theme.fontUiSmall
        color: Theme.textMuted
        wrapMode: Text.Wrap
    }
}
