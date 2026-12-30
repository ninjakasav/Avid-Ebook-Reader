pragma ComponentBehavior: Bound

import QtQuick

// Design frame 14, "Notes sidebar": the open book's highlights and notes in book order
// under their chapters, a filter and a search, a composer for a note on this page, and
// the sync status. Clicking an entry goes to its place; editing happens in place.
Rectangle {
    id: root

    required property var notes
    property string editingUid: ""

    signal closeRequested
    signal exportRequested
    signal navigated  // an entry was clicked: give the page its focus back

    function edit(uid: string) {
        editingUid = uid
        const row = notes.indexOf(uid)
        if (row >= 0)
            list.positionViewAtIndex(row, ListView.Contain)
    }

    objectName: "notesSidebar"
    color: Theme.bgSurface

    Connections {
        target: root.notes

        function onEditRequested(uid: string) {
            Qt.callLater(root.edit, uid)
        }
    }

    Rectangle {
        width: 1
        height: parent.height
        color: Theme.borderStrong
    }

    // -- header ---------------------------------------------------------------------------

    UiText {
        x: Theme.space5
        y: 16
        text: qsTr("Notes")
        font: Theme.fontUiBodyStrong
    }

    UiText {
        objectName: "notesCount"
        x: 72
        y: 17
        text: root.notes.count > 0 ? String(root.notes.count) : ""
        font: Theme.fontUiSmall
        color: Theme.textMuted
    }

    IconButton {
        objectName: "notesExport"
        x: parent.width - 2 * width - Theme.space3 - Theme.space1
        y: 10
        visible: root.notes.count > 0
        iconName: "download"
        toolTip: qsTr("Export notes…")
        onClicked: root.exportRequested()
    }

    IconButton {
        objectName: "notesClose"
        x: parent.width - width - Theme.space3
        y: 10
        iconName: "close"
        toolTip: qsTr("Close notes (Ctrl+Shift+N)")
        onClicked: root.closeRequested()
    }

    Rectangle {
        x: 1
        y: 47
        width: parent.width - 1
        height: 1
        color: Theme.borderDefault
    }

    // -- filter, search, composer -----------------------------------------------------------

    Column {
        id: controls

        x: Theme.space5
        y: 60
        width: parent.width - 2 * Theme.space5
        spacing: Theme.space3

        SegmentedChoice {
            objectName: "notesFilter"
            width: parent.width
            choices: [
                { value: "all", text: qsTr("All") },
                { value: "highlight", text: qsTr("Highlights") },
                { value: "note", text: qsTr("Notes") },
            ]
            value: root.notes.filter
            onChosen: (value) => root.notes.setFilter(value)
        }

        SearchField {
            objectName: "notesSearch"
            width: parent.width
            placeholderText: qsTr("Search notes and highlights")
            onSearched: (query) => root.notes.setQuery(query)
        }

        NoteEditor {
            id: composer

            objectName: "notesComposer"
            width: parent.width
            placeholder: qsTr("Write a note on page %1…").arg(Backend.app.reader.page)
            hint: qsTr("Markdown · Ctrl+Return to add")
            onSaved: (text) => {
                if (root.notes.addNote(text).length > 0)
                    composer.clear()
            }
            onCancelled: composer.clear()
        }
    }

    // -- the list ---------------------------------------------------------------------------

    ListView {
        id: list

        objectName: "notesList"
        x: Theme.space3
        y: controls.y + controls.height + Theme.space4
        width: parent.width - 2 * Theme.space3
        height: highlightBar.y - y
        clip: true
        model: root.notes.model
        spacing: Theme.space1
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        delegate: NoteEntry {
            width: list.width
            notes: root.notes
            editing: root.editingUid === uid
            onNavigated: root.navigated()
            onEditRequested: root.edit(uid)
            onEditFinished: root.editingUid = ""
        }
    }

    UiText {
        objectName: "notesEmpty"
        x: Theme.space5
        y: list.y + Theme.space2
        width: parent.width - 2 * Theme.space5
        visible: list.count === 0
        wrapMode: Text.WordWrap
        text: root.notes.count === 0
              ? qsTr("No highlights or notes yet. Select text in the book to highlight it, or write a note on this page above.")
              : qsTr("Nothing matches.")
        font: Theme.fontUiSmall
        lineHeight: 1.3
        color: Theme.textMuted
    }

    // -- highlights from other devices, through the KOReader sync server ------------------------

    Item {
        id: highlightBar

        readonly property var sync: Backend.app.highlightSync

        y: syncBar.y - height
        width: parent.width
        height: sync.available ? Math.max(48, highlightStatus.implicitHeight + 2 * Theme.space3) : 0
        visible: height > 0

        Rectangle {
            x: 1
            width: parent.width - 1
            height: 1
            color: Theme.borderDefault
        }

        UiText {
            id: highlightStatus

            objectName: "highlightStatus"
            x: Theme.space5
            anchors.verticalCenter: parent.verticalCenter
            width: syncHighlights.x - x - Theme.space3
            wrapMode: Text.WordWrap
            text: highlightBar.sync.status.length > 0 ? highlightBar.sync.status
                                                      : qsTr("Highlights on your e-reader")
            font: Theme.fontUiCaption
            color: highlightBar.sync.statusIsError ? Theme.statusError : Theme.textMuted
        }

        TextLink {
            id: syncHighlights

            objectName: "syncHighlights"
            x: parent.width - width - Theme.space5
            anchors.verticalCenter: parent.verticalCenter
            text: qsTr("Sync now")
            color: Theme.accent
            hoverColor: Theme.textPrimary
            enabled: !highlightBar.sync.busy
            onClicked: highlightBar.sync.syncNow()
        }
    }

    // -- sync status ------------------------------------------------------------------------

    Item {
        id: syncBar

        y: parent.height - height
        width: parent.width
        height: root.notes.syncText.length > 0 ? 48 : 0
        visible: height > 0

        Rectangle {
            x: 1
            width: parent.width - 1
            height: 1
            color: Theme.borderDefault
        }

        Rectangle {
            x: Theme.space5
            anchors.verticalCenter: parent.verticalCenter
            width: 6
            height: 6
            radius: 3
            color: root.notes.syncState === "ok" ? Theme.statusSuccess
                 : root.notes.syncState === "error" ? Theme.statusError
                 : Theme.textMuted
        }

        UiText {
            objectName: "notesSyncStatus"
            x: Theme.space5 + 14
            anchors.verticalCenter: parent.verticalCenter
            width: syncNow.x - x - Theme.space2
            elide: Text.ElideRight
            text: root.notes.syncText
            font: Theme.fontUiCaption
            color: root.notes.syncState === "error" ? Theme.statusError : Theme.textMuted
        }

        TextLink {
            id: syncNow

            objectName: "notesSyncNow"
            x: parent.width - width - Theme.space5
            anchors.verticalCenter: parent.verticalCenter
            text: qsTr("Sync now")
            color: Theme.accent
            hoverColor: Theme.textPrimary
            enabled: root.notes.syncState !== "busy"
            onClicked: root.notes.syncNow()
        }
    }
}
