import QtQuick
import QtQuick.Layouts

// Settings (not in the design; built from its dialog, switch and select parts). Each
// section is its own component.
Dialog {
    id: dialog

    required property bool useSystemTitleBar

    signal systemTitleBarToggled(bool on)

    objectName: "settingsDialog"
    title: qsTr("Settings")
    width: 560

    Flickable {
        id: scroller

        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, dialog.parent ? dialog.parent.height - 220 : 560)
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: column

            width: scroller.width - Theme.space3
            spacing: 0

            SettingsAppearance {
                topMargin: 0
            }

            SettingsWindow {
                useSystemTitleBar: dialog.useSystemTitleBar
                onSystemTitleBarToggled: (on) => dialog.systemTitleBarToggled(on)
            }

            SettingsLibraries {}

            SettingsDownloads {}

            SettingsKoreader {}

            SettingsNotes {}

            SettingsAbout {}
        }
    }

    actions: [
        Button {
            objectName: "settingsDone"
            kind: "primary"
            text: qsTr("Done")
            onClicked: dialog.accept()
        }
    ]
}
