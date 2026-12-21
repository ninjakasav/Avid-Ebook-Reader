import QtQuick

// Design component "Tree row" as used for shelves under a library (frame 01).
SidebarRow {
    id: root

    property string name
    property int count: 0
    property int depth: 0
    property bool hasChildren: false
    property bool expanded: false

    signal toggled

    accessibleName: root.name
    Accessible.description: hasChildren ? (expanded ? qsTr("Expanded") : qsTr("Collapsed")) : ""
    onExpandKey: (open) => {
        if (hasChildren && expanded !== open)
            toggled()
    }

    implicitWidth: 216

    TreeChevron {
        visible: root.hasChildren
        open: root.expanded
        x: (open ? 12 : 13) + root.depth * 6
        onClicked: root.toggled()
    }

    Text {
        x: 26 + root.depth * 6
        y: 6
        width: 172 - 8 - x
        text: root.name
        font: root.selected ? Theme.fontUiBodyStrong : Theme.fontUiBody
        color: root.depth === 0 || root.selected || root.hovered ? Theme.textPrimary : Theme.textSecondary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Text {
        x: 172
        y: 7
        width: 32
        horizontalAlignment: Text.AlignRight
        text: root.count.toLocaleString(Qt.locale(), "f", 0)
        font: Theme.fontUiCaption
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }
}
