import QtQuick

// Design component "Title bar": centred window title and window controls.
// Drag to move, double-click to maximise.
Rectangle {
    id: root

    required property Window window
    property string title: window.title
    readonly property bool maximized: window.visibility === Window.Maximized

    implicitHeight: Theme.titleBarHeight
    color: Theme.bgSurface

    function toggleMaximized() {
        if (maximized)
            window.showNormal();
        else
            window.showMaximized();
    }

    DragHandler {
        target: null
        grabPermissions: PointerHandler.CanTakeOverFromAnything
        onActiveChanged: if (active) root.window.startSystemMove()
    }

    TapHandler {
        acceptedButtons: Qt.LeftButton
        gesturePolicy: TapHandler.DragThreshold
        onDoubleTapped: root.toggleMaximized()
    }

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: Theme.borderDefault
    }

    Text {
        anchors.centerIn: parent
        width: Math.min(600, parent.width - 2 * controls.width - 2 * Theme.space6)
        text: root.title
        font: Theme.fontUiBodyStrong
        color: Theme.textPrimary
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideMiddle
        renderType: Text.NativeRendering
    }

    Row {
        id: controls

        anchors.right: parent.right
        anchors.rightMargin: Theme.space4
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space2

        IconButton {
            size: 24
            iconName: "minimize"
            toolTip: qsTr("Minimise")
            onClicked: root.window.showMinimized()
        }

        IconButton {
            size: 24
            iconName: "maximize"
            toolTip: root.maximized ? qsTr("Restore") : qsTr("Maximise")
            onClicked: root.toggleMaximized()
        }

        IconButton {
            size: 24
            iconName: "close"
            toolTip: qsTr("Close")
            onClicked: root.window.close()
        }
    }
}
