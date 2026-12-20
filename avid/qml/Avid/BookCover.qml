import QtQuick
import QtQuick.Shapes

// The cover part of the design's "Book card" (frames 01, 03): the book's own
// cover image, or a generated one from the cover palette with its title and
// author. A progress bar is welded to the bottom edge; opened books get a dog-ear.
Item {
    id: root

    property string title
    property string authors
    property string source: ""
    property int paletteIndex: 0
    property real fraction: 0
    property bool opened: false
    property bool hovered: false
    property bool small: false

    readonly property var swatch: Theme.coverPalette[paletteIndex % Theme.coverPalette.length]
    readonly property real unit: small ? 0.5 : 1

    implicitWidth: small ? 84 : 168
    implicitHeight: small ? 126 : 252

    Rectangle {
        anchors.fill: parent
        color: root.swatch[0]
        visible: image.status !== Image.Ready

        Rectangle {
            anchors.fill: parent
            anchors.margins: 12 * root.unit
            color: "transparent"
            border.width: 1
            border.color: root.swatch[1]
        }

        Text {
            x: 16 * root.unit
            y: 83 * root.unit
            width: parent.width - 32 * root.unit
            text: root.title
            font: Theme.fontCoverTitle
            lineHeightMode: Text.FixedHeight
            lineHeight: Math.round(Theme.fontCoverTitle.pixelSize * Theme.fontCoverTitleLineHeight)
            color: Theme.coverTitle
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            maximumLineCount: root.small ? 3 : 5
            elide: Text.ElideRight
            visible: !root.small
        }

        Text {
            x: 16 * root.unit
            y: 202 * root.unit
            width: parent.width - 32 * root.unit
            text: root.authors.toUpperCase()
            font: root.small ? Theme.fontCoverAuthorSmall : Theme.fontCoverAuthor
            color: Theme.coverAuthor
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            visible: !root.small && root.authors.length > 0
        }
    }

    Image {
        id: image

        anchors.fill: parent
        source: root.source
        sourceSize.width: 336
        sourceSize.height: 504
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: true
        visible: status === Image.Ready
    }

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 4
        color: Theme.bgTrack

        Rectangle {
            width: parent.width * Math.max(0, Math.min(1, root.fraction))
            height: parent.height
            color: Theme.accent
        }
    }

    Shape {
        visible: root.opened
        anchors.right: parent.right
        width: 29 * root.unit
        height: width
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            fillColor: Theme.paperDogEar
            strokeColor: "transparent"
            startX: 0; startY: 0
            PathLine { x: 29 * root.unit; y: 0 }
            PathLine { x: 29 * root.unit; y: 29 * root.unit }
            PathLine { x: 0; y: 0 }
        }

        ShapePath {
            fillColor: "transparent"
            strokeColor: Theme.paperCrease
            strokeWidth: 1
            startX: 0; startY: 0
            PathLine { x: 29 * root.unit; y: 29 * root.unit }
        }
    }

    // Hover: a 1 px accent border drawn inside the cover edge (frame 03).
    Rectangle {
        anchors.fill: parent
        visible: root.hovered
        color: "transparent"
        border.width: 1
        border.color: Theme.accent
    }
}
