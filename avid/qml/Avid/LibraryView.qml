pragma ComponentBehavior: Bound

import QtQuick

// A library or shelf: header, offline / unreadable banners, and the book grid
// (frames 01, 08, 09).
Item {
    id: root

    readonly property var app: Backend.app
    readonly property var current: app.browser.current
    readonly property bool offline: current.status === "offline"
    readonly property bool scanning: current.status === "scanning"
    readonly property bool searching: current.searching ?? false
    readonly property bool empty: app.browser.books.count === 0 && !scanning && !offline && app.browser.currentShelf === "" && !searching
    readonly property bool noMatches: searching && app.browser.books.count === 0
    readonly property bool bannerShown: offline || (current.showErrors ?? false)
    readonly property bool grouped: (current.groupBy ?? "none") !== "none"
    readonly property int bookColumns: Math.max(1, Math.floor((width - 2 * margin + columnGap) / (cardWidth + columnGap)))

    onBookColumnsChanged: app.browser.setColumns(bookColumns)
    Component.onCompleted: app.browser.setColumns(bookColumns)

    signal removeRequested(int libraryId, string name)
    signal locateRequested(int libraryId)
    signal showFilesRequested(int libraryId)
    signal browseCatalogsRequested

    readonly property int cardWidth: 168
    readonly property int columnGap: 60
    readonly property int rowPitch: 338
    readonly property int margin: 40

    UiText {
        x: root.margin
        y: 36
        width: parent.width - 2 * root.margin
        text: root.current.title ?? ""
        font: Theme.fontUiDisplay
        elide: Text.ElideRight
    }

    // Fuzzy search on title, series and author (Ctrl+F; Esc clears).
    SearchField {
        id: searchField

        objectName: "librarySearch"
        x: root.margin
        y: 96
        width: Math.max(160, Math.min(320, viewOptions.x - x - Theme.space4))
        visible: !root.empty
        placeholderText: qsTr("Search title, series or author")
        onSearched: (query) => root.app.browser.setSearch(query)

        // Follow the controller when it clears the search (another library chosen).
        Connections {
            target: root.app.browser

            function onCurrentChanged() {
                const query = root.app.browser.current.query ?? ""
                if (query !== searchField.text && !searchField.activeFocus)
                    searchField.text = query
            }
        }
    }

    Shortcut {
        sequences: [StandardKey.Find]
        onActivated: {
            searchField.forceActiveFocus()
            searchField.selectAll()
        }
    }

    LibraryOptions {
        id: viewOptions

        x: parent.width - root.margin - width
        y: 96
        visible: !root.empty
        library: root.current
    }

    UiText {
        x: root.margin
        y: 70
        width: parent.width - 2 * root.margin
        text: root.current.meta ?? ""
        font: Theme.fontUiSmall
        color: Theme.textMuted
        elide: Text.ElideMiddle
    }

    Banner {
        x: root.margin
        y: 144
        width: parent.width - 2 * root.margin
        visible: root.offline
        kind: "warning"
        title: qsTr("This library's folder can't be reached")
        body: qsTr("%1 is offline. Books stay listed and your reading progress is kept; they open again when the folder is back.").arg(root.current.displayPath ?? "")
        actionText: qsTr("Locate folder…")
        secondaryText: qsTr("Remove library")
        onActionClicked: root.locateRequested(root.current.libraryId)
        onSecondaryClicked: root.removeRequested(root.current.libraryId, root.current.name)
    }

    Banner {
        x: root.margin
        y: 144
        width: parent.width - 2 * root.margin
        visible: !root.offline && (root.current.showErrors ?? false)
        kind: "warning"
        title: root.current.errorCount === 1 ? qsTr("1 file couldn't be read") : qsTr("%1 files couldn't be read").arg(root.current.errorCount ?? 0)
        body: qsTr("Damaged or DRM-protected files are skipped. They stay in the folder.")
        actionText: qsTr("Show files")
        onActionClicked: root.showFilesRequested(root.current.libraryId)
        onSecondaryClicked: root.app.libraries.dismissErrors(root.current.libraryId)
    }

    GridView {
        id: grid

        objectName: "bookGrid"

        x: root.margin
        y: root.bannerShown ? 240 : 152
        width: root.bookColumns * (root.cardWidth + root.columnGap)
        height: parent.height - y
        visible: !root.empty && !root.grouped
        clip: true
        cellWidth: root.cardWidth + root.columnGap
        cellHeight: root.rowPitch
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: root.rowPitch * 2
        model: root.app.browser.books

        ScrollBar.vertical: PageScrollBar { view: grid }

        delegate: BookCard {
            id: card

            required property int bookId
            required property string workKey
            required property var formats
            required property string formatOverride
            required title
            required authors
            required coverSource
            required paletteIndex
            required fraction
            required opened
            required property int highlights
            required property int notes
            required formatsText

            noted: highlights + notes > 0

            available: !root.offline
            onMenuRequested: (x, y) => bookMenu.show(card, x, y, card)
            onActivated: root.app.reader.openBook(card.bookId)
        }
    }

    GroupedBooks {
        x: root.margin
        y: grid.y
        width: root.bookColumns * (root.cardWidth + root.columnGap)
        height: parent.height - y
        visible: !root.empty && root.grouped
        model: root.grouped ? root.app.browser.bookRows : null
        columnGap: root.columnGap
        rowPitch: root.rowPitch
        available: !root.offline
        onMenuRequested: (card, x, y, book) => bookMenu.show(card, x, y, book)
    }

    BookMenu {
        id: bookMenu

        objectName: "bookMenu"
        offline: root.offline
        preferredFormat: root.current.preferredFormat ?? "epub"
        onExportRequested: (bookId) => exportDialog.ask(bookId)
    }

    ExportNotesDialog {
        id: exportDialog
    }

    // A search that matched nothing.
    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 304
        width: 500
        visible: root.noMatches
        spacing: 12

        UiText {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("No books match “%1”").arg(root.current.query ?? "")
            font: Theme.fontUiHeading
            elide: Text.ElideRight
        }

        UiText {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.app.browser.currentShelf !== "" ? qsTr("Only this shelf was searched. Try the whole library, or fewer words.") : qsTr("Check the spelling, or try fewer words.")
            font: Theme.fontUiSmall
            color: Theme.textSecondary
            wrapMode: Text.Wrap
        }

        Item { width: 1; height: 8 }

        Button {
            anchors.horizontalCenter: parent.horizontalCenter
            kind: "secondary"
            text: qsTr("Clear search")
            onClicked: searchField.clear()
        }
    }

    EmptyLibrary {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 304
        visible: root.empty
        library: root.current
        onBrowseCatalogsRequested: root.browseCatalogsRequested()
    }
}
