import QtQuick
import QtQuick.Layouts

// The KOReader sync account.
SettingsSection {
    id: section

    readonly property var sync: Backend.app.koreaderSync

    title: qsTr("KOREADER SYNC")

    SettingsNote {
        Layout.topMargin: Theme.space3
        text: section.sync.signedIn
              ? qsTr("Signed in as %1 at %2.").arg(section.sync.username).arg(section.sync.server.replace(/^https?:\/\//, ""))
              : qsTr("Share your reading position with KOReader through a KOReader sync server. Positions match when both devices have the same EPUB file.")
        color: Theme.textSecondary
    }

    GridLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        visible: !section.sync.signedIn
        columns: 2
        columnSpacing: Theme.space3
        rowSpacing: Theme.space2

        TextField {
            id: syncServer

            objectName: "syncServerField"
            Layout.columnSpan: 2
            Layout.fillWidth: true
            placeholderText: qsTr("Sync server")
            Component.onCompleted: text = section.sync.server
            inputMethodHints: Qt.ImhUrlCharactersOnly
        }

        TextField {
            id: syncUser

            objectName: "syncUserField"
            Layout.fillWidth: true
            placeholderText: qsTr("User name")
            Component.onCompleted: text = section.sync.username
        }

        TextField {
            id: syncPassword

            objectName: "syncPasswordField"
            Layout.fillWidth: true
            placeholderText: qsTr("Password")
            echoMode: TextInput.Password
            passwordCharacter: "•"
            onAccepted: section.sync.signIn(syncServer.text, syncUser.text, text)
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        spacing: Theme.space2

        Button {
            objectName: "syncSignIn"
            visible: !section.sync.signedIn
            enabled: !section.sync.busy
            kind: "secondary"
            text: qsTr("Sign in")
            onClicked: section.sync.signIn(syncServer.text, syncUser.text, syncPassword.text)
        }

        Button {
            objectName: "syncRegister"
            visible: !section.sync.signedIn
            enabled: !section.sync.busy
            kind: "ghost"
            text: qsTr("Register")
            onClicked: section.sync.register(syncServer.text, syncUser.text, syncPassword.text)
        }

        Button {
            objectName: "syncSignOut"
            visible: section.sync.signedIn
            kind: "secondary"
            text: qsTr("Sign out")
            onClicked: {
                syncPassword.text = ""
                section.sync.signOut()
            }
        }

        SettingsNote {
            objectName: "syncStatus"
            Layout.leftMargin: Theme.space2
            text: section.sync.status
            color: section.sync.statusIsError ? Theme.statusError : Theme.textMuted
        }
    }

    OptionSwitch {
        objectName: "syncAutoSwitch"
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        visible: section.sync.signedIn
        checked: section.sync.auto
        text: qsTr("Sync automatically")
        note: qsTr("Send your place as you read, and offer another device's place when you open a book.")
        onToggled: section.sync.setAuto(checked)
    }

    OptionSwitch {
        objectName: "syncHighlightsSwitch"
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        visible: section.sync.signedIn
        enabled: section.sync.auto
        checked: section.sync.highlights
        text: qsTr("Sync highlights and notes")
        note: qsTr("Share an EPUB's highlights and their notes with your e-reader through the sync server. Needs BookOrbit. Deleting one here also deletes it on your other devices.")
        onToggled: section.sync.setHighlights(checked)
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        visible: section.sync.signedIn
        spacing: Theme.space3

        SettingsNote {
            text: qsTr("This device's name, as KOReader shows it.")
            color: Theme.textSecondary
        }

        TextField {
            objectName: "syncDeviceField"
            Layout.preferredWidth: 200
            placeholderText: qsTr("Device name")
            text: section.sync.deviceName
            onEditingFinished: section.sync.setDeviceName(text)
        }
    }
}
