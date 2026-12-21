import QtQuick

// Design component "Catalog row" (frame 13): a globe, the name, and a lock when the
// catalog needs a password or a warning when it can't be read.
SidebarRow {
    id: root

    property string name
    property string status: "ok"
    property string error: ""

    readonly property bool locked: status === "locked"
    readonly property bool failed: status === "error"

    accessibleName: locked ? qsTr("%1 catalog, signed out").arg(name)
                  : failed ? qsTr("%1 catalog, can't be reached").arg(name)
                  : qsTr("%1 catalog").arg(name)

    Icon {
        x: 26
        y: 6
        name: "catalog"
        color: Theme.textSecondary
    }

    Text {
        x: 48
        y: 6
        width: 172
        text: root.name
        font: root.selected ? Theme.fontUiBodyStrong : Theme.fontUiBody
        color: Theme.textPrimary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Icon {
        x: 220
        y: 6
        visible: root.locked || root.failed
        name: root.locked ? "lock" : "warning"
        color: root.locked ? Theme.textSecondary : Theme.statusError
    }
}
