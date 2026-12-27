pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts

// The interface's mode and accent colour.
SettingsSection {
    id: section

    readonly property var look: Backend.app.appearance

    title: qsTr("APPEARANCE")

    SegmentedChoice {
        objectName: "modeChoice"
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        choices: section.look.modeChoices
        value: section.look.mode
        onChosen: (value) => section.look.setMode(value)
    }

    SettingsNote {
        Layout.topMargin: Theme.space2
        text: qsTr("OLED uses true black, which saves power on OLED screens. The reader's paper follows the mode until you pick one in the reader.")
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space4
        spacing: Theme.space2

        UiText {
            Layout.rightMargin: Theme.space2
            text: qsTr("Accent")
        }

        Repeater {
            model: section.look.accentChoices

            Rectangle {
                id: swatch

                required property var modelData

                readonly property bool selected: section.look.accent === modelData.key

                objectName: "accent-" + modelData.key
                implicitWidth: 28
                implicitHeight: 28
                radius: 14
                color: "transparent"
                border.width: 2
                border.color: selected || activeFocus ? Theme.textPrimary : "transparent"
                activeFocusOnTab: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: qsTr("%1 accent").arg(modelData.label)
                Accessible.checked: selected
                Accessible.onPressAction: section.look.setAccent(modelData.key)
                Keys.onReturnPressed: section.look.setAccent(modelData.key)
                Keys.onSpacePressed: section.look.setAccent(modelData.key)

                Rectangle {
                    anchors.centerIn: parent
                    width: 20
                    height: 20
                    radius: 10
                    color: swatch.modelData.color
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: section.look.setAccent(swatch.modelData.key)
                }
            }
        }

        Item {
            Layout.fillWidth: true
        }

        Button {
            objectName: "customAccent"
            kind: section.look.customAccent ? "secondary" : "ghost"
            size: "small"
            text: section.look.customAccent ? qsTr("Custom") : qsTr("Custom…")
            iconName: ""
            onClicked: {
                colorDialog.selectedColor = Theme.accent
                colorDialog.open()
            }
        }
    }

    ColorDialog {
        id: colorDialog

        title: qsTr("Accent colour")
        // Avid shades it per mode so it stays readable; the swatch shows the result.
        onAccepted: section.look.setAccent(selectedColor.toString())
    }
}
