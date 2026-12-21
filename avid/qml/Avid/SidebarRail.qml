import QtQuick

// Design component "Sidebar rail": the collapsed sidebar (frame 02).
Rectangle {
    id: root

    property string current: ""   // "continue" | "library" once those views exist

    signal expandRequested
    signal addLibraryRequested
    signal refreshRequested
    signal navigate(string destination)
    signal settingsRequested

    implicitWidth: Theme.railWidth
    color: Theme.bgSurface

    Rectangle {
        anchors.right: parent.right
        width: 1
        height: parent.height
        color: Theme.borderDefault
    }

    Text {
        x: 24
        y: 26
        width: 16
        horizontalAlignment: Text.AlignHCenter
        text: "A"
        font: Theme.fontUiWordmarkCompact
        color: Theme.textPrimary
        renderType: Text.NativeRendering
    }

    Column {
        x: 18
        y: 96
        spacing: Theme.space2

        IconButton {
            iconName: "bookmark-filled"
            active: root.current === "continue"
            iconColor: Theme.accent
            toolTip: qsTr("Continue reading")
            onClicked: root.navigate("continue")
        }

        IconButton {
            iconName: "library"
            active: root.current === "library"
            toolTip: qsTr("Library")
            onClicked: root.navigate("library")
        }
    }

    Column {
        x: 18
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        spacing: Theme.space2

        IconButton {
            iconName: "plus"
            toolTip: qsTr("Add library")
            onClicked: root.addLibraryRequested()
        }

        IconButton {
            iconName: "refresh"
            toolTip: qsTr("Rescan libraries")
            onClicked: root.refreshRequested()
        }

        IconButton {
            iconName: "settings"
            toolTip: qsTr("Settings")
            onClicked: root.settingsRequested()
        }

        IconButton {
            iconName: "panel-expand"
            toolTip: qsTr("Expand sidebar")
            onClicked: root.expandRequested()
        }
    }
}
