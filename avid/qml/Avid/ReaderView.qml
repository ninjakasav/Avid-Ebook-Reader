pragma ComponentBehavior: Bound

import QtQml
import QtQuick

// The open book (design frames 04, 05, 06): toolbar, page, bottom bar. The book shows
// in WebReaderPage. The popovers (BookmarksPopover and the others below) are not in the
// design; they use the menu surface and the existing controls.
Item {
    id: root

    readonly property var reader: Backend.app.reader
    readonly property var notes: reader.notesController
    readonly property bool popoverOpen: bookmarksPopover.opened || appearancePopover.opened
        || searchPopover.opened || fontsPopover.opened || tocPopover.opened
    readonly property int notesWidth: notes.open ? Math.min(360, Math.max(280, width * 0.3)) : 0

    signal fullScreenRequested

    objectName: "readerView"

    Rectangle {
        anchors.fill: parent
        color: Theme.bgWindow
    }

    function act(action: string) {
        switch (action) {
        case "back":
            if ((root.notes.menu.kind ?? "").length > 0)
                root.notes.dismissMenu()
            else
                root.reader.close()
            break
        case "selectionMenu":
            selectionMenu.focusFirst()
            break
        case "notes":
            root.notes.toggleOpen()
            break
        case "bookmark":
            root.reader.bookmarks.toggle()
            break
        case "bigger":
            root.reader.settings.stepFontSize(1)
            break
        case "smaller":
            root.reader.settings.stepFontSize(-1)
            break
        case "resetSize":
            root.reader.settings.resetFontSize()
            break
        case "search":
            searchPopover.toggleAt(toolbar.searchButton, "right", false)
            break
        case "page":
            toolbar.pageField.forceActiveFocus()
            break
        case "fullScreen":
            root.fullScreenRequested()
            break
        }
    }

    function focusPage() {
        const page = webLoader.item as Item
        if (page) {
            page.forceActiveFocus()
            root.reader.focusPage()
        }
    }

    function seek(fraction: real) {
        root.reader.goToFraction(fraction)
        root.focusPage()
    }

    Connections {
        target: root.reader

        function onActionRequested(action: string) {
            root.act(action)
        }
    }

    ReaderToolbar {
        id: toolbar

        width: parent.width
        reader: root.reader
        onBackClicked: root.reader.close()
        onBookmarksClicked: bookmarksPopover.toggleAt(toolbar.bookmarksButton, "left", false)
        onAppearanceClicked: appearancePopover.toggleAt(toolbar.appearanceButton, "right", false)
        onSearchClicked: searchPopover.toggleAt(toolbar.searchButton, "right", false)
        onFontsClicked: fontsPopover.toggleAt(toolbar.fontsButton, "right", false)
        onNotesClicked: root.notes.toggleOpen()
    }

    Item {
        id: stage

        y: toolbar.height
        width: parent.width - root.notesWidth
        height: parent.height - toolbar.height - bottomBar.height
        clip: true

        Loader {
            id: webLoader

            anchors.fill: parent
            active: root.reader.active
            sourceComponent: WebReaderPage {
                reader: root.reader
            }
        }

        Rectangle {
            anchors.fill: parent
            visible: root.reader.error.length > 0
            color: Theme.bgWindow

            Column {
                anchors.centerIn: parent
                width: Math.min(parent.width - 64, 440)
                spacing: Theme.space4

                Icon {
                    anchors.horizontalCenter: parent.horizontalCenter
                    name: "warning"
                    size: 16
                    color: Theme.statusError
                }

                UiText {
                    objectName: "readerError"
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: qsTr("“%1” could not be opened.").arg(root.reader.title)
                    font: Theme.fontUiHeading
                }

                UiText {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: root.reader.error
                    color: Theme.textSecondary
                }

                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Back to the library")
                    onClicked: root.reader.close()
                }
            }
        }

        SelectionMenu {
            id: selectionMenu

            notes: root.notes
            onFinished: root.focusPage()
        }
    }

    NotesSidebar {
        id: notesSidebar

        x: parent.width - width
        y: toolbar.height
        width: root.notesWidth
        height: stage.height
        visible: root.notes.open && root.reader.active
        notes: root.notes
        onCloseRequested: {
            root.notes.setOpen(false)
            root.focusPage()
        }
        onNavigated: root.focusPage()
        onExportRequested: exportDialog.ask(root.reader.bookId)
    }

    ExportNotesDialog {
        id: exportDialog

        onClosed: root.focusPage()
    }

    // KOReader sync found this book further on (or back) on another device.
    Banner {
        objectName: "remoteBanner"
        anchors.horizontalCenter: parent.horizontalCenter
        y: toolbar.height + Theme.space3
        width: Math.min(560, parent.width - 2 * Theme.space5)
        visible: root.reader.remote.available
        kind: "info"
        iconName: "refresh"
        title: qsTr("KOReader on %1 is at %2%").arg(root.reader.remote.device).arg(root.reader.remote.percent)
        body: qsTr("You're at %1% here.").arg(Math.round(root.reader.fraction * 100))
        actionText: qsTr("Go there")
        secondaryText: qsTr("Stay here")
        onActionClicked: {
            root.reader.remote.go()
            root.focusPage()
        }
        onSecondaryClicked: {
            root.reader.remote.dismiss()
            root.focusPage()
        }
    }

    ReaderBottomBar {
        id: bottomBar

        y: parent.height - height
        width: parent.width
        reader: root.reader
        onSeekRequested: (fraction) => root.seek(fraction)
        onChapterClicked: tocPopover.toggleAt(bottomBar.chapterLabel, "right", true)
    }

    // -- popovers ---------------------------------------------------------------------

    BookmarksPopover {
        id: bookmarksPopover

        reader: root.reader
        onClosed: root.focusPage()
    }

    AppearancePopover {
        id: appearancePopover

        settings: root.reader.settings
        viewHeight: root.height
        onClosed: root.focusPage()
    }

    SearchPopover {
        id: searchPopover

        reader: root.reader
        onClosed: root.focusPage()
    }

    TextPopover {
        id: fontsPopover

        settings: root.reader.settings
        onClosed: root.focusPage()
    }

    ContentsPopover {
        id: tocPopover

        reader: root.reader
        viewHeight: root.height
        onClosed: root.focusPage()
    }

    // -- keyboard (when the page itself does not have focus) ---------------------------

    Instantiator {
        model: root.reader.shortcuts

        delegate: Shortcut {
            required property var modelData

            sequences: modelData.sequences
            enabled: root.reader.active && (modelData.action !== "back"
                || (!root.popoverOpen && !toolbar.pageField.activeFocus))
            onActivated: root.act(modelData.action)
        }
    }
}
