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

    function showBookMenu(card: Item, x: real, y: real, book: var) {
        bookMenu.bookId = book.bookId
        bookMenu.workKey = book.workKey
        bookMenu.formats = book.formats
        bookMenu.formatOverride = book.formatOverride
        bookMenu.highlights = book.highlights
        bookMenu.notes = book.notes
        bookMenu.popup(card, x, y)
    }

    signal removeRequested(int libraryId, string name)
    signal locateRequested(int libraryId)
    signal showFilesRequested(int libraryId)
    signal browseCatalogsRequested

    readonly property int cardWidth: 168
    readonly property int cardHeight: 302
    readonly property int columnGap: 60
    readonly property int rowPitch: 338
    readonly property int margin: 40

    Text {
        x: root.margin
        y: 36
        width: parent.width - 2 * root.margin
        text: root.current.title ?? ""
        font: Theme.fontUiDisplay
        color: Theme.textPrimary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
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

    // How this library's shelves are made, and which format its books open in.
    Row {
        id: viewOptions

        x: parent.width - root.margin - width
        y: 96
        spacing: Theme.space2
        visible: !root.empty

        Select {
            objectName: "groupSelect"
            width: 164
            label: qsTr("Group")
            model: root.app.libraries.groupChoices
            textRole: "text"
            valueRole: "value"
            currentIndex: count > 0 ? indexOfValue(root.current.groupBy ?? "none") : -1
            onActivated: root.app.libraries.setGroupBy(root.current.libraryId, currentValue)
        }

        Select {
            objectName: "sortSelect"
            width: 148
            label: qsTr("Sort")
            model: root.app.libraries.sortChoices
            textRole: "text"
            valueRole: "value"
            currentIndex: count > 0 ? indexOfValue(root.current.sortBy ?? "title") : -1
            onActivated: root.app.libraries.setSortBy(root.current.libraryId, currentValue)
        }

        Select {
            id: shelvesSelect

            objectName: "shelvesSelect"
            width: 164
            label: qsTr("Shelves")
            model: root.app.libraries.shelfSourceChoices
            textRole: "text"
            valueRole: "value"
            currentIndex: count > 0 ? indexOfValue(root.current.shelfSource ?? "folders") : -1
            onActivated: root.app.libraries.setShelfSource(root.current.libraryId, currentValue)
        }

        Select {
            id: formatSelect

            objectName: "formatSelect"
            width: 148
            label: qsTr("Open as")
            model: root.app.libraries.formatChoices
            textRole: "text"
            valueRole: "value"
            currentIndex: count > 0 ? indexOfValue(root.current.preferredFormat ?? "epub") : -1
            onActivated: root.app.libraries.setPreferredFormat(root.current.libraryId, currentValue)
        }
    }

    Text {
        x: root.margin
        y: 70
        width: parent.width - 2 * root.margin
        text: root.current.meta ?? ""
        font: Theme.fontUiSmall
        color: Theme.textMuted
        elide: Text.ElideMiddle
        renderType: Text.NativeRendering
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

        ScrollBar.vertical: ScrollBar {
            parent: root
            x: root.width - 16
            y: grid.y
            height: grid.height - 32
            // Parented to the view's parent, so it must follow the view's visibility:
            // the grid and the grouped list sit in the same place, one hidden.
            visible: grid.visible && size < 1
        }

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
            onMenuRequested: (x, y) => root.showBookMenu(card, x, y, card)
            onActivated: root.app.reader.openBook(card.bookId)
        }
    }

    // Grouped view: a header per group (click to fold it), then rows of books.
    ListView {
        id: groupedList

        objectName: "groupedList"

        x: root.margin
        y: grid.y
        width: root.bookColumns * (root.cardWidth + root.columnGap)
        height: parent.height - y
        visible: !root.empty && root.grouped
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: root.rowPitch * 2
        model: root.grouped ? root.app.browser.bookRows : null

        ScrollBar.vertical: ScrollBar {
            parent: root
            x: root.width - 16
            y: groupedList.y
            height: groupedList.height - 32
            // Parented to the view's parent, so it must follow the view's visibility:
            // the grid and the grouped list sit in the same place, one hidden.
            visible: groupedList.visible && size < 1
        }

        delegate: Item {
            id: row

            required property string kind
            required property string groupKey
            required property string title
            required property int count
            required property bool collapsed
            required property var books

            width: groupedList.width
            height: kind === "header" ? 48 : root.rowPitch

            Item {
                visible: row.kind === "header"
                width: parent.width - root.columnGap
                height: 32

                TreeChevron {
                    y: open ? 14 : 12
                    open: !row.collapsed
                }

                Text {
                    id: groupTitle

                    x: 28
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, parent.width - x - 60)
                    text: row.title
                    font: Theme.fontUiHeading
                    color: Theme.textPrimary
                    elide: Text.ElideRight
                    renderType: Text.NativeRendering
                }

                Text {
                    x: groupTitle.x + groupTitle.width + Theme.space2
                    anchors.baseline: groupTitle.baseline
                    text: row.count
                    font: Theme.fontUiCaption
                    color: Theme.textMuted
                    renderType: Text.NativeRendering
                }

                Rectangle {
                    y: parent.height - 1
                    width: parent.width
                    height: 1
                    color: Theme.borderDefault
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.app.browser.toggleGroup(row.groupKey)
                }
            }

            Row {
                y: 8
                visible: row.kind === "books"
                spacing: root.columnGap

                Repeater {
                    model: row.kind === "books" ? row.books : []

                    BookCard {
                        id: groupedCard

                        required property var modelData

                        // An opened-up title reaches below the row: lift the row too.
                        onShowFullTitleChanged: row.z = showFullTitle ? 1 : 0

                        title: modelData.title
                        authors: modelData.authors
                        coverSource: modelData.coverSource
                        paletteIndex: modelData.paletteIndex
                        fraction: modelData.fraction
                        opened: modelData.opened
                        formatsText: modelData.formatsText
                        noted: modelData.highlights + modelData.notes > 0
                        available: !root.offline
                        onMenuRequested: (x, y) => root.showBookMenu(groupedCard, x, y, groupedCard.modelData)
                        onActivated: root.app.reader.openBook(groupedCard.modelData.bookId)
                    }
                }
            }
        }
    }

    // Right-click on a book: read it, or choose which of its formats it opens in.
    Menu {
        id: bookMenu

        objectName: "bookMenu"

        property int bookId: -1
        property string workKey
        property var formats: []
        property string formatOverride
        property int highlights: 0
        property int notes: 0

        // "3 highlights · 2 notes"
        function noteCounts(): string {
            const parts = []
            if (highlights > 0)
                parts.push(highlights === 1 ? qsTr("1 highlight") : qsTr("%1 highlights").arg(highlights))
            if (notes > 0)
                parts.push(notes === 1 ? qsTr("1 note") : qsTr("%1 notes").arg(notes))
            return parts.join(" · ")
        }

        function label(fmt: string): string {
            const choice = root.app.libraries.formatChoices.find(c => c.value === fmt)
            return choice ? choice.text : fmt.toUpperCase()
        }

        MenuItem {
            objectName: "readBook"
            text: qsTr("Read")
            enabled: !root.offline
            onTriggered: root.app.reader.openBook(bookMenu.bookId)
        }

        MenuItem {
            objectName: "openNotes"
            text: bookMenu.noteCounts()
            visible: text.length > 0
            height: visible ? implicitHeight : 0
            enabled: !root.offline
            onTriggered: root.app.reader.openNotes(bookMenu.bookId)
        }

        MenuItem {
            text: qsTr("Open as")
            enabled: false
        }

        MenuItem {
            checkable: true
            checked: bookMenu.formatOverride === ""
            text: qsTr("Library default (%1)").arg(bookMenu.label(root.current.preferredFormat ?? "epub"))
            onTriggered: root.app.browser.setBookFormat(bookMenu.workKey, "")
        }

        Instantiator {
            model: bookMenu.formats

            delegate: MenuItem {
                required property string modelData

                checkable: true
                checked: bookMenu.formatOverride === modelData
                text: bookMenu.label(modelData)
                onTriggered: root.app.browser.setBookFormat(bookMenu.workKey, modelData)
            }

            onObjectAdded: (index, object) => bookMenu.insertItem(index + 4, object)
            onObjectRemoved: (index, object) => bookMenu.removeItem(object)
        }

        MenuItem {
            objectName: "exportNotes"
            text: qsTr("Export notes…")
            visible: bookMenu.highlights + bookMenu.notes > 0
            height: visible ? implicitHeight : 0
            onTriggered: exportDialog.ask(bookMenu.bookId)
        }

        MenuItem {
            text: qsTr("Show file in folder")
            onTriggered: root.app.browser.showBookFile(bookMenu.bookId)
        }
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

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("No books match “%1”").arg(root.current.query ?? "")
            font: Theme.fontUiHeading
            color: Theme.textPrimary
            elide: Text.ElideRight
            renderType: Text.NativeRendering
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.app.browser.currentShelf !== "" ? qsTr("Only this shelf was searched. Try the whole library, or fewer words.") : qsTr("Check the spelling, or try fewer words.")
            font: Theme.fontUiSmall
            color: Theme.textSecondary
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
        }

        Item { width: 1; height: 8 }

        Button {
            anchors.horizontalCenter: parent.horizontalCenter
            kind: "secondary"
            text: qsTr("Clear search")
            onClicked: searchField.clear()
        }
    }

    // Empty library (frame 08).
    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 304
        width: 600
        visible: root.empty
        spacing: 0

        Icon {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "folder-large"
            color: Theme.textLabel
            iconWidth: 54
            iconHeight: 44
        }

        Item { width: 1; height: 21 }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("%1 is empty").arg(root.current.name ?? "")
            font: Theme.fontUiHeading
            color: Theme.textPrimary
            renderType: Text.NativeRendering
        }

        Item { width: 1; height: 12 }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 500
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("Avid looks for EPUB, KEPUB, MOBI, AZW3, FB2 and CBZ files in %1 and its subfolders. Add some there and rescan, or download books from a catalog.").arg(root.current.displayPath ?? "")
            font: Theme.fontUiNote
            lineHeightMode: Text.FixedHeight
            lineHeight: Math.round(Theme.fontUiNote.pixelSize * Theme.fontUiNoteLineHeight)
            color: Theme.textSecondary
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
        }

        Item { width: 1; height: 34 }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.space2

            Button {
                kind: "primary"
                iconName: "folder"
                text: qsTr("Open folder")
                onClicked: root.app.browser.openFolder(root.current.libraryId)
            }

            Button {
                kind: "secondary"
                iconName: "refresh"
                text: qsTr("Rescan")
                onClicked: root.app.scans.rescan(root.current.libraryId)
            }

            Button {
                kind: "ghost"
                objectName: "browseCatalogs"
                text: qsTr("Browse catalogs")
                onClicked: root.browseCatalogsRequested()
            }
        }
    }
}
