import QtQuick

// The expanded sidebar (frame 01). In M0 it is the empty shell: wordmark,
// Continue reading, the Libraries and Catalogs headers, and the footer.
Rectangle {
    id: root

    signal collapseRequested
    signal addLibraryRequested
    signal addCatalogRequested
    signal refreshRequested
    signal downloadsRequested

    implicitWidth: Theme.sidebarWidth
    color: Theme.bgSurface

    Rectangle {
        anchors.right: parent.right
        width: 1
        height: parent.height
        color: Theme.borderDefault
    }

    Text {
        x: Theme.space6
        y: 26
        text: "AVID"
        font: Theme.fontUiWordmark
        color: Theme.textPrimary
        renderType: Text.NativeRendering
    }

    Text {
        x: Theme.space6
        y: 72
        text: qsTr("CONTINUE READING")
        font: Theme.fontUiOverline
        color: Theme.textLabel
        renderType: Text.NativeRendering
    }

    Text {
        x: Theme.space6
        y: 100
        width: parent.width - 2 * Theme.space6
        text: qsTr("Books you open will appear here.")
        font: Theme.fontUiSmall
        color: Theme.textMuted
        wrapMode: Text.Wrap
        renderType: Text.NativeRendering
    }

    Rectangle {
        x: Theme.space6
        y: 248
        width: parent.width - 2 * Theme.space6
        height: 1
        color: Theme.borderDefault
    }

    Column {
        x: Theme.space4
        y: 264
        width: parent.width - 2 * Theme.space4

        SectionHeader {
            width: parent.width
            label: qsTr("LIBRARIES")
            actionToolTip: qsTr("Add library")
            onActionClicked: root.addLibraryRequested()
        }

        Item { width: 1; height: Theme.space8 }

        SectionHeader {
            width: parent.width
            label: qsTr("CATALOGS")
            actionToolTip: qsTr("Add catalog")
            onActionClicked: root.addCatalogRequested()
        }
    }

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width - 1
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
                onClicked: root.refreshRequested()
            }
        }

        IconButton {
            x: 240
            anchors.verticalCenter: parent.verticalCenter
            iconName: "download"
            toolTip: qsTr("Downloads")
            onClicked: root.downloadsRequested()
        }
    }
}
