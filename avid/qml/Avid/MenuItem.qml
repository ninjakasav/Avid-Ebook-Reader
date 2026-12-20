import QtQuick
import QtQuick.Templates as T

T.MenuItem {
    id: control

    property bool destructive: false

    implicitWidth: 192
    implicitHeight: 28
    leftPadding: Theme.space3
    rightPadding: Theme.space3
    font: Theme.fontUiBody

    // A checkable item shows a check mark at the right when it is the current choice.
    contentItem: Item {
        implicitHeight: label.implicitHeight

        Text {
            id: label

            width: parent.width - (control.checkable ? 16 + Theme.space2 : 0)
            height: parent.height
            text: control.text
            font: control.font
            color: !control.enabled ? Theme.textMuted : control.destructive ? Theme.statusError : control.checked ? Theme.accent : Theme.textPrimary
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            renderType: Text.NativeRendering
        }

        Icon {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            visible: control.checkable && control.checked
            name: "check"
            color: Theme.accent
        }
    }

    background: Rectangle {
        radius: Theme.radiusSmall
        color: control.highlighted ? Theme.bgSurfaceHover : "transparent"
    }
}
