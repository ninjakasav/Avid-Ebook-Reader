import QtQuick
import QtQuick.Layouts

// The window's own frame, or the desktop's.
SettingsSection {
    id: section

    required property bool useSystemTitleBar

    signal systemTitleBarToggled(bool on)

    title: qsTr("WINDOW")

    OptionSwitch {
        objectName: "systemTitleBarSwitch"
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        checked: section.useSystemTitleBar
        text: qsTr("Use system title bar")
        note: qsTr("Your desktop's own window frame instead of Avid's. Try it if the window doesn't snap or resize well.")
        onToggled: section.systemTitleBarToggled(checked)
    }
}
