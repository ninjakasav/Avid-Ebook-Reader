import QtQuick
import QtQuick.Templates as T

// Design component "Text field": State = Default | Placeholder | Focus | Error,
// with an optional leading icon.
T.TextField {
    id: control

    property string iconName: ""
    property bool error: false
    property bool showFocus: false   // gallery only

    readonly property bool focusLook: activeFocus || showFocus

    implicitWidth: 320
    implicitHeight: 32
    leftPadding: iconName.length > 0 ? Theme.space3 + 16 + Theme.space2 : Theme.space3
    rightPadding: Theme.space3
    topPadding: 0
    bottomPadding: 0
    verticalAlignment: TextInput.AlignVCenter
    font: Theme.fontUiBody
    color: Theme.textPrimary
    placeholderTextColor: Theme.textMuted
    Accessible.name: placeholderText
    selectionColor: Theme.accent
    selectedTextColor: Theme.bgWindow
    selectByMouse: true
    opacity: enabled ? 1 : 0.4

    Icon {
        x: Theme.space3
        anchors.verticalCenter: parent.verticalCenter
        visible: control.iconName.length > 0
        name: control.iconName
    }

    Text {
        x: control.leftPadding
        width: control.width - control.leftPadding - control.rightPadding
        anchors.verticalCenter: parent.verticalCenter
        visible: control.length === 0 && !control.preeditText
        text: control.placeholderText
        font: control.font
        color: control.placeholderTextColor
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    background: Rectangle {
        radius: Theme.radiusSmall
        color: Theme.bgWindow
        border.width: 1
        border.color: control.error ? Theme.statusError : control.focusLook ? Theme.accent : Theme.borderStrong
    }
}
