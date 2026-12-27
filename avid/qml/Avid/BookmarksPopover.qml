pragma ComponentBehavior: Bound

import QtQuick

// The open book's bookmarks, and a button to bookmark the page being read.
Popover {
    id: root

    required property var reader

    objectName: "bookmarksPopover"
    title: qsTr("BOOKMARKS")
    width: 320

    contentItem: Column {
        spacing: Theme.space3

        Button {
            objectName: "toggleBookmark"
            width: parent.width
            iconName: root.reader.bookmarks.here ? "bookmark-filled" : "bookmark"
            text: root.reader.bookmarks.here ? qsTr("Remove this page's bookmark")
                                         : qsTr("Bookmark this page")
            enabled: root.reader.page > 0
            onClicked: root.reader.bookmarks.toggle()
        }

        UiText {
            width: parent.width
            visible: root.reader.bookmarks.model.count === 0
            wrapMode: Text.WordWrap
            text: qsTr("No bookmarks yet. Ctrl+B marks the page you are on.")
            font: Theme.fontUiSmall
            color: Theme.textMuted
        }

        ListView {
            id: bookmarkList

            objectName: "bookmarkList"
            width: parent.width
            height: Math.min(contentHeight, 320)
            visible: count > 0
            clip: true
            model: root.reader.bookmarks.model
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            delegate: Rectangle {
                id: mark

                required property int bookmarkId
                required property string label
                required property string percent

                width: bookmarkList.width
                height: 36
                color: markMouse.containsMouse ? Theme.bgSurfaceHover : "transparent"
                radius: Theme.radiusSmall

                MouseArea {
                    id: markMouse

                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        root.reader.bookmarks.goTo(mark.bookmarkId)
                        root.close()
                    }
                }

                UiText {
                    x: Theme.space2
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - 100
                    elide: Text.ElideRight
                    text: mark.label.length > 0 ? mark.label : qsTr("Bookmark")
                }

                UiText {
                    anchors.right: removeMark.left
                    anchors.rightMargin: Theme.space2
                    anchors.verticalCenter: parent.verticalCenter
                    text: mark.percent
                    font: Theme.fontUiCaption
                    color: Theme.textMuted
                }

                IconButton {
                    id: removeMark

                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    size: 24
                    iconName: "close"
                    toolTip: qsTr("Remove bookmark")
                    visible: markMouse.containsMouse || hovered
                    onClicked: root.reader.bookmarks.remove(mark.bookmarkId)
                }
            }
        }
    }
}
