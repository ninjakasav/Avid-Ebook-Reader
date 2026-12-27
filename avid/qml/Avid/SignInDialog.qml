import QtQuick
import QtQuick.Layouts

// Sign in to a catalog that rejected its password (frame 13's banner, "Sign in…").
Dialog {
    id: dialog

    readonly property var accounts: Backend.app.catalogs.accounts
    property int catalogId: -1
    property string catalogName: ""
    property string username: ""
    property bool busy: false
    property string error: ""

    title: qsTr("Sign in to %1").arg(catalogName)
    note: qsTr("The password is kept in the system keyring, not in Avid's database.")

    onAboutToShow: {
        busy = false
        error = ""
        userField.text = username
        passwordField.text = ""
        if (username.length > 0)
            passwordField.forceActiveFocus()
        else
            userField.forceActiveFocus()
    }

    function submit() {
        if (busy || userField.text.length === 0)
            return
        busy = true
        error = ""
        accounts.signIn(catalogId, userField.text, passwordField.text)
    }

    Connections {
        target: dialog.accounts

        function onSignInFinished(answer) {
            if (!dialog.visible || answer.catalogId !== dialog.catalogId)
                return
            dialog.busy = false
            if (answer.ok)
                dialog.accept()
            else
                dialog.error = answer.error
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space1
        spacing: Theme.space2

        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            spacing: 5

            Text {
                text: qsTr("Username")
                font: Theme.fontUiSmall
                color: Theme.textSecondary
                renderType: Text.NativeRendering
            }

            TextField {
                id: userField

                objectName: "signInUserField"
                Layout.fillWidth: true
                onAccepted: passwordField.forceActiveFocus()
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            spacing: 5

            Text {
                text: qsTr("Password")
                font: Theme.fontUiSmall
                color: Theme.textSecondary
                renderType: Text.NativeRendering
            }

            TextField {
                id: passwordField

                objectName: "signInPasswordField"
                Layout.fillWidth: true
                iconName: "lock"
                echoMode: TextInput.Password
                passwordCharacter: "•"
                onAccepted: dialog.submit()
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 6
        opacity: dialog.busy || dialog.error.length > 0 ? 1 : 0

        Icon {
            visible: !dialog.busy
            name: "warning"
            color: Theme.statusError
        }

        Text {
            Layout.fillWidth: true
            text: dialog.busy ? qsTr("Signing in…") : dialog.error
            font: Theme.fontUiSmall
            color: dialog.busy ? Theme.textSecondary : Theme.statusError
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
        }
    }

    actions: [
        Button {
            kind: "ghost"
            text: qsTr("Cancel")
            onClicked: dialog.reject()
        },
        Button {
            objectName: "signInButton"
            kind: "primary"
            text: qsTr("Sign in")
            enabled: !dialog.busy && userField.text.length > 0
            onClicked: dialog.submit()
        }
    ]
}
