import QtQuick
import QtQuick.Templates as T

// Design component "Icon button": Size = 24 | 28 | 32, State = Default | Hover.
// Hover draws the 1 px accent border and tints the icon.
T.AbstractButton {
    id: control

    property string iconName
    property int size: 28
    property color iconColor: Theme.textSecondary
    property bool active: false        // e.g. the current rail destination
    property bool forceHover: false    // gallery only
    property string toolTip: ""

    readonly property bool lit: hovered || forceHover || visualFocus

    implicitWidth: size
    implicitHeight: size
    padding: 0
    focusPolicy: Qt.TabFocus
    opacity: enabled ? 1 : 0.4
    Accessible.name: toolTip

    contentItem: Item {
        Icon {
            anchors.centerIn: parent
            name: control.iconName
            color: control.lit || control.active ? Theme.accent : control.iconColor
        }
    }

    background: Rectangle {
        color: control.down ? Theme.bgSurface : control.lit ? Theme.bgSurfaceHover : "transparent"
        border.width: control.lit ? 1 : 0
        border.color: Theme.accent
    }
}
