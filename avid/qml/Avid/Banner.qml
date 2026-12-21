import QtQuick
import QtQuick.Layouts

// Design component "Banner": Kind = Warning | Error | Info.
Rectangle {
    id: root

    property string kind: "warning"
    property string title
    property string body
    property string actionText: ""
    property string secondaryText: qsTr("Dismiss")
    property string iconName: kind === "info" ? "lock" : "warning"

    signal actionClicked
    signal secondaryClicked

    implicitWidth: 640
    implicitHeight: row.implicitHeight + 2 * Theme.space3
    radius: Theme.radiusMedium
    color: Theme.bgSurface
    border.width: 1
    border.color: Theme.borderStrong

    RowLayout {
        id: row

        anchors.fill: parent
        anchors.leftMargin: Theme.space4
        anchors.rightMargin: Theme.space3
        anchors.topMargin: Theme.space3
        anchors.bottomMargin: Theme.space3
        spacing: Theme.space3

        Icon {
            Layout.alignment: Qt.AlignVCenter
            name: root.iconName
            color: root.kind === "error" ? Theme.statusError : root.kind === "warning" ? Theme.accent : Theme.textSecondary
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            Text {
                Layout.fillWidth: true
                text: root.title
                font: Theme.fontUiBodyStrong
                color: Theme.textPrimary
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }

            Text {
                Layout.fillWidth: true
                visible: root.body.length > 0
                text: root.body
                font: Theme.fontUiSmall
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }
        }

        Button {
            visible: root.actionText.length > 0
            kind: "secondary"
            size: "small"
            text: root.actionText
            onClicked: root.actionClicked()
        }

        Button {
            visible: root.secondaryText.length > 0
            kind: "ghost"
            size: "small"
            text: root.secondaryText
            onClicked: root.secondaryClicked()
        }
    }
}
