pragma ComponentBehavior: Bound

import QtQuick

// The expanded sidebar (frame 01): wordmark, Continue reading, the library list
// with the selected library's shelves, the Catalogs header and the footer.
Rectangle {
    id: root

    readonly property var app: Backend.app
    property bool shelvesOpen: true

    signal collapseRequested
    signal addLibraryRequested
    signal addCatalogRequested
    signal removeLibraryRequested(int libraryId, string name)
    signal signInRequested(int catalogId)
    signal settingsRequested

    implicitWidth: Theme.sidebarWidth
    color: Theme.bgSurface

    Connections {
        target: root.app.browser

        function onCurrentChanged() {
            if (root.app.browser.currentShelf === "")
                root.shelvesOpen = true
        }
    }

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

    Column {
        x: Theme.space4
        y: 96
        spacing: Theme.space2

        Repeater {
            model: root.app.browser.continueReading

            ContinueReadingItem {
                id: crItem

                required property int index
                required property int bookId
                required title
                required authors
                required coverSource
                required paletteIndex
                required fraction

                selected: index === 0
                onClicked: root.app.reader.openBook(crItem.bookId)
            }
        }
    }

    Text {
        x: Theme.space6
        y: 100
        width: parent.width - 2 * Theme.space6
        visible: root.app.browser.continueReading.count === 0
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

    Flickable {
        id: nav

        x: Theme.space4
        y: 264
        width: parent.width - 2 * Theme.space4
        height: parent.height - y - Theme.sidebarFooterHeight - Theme.space2
        contentHeight: navColumn.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        ScrollBar.vertical: ScrollBar {}

        Column {
            id: navColumn

            width: nav.width

            SectionHeader {
                width: parent.width
                label: qsTr("LIBRARIES")
                actionToolTip: qsTr("Add library")
                onActionClicked: root.addLibraryRequested()
            }

            Repeater {
                model: root.app.libraries.model

                Column {
                    id: libraryItem

                    required property int libraryId
                    required property string name
                    required property string status
                    required property int bookCount
                    required property bool useShelves
                    required property int scanDone
                    required property int scanTotal
                    required property bool watch

                    readonly property bool isCurrent: libraryId === root.app.browser.currentLibraryId
                    readonly property bool showShelves: isCurrent && root.shelvesOpen && root.app.browser.shelves.count > 0

                    width: navColumn.width

                    LibraryRow {
                        id: libraryRow

                        width: parent.width
                        name: libraryItem.name
                        status: libraryItem.status
                        count: libraryItem.bookCount
                        scanDone: libraryItem.scanDone
                        scanTotal: libraryItem.scanTotal
                        selected: libraryItem.isCurrent && root.app.browser.currentShelf === "" && !root.app.catalogs.active
                        expandable: libraryItem.useShelves && (!libraryItem.isCurrent || root.app.browser.shelves.count > 0)
                        expanded: libraryItem.showShelves
                        onClicked: root.app.browser.selectLibrary(libraryItem.libraryId)
                        onToggled: {
                            if (libraryItem.isCurrent)
                                root.shelvesOpen = !root.shelvesOpen
                            else
                                root.app.browser.selectLibrary(libraryItem.libraryId)
                        }
                        onRightClicked: (x, y) => {
                            libraryMenu.libraryId = libraryItem.libraryId
                            libraryMenu.libraryName = libraryItem.name
                            libraryMenu.watching = libraryItem.watch
                            libraryMenu.popup(libraryRow, x, y)
                        }
                    }

                    Item {
                        visible: libraryItem.showShelves
                        width: parent.width
                        height: visible ? shelfColumn.height : 0

                        Rectangle {
                            x: 32
                            width: 1
                            height: parent.height
                            color: Theme.borderDefault
                        }

                        Column {
                            id: shelfColumn

                            x: 32
                            width: parent.width - 32

                            Repeater {
                                model: libraryItem.isCurrent ? root.app.browser.shelves : null

                                ShelfRow {
                                    required property string path
                                    required name
                                    required count
                                    required depth
                                    required hasChildren
                                    required expanded

                                    width: shelfColumn.width
                                    selected: path === root.app.browser.currentShelf && !root.app.catalogs.active
                                    onClicked: root.app.browser.selectShelf(path)
                                    onToggled: root.app.browser.toggleShelf(path)
                                }
                            }
                        }
                    }
                }
            }

            Item {
                width: parent.width
                height: 32

                Rectangle {
                    x: 8
                    y: 15
                    width: parent.width - 16
                    height: 1
                    color: Theme.borderDefault
                }
            }

            SectionHeader {
                width: parent.width
                label: qsTr("CATALOGS")
                actionToolTip: qsTr("Add catalog")
                onActionClicked: root.addCatalogRequested()
            }

            Repeater {
                model: root.app.catalogs.accounts.model

                CatalogRow {
                    id: catalogRow

                    required property int catalogId
                    required name
                    required status
                    required error

                    width: navColumn.width
                    selected: catalogId === root.app.catalogs.currentCatalogId
                    onClicked: root.app.catalogs.selectCatalog(catalogId)
                    onRightClicked: (x, y) => {
                        catalogMenu.catalogId = catalogRow.catalogId
                        catalogMenu.popup(catalogRow, x, y)
                    }
                }
            }

            Text {
                x: Theme.space2
                width: navColumn.width - 2 * Theme.space2
                topPadding: Theme.space1
                visible: root.app.catalogs.accounts.model.count === 0
                text: qsTr("Add an OPDS feed to browse and download books.")
                font: Theme.fontUiSmall
                color: Theme.textMuted
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }
        }
    }

    Menu {
        id: catalogMenu

        objectName: "catalogMenu"

        property int catalogId: -1

        MenuItem {
            objectName: "refreshCatalog"
            text: qsTr("Refresh")
            onTriggered: root.app.catalogs.refreshCatalog(catalogMenu.catalogId)
        }

        MenuItem {
            text: qsTr("Sign in…")
            onTriggered: root.signInRequested(catalogMenu.catalogId)
        }

        MenuItem {
            text: qsTr("Remove catalog")
            destructive: true
            onTriggered: root.app.catalogs.accounts.remove(catalogMenu.catalogId)
        }
    }

    Menu {
        id: libraryMenu

        property int libraryId: -1
        property string libraryName
        property bool watching: false

        MenuItem {
            text: qsTr("Rescan")
            onTriggered: root.app.scans.rescan(libraryMenu.libraryId)
        }

        MenuItem {
            text: libraryMenu.watching ? qsTr("Stop watching the folder") : qsTr("Watch the folder for changes")
            onTriggered: root.app.libraries.setWatch(libraryMenu.libraryId, !libraryMenu.watching)
        }

        MenuItem {
            text: qsTr("Open folder")
            onTriggered: root.app.browser.openFolder(libraryMenu.libraryId)
        }

        MenuItem {
            text: qsTr("Remove library…")
            destructive: true
            onTriggered: root.removeLibraryRequested(libraryMenu.libraryId, libraryMenu.libraryName)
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
}
