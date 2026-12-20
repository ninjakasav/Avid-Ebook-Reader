import QtQuick

// Design component "Sidebar section header": an overline label with an
// optional action button at the right (Add library, Add catalog).
Item {
    id: root

    property string label
    property string actionIcon: "plus"
    property string actionToolTip: ""
    property bool showAction: true

    signal actionClicked

    implicitWidth: 248
    implicitHeight: 28

    Text {
        x: Theme.space2
        y: 5   // the design's 28 px header puts the label near the top, level with the + button
        text: root.label
        font: Theme.fontUiOverline
        color: Theme.textLabel
        renderType: Text.NativeRendering
    }

    IconButton {
        anchors.right: parent.right
        visible: root.showAction
        size: 24
        iconName: root.actionIcon
        toolTip: root.actionToolTip
        onClicked: root.actionClicked()
    }
}
