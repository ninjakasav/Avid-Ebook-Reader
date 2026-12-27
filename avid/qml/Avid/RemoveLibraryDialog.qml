import QtQuick

// Confirms removing a library. Only Avid's index is removed, never the files.
Dialog {
    id: dialog

    property int libraryId: -1
    property string libraryName

    title: qsTr("Remove %1?").arg(libraryName)
    note: qsTr("Avid forgets this library, its shelves and the reading progress of its books. The files in the folder stay where they are.")

    actions: [
        Button {
            kind: "ghost"
            text: qsTr("Cancel")
            onClicked: dialog.reject()
        },
        Button {
            kind: "primary"
            text: qsTr("Remove library")
            onClicked: {
                Backend.app.libraries.remove(dialog.libraryId)
                dialog.accept()
            }
        }
    ]
}
