import QtQuick

// A navigation entry in a catalog (frame 11): title, summary, count and a chevron.
Item {
    id: root

    property string title
    property string summary
    property string countText

    signal clicked

    implicitWidth: 1080
    implicitHeight: 56

    Rectangle {
        anchors.fill: parent
        anchors.bottomMargin: 1
        visible: mouse.containsMouse || root.activeFocus
        radius: Theme.radiusSmall
        color: Theme.bgSurfaceHover
        border.width: 1
        border.color: Theme.accent
    }

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: Theme.borderDefault
    }

    Text {
        x: Theme.space4
        y: root.summary.length > 0 ? 9 : 19
        width: parent.width - 2 * Theme.space4 - 120
        text: root.title
        font: Theme.fontUiBodyStrong
        color: Theme.textPrimary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Text {
        x: Theme.space4
        y: 29
        width: parent.width - 2 * Theme.space4 - 120
        visible: root.summary.length > 0
        text: root.summary
        font: Theme.fontUiSmall
        color: Theme.textSecondary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Text {
        anchors.right: parent.right
        anchors.rightMargin: 64
        anchors.verticalCenter: parent.verticalCenter
        text: root.countText
        font: Theme.fontUiCaption
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }

    Icon {
        anchors.right: parent.right
        anchors.rightMargin: 18
        anchors.verticalCenter: parent.verticalCenter
        name: "chevron-right"
        color: mouse.containsMouse ? Theme.textPrimary : Theme.textSecondary
    }

    MouseArea {
        id: mouse

        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }

    Keys.onReturnPressed: root.clicked()
    Keys.onEnterPressed: root.clicked()
    Keys.onSpacePressed: root.clicked()
    activeFocusOnTab: true
    Accessible.role: Accessible.Link
    Accessible.name: countText.length > 0 ? qsTr("%1, %2").arg(title).arg(countText) : title
    Accessible.description: summary
    Accessible.onPressAction: root.clicked()
}
