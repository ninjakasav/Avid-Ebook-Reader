pragma ComponentBehavior: Bound

import QtQuick

// Design component "Reader bottom bar": position, a progress track with a marker per
// chapter (click or drag to move), the current chapter and the percentage read.
Rectangle {
    id: root

    required property var reader

    readonly property alias chapterLabel: chapterLabel

    signal chapterClicked
    signal seekRequested(real fraction)

    // While dragging, the track shows where the reader will land.
    readonly property real shownFraction: seek.pressed ? seek.fraction : root.reader.fraction
    readonly property int shownPage: root.reader.pages > 0
        ? Math.min(root.reader.pages, Math.max(1, Math.round(shownFraction * (root.reader.pages - 1)) + 1))
        : 0

    implicitHeight: 56
    color: Theme.bgSurface

    Rectangle {
        width: parent.width
        height: 1
        color: Theme.borderDefault
    }

    Text {
        objectName: "readerPosition"
        x: Theme.space6
        y: 21
        width: track.x - x - Theme.space4
        elide: Text.ElideRight
        text: root.reader.pages > 0
            ? qsTr("Page %1 of %2").arg(seek.pressed ? root.shownPage : root.reader.page).arg(root.reader.pages)
            : ""
        font: Theme.fontUiCaption
        color: Theme.textSecondary
        renderType: Text.NativeRendering
    }

    Item {
        id: track

        x: 220
        width: Math.max(120, root.width - 220 - 328)
        height: parent.height

        Rectangle {
            y: 27
            width: parent.width
            height: 2
            color: Theme.borderStrong
        }

        Rectangle {
            y: 27
            width: Math.round(parent.width * root.shownFraction)
            height: 2
            color: Theme.accent
        }

        Repeater {
            model: root.reader.sections

            delegate: Rectangle {
                required property real modelData

                x: Math.round(track.width * modelData)
                y: 23
                width: 1
                height: 8
                color: Theme.borderMarker
            }
        }

        Rectangle {
            x: Math.round(parent.width * root.shownFraction) - 1
            y: 21
            width: 3
            height: 14
            color: Theme.accent
            visible: root.reader.active
        }

        MouseArea {
            id: seek

            property real fraction: 0

            objectName: "readerTrack"
            Accessible.role: Accessible.Slider
            Accessible.name: qsTr("Position in book")
            Accessible.description: qsTr("%1% read").arg(Math.round(root.shownFraction * 100))
            anchors.fill: parent
            anchors.topMargin: 12
            anchors.bottomMargin: 12
            enabled: root.reader.active && root.reader.error.length === 0
            cursorShape: Qt.PointingHandCursor
            preventStealing: true
            onPressed: (event) => fraction = Math.min(1, Math.max(0, event.x / width))
            onPositionChanged: (event) => fraction = Math.min(1, Math.max(0, event.x / width))
            onReleased: root.seekRequested(fraction)
        }
    }

    Text {
        id: chapterLabel

        objectName: "readerChapter"
        anchors.right: parent.right
        anchors.rightMargin: 160
        y: 21
        width: Math.min(implicitWidth, 220)
        horizontalAlignment: Text.AlignRight
        elide: Text.ElideRight
        text: root.reader.chapter
        font: Theme.fontUiCaption
        color: chapterMouse.containsMouse ? Theme.textPrimary : Theme.textMuted
        renderType: Text.NativeRendering

        Accessible.role: Accessible.Button
        Accessible.name: qsTr("Contents, at %1").arg(root.reader.chapter)
        Accessible.onPressAction: root.chapterClicked()

        MouseArea {
            id: chapterMouse

            anchors.fill: parent
            anchors.margins: -Theme.space2
            hoverEnabled: true
            enabled: root.reader.toc.count > 0
            cursorShape: Qt.PointingHandCursor
            onClicked: root.chapterClicked()
        }
    }

    Text {
        objectName: "readerPercent"
        anchors.right: parent.right
        anchors.rightMargin: Theme.space6
        y: 21
        text: root.reader.active ? qsTr("%1%").arg(Math.round(root.shownFraction * 100)) : ""
        font: Theme.fontUiCaption
        color: Theme.textPrimary
        renderType: Text.NativeRendering
    }
}
