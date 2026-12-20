import QtQuick

// Design component "Book card": cover plus the title under it, and the formats the book
// comes in when there are several ("EPUB · KEPUB · FB2").
Item {
    id: root

    property string title
    property string authors
    property string coverSource: ""
    property int paletteIndex: 0
    property real fraction: 0
    property bool opened: false
    property bool available: true
    property string formatsText: ""

    signal activated
    signal menuRequested(real x, real y)

    implicitWidth: 168
    implicitHeight: 302
    opacity: available ? 1 : 0.4

    BookCover {
        id: cover

        title: root.title
        authors: root.authors
        source: root.coverSource
        paletteIndex: root.paletteIndex
        fraction: root.fraction
        opened: root.opened
        hovered: mouse.containsMouse && root.available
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

    Text {
        y: 284
        width: parent.width
        visible: root.formatsText.length > 0
        text: root.formatsText
        font: Theme.fontUiSmall
        color: Theme.textMuted
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    MouseArea {
        id: mouse

        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: root.available ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: (event) => {
            if (event.button === Qt.RightButton)
                root.menuRequested(event.x, event.y)
        }
        onDoubleClicked: (event) => {
            if (event.button === Qt.LeftButton && root.available)
                root.activated()
        }
    }
}
