pragma ComponentBehavior: Bound

import QtQuick

// A library's books in groups: a header per group (click to fold it), then rows of books.
ListView {
    id: root

    required property int columnGap
    required property int rowPitch
    property bool available: true   // false while the library's folder can't be reached

    // ``book`` is the row of the books model the card shows.
    signal menuRequested(Item card, real x, real y, var book)

    objectName: "groupedList"
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    cacheBuffer: rowPitch * 2

    ScrollBar.vertical: PageScrollBar { view: root }

    delegate: Item {
        id: row

        required property string kind
        required property string groupKey
        required property string title
        required property int count
        required property bool collapsed
        required property var books

        width: root.width
        height: kind === "header" ? 48 : root.rowPitch

        Item {
            visible: row.kind === "header"
            width: parent.width - root.columnGap
            height: 32

            TreeChevron {
                y: open ? 14 : 12
                open: !row.collapsed
            }

            UiText {
                id: groupTitle

                x: 28
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, parent.width - x - 60)
                text: row.title
                font: Theme.fontUiHeading
                elide: Text.ElideRight
            }

            UiText {
                x: groupTitle.x + groupTitle.width + Theme.space2
                anchors.baseline: groupTitle.baseline
                text: row.count
                font: Theme.fontUiCaption
                color: Theme.textMuted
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
                onClicked: Backend.app.browser.toggleGroup(row.groupKey)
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
                    available: root.available
                    onMenuRequested: (x, y) => root.menuRequested(groupedCard, x, y, groupedCard.modelData)
                    onActivated: Backend.app.reader.openBook(groupedCard.modelData.bookId)
                }
            }
        }
    }
}
