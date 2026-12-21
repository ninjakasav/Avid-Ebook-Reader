pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts

// Settings (not in the design; built from its dialog, switch and select parts): the
// appearance (mode and accent), the window frame, each library's watching and format, where downloads go, KOReader
// sync, and the licenses of what Avid bundles.
Dialog {
    id: dialog

    readonly property var app: Backend.app
    readonly property var sync: Backend.app.sync
    readonly property var noteSync: app.noteSync
    readonly property var look: Backend.app.appearance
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
                text: qsTr("APPEARANCE")
            }

            SegmentedChoice {
                objectName: "modeChoice"
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                choices: dialog.look.modeChoices
                value: dialog.look.mode
                onChosen: (value) => dialog.look.setMode(value)
            }

            Text {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space2
                text: qsTr("OLED uses true black, which saves power on OLED screens. The reader's paper follows the mode until you pick one in the reader.")
                font: Theme.fontUiSmall
                color: Theme.textMuted
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space4
                spacing: Theme.space2

                Text {
                    Layout.rightMargin: Theme.space2
                    text: qsTr("Accent")
                    font: Theme.fontUiBody
                    color: Theme.textPrimary
                    renderType: Text.NativeRendering
                }

                Repeater {
                    model: dialog.look.accentChoices

                    Rectangle {
                        id: swatch

                        required property var modelData

                        readonly property bool selected: dialog.look.accent === modelData.key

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
                        Accessible.onPressAction: dialog.look.setAccent(modelData.key)
                        Keys.onReturnPressed: dialog.look.setAccent(modelData.key)
                        Keys.onSpacePressed: dialog.look.setAccent(modelData.key)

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
                            onClicked: dialog.look.setAccent(swatch.modelData.key)
                        }
                    }
                }

                Item {
                    Layout.fillWidth: true
                }

                Button {
                    objectName: "customAccent"
                    kind: dialog.look.customAccent ? "secondary" : "ghost"
                    size: "small"
                    text: dialog.look.customAccent ? qsTr("Custom") : qsTr("Custom…")
                    iconName: ""
                    onClicked: {
                        colorDialog.selectedColor = Theme.accent
                        colorDialog.open()
                    }
                }
            }

            SectionLabel {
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
                text: qsTr("KOREADER SYNC")
            }

            Text {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                text: dialog.sync.signedIn
                      ? qsTr("Signed in as %1 at %2.").arg(dialog.sync.username).arg(dialog.sync.server.replace(/^https?:\/\//, ""))
                      : qsTr("Share your reading position with KOReader through a KOReader sync server. Positions match when both devices have the same EPUB file.")
                font: Theme.fontUiSmall
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }

            GridLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                visible: !dialog.sync.signedIn
                columns: 2
                columnSpacing: Theme.space3
                rowSpacing: Theme.space2

                TextField {
                    id: syncServer

                    objectName: "syncServerField"
                    Layout.columnSpan: 2
                    Layout.fillWidth: true
                    placeholderText: qsTr("Sync server")
                    Component.onCompleted: text = dialog.sync.server
                    inputMethodHints: Qt.ImhUrlCharactersOnly
                }

                TextField {
                    id: syncUser

                    objectName: "syncUserField"
                    Layout.fillWidth: true
                    placeholderText: qsTr("User name")
                    Component.onCompleted: text = dialog.sync.username
                }

                TextField {
                    id: syncPassword

                    objectName: "syncPasswordField"
                    Layout.fillWidth: true
                    placeholderText: qsTr("Password")
                    echoMode: TextInput.Password
                    passwordCharacter: "•"
                    onAccepted: dialog.sync.signIn(syncServer.text, syncUser.text, text)
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                spacing: Theme.space2

                Button {
                    objectName: "syncSignIn"
                    visible: !dialog.sync.signedIn
                    enabled: !dialog.sync.busy
                    kind: "secondary"
                    text: qsTr("Sign in")
                    onClicked: dialog.sync.signIn(syncServer.text, syncUser.text, syncPassword.text)
                }

                Button {
                    objectName: "syncRegister"
                    visible: !dialog.sync.signedIn
                    enabled: !dialog.sync.busy
                    kind: "ghost"
                    text: qsTr("Register")
                    onClicked: dialog.sync.register(syncServer.text, syncUser.text, syncPassword.text)
                }

                Button {
                    objectName: "syncSignOut"
                    visible: dialog.sync.signedIn
                    kind: "secondary"
                    text: qsTr("Sign out")
                    onClicked: {
                        syncPassword.text = ""
                        dialog.sync.signOut()
                    }
                }

                Text {
                    objectName: "syncStatus"
                    Layout.fillWidth: true
                    Layout.leftMargin: Theme.space2
                    text: dialog.sync.status
                    font: Theme.fontUiSmall
                    color: dialog.sync.statusIsError ? Theme.statusError : Theme.textMuted
                    wrapMode: Text.Wrap
                    renderType: Text.NativeRendering
                }
            }

            OptionSwitch {
                objectName: "syncAutoSwitch"
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                visible: dialog.sync.signedIn
                checked: dialog.sync.auto
                text: qsTr("Sync automatically")
                note: qsTr("Send your place as you read, and offer another device's place when you open a book.")
                onToggled: dialog.sync.setAuto(checked)
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                visible: dialog.sync.signedIn
                spacing: Theme.space3

                Text {
                    Layout.fillWidth: true
                    text: qsTr("This device's name, as KOReader shows it.")
                    font: Theme.fontUiSmall
                    color: Theme.textSecondary
                    wrapMode: Text.Wrap
                    renderType: Text.NativeRendering
                }

                TextField {
                    objectName: "syncDeviceField"
                    Layout.preferredWidth: 200
                    placeholderText: qsTr("Device name")
                    text: dialog.sync.deviceName
                    onEditingFinished: dialog.sync.setDeviceName(text)
                }
            }

            SectionLabel {
                text: qsTr("NOTES SYNC")
            }

            Text {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                text: dialog.noteSync.connected
                      ? qsTr("Connected to %1 at %2. Each book's highlights and notes are one note there, tagged #%3.")
                            .arg(dialog.noteSync.serviceLabel)
                            .arg(dialog.noteSync.server.replace(/^https?:\/\//, ""))
                            .arg(dialog.noteSync.tag)
                      : qsTr("Keep your highlights and notes on a note server, one note per book. Make an access token in Blinko's settings and paste it here.")
                font: Theme.fontUiSmall
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }

            GridLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                visible: !dialog.noteSync.connected
                columns: 2
                columnSpacing: Theme.space3
                rowSpacing: Theme.space2

                Select {
                    id: notesService

                    objectName: "notesServiceSelect"
                    Layout.preferredWidth: 140
                    label: qsTr("Service")
                    model: dialog.noteSync.serviceChoices
                    textRole: "text"
                    valueRole: "value"
                    currentIndex: 0
                }

                TextField {
                    id: notesServer

                    objectName: "notesServerField"
                    Layout.fillWidth: true
                    placeholderText: qsTr("Server address")
                    // Filled once: a failed attempt must not wipe what was typed.
                    Component.onCompleted: text = dialog.noteSync.server
                    inputMethodHints: Qt.ImhUrlCharactersOnly
                }

                TextField {
                    id: notesToken

                    objectName: "notesTokenField"
                    Layout.columnSpan: 2
                    Layout.fillWidth: true
                    placeholderText: qsTr("Access token")
                    echoMode: TextInput.Password
                    passwordCharacter: "•"
                    onAccepted: dialog.noteSync.connectService(notesService.currentValue, notesServer.text, text)
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                spacing: Theme.space2

                Button {
                    objectName: "notesConnect"
                    visible: !dialog.noteSync.connected
                    enabled: !dialog.noteSync.busy
                    kind: "secondary"
                    text: qsTr("Connect")
                    onClicked: dialog.noteSync.connectService(notesService.currentValue, notesServer.text, notesToken.text)
                }

                Button {
                    objectName: "notesDisconnect"
                    visible: dialog.noteSync.connected
                    kind: "secondary"
                    text: qsTr("Disconnect")
                    onClicked: {
                        notesToken.text = ""
                        dialog.noteSync.disconnectService()
                    }
                }

                Text {
                    objectName: "notesStatus"
                    Layout.fillWidth: true
                    Layout.leftMargin: Theme.space2
                    text: dialog.noteSync.status
                    font: Theme.fontUiSmall
                    color: dialog.noteSync.statusIsError ? Theme.statusError : Theme.textMuted
                    wrapMode: Text.Wrap
                    renderType: Text.NativeRendering
                }
            }

            OptionSwitch {
                objectName: "notesAutoSwitch"
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                visible: dialog.noteSync.connected
                checked: dialog.noteSync.auto
                text: qsTr("Sync automatically")
                note: qsTr("Fetch a book's note when you open it, and send your changes a few seconds after you make them.")
                onToggled: dialog.noteSync.setAuto(checked)
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space3
                visible: dialog.noteSync.connected
                spacing: Theme.space3

                Text {
                    Layout.fillWidth: true
                    text: qsTr("The tag new notes are filed under.")
                    font: Theme.fontUiSmall
                    color: Theme.textSecondary
                    wrapMode: Text.Wrap
                    renderType: Text.NativeRendering
                }

                TextField {
                    objectName: "notesTagField"
                    Layout.preferredWidth: 200
                    placeholderText: qsTr("Tag")
                    text: "#" + dialog.noteSync.tag
                    onEditingFinished: dialog.noteSync.setTag(text)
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
                text: qsTr("Free software under the GNU GPL, version 3 or later. Reading uses foliate-js (MIT). Fonts: Inter, Avid Serif (made from Merriweather by Eben Sorkin), Literata, EB Garamond, Atkinson Hyperlegible and OpenDyslexic, under the SIL Open Font License.")
                font: Theme.fontUiSmall
                color: Theme.textMuted
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }
        }
    }

    ColorDialog {
        id: colorDialog

        title: qsTr("Accent colour")
        // Avid shades it per mode so it stays readable; the swatch shows the result.
        onAccepted: dialog.look.setAccent(selectedColor.toString())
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
