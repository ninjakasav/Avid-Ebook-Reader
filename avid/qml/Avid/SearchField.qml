import QtQuick

// A text field with a search icon and a clear button. `searched` fires a moment after
// typing stops, so the library isn't filtered on every key.
TextField {
    id: control

    property int delay: 120

    signal searched(string query)

    iconName: "search"
    rightPadding: text.length > 0 ? Theme.space3 + 16 + Theme.space2 : Theme.space3

    function clear() {
        text = ""
        searched("")
    }

    onTextEdited: typing.restart()
    Keys.onEscapePressed: (event) => {
        if (text.length > 0)
            clear()
        else
            focus = false
        event.accepted = true
    }
    onAccepted: {
        typing.stop()
        searched(text)
    }

    Timer {
        id: typing

        interval: control.delay
        onTriggered: control.searched(control.text)
    }

    Icon {
        id: clearIcon

        x: control.width - width - Theme.space3
        anchors.verticalCenter: parent.verticalCenter
        visible: control.text.length > 0
        name: "close"
        color: clearArea.containsMouse ? Theme.textPrimary : Theme.textMuted

        MouseArea {
            id: clearArea

            anchors.fill: parent
            anchors.margins: -6
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: control.clear()
        }
    }
}
