import QtQuick
import QtQuick.Templates as T

// A word that acts as a button ("Retry", "Clear finished", a breadcrumb): muted text
// that brightens on hover, reachable with Tab and drawn with a focus ring there.
T.AbstractButton {
    id: control

    property color color: Theme.textSecondary
    property color hoverColor: Theme.textPrimary

    implicitWidth: contentItem.implicitWidth + leftPadding + rightPadding
    implicitHeight: contentItem.implicitHeight + topPadding + bottomPadding
    padding: 0
    focusPolicy: Qt.TabFocus
    font: Theme.fontUiCaption
    hoverEnabled: true
    Accessible.role: Accessible.Link
    Accessible.name: text

    contentItem: Text {
        text: control.text
        font: control.font
        color: control.hovered || control.visualFocus ? control.hoverColor : control.color
        renderType: Text.NativeRendering
    }

    // A larger hit area than the text, as the design's links have.
    MouseArea {
        anchors.fill: parent
        anchors.margins: -6
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.NoButton
    }

    background: Rectangle {
        x: -4
        y: -2
        width: control.width + 8
        height: control.height + 4
        radius: Theme.radiusSmall
        color: "transparent"
        border.width: control.visualFocus ? 1 : 0
        border.color: Theme.accent
    }
}
