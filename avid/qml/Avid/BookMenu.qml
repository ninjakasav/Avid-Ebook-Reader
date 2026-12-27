pragma ComponentBehavior: Bound

import QtQuick

// Right-click on a book: read it, or choose which of its formats it opens in.
Menu {
    id: root

    readonly property var app: Backend.app
    property bool offline: false
    property string preferredFormat: "epub"   // the library's

    property int bookId: -1
    property string workKey
    property var formats: []
    property string formatOverride
    property int highlights: 0
    property int notes: 0

    signal exportRequested(int bookId)

    // ``book`` is a row of the books model, or a card with the same properties.
    function show(card: Item, x: real, y: real, book: var) {
        bookId = book.bookId
        workKey = book.workKey
        formats = book.formats
        formatOverride = book.formatOverride
        highlights = book.highlights
        notes = book.notes
        popup(card, x, y)
    }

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
        const choice = app.libraries.formatChoices.find(c => c.value === fmt)
        return choice ? choice.text : fmt.toUpperCase()
    }

    MenuItem {
        objectName: "readBook"
        text: qsTr("Read")
        enabled: !root.offline
        onTriggered: root.app.reader.openBook(root.bookId)
    }

    MenuItem {
        objectName: "openNotes"
        text: root.noteCounts()
        visible: text.length > 0
        height: visible ? implicitHeight : 0
        enabled: !root.offline
        onTriggered: root.app.reader.openNotes(root.bookId)
    }

    MenuItem {
        text: qsTr("Open as")
        enabled: false
    }

    MenuItem {
        checkable: true
        checked: root.formatOverride === ""
        text: qsTr("Library default (%1)").arg(root.label(root.preferredFormat))
        onTriggered: root.app.browser.setBookFormat(root.workKey, "")
    }

    Instantiator {
        model: root.formats

        delegate: MenuItem {
            required property string modelData

            checkable: true
            checked: root.formatOverride === modelData
            text: root.label(modelData)
            onTriggered: root.app.browser.setBookFormat(root.workKey, modelData)
        }

        onObjectAdded: (index, object) => root.insertItem(index + 4, object)
        onObjectRemoved: (index, object) => root.removeItem(object)
    }

    MenuItem {
        objectName: "exportNotes"
        text: qsTr("Export notes…")
        visible: root.highlights + root.notes > 0
        height: visible ? implicitHeight : 0
        onTriggered: root.exportRequested(root.bookId)
    }

    MenuItem {
        text: qsTr("Show file in folder")
        onTriggered: root.app.browser.showBookFile(root.bookId)
    }
}
