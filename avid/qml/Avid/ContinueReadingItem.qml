import QtQuick

// Design component "CR item" (frame 01): thumbnail, title, author and progress.
SidebarRow {
    id: root

    property string title
    property string authors
    property string coverSource: ""
    property int paletteIndex: 0
    property real fraction: 0

    accessibleName: qsTr("Continue %1 by %2, %3% read").arg(title).arg(authors).arg(Math.round(fraction * 100))

    implicitHeight: 64

    Item {
        id: thumb

        x: 16
        y: 12
        width: 36
        height: 52
        clip: true

        readonly property var swatch: Theme.coverPalette[root.paletteIndex % Theme.coverPalette.length]

        Rectangle {
            anchors.fill: parent
            color: thumb.swatch[0]

            Rectangle {
                anchors.fill: parent
                anchors.margins: 5
                color: "transparent"
                border.width: 1
                border.color: thumb.swatch[1]
            }
        }

        Image {
            anchors.fill: parent
            source: root.coverSource
            sourceSize.width: 72
            sourceSize.height: 104
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            visible: status === Image.Ready
        }

        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 4
            color: Theme.bgTrack

            Rectangle {
                width: parent.width * root.fraction
                height: parent.height
                color: Theme.accent
            }
        }
    }

    Text {
        x: 64
        y: 16
        width: 168
        text: root.title
        font: Theme.fontUiBody
        color: Theme.textPrimary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Text {
        x: 64
        y: 36
        width: 132
        text: root.authors
        font: Theme.fontUiCaption
        color: Theme.textSecondary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Text {
        x: 200
        y: 36
        width: 32
        horizontalAlignment: Text.AlignRight
        text: Math.round(root.fraction * 100) + "%"
        font: Theme.fontUiCaption
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }
}
