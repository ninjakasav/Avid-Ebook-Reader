pragma ComponentBehavior: Bound

import QtQuick

// A library in the sidebar, with its shelves under it while it is the current one.
Column {
    id: root

    readonly property var app: Backend.app
    property bool shelvesOpen: true   // the current library's shelves

    required property int libraryId
    required property string name
    required property string status
    required property int bookCount
    required property bool useShelves
    required property int scanDone
    required property int scanTotal
    required property bool watch

    readonly property bool isCurrent: libraryId === root.app.browser.currentLibraryId
    readonly property bool showShelves: isCurrent && shelvesOpen && root.app.browser.shelves.count > 0

    signal shelvesToggled
    signal menuRequested(Item row, real x, real y)

    LibraryRow {
        id: libraryRow

        width: parent.width
        name: root.name
        status: root.status
        count: root.bookCount
        scanDone: root.scanDone
        scanTotal: root.scanTotal
        selected: root.isCurrent && root.app.browser.currentShelf === "" && !root.app.catalogs.active
        expandable: root.useShelves && (!root.isCurrent || root.app.browser.shelves.count > 0)
        expanded: root.showShelves
        onClicked: root.app.browser.selectLibrary(root.libraryId)
        onToggled: {
            if (root.isCurrent)
                root.shelvesToggled()
            else
                root.app.browser.selectLibrary(root.libraryId)
        }
        onRightClicked: (x, y) => root.menuRequested(libraryRow, x, y)
    }

    Item {
        visible: root.showShelves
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
                model: root.isCurrent ? root.app.browser.shelves : null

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
