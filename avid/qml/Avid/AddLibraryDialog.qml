import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts

// Frame 07: pick a folder, name it, choose shelves and watching. Picking a folder
// validates it and counts its books without opening them.
Dialog {
    id: dialog

    readonly property var app: Backend.app
    property string folderPath: ""
    property string checkedPath: ""
    property string checkError: ""
    property string summary: ""
    property bool checking: false
    property bool nameEdited: false
    property string addError: ""

    readonly property bool ready: folderPath.length > 0 && checkedPath === folderPath && !checking && checkError.length === 0

    title: qsTr("Add library")
    note: qsTr("A library is one folder. Avid indexes the books in it and in its subfolders. Files are never moved, renamed or changed.")

    onAboutToShow: {
        folderPath = ""
        checkedPath = ""
        checkError = ""
        summary = ""
        addError = ""
        checking = false
        nameEdited = false
        folderField.text = ""
        nameField.text = ""
        shelvesSelect.currentIndex = 0
        formatSelect.currentIndex = 0
        watchSwitch.checked = false
    }

    function pick(path: string) {
        if (path.length === 0)
            return
        folderPath = path
        checking = true
        addError = ""
        app.libraries.checkFolder(path)
    }

    function add() {
        if (!ready)
            return
        addError = app.libraries.add(checkedPath, nameField.text, shelvesSelect.currentValue, formatSelect.currentValue, watchSwitch.checked)
        if (addError.length === 0)
            dialog.accept()
    }

    Connections {
        target: dialog.app.libraries

        function onFolderChecked(result) {
            if (!dialog.visible)
                return
            dialog.checking = false
            dialog.checkError = result.error
            dialog.summary = result.summary
            dialog.folderPath = result.path
            dialog.checkedPath = result.path
            folderField.text = result.displayPath
            if (!dialog.nameEdited)
                nameField.text = result.name
        }
    }

    FolderDialog {
        id: folderDialog

        title: qsTr("Choose a library folder")
        onAccepted: dialog.pick(selectedFolder.toString())
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space1
        spacing: 0

        Text {
            text: qsTr("Folder")
            font: Theme.fontUiSmall
            color: Theme.textSecondary
            renderType: Text.NativeRendering
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 5
            spacing: Theme.space2

            TextField {
                id: folderField

                objectName: "folderField"
                Layout.fillWidth: true
                iconName: "folder"
                placeholderText: qsTr("Choose a folder")
                error: dialog.checkError.length > 0
                onEditingFinished: if (text.length > 0 && text !== dialog.folderPath) dialog.pick(text)
            }

            Button {
                kind: "secondary"
                text: qsTr("Browse…")
                onClicked: folderDialog.open()
            }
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

            objectName: "nameField"
            Layout.fillWidth: true
            Layout.topMargin: 5
            placeholderText: qsTr("Library name")
            onTextEdited: dialog.nameEdited = true
            onAccepted: dialog.add()
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space5
            spacing: Theme.space2

            Select {
                id: shelvesSelect

                objectName: "addShelvesSelect"
                Layout.fillWidth: true
                label: qsTr("Shelves")
                model: dialog.app.libraries.shelfSourceChoices
                textRole: "text"
                valueRole: "value"
            }

            Select {
                id: formatSelect

                objectName: "addFormatSelect"
                Layout.fillWidth: true
                label: qsTr("Open as")
                model: dialog.app.libraries.formatChoices
                textRole: "text"
                valueRole: "value"
            }
        }

        Text {
            Layout.fillWidth: true
            Layout.topMargin: 6
            text: {
                switch (shelvesSelect.currentValue) {
                case "series": return qsTr("Each series is a shelf, in series order.")
                case "tags": return qsTr("Each genre in the books' metadata is a shelf; Fiction/Fantasy nests.")
                case "none": return qsTr("All books in one list.")
                default: return qsTr("Comics/Marvel/X-Men becomes an X-Men shelf inside Marvel.")
                }
            }
            font: Theme.fontUiSmall
            color: Theme.textMuted
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
        }

        Text {
            Layout.fillWidth: true
            text: qsTr("A book in several formats shows once and opens in the format chosen here.")
            font: Theme.fontUiSmall
            color: Theme.textMuted
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
        }

        OptionSwitch {
            id: watchSwitch

            Layout.fillWidth: true
            Layout.topMargin: Theme.space5
            text: qsTr("Watch the folder for changes")
            note: qsTr("Otherwise Avid rescans on launch and when you press Refresh.")
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 29
            spacing: 6
            opacity: dialog.folderPath.length > 0 ? 1 : 0

            Icon {
                readonly property bool failed: dialog.checkError.length > 0 || dialog.addError.length > 0

                name: failed ? "warning" : "check"
                color: failed ? Theme.statusError : Theme.textSecondary
                visible: !dialog.checking
            }

            Text {
                Layout.fillWidth: true
                text: dialog.addError || dialog.checkError || (dialog.checking ? qsTr("Counting books…") : dialog.summary)
                font: Theme.fontUiSmall
                color: dialog.checkError.length > 0 || dialog.addError.length > 0 ? Theme.statusError : Theme.textSecondary
                elide: Text.ElideRight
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
            objectName: "addLibraryButton"
            kind: "primary"
            text: qsTr("Add library")
            enabled: dialog.ready
            onClicked: dialog.add()
        }
    ]
}
