import QtQuick
import QtQuick.Layouts

// Frame 10: a feed's address, a name, and an optional sign-in. Test connection
// fetches the feed and says what it is; Add catalog needs a passing test of what is
// in the fields now.
Dialog {
    id: dialog

    readonly property var catalogs: Backend.app.catalogs
    property bool testing: false
    property var answer: null          // the last connectionTested answer
    property string testedKey: ""      // the inputs that answer is for
    property bool nameEdited: false
    property string addError: ""

    readonly property string inputKey: [urlField.text.trim(), signInSwitch.checked ? userField.text : "",
                                        signInSwitch.checked ? passwordField.text : ""].join("\n")
    readonly property bool passed: answer !== null && answer.ok && testedKey === inputKey
    readonly property bool insecure: signInSwitch.checked && catalogs.insecure(urlField.text)

    title: qsTr("Add catalog")
    note: qsTr("Connect an OPDS feed: a public library such as Standard Ebooks, or your own Calibre, Calibre-Web, Kavita or Komga server.")

    onAboutToShow: {
        testing = false
        answer = null
        testedKey = ""
        nameEdited = false
        addError = ""
        urlField.text = ""
        nameField.text = ""
        userField.text = ""
        passwordField.text = ""
        signInSwitch.checked = false
        urlField.forceActiveFocus()
    }

    function test() {
        if (urlField.text.trim().length === 0)
            return
        testing = true
        addError = ""
        testedKey = inputKey
        catalogs.testConnection(urlField.text, signInSwitch.checked ? userField.text : "",
                                signInSwitch.checked ? passwordField.text : "")
    }

    function add() {
        if (!passed)
            return
        addError = catalogs.addCatalog(answer.url, nameField.text || answer.name,
                                       signInSwitch.checked ? userField.text : "",
                                       signInSwitch.checked ? passwordField.text : "", answer.version)
        if (addError.length === 0)
            dialog.accept()
    }

    Connections {
        target: dialog.catalogs

        function onConnectionTested(answer) {
            if (!dialog.visible)
                return
            dialog.testing = false
            dialog.answer = answer
            if (answer.ok && !dialog.nameEdited)
                nameField.text = answer.name
            if (answer.authRequired && !signInSwitch.checked) {
                signInSwitch.checked = true
                userField.forceActiveFocus()
            }
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space1
        spacing: 0

        Text {
            text: qsTr("Feed URL")
            font: Theme.fontUiSmall
            color: Theme.textSecondary
            renderType: Text.NativeRendering
        }

        TextField {
            id: urlField

            objectName: "catalogUrlField"
            Layout.fillWidth: true
            Layout.topMargin: 5
            iconName: "catalog"
            placeholderText: "https://standardebooks.org/feeds/opds"
            error: dialog.answer !== null && !dialog.answer.ok && !dialog.answer.authRequired
                   && dialog.testedKey === dialog.inputKey
            onAccepted: dialog.test()
        }

        Text {
            Layout.topMargin: Theme.space4
            text: qsTr("Name")
            font: Theme.fontUiSmall
            color: Theme.textSecondary
            renderType: Text.NativeRendering
        }

        TextField {
            id: nameField

            objectName: "catalogNameField"
            Layout.fillWidth: true
            Layout.topMargin: 5
            placeholderText: qsTr("From the feed's title")
            onTextEdited: dialog.nameEdited = true
            onAccepted: dialog.passed ? dialog.add() : dialog.test()
        }

        OptionSwitch {
            id: signInSwitch

            objectName: "signInSwitch"
            Layout.fillWidth: true
            Layout.topMargin: Theme.space5
            text: qsTr("Requires sign-in")
            note: qsTr("Avid sends a username and password with every request (HTTP Basic).")
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space4
            spacing: Theme.space2
            visible: signInSwitch.checked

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

                    objectName: "catalogUserField"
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

                    objectName: "catalogPasswordField"
                    Layout.fillWidth: true
                    iconName: "lock"
                    echoMode: TextInput.Password
                    passwordCharacter: "•"
                    onAccepted: dialog.test()
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space3
            spacing: 6
            visible: signInSwitch.checked

            Icon {
                name: dialog.insecure ? "warning" : "lock"
                color: dialog.insecure ? Theme.accent : Theme.textSecondary
            }

            Text {
                Layout.fillWidth: true
                text: dialog.insecure
                      ? qsTr("This address isn't encrypted: the password would cross the internet readable. Use https:// if the server offers it.")
                      : qsTr("The password is kept in the system keyring, not in Avid's database.")
                font: Theme.fontUiSmall
                color: dialog.insecure ? Theme.accent : Theme.textSecondary
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }
        }

        RowLayout {
            id: statusRow

            Layout.fillWidth: true
            Layout.topMargin: Theme.space3
            spacing: 6
            opacity: dialog.testing || dialog.answer !== null || dialog.addError.length > 0 ? 1 : 0

            readonly property bool good: dialog.passed && dialog.addError.length === 0

            Icon {
                visible: !dialog.testing
                name: statusRow.good ? "check" : dialog.answer !== null && dialog.answer.authRequired && dialog.addError.length === 0 ? "lock" : "warning"
                color: statusRow.good ? Theme.statusSuccess : Theme.statusError
            }

            Text {
                objectName: "catalogTestResult"
                Layout.fillWidth: true
                text: {
                    if (dialog.testing)
                        return qsTr("Connecting…")
                    if (dialog.addError.length > 0)
                        return dialog.addError
                    if (dialog.answer === null)
                        return ""
                    if (dialog.answer.ok)
                        return dialog.testedKey === dialog.inputKey ? dialog.answer.summary
                                                                    : qsTr("Changed since the test. Test again to add it.")
                    if (dialog.answer.authRequired && userField.text.length === 0)
                        return qsTr("This catalog asks you to sign in.")
                    return dialog.answer.error
                }
                font: Theme.fontUiSmall
                color: dialog.testing ? Theme.textSecondary : statusRow.good ? Theme.statusSuccess : Theme.statusError
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }
        }
    }

    actions: [
        Button {
            kind: "ghost"
            text: qsTr("Cancel")
            onClicked: dialog.reject()
        },
        Button {
            objectName: "testConnectionButton"
            kind: "secondary"
            text: dialog.answer === null ? qsTr("Test connection") : qsTr("Test again")
            enabled: urlField.text.trim().length > 0 && !dialog.testing
            onClicked: dialog.test()
        },
        Button {
            objectName: "addCatalogButton"
            kind: "primary"
            text: qsTr("Add catalog")
            enabled: dialog.passed && !dialog.testing
            onClicked: dialog.add()
        }
    ]
}
