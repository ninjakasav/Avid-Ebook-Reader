import QtQuick

// Design component "Reader toolbar" (frames 04–06, 14): bookmarks on the left, the page
// field in the middle, notes, theme, search and fonts on the right. The back button is not
// in the design; Esc does the same.
Rectangle {
    id: root

    required property var reader

    readonly property alias bookmarksButton: bookmarksButton
    readonly property alias appearanceButton: appearanceButton
    readonly property alias searchButton: searchButton
    readonly property alias fontsButton: fontsButton
    readonly property alias notesButton: notesButton
    readonly property alias pageField: pageField

    signal backClicked
    signal bookmarksClicked
    signal appearanceClicked
    signal searchClicked
    signal fontsClicked
    signal notesClicked

    implicitHeight: 48
    color: Theme.bgSurface

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: Theme.borderDefault
    }

    Row {
        x: Theme.space6
        y: 10
        spacing: Theme.space2

        IconButton {
            objectName: "readerBack"
            iconName: "chevron-left"
            toolTip: qsTr("Back to the library (Esc)")
            onClicked: root.backClicked()
        }

        IconButton {
            id: bookmarksButton

            objectName: "readerBookmarks"
            iconName: root.reader.bookmarked ? "bookmark-filled" : "bookmark"
            active: root.reader.bookmarked
            toolTip: qsTr("Bookmarks")
            onClicked: root.bookmarksClicked()
        }
    }

    TextField {
        id: pageField

        objectName: "readerPageField"
        x: Math.round(root.width / 2 - 60)
        y: 10
        width: 72
        height: 28
        leftPadding: Theme.space2
        rightPadding: Theme.space2
        horizontalAlignment: TextInput.AlignHCenter
        enabled: root.reader.pages > 0
        validator: IntValidator { bottom: 1; top: Math.max(1, root.reader.pages) }
        inputMethodHints: Qt.ImhDigitsOnly
        Accessible.name: qsTr("Page")

        // Show the reader's page unless the user is typing one.
        text: activeFocus ? text : (root.reader.page > 0 ? String(root.reader.page) : "")

        onAccepted: {
            root.reader.goToPage(parseInt(text))
            root.reader.focusPage()
            focus = false
        }
        onActiveFocusChanged: if (activeFocus) selectAll()
        Keys.onEscapePressed: focus = false
    }

    Text {
        x: pageField.x + pageField.width + Theme.space2
        anchors.verticalCenter: pageField.verticalCenter
        text: root.reader.pages > 0 ? qsTr("/ %1").arg(root.reader.pages) : ""
        font: Theme.fontUiSmall
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }

    Row {
        anchors.right: parent.right
        anchors.rightMargin: Theme.space6
        y: 10
        spacing: Theme.space2

        IconButton {
            id: notesButton

            objectName: "readerNotes"
            iconName: "notes"
            active: root.reader.notesController.open
            toolTip: qsTr("Notes and highlights (Ctrl+Shift+N)")
            onClicked: root.notesClicked()
        }

        IconButton {
            id: appearanceButton

            objectName: "readerAppearance"
            iconName: "palette"
            toolTip: qsTr("Layout and theme")
            onClicked: root.appearanceClicked()
        }

        IconButton {
            id: searchButton

            objectName: "readerSearch"
            iconName: "search"
            toolTip: qsTr("Search in book (Ctrl+F)")
            onClicked: root.searchClicked()
        }

        IconButton {
            id: fontsButton

            objectName: "readerFonts"
            iconName: "fonts"
            toolTip: qsTr("Text")
            onClicked: root.fontsClicked()
        }
    }
}
