import QtQuick

// One highlight or note in the notes sidebar, under its chapter's name when it is the
// chapter's first. Clicking it goes to its place; editing happens in place.
Column {
    id: root

    required property var notes   // the NotesController
    property bool editing: false

    required property int index
    required property string uid
    required property string kind
    required property string quote
    required property string body
    required property string color
    required property int page
    required property bool placed
    required property string section

    readonly property bool lit: card.containsMouse || actions.activeFocus

    signal navigated
    signal editRequested
    signal editFinished

    spacing: Theme.space2

    UiText {
        visible: root.section.length > 0
        x: Theme.space2
        topPadding: root.index > 0 ? Theme.space3 : 0
        width: parent.width - Theme.space4
        elide: Text.ElideRight
        text: root.section.toUpperCase()
        font: Theme.fontUiOverline
        color: Theme.textMuted
    }

    Rectangle {
        objectName: "noteEntry"
        width: parent.width
        height: content.height + 2 * Theme.space2
        radius: Theme.radiusSmall
        color: root.lit && !root.editing ? Theme.bgSurfaceHover : "transparent"

        MouseArea {
            id: card

            anchors.fill: parent
            hoverEnabled: true
            enabled: !root.editing
            cursorShape: root.placed ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: {
                root.notes.goTo(root.uid)
                root.navigated()
            }
        }

        Rectangle {
            x: Theme.space2
            y: Theme.space2
            width: 3
            height: Math.min(content.height, root.quote.length > 0 ? quoteText.height : content.height)
            radius: 1.5
            color: root.kind === "highlight" ? root.notes.swatches[root.color] : Theme.borderMarker
        }

        Column {
            id: content

            x: 20
            y: Theme.space2
            width: parent.width - x - Theme.space3
            spacing: Theme.space2

            UiText {
                id: quoteText

                visible: root.quote.length > 0
                width: parent.width
                wrapMode: Text.WordWrap
                maximumLineCount: 8
                elide: Text.ElideRight
                text: root.quote
                font: Theme.fontUiSmall
                lineHeight: 1.25
                color: Theme.textSecondary
            }

            UiText {
                objectName: "noteBody"
                visible: root.body.length > 0 && !root.editing
                width: parent.width
                wrapMode: Text.WordWrap
                textFormat: Text.MarkdownText
                text: root.body
                linkColor: Theme.accent
            }

            NoteEditor {
                objectName: "noteEditor"
                visible: root.editing
                width: parent.width
                text: root.body
                placeholder: qsTr("Write a note…")
                active: root.editing
                onSaved: (text) => {
                    root.notes.setBody(root.uid, text)
                    root.editFinished()
                }
                onCancelled: root.editFinished()
            }

            Item {
                width: parent.width
                height: meta.height
                visible: !root.editing

                UiText {
                    id: meta

                    text: (root.page > 0 ? qsTr("p. %1").arg(root.page) : qsTr("Not placed"))
                          + (root.kind === "note" ? qsTr(" · Note") : "")
                    font: Theme.fontUiCaption
                    color: Theme.textMuted
                }

                Row {
                    id: actions

                    anchors.right: parent.right
                    spacing: Theme.space3
                    opacity: root.lit || activeFocus ? 1 : 0

                    TextLink {
                        objectName: "editNote"
                        text: root.body.length > 0 ? qsTr("Edit") : qsTr("Note")
                        color: Theme.accent
                        hoverColor: Theme.textPrimary
                        onClicked: root.editRequested()
                    }

                    TextLink {
                        objectName: "deleteNote"
                        text: qsTr("Delete")
                        color: Theme.accent
                        hoverColor: Theme.textPrimary
                        onClicked: root.notes.remove(root.uid)
                    }
                }
            }
        }
    }
}
