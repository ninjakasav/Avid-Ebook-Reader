pragma ComponentBehavior: Bound

import QtQuick

// The downloads queue (frame 12), opened from the download button in the sidebar
// footer: one row per download, with its progress and what can be done with it.
Popover {
    id: root

    readonly property var downloads: Backend.app.downloads

    objectName: "downloadsPopover"
    width: 344
    padding: 0
    topPadding: 0
    bottomPadding: Theme.space2

    contentItem: Column {
        Item {
            width: parent.width
            height: 44

            Text {
                x: Theme.space4
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("Downloads")
                font: Theme.fontUiBodyStrong
                color: Theme.textPrimary
                renderType: Text.NativeRendering
            }

            Text {
                id: clearText

                objectName: "clearFinished"
                anchors.right: parent.right
                anchors.rightMargin: Theme.space4
                anchors.verticalCenter: parent.verticalCenter
                visible: list.count > 0
                text: qsTr("Clear finished")
                font: Theme.fontUiCaption
                color: clearMouse.containsMouse ? Theme.textPrimary : Theme.textSecondary
                renderType: Text.NativeRendering

                MouseArea {
                    id: clearMouse

                    anchors.fill: parent
                    anchors.margins: -6
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.downloads.clearFinished()
                }
            }
        }

        Text {
            x: Theme.space4
            width: parent.width - 2 * Theme.space4
            height: 56
            visible: list.count === 0
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.WordWrap
            text: qsTr("Nothing downloading. Books you download from a catalog show here.")
            font: Theme.fontUiSmall
            color: Theme.textMuted
            renderType: Text.NativeRendering
        }

        ListView {
            id: list

            objectName: "downloadList"
            width: parent.width
            height: Math.min(contentHeight, 5 * 56)
            visible: count > 0
            clip: true
            model: root.downloads.model
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            delegate: Item {
                id: row

                required property int downloadId
                required property string title
                required property string downloadState
                required property real fraction
                required property string detail

                width: ListView.view.width
                height: 56

                Rectangle {
                    anchors.fill: parent
                    anchors.leftMargin: Theme.space1
                    anchors.rightMargin: Theme.space1
                    radius: Theme.radiusSmall
                    color: rowMouse.containsMouse ? Theme.bgSurfaceHover : "transparent"
                }

                MouseArea {
                    id: rowMouse

                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.NoButton
                }

                Text {
                    x: 20
                    y: 9
                    width: parent.width - x - 56
                    text: row.title
                    font: Theme.fontUiBody
                    color: Theme.textPrimary
                    elide: Text.ElideRight
                    renderType: Text.NativeRendering
                }

                Text {
                    x: 20
                    y: 29
                    width: parent.width - x - 56
                    text: row.detail
                    font: Theme.fontUiCaption
                    color: row.downloadState === "failed" ? Theme.statusError : Theme.textMuted
                    elide: Text.ElideMiddle
                    renderType: Text.NativeRendering
                }

                ProgressLine {
                    x: 20
                    y: parent.height - 4
                    width: parent.width - 2 * x
                    visible: row.downloadState === "active"
                    value: row.fraction
                }

                IconButton {
                    objectName: "downloadAction"
                    anchors.right: parent.right
                    anchors.rightMargin: Theme.space4
                    anchors.verticalCenter: parent.verticalCenter
                    visible: row.downloadState !== "done" && row.downloadState !== "cancelled"
                    iconName: row.downloadState === "failed" ? "refresh" : "close"
                    toolTip: row.downloadState === "failed" ? qsTr("Retry") : qsTr("Cancel")
                    onClicked: row.downloadState === "failed" ? root.downloads.retry(row.downloadId)
                                                      : root.downloads.cancel(row.downloadId)
                }

                Icon {
                    anchors.right: parent.right
                    anchors.rightMargin: Theme.space4 + 6
                    anchors.verticalCenter: parent.verticalCenter
                    visible: row.downloadState === "done"
                    name: "check"
                    color: Theme.statusSuccess
                }
            }
        }
    }
}
