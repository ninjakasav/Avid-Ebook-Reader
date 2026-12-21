import QtQuick

// Design component "Catalog book" (frames 11–13): the cover, the title, and what can
// be done with the book: Download, In library, or Purchase only.
Item {
    id: root

    property string title
    property string authors
    property string coverSource: ""
    property int paletteIndex: 0
    property string action: "download"   // download | inLibrary | purchase | unavailable
    property string formatText: ""   // "EPUB · 500 KB", for the downloads queue

    signal downloadClicked
    signal purchaseClicked

    implicitWidth: 168
    implicitHeight: 318

    BookCover {
        id: cover

        title: root.title
        authors: root.authors
        source: root.coverSource
        paletteIndex: root.paletteIndex
        hovered: mouse.containsMouse
    }

    MouseArea {
        id: mouse

        width: cover.width
        height: cover.height
        hoverEnabled: true
    }

    Text {
        y: 264
        width: parent.width
        text: root.title
        font: Theme.fontUiBody
        color: Theme.textPrimary
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    // Downloading into a library comes with the downloads queue (M4); until then
    // the button shows the format it would fetch but can't be pressed.
    Button {
        objectName: "downloadButton"
        y: 292
        visible: root.action === "download"
        enabled: false
        kind: "secondary"
        size: "small"
        iconName: "download"
        text: qsTr("Download")
        onClicked: root.downloadClicked()
    }

    Row {
        y: 297
        x: Theme.space1
        spacing: 6
        visible: root.action !== "download"

        Icon {
            anchors.verticalCenter: parent.verticalCenter
            name: root.action === "inLibrary" ? "check" : root.action === "purchase" ? "lock" : "warning"
            color: root.action === "inLibrary" ? Theme.statusSuccess : Theme.textMuted
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: root.action === "inLibrary" ? qsTr("In library")
                : root.action === "purchase" ? qsTr("Purchase only")
                : qsTr("No supported format")
            font: Theme.fontUiCaption
            color: Theme.textSecondary
            renderType: Text.NativeRendering

            MouseArea {
                anchors.fill: parent
                enabled: root.action === "purchase"
                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: root.purchaseClicked()
            }
        }
    }
}
