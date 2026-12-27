import QtQuick

// The sidebar's footer: collapse, add a library, rescan, settings and downloads.
Rectangle {
    id: root

    readonly property var app: Backend.app

    signal collapseRequested
    signal addLibraryRequested
    signal settingsRequested

    height: Theme.sidebarFooterHeight
    color: Theme.bgWindow

    Rectangle {
        width: parent.width
        height: 1
        color: Theme.borderDefault
    }

    Row {
        x: Theme.space6
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space2

        IconButton {
            iconName: "panel-collapse"
            toolTip: qsTr("Collapse sidebar")
            onClicked: root.collapseRequested()
        }

        IconButton {
            iconName: "plus"
            toolTip: qsTr("Add library")
            onClicked: root.addLibraryRequested()
        }

        IconButton {
            iconName: "refresh"
            toolTip: qsTr("Rescan libraries")
            onClicked: root.app.scans.rescanAll()
        }

        IconButton {
            objectName: "settingsButton"
            iconName: "settings"
            toolTip: qsTr("Settings")
            onClicked: root.settingsRequested()
        }
    }

    // The popover opens above the footer, lined up with the sidebar's content.
    Item {
        id: popoverAnchor

        x: Theme.space4
        width: 1
        height: parent.height
    }

    IconButton {
        id: downloadsButton

        objectName: "downloadsButton"
        x: 240
        anchors.verticalCenter: parent.verticalCenter
        iconName: "download"
        toolTip: qsTr("Downloads")
        onClicked: downloadsPopover.toggleAt(popoverAnchor, "left", true)

        // Something is queued, running or failed.
        Rectangle {
            objectName: "downloadsBadge"
            x: parent.width - 10
            y: 3
            width: 7
            height: 7
            radius: 3.5
            visible: root.app.downloads.busy
            color: Theme.accent
        }
    }

    DownloadsPopover {
        id: downloadsPopover
    }
}
