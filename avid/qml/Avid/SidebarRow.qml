import QtQuick

// Shared look of the sidebar's library, shelf and catalog rows (frames 01, 03, 13):
// selected rows get the surface lift and a 2 px accent bar; hovered rows get the
// lift and a 1 px accent inner border. The keyboard reaches each row with Tab:
// Return opens it, the Menu key (or Shift+F10) opens its menu, and Left/Right fold
// rows that have children. Focus looks like hover.
Item {
    id: root

    property bool selected: false
    property string accessibleName: ""
    readonly property bool hovered: mouse.containsMouse
    readonly property bool lit: hovered || activeFocus

    signal clicked
    signal rightClicked(real x, real y)
    signal expandKey(bool open)

    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: accessibleName
    Accessible.selected: selected
    Accessible.onPressAction: root.clicked()

    Keys.onReturnPressed: root.clicked()
    Keys.onEnterPressed: root.clicked()
    Keys.onSpacePressed: root.clicked()
    Keys.onRightPressed: root.expandKey(true)
    Keys.onLeftPressed: root.expandKey(false)
    Keys.onMenuPressed: root.rightClicked(width / 2, height / 2)
    Keys.onPressed: (event) => {
        if (event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier)) {
            root.rightClicked(width / 2, height / 2)
            event.accepted = true
        }
    }

    implicitWidth: 248
    implicitHeight: 28

    Rectangle {
        anchors.fill: parent
        visible: root.selected || root.lit
        color: Theme.bgSurfaceHover
        border.width: root.lit && (!root.selected || root.activeFocus) ? 1 : 0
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
