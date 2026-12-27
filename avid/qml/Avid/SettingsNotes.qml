import QtQuick
import QtQuick.Layouts

// The note service that highlights and notes are kept on.
SettingsSection {
    id: section

    readonly property var noteSync: Backend.app.noteSync
    readonly property string tokenHint: noteSync.serviceChoices[notesService.currentIndex]?.hint ?? ""

    title: qsTr("NOTES SYNC")

    SettingsNote {
        Layout.topMargin: Theme.space3
        text: section.noteSync.connected
              ? qsTr("Connected to %1 at %2. Each book's highlights and notes are one note there, tagged #%3.")
                    .arg(section.noteSync.serviceLabel)
                    .arg(section.noteSync.server.replace(/^https?:\/\//, ""))
                    .arg(section.noteSync.tag)
              : qsTr("Keep your highlights and notes on a note server, one note per book.") + " " + section.tokenHint
        color: Theme.textSecondary
    }

    GridLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        visible: !section.noteSync.connected
        columns: 2
        columnSpacing: Theme.space3
        rowSpacing: Theme.space2

        Select {
            id: notesService

            objectName: "notesServiceSelect"
            Layout.preferredWidth: 140
            label: qsTr("Service")
            model: section.noteSync.serviceChoices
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
            Component.onCompleted: text = section.noteSync.server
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
            onAccepted: section.noteSync.connectService(notesService.currentValue, notesServer.text, text)
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        spacing: Theme.space2

        Button {
            objectName: "notesConnect"
            visible: !section.noteSync.connected
            enabled: !section.noteSync.busy
            kind: "secondary"
            text: qsTr("Connect")
            onClicked: section.noteSync.connectService(notesService.currentValue, notesServer.text, notesToken.text)
        }

        Button {
            objectName: "notesDisconnect"
            visible: section.noteSync.connected
            kind: "secondary"
            text: qsTr("Disconnect")
            onClicked: {
                notesToken.text = ""
                section.noteSync.disconnectService()
            }
        }

        SettingsNote {
            objectName: "notesStatus"
            Layout.leftMargin: Theme.space2
            text: section.noteSync.status
            color: section.noteSync.statusIsError ? Theme.statusError : Theme.textMuted
        }
    }

    OptionSwitch {
        objectName: "notesAutoSwitch"
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        visible: section.noteSync.connected
        checked: section.noteSync.auto
        text: qsTr("Sync automatically")
        note: qsTr("Fetch a book's note when you open it, and send your changes a few seconds after you make them.")
        onToggled: section.noteSync.setAuto(checked)
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        visible: section.noteSync.connected
        spacing: Theme.space3

        SettingsNote {
            text: qsTr("The tag new notes are filed under.")
            color: Theme.textSecondary
        }

        TextField {
            objectName: "notesTagField"
            Layout.preferredWidth: 200
            placeholderText: qsTr("Tag")
            text: "#" + section.noteSync.tag
            onEditingFinished: section.noteSync.setTag(text)
        }
    }
}
