import QtQuick
import QtQuick.Dialogs

// Export notes…: asks where to save a book's highlights and notes, then writes them.
// Markdown is the document a note service gets, which Avid can read back; plain text is
// the same without Avid's markers. A failure shows in a dialog.
Item {
    id: root

    property int bookId: -1

    signal closed  // the file dialog, whichever way

    function ask(book: int) {
        bookId = book
        files.selectedFile = Backend.app.exporter.notesFile(book)
        files.open()
    }

    function save(file: url, plain: bool) {
        failure.note = Backend.app.exporter.exportNotes(bookId, file.toString(), plain)
        if (failure.note.length > 0)
            failure.open()
    }

    FileDialog {
        id: files

        readonly property bool plain: selectedNameFilter.index === 1

        objectName: "exportNotesFile"
        title: qsTr("Export notes")
        fileMode: FileDialog.SaveFile
        nameFilters: [qsTr("Markdown (*.md)"), qsTr("Plain text, without Avid's markers (*.txt)")]
        defaultSuffix: plain ? "txt" : "md"
        onAccepted: {
            root.save(selectedFile, plain || selectedFile.toString().toLowerCase().endsWith(".txt"))
            root.closed()
        }
        onRejected: root.closed()
    }

    Dialog {
        id: failure

        objectName: "exportNotesError"
        title: qsTr("Notes not exported")
        actions: [
            Button {
                kind: "primary"
                text: qsTr("Close")
                onClicked: failure.accept()
            }
        ]
    }
}
