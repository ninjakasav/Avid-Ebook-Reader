pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts

// Each library's watching and preferred format.
SettingsSection {
    id: section

    readonly property var manager: Backend.app.libraries

    title: qsTr("LIBRARIES")

    UiText {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space2
        visible: libraries.count === 0
        text: qsTr("No libraries yet.")
        font: Theme.fontUiSmall
        color: Theme.textMuted
    }

    Repeater {
        id: libraries

        model: section.manager.model

        ColumnLayout {
            id: lib

            required property int libraryId
            required property string name
            required property string displayPath
            required property string preferredFormat
            required property bool watch

            Layout.fillWidth: true
            Layout.topMargin: Theme.space3
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space3

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    UiText {
                        Layout.fillWidth: true
                        text: lib.name
                        font: Theme.fontUiBodyStrong
                        elide: Text.ElideRight
                    }

                    UiText {
                        Layout.fillWidth: true
                        text: lib.displayPath
                        font: Theme.fontUiSmall
                        color: Theme.textMuted
                        elide: Text.ElideMiddle
                    }
                }

                Select {
                    objectName: "settingsFormatSelect"
                    Layout.preferredWidth: 170
                    label: qsTr("Open as")
                    model: section.manager.formatChoices
                    textRole: "text"
                    valueRole: "value"
                    currentIndex: Math.max(0, indexOfValue(lib.preferredFormat))
                    onActivated: section.manager.setPreferredFormat(lib.libraryId, currentValue)
                }
            }

            OptionSwitch {
                objectName: "watchSwitch"
                Layout.fillWidth: true
                Layout.topMargin: Theme.space2
                checked: lib.watch
                text: qsTr("Watch the folder for changes")
                note: qsTr("Otherwise Avid rescans on launch and when you press Refresh.")
                onToggled: section.manager.setWatch(lib.libraryId, checked)
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                implicitHeight: 1
                color: Theme.borderDefault
            }
        }
    }
}
