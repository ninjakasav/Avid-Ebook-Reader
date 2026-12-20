import QtQuick

// Shared look of the sidebar's library, shelf and catalog rows (frames 01, 03, 13):
// selected rows get the surface lift and a 2 px accent bar; hovered rows get the
// lift and a 1 px accent inner border.
Item {
    id: root

    property bool selected: false
    readonly property bool hovered: mouse.containsMouse

    signal clicked
    signal rightClicked(real x, real y)

    implicitWidth: 248
    implicitHeight: 28

    Rectangle {
        anchors.fill: parent
        visible: root.selected || root.hovered
        color: Theme.bgSurfaceHover
        border.width: root.hovered && !root.selected ? 1 : 0
        border.color: Theme.accent
    }

    Rectangle {
        visible: root.selected
        width: 2
        height: parent.height
        color: Theme.accent
    }

    MouseArea {
        id: mouse

        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: (event) => event.button === Qt.RightButton ? root.rightClicked(event.x, event.y) : root.clicked()
    }
}
