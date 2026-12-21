import QtQuick
import QtQuick.Templates as T

// Design component "Button": Kind = Primary | Secondary | Ghost, Size = Regular | Small.
T.Button {
    id: control

    property string kind: "secondary"
    property string size: "regular"
    property string iconName: ""

    readonly property bool small: size === "small"
    readonly property color foreground: {
        if (kind === "primary")
            return Theme.onAccent;
        if (kind === "secondary")
            return Theme.textPrimary;
        return control.hovered ? Theme.textPrimary : Theme.textSecondary;
    }

    implicitWidth: Math.max(implicitBackgroundWidth, implicitContentWidth + leftPadding + rightPadding)
    implicitHeight: small ? 26 : 32
    leftPadding: small ? Theme.space3 : Theme.space4
    rightPadding: leftPadding
    topPadding: 0
    bottomPadding: 0
    spacing: Theme.space2
    font: small ? Theme.fontUiCaption : Theme.fontUiBodyStrong
    opacity: enabled ? 1 : 0.4
    focusPolicy: Qt.StrongFocus

    contentItem: Row {
        spacing: control.spacing

        Icon {
            anchors.verticalCenter: parent.verticalCenter
            visible: control.iconName.length > 0
            name: control.iconName
            color: control.foreground
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: control.text
            font: control.font
            color: control.foreground
            renderType: Text.NativeRendering
        }
    }

    background: Rectangle {
        radius: Theme.radiusSmall
        color: {
            if (control.kind === "primary")
                return control.down ? Qt.darker(Theme.accent, 1.12) : control.hovered ? Qt.lighter(Theme.accent, 1.08) : Theme.accent;
            if (control.kind === "secondary")
                return control.down ? Theme.bgSurface : Theme.bgSurfaceHover;
            return control.down ? Theme.bgSurface : control.hovered ? Theme.bgSurfaceHover : "transparent";
        }
        border.width: control.kind === "secondary" || control.visualFocus ? 1 : 0
        border.color: control.visualFocus || (control.kind === "secondary" && control.hovered) ? Theme.accent : Theme.borderStrong
    }
}
