import QtQuick

// A 2 px progress bar in the accent colour on a dark track (frame 12).
Rectangle {
    id: root

    property real value: 0  // 0–1

    implicitWidth: 168
    implicitHeight: 2
    radius: 1
    color: Theme.bgTrack

    Rectangle {
        width: parent.width * Math.max(0, Math.min(1, root.value))
        height: parent.height
        radius: parent.radius
        color: Theme.accent

        Behavior on width {
            NumberAnimation { duration: 120 }
        }
    }
}
