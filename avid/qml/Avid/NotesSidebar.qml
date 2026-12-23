pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Templates as T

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

    readonly property var swatches: ({
        yellow: "#E8C34A", green: "#7FBF6A", blue: "#6FA8DC", pink: "#E08AB0"
    })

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

    Text {
        x: Theme.space5
        y: 16
        text: qsTr("Notes")
        font: Theme.fontUiBodyStrong
        color: Theme.textPrimary
        renderType: Text.NativeRendering
    }

    Text {
        objectName: "notesCount"
        x: 72
        y: 17
        text: root.notes.count > 0 ? String(root.notes.count) : ""
        font: Theme.fontUiSmall
        color: Theme.textMuted
        renderType: Text.NativeRendering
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
        height: syncBar.y - y
        clip: true
        model: root.notes.model
        spacing: Theme.space1
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        delegate: Column {
            id: entry

            required property int index
            required property string uid
            required property string kind
            required property string quote
            required property string body
            required property string color
            required property int page
            required property bool placed
            required property string section

            readonly property bool editing: root.editingUid === uid
            readonly property bool lit: card.containsMouse || actions.activeFocus

            width: list.width
            spacing: Theme.space2

            Text {
                visible: entry.section.length > 0
                x: Theme.space2
                topPadding: entry.index > 0 ? Theme.space3 : 0
                width: parent.width - Theme.space4
                elide: Text.ElideRight
                text: entry.section.toUpperCase()
                font: Theme.fontUiOverline
                color: Theme.textMuted
                renderType: Text.NativeRendering
            }

            Rectangle {
                objectName: "noteEntry"
                width: parent.width
                height: content.height + 2 * Theme.space2
                radius: Theme.radiusSmall
                color: entry.lit && !entry.editing ? Theme.bgSurfaceHover : "transparent"

                MouseArea {
                    id: card

                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: !entry.editing
                    cursorShape: entry.placed ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: {
                        root.notes.goTo(entry.uid)
                        root.navigated()
                    }
                }

                Rectangle {
                    x: Theme.space2
                    y: Theme.space2
                    width: 3
                    height: Math.min(content.height, entry.quote.length > 0 ? quoteText.height : content.height)
                    radius: 1.5
                    color: entry.kind === "highlight" ? root.swatches[entry.color] : Theme.borderMarker
                }

                Column {
                    id: content

                    x: 20
                    y: Theme.space2
                    width: parent.width - x - Theme.space3
                    spacing: Theme.space2

                    Text {
                        id: quoteText

                        visible: entry.quote.length > 0
                        width: parent.width
                        wrapMode: Text.WordWrap
                        maximumLineCount: 8
                        elide: Text.ElideRight
                        text: entry.quote
                        font: Theme.fontUiSmall
                        lineHeight: 1.25
                        color: Theme.textSecondary
                        renderType: Text.NativeRendering
                    }

                    Text {
                        objectName: "noteBody"
                        visible: entry.body.length > 0 && !entry.editing
                        width: parent.width
                        wrapMode: Text.WordWrap
                        textFormat: Text.MarkdownText
                        text: entry.body
                        font: Theme.fontUiBody
                        color: Theme.textPrimary
                        linkColor: Theme.accent
                        renderType: Text.NativeRendering
                    }

                    NoteEditor {
                        objectName: "noteEditor"
                        visible: entry.editing
                        width: parent.width
                        text: entry.body
                        placeholder: qsTr("Write a note…")
                        active: entry.editing
                        onSaved: (text) => {
                            root.notes.setBody(entry.uid, text)
                            root.editingUid = ""
                        }
                        onCancelled: root.editingUid = ""
                    }

                    Item {
                        width: parent.width
                        height: meta.height
                        visible: !entry.editing

                        Text {
                            id: meta

                            text: (entry.page > 0 ? qsTr("p. %1").arg(entry.page) : qsTr("Not placed"))
                                  + (entry.kind === "note" ? qsTr(" · Note") : "")
                            font: Theme.fontUiCaption
                            color: Theme.textMuted
                            renderType: Text.NativeRendering
                        }

                        Row {
                            id: actions

                            anchors.right: parent.right
                            spacing: Theme.space3
                            opacity: entry.lit || activeFocus ? 1 : 0

                            TextLink {
                                objectName: "editNote"
                                text: entry.body.length > 0 ? qsTr("Edit") : qsTr("Note")
                                color: Theme.accent
                                hoverColor: Theme.textPrimary
                                onClicked: root.edit(entry.uid)
                            }

                            TextLink {
                                objectName: "deleteNote"
                                text: qsTr("Delete")
                                color: Theme.accent
                                hoverColor: Theme.textPrimary
                                onClicked: root.notes.remove(entry.uid)
                            }
                        }
                    }
                }
            }
        }
    }

    Text {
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
        renderType: Text.NativeRendering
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

        Text {
            objectName: "notesSyncStatus"
            x: Theme.space5 + 14
            anchors.verticalCenter: parent.verticalCenter
            width: syncNow.x - x - Theme.space2
            elide: Text.ElideRight
            text: root.notes.syncText
            font: Theme.fontUiCaption
            color: root.notes.syncState === "error" ? Theme.statusError : Theme.textMuted
            renderType: Text.NativeRendering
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

    // A note being written: grows with its text, Ctrl+Return saves, Escape cancels.
    component NoteEditor: Column {
        id: editor

        property alias text: area.text
        property string placeholder: ""
        property string hint: ""
        property bool active: false

        signal saved(string text)
        signal cancelled

        function clear() {
            area.text = ""
            area.focus = false
        }

        spacing: Theme.space2

        onActiveChanged: if (active) {
            area.forceActiveFocus()
            area.cursorPosition = area.length
        }

        Rectangle {
            width: parent.width
            height: Math.max(64, area.implicitHeight + (editor.hint.length > 0 ? 22 : 0))
            radius: Theme.radiusSmall
            color: Theme.bgWindow
            border.width: 1
            border.color: area.activeFocus ? Theme.accent : Theme.borderStrong

            T.TextArea {
                id: area

                width: parent.width
                // The bare template doesn't size itself to its text.
                implicitHeight: Math.max(contentHeight, font.pixelSize * 1.4) + topPadding + bottomPadding
                padding: Theme.space3
                wrapMode: TextEdit.Wrap
                font: Theme.fontUiBody
                color: Theme.textPrimary
                selectionColor: Theme.accent
                selectedTextColor: Theme.onAccent
                selectByMouse: true
                Accessible.name: editor.placeholder

                Keys.onPressed: (event) => {
                    if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                            && (event.modifiers & Qt.ControlModifier)) {
                        if (area.text.trim().length > 0 || editor.active)
                            editor.saved(area.text)
                        event.accepted = true
                    } else if (event.key === Qt.Key_Escape) {
                        editor.cancelled()
                        event.accepted = true
                    }
                }
            }

            Text {
                x: Theme.space3
                y: Theme.space3
                width: parent.width - 2 * Theme.space3
                visible: area.length === 0 && area.preeditText.length === 0
                elide: Text.ElideRight
                text: editor.placeholder
                font: Theme.fontUiBody
                color: Theme.textMuted
                renderType: Text.NativeRendering
            }

            Text {
                x: Theme.space3
                y: parent.height - height - Theme.space2
                visible: editor.hint.length > 0
                text: editor.hint
                font: Theme.fontUiCaption
                color: Theme.textMuted
                renderType: Text.NativeRendering
            }
        }

        Row {
            anchors.right: parent.right
            spacing: Theme.space3
            visible: editor.active || area.text.length > 0

            TextLink {
                objectName: "cancelNote"
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("Cancel")
                font: Theme.fontUiSmall
                onClicked: editor.cancelled()
            }

            Button {
                objectName: "saveNote"
                kind: "primary"
                size: "small"
                text: editor.active ? qsTr("Save") : qsTr("Add note")
                onClicked: editor.saved(area.text)
            }
        }
    }
}
