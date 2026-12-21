import QtQuick

// Design component "Library row": Selected = Yes | No, Status = Ready | Scanning | Offline.
SidebarRow {
    id: root

    property string name
    property string status: "ready"
    property int count: 0
    property bool expanded: false
    property bool expandable: false
    property int scanDone: 0
    property int scanTotal: 0

    readonly property bool offline: status === "offline"
    readonly property bool scanning: status === "scanning"

    signal toggled

    accessibleName: offline ? qsTr("%1, offline").arg(name)
                  : count === 1 ? qsTr("%1, 1 book").arg(name)
                  : qsTr("%1, %2 books").arg(name).arg(count.toLocaleString(Qt.locale(), "f", 0))
    Accessible.description: expandable ? (expanded ? qsTr("Expanded") : qsTr("Collapsed")) : ""
    onExpandKey: (open) => {
        if (expandable && expanded !== open)
            toggled()
    }

    TreeChevron {
        visible: root.expandable
        open: root.expanded
        onClicked: root.toggled()
    }

    Icon {
        x: 26
        y: 6
        name: root.offline ? "warning" : "folder"
        color: root.offline ? Theme.accent : Theme.textSecondary
    }

    Text {
        x: 48
        y: 6
        width: 104
        text: root.name
        font: root.selected ? Theme.fontUiBodyStrong : Theme.fontUiBody
        color: root.offline ? Theme.textMuted : Theme.textPrimary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Text {
        x: 156
        y: 7
        width: 80
        horizontalAlignment: Text.AlignRight
        text: root.offline ? qsTr("Offline") : root.scanning ? qsTr("Scanning…") : root.count.toLocaleString(Qt.locale(), "f", 0)
        font: Theme.fontUiCaption
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }

    Rectangle {
        visible: root.scanning
        x: 48
        y: 25
        width: 188
        height: 2
        radius: 1
        color: Theme.bgTrack

        Rectangle {
            width: root.scanTotal > 0 ? parent.width * root.scanDone / root.scanTotal : 0
            height: parent.height
            radius: 1
            color: Theme.accent
        }
    }
}
