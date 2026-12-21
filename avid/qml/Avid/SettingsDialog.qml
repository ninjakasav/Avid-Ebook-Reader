pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts

// Settings (not in the design; built from its dialog, switch and select parts): the
// window frame, each library's watching and format, where downloads go, and the
// licenses of what Avid bundles.
Dialog {
    id: dialog

    readonly property var app: Backend.app
    required property bool useSystemTitleBar

    signal systemTitleBarToggled(bool on)

    objectName: "settingsDialog"
    title: qsTr("Settings")
    width: 560

    component SectionLabel: Text {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space5
        font: Theme.fontUiOverline
        color: Theme.textLabel
        renderType: Text.NativeRendering
    }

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

            SectionLabel {
                Layout.topMargin: 0
                text: qsTr("WINDOW")
            }

            OptionSwitch {
                objectName: "systemTitleBarSwitch"
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                checked: dialog.useSystemTitleBar
                text: qsTr("Use system title bar")
                note: qsTr("Your desktop's own window frame instead of Avid's. Try it if the window doesn't snap or resize well.")
                onToggled: dialog.systemTitleBarToggled(checked)
            }

            SectionLabel {
                text: qsTr("LIBRARIES")
            }

            Text {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space2
                visible: libraries.count === 0
                text: qsTr("No libraries yet.")
                font: Theme.fontUiSmall
                color: Theme.textMuted
                renderType: Text.NativeRendering
            }

            Repeater {
                id: libraries

                model: dialog.app.libraries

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

                            Text {
                                Layout.fillWidth: true
                                text: lib.name
                                font: Theme.fontUiBodyStrong
                                color: Theme.textPrimary
                                elide: Text.ElideRight
                                renderType: Text.NativeRendering
                            }

                            Text {
                                Layout.fillWidth: true
                                text: lib.displayPath
                                font: Theme.fontUiSmall
                                color: Theme.textMuted
                                elide: Text.ElideMiddle
                                renderType: Text.NativeRendering
                            }
                        }

                        Select {
                            objectName: "settingsFormatSelect"
                            Layout.preferredWidth: 170
                            label: qsTr("Open as")
                            model: dialog.app.formatChoices
                            textRole: "text"
                            valueRole: "value"
                            currentIndex: Math.max(0, indexOfValue(lib.preferredFormat))
                            onActivated: dialog.app.setPreferredFormat(lib.libraryId, currentValue)
                        }
                    }

                    OptionSwitch {
                        objectName: "watchSwitch"
                        Layout.fillWidth: true
                        Layout.topMargin: Theme.space2
                        checked: lib.watch
                        text: qsTr("Watch the folder for changes")
                        note: qsTr("Otherwise Avid rescans on launch and when you press Refresh.")
                        onToggled: dialog.app.setWatch(lib.libraryId, checked)
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.topMargin: Theme.space3
                        implicitHeight: 1
                        color: Theme.borderDefault
                    }
                }
            }

            SectionLabel {
                text: qsTr("DOWNLOADS")
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                spacing: Theme.space3

                Text {
                    Layout.fillWidth: true
                    text: qsTr("The library that books downloaded from catalogs go into, in its OPDS folder.")
                    font: Theme.fontUiSmall
                    color: Theme.textSecondary
                    wrapMode: Text.Wrap
                    renderType: Text.NativeRendering
                }

                Select {
                    objectName: "settingsSaveToSelect"
                    Layout.preferredWidth: 200
                    enabled: count > 0
                    label: qsTr("Save to")
                    model: dialog.app.downloads.libraryChoices
                    textRole: "text"
                    valueRole: "value"
                    currentIndex: count > 0 ? Math.max(0, indexOfValue(dialog.app.downloads.libraryId)) : -1
                    onActivated: dialog.app.downloads.setLibrary(currentValue)
                }
            }

            SectionLabel {
                text: qsTr("ABOUT")
            }

            Text {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                text: qsTr("Avid %1").arg(dialog.app.version)
                font: Theme.fontUiBody
                color: Theme.textPrimary
                renderType: Text.NativeRendering
            }

            Text {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space1
                text: qsTr("Free software under the GNU GPL, version 3 or later. Reading uses foliate-js (MIT). Fonts: Inter, Merriweather, Literata, EB Garamond, Atkinson Hyperlegible and OpenDyslexic, under the SIL Open Font License.")
                font: Theme.fontUiSmall
                color: Theme.textMuted
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }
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
