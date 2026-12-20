pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts

// "Show files" from the unreadable-files banner: each file and why it failed.
Dialog {
    id: dialog

    property var files: []

    title: files.length === 1 ? qsTr("1 file couldn't be read") : qsTr("%1 files couldn't be read").arg(files.length)
    note: qsTr("Damaged or DRM-protected files are skipped. They stay in the folder, and Avid tries again when they change.")

    ListView {
        id: list

        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, 240)
        clip: true
        model: dialog.files
        spacing: Theme.space1

        ScrollBar.vertical: ScrollBar {}

        delegate: Text {
            required property string modelData

            width: list.width - 8
            text: modelData
            font: Theme.fontUiSmall
            color: Theme.textSecondary
            elide: Text.ElideMiddle
            renderType: Text.NativeRendering
        }
    }

    actions: [
        Button {
            kind: "primary"
            text: qsTr("Close")
            onClicked: dialog.close()
        }
    ]
}
