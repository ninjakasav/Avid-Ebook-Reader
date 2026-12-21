import QtQuick

// Design component "Catalog book" (frames 11–13): the cover, the title, and what can
// be done with the book: Download, In library (with Download again, for a wrong match or
// a fresh copy), or Purchase only. While it downloads
// the card shows the download instead: queued, its progress, or why it failed.
Item {
    id: root

    property string title
    property string authors
    property string coverSource: ""
    property int paletteIndex: 0
    property string action: "download"   // download | inLibrary | purchase | unavailable
    property string formatText: ""   // "EPUB · 500 KB": the button's tooltip
    property string downloadState: ""   // "" | queued | active | failed
    property real downloadFraction: 0
    readonly property bool downloading: action === "download" && downloadState !== ""

    signal downloadClicked
    signal purchaseClicked
    signal cancelClicked
    signal retryClicked
    signal downloadAgainClicked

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

    Button {
        objectName: "downloadButton"
        y: 292
        visible: root.action === "download" && !root.downloading
        kind: "secondary"
        size: "small"
        iconName: "download"
        text: qsTr("Download")
        Accessible.name: qsTr("Download %1").arg(root.title)
        onClicked: root.downloadClicked()
    }

    // Downloading · 62%
    Item {
        objectName: "downloadProgress"
        y: 292
        width: parent.width
        height: 26
        visible: root.downloading && root.downloadState === "active"

        ProgressLine {
            y: 2
            width: parent.width
            value: root.downloadFraction
        }

        Text {
            y: 12
            text: root.downloadFraction > 0
                  ? qsTr("Downloading · %1%").arg(Math.floor(root.downloadFraction * 100))
                  : qsTr("Downloading…")
            font: Theme.fontUiCaption
            color: Theme.textSecondary
            renderType: Text.NativeRendering
        }
    }

    // Queued ×, or ⚠ Download failed · Retry
    Item {
        objectName: "downloadStatus"
        y: 292
        width: parent.width
        height: 26
        visible: root.downloading && root.downloadState !== "active"

        Row {
            x: Theme.space1
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6

            Icon {
                anchors.verticalCenter: parent.verticalCenter
                visible: root.downloadState === "failed"
                name: "warning"
                color: Theme.statusError
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: root.downloadState === "failed" ? qsTr("Download failed") : qsTr("Queued")
                font: Theme.fontUiCaption
                color: root.downloadState === "failed" ? Theme.textSecondary : Theme.textMuted
                renderType: Text.NativeRendering
            }
        }

        IconButton {
            objectName: "cancelDownload"
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            visible: root.downloadState === "queued"
            size: 24
            iconName: "close"
            toolTip: qsTr("Cancel")
            Accessible.name: qsTr("Cancel downloading %1").arg(root.title)
            onClicked: root.cancelClicked()
        }

        TextLink {
            objectName: "retryDownload"
            anchors.right: parent.right
            anchors.rightMargin: Theme.space3
            anchors.verticalCenter: parent.verticalCenter
            visible: root.downloadState === "failed"
            text: qsTr("Retry")
            Accessible.name: qsTr("Retry downloading %1").arg(root.title)
            onClicked: root.retryClicked()
        }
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
            visible: root.action !== "purchase"
            text: root.action === "inLibrary" ? qsTr("In library") : qsTr("No supported format")
            font: Theme.fontUiCaption
            color: Theme.textSecondary
            renderType: Text.NativeRendering
        }

        TextLink {
            objectName: "purchaseLink"
            anchors.verticalCenter: parent.verticalCenter
            visible: root.action === "purchase"
            text: qsTr("Purchase only")
            Accessible.name: qsTr("%1 is for sale: open its page").arg(root.title)
            onClicked: root.purchaseClicked()
        }
    }

    TextLink {
        objectName: "downloadAgain"
        y: 297
        anchors.right: parent.right
        anchors.rightMargin: Theme.space1
        visible: root.action === "inLibrary"
        text: qsTr("Download again")
        Accessible.name: qsTr("Download %1 again").arg(root.title)
        onClicked: root.downloadAgainClicked()
    }
}
