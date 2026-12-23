import QtQuick

// Design component "Book card": cover plus the title under it, and the formats the book
// comes in when there are several ("EPUB · KEPUB · FB2"). Titles stay on one line so the
// grid keeps its rhythm; a cut-off title opens up in place, whole, while the card is
// hovered or has keyboard focus.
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
    property bool noted: false   // it has highlights or notes

    signal activated
    signal menuRequested(real x, real y)

    readonly property bool showFullTitle: titleText.truncated
                                          && ((mouse.containsMouse && available) || activeFocus)

    implicitWidth: 168
    implicitHeight: 302
    opacity: available ? 1 : 0.4
    z: showFullTitle ? 1 : 0   // over the next row's covers

    // Tab reaches each card; Return opens the book, the Menu key opens its menu.
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: authors.length > 0 ? qsTr("%1 by %2").arg(title).arg(authors) : title
    Accessible.description: !available ? qsTr("File missing")
                          : [fraction > 0 ? qsTr("%1% read").arg(Math.round(fraction * 100)) : "",
                             noted ? qsTr("has notes") : ""].filter(s => s.length > 0).join(", ")
    Accessible.onPressAction: if (available) root.activated()
    Keys.onReturnPressed: if (available) root.activated()
    Keys.onEnterPressed: if (available) root.activated()
    Keys.onSpacePressed: if (available) root.activated()
    Keys.onMenuPressed: root.menuRequested(cover.width / 2, cover.height / 2)

    BookCover {
        id: cover

        title: root.title
        authors: root.authors
        source: root.coverSource
        paletteIndex: root.paletteIndex
        fraction: root.fraction
        opened: root.opened
        hovered: (mouse.containsMouse && root.available) || root.activeFocus
    }

    // The note mark, sitting on the progress bar at its far end.
    Rectangle {
        objectName: "noteMark"
        x: cover.width - width - Theme.space2
        y: cover.height - 4 - height - Theme.space2
        width: 24
        height: 24
        visible: root.noted
        radius: Theme.radiusSmall
        color: Theme.bgSurface
        border.width: 1
        border.color: Theme.borderStrong

        Icon {
            anchors.centerIn: parent
            name: "notes"
            color: Theme.accent
        }
    }

    Text {
        id: titleText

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

    // The whole title, over the one-line title (same type, same centre line).
    Rectangle {
        objectName: "fullTitle"
        x: -Theme.space2
        y: titleText.y - Theme.space1 - 1
        width: parent.width + 2 * Theme.space2
        height: fullTitle.implicitHeight + 2 * Theme.space1 + 2
        visible: root.showFullTitle
        radius: Theme.radiusSmall
        color: Theme.bgSurface
        border.width: 1
        border.color: Theme.borderStrong

        Text {
            id: fullTitle

            x: Theme.space2
            y: Theme.space1 + 1
            width: parent.width - 2 * Theme.space2
            text: root.title
            font: Theme.fontUiBody
            color: Theme.textPrimary
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            maximumLineCount: 5
            elide: Text.ElideRight
            renderType: Text.NativeRendering
        }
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
