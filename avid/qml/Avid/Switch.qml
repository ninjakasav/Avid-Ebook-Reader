import QtQuick
import QtQuick.Templates as T

// Design component "Switch": Value = On | Off. Optional text to the right.
T.Switch {
    id: control

    implicitWidth: text.length > 0 ? indicator.width + spacing + implicitContentWidth : indicator.width
    implicitHeight: Math.max(16, implicitContentHeight)
    padding: 0
    spacing: Theme.space3
    font: Theme.fontUiBody
    opacity: enabled ? 1 : 0.4

    indicator: Rectangle {
        y: (control.height - height) / 2
        width: 28
        height: 16
        radius: 8
        color: control.checked ? Theme.accent : Theme.borderStrong
        border.width: control.visualFocus ? 1 : 0
        border.color: Theme.textPrimary

        Rectangle {
            x: control.checked ? 14 : 2
            y: 2
            width: 12
            height: 12
            radius: 6
            color: control.checked ? Theme.bgWindow : control.hovered ? Theme.textPrimary : Theme.textSecondary

            Behavior on x {
                NumberAnimation { duration: 120; easing.type: Easing.OutCubic }
            }
        }
    }

    contentItem: Text {
        leftPadding: control.text.length > 0 ? control.indicator.width + control.spacing : 0
        text: control.text
        font: control.font
        color: Theme.textPrimary
        verticalAlignment: Text.AlignVCenter
        renderType: Text.NativeRendering
    }
}
