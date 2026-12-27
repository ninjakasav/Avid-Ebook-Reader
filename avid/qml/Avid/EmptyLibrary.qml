import QtQuick

// A library without books (frame 08): what Avid looks for, and where to get some.
Column {
    id: root

    required property var library   // the current library's row

    signal browseCatalogsRequested

    width: 600
    spacing: 0

    Icon {
        anchors.horizontalCenter: parent.horizontalCenter
        name: "folder-large"
        color: Theme.textLabel
        iconWidth: 54
        iconHeight: 44
    }

    Item { width: 1; height: 21 }

    UiText {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: qsTr("%1 is empty").arg(root.library.name ?? "")
        font: Theme.fontUiHeading
    }

    Item { width: 1; height: 12 }

    UiText {
        anchors.horizontalCenter: parent.horizontalCenter
        width: 500
        horizontalAlignment: Text.AlignHCenter
        text: qsTr("Avid looks for EPUB, KEPUB, MOBI, AZW3, FB2 and CBZ files in %1 and its subfolders. Add some there and rescan, or download books from a catalog.").arg(root.library.displayPath ?? "")
        font: Theme.fontUiNote
        lineHeightMode: Text.FixedHeight
        lineHeight: Math.round(Theme.fontUiNote.pixelSize * Theme.fontUiNoteLineHeight)
        color: Theme.textSecondary
        wrapMode: Text.Wrap
    }

    Item { width: 1; height: 34 }

    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: Theme.space2

        Button {
            kind: "primary"
            iconName: "folder"
            text: qsTr("Open folder")
            onClicked: Backend.app.browser.openFolder(root.library.libraryId)
        }

        Button {
            kind: "secondary"
            iconName: "refresh"
            text: qsTr("Rescan")
            onClicked: Backend.app.scans.rescan(root.library.libraryId)
        }

        Button {
            kind: "ghost"
            objectName: "browseCatalogs"
            text: qsTr("Browse catalogs")
            onClicked: root.browseCatalogsRequested()
        }
    }
}
