pragma ComponentBehavior: Bound

import QtQuick

// The table of contents, opened at the current chapter.
Popover {
    id: root

    required property var reader
    required property real viewHeight

    objectName: "tocPopover"
    title: qsTr("CONTENTS")
    width: 360
    onOpened: tocList.positionViewAtIndex(Math.max(0, tocList.currentRow), ListView.Center)

    contentItem: ListView {
        id: tocList

        readonly property int currentRow: root.reader.chapterIndex

        implicitHeight: Math.min(contentHeight, root.viewHeight * 0.6)
        clip: true
        model: root.reader.toc
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        delegate: Rectangle {
            id: entry

            required property string label
            required property string href
            required property int depth
            required property bool current

            width: tocList.width
            height: 32
            radius: Theme.radiusSmall
            color: entryMouse.containsMouse ? Theme.bgSurfaceHover : "transparent"

            Rectangle {
                visible: entry.current
                width: 2
                height: parent.height - 8
                y: 4
                color: Theme.accent
            }

            UiText {
                x: Theme.space3 + Math.min(entry.depth, 4) * 14
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - x - Theme.space2
                elide: Text.ElideRight
                text: entry.label
                font: entry.current ? Theme.fontUiBodyStrong : Theme.fontUiBody
                color: entry.current ? Theme.textPrimary : Theme.textSecondary
            }

            MouseArea {
                id: entryMouse

                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    root.reader.goTo(entry.href)
                    root.close()
                }
            }
        }
    }
}
