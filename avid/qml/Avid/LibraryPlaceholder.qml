import QtQuick
import QtQuick.Layouts

// Main area before any library exists. Replaced by the library view in M1.
Item {
    id: root

    signal addLibraryRequested

    Text {
        x: Theme.space10
        y: 36
        text: qsTr("Library")
        font: Theme.fontUiDisplay
        color: Theme.textPrimary
        renderType: Text.NativeRendering
    }

    Text {
        x: Theme.space10
        y: 70
        text: qsTr("No libraries yet")
        font: Theme.fontUiSmall
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }

    ColumnLayout {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: -60
        width: 500
        spacing: Theme.space3

        Icon {
            Layout.alignment: Qt.AlignHCenter
            Layout.bottomMargin: Theme.space3
            name: "folder"
            size: 56
            color: Theme.textLabel
        }

        Text {
            Layout.fillWidth: true
            text: qsTr("Add your first library")
            font: Theme.fontUiHeading
            color: Theme.textPrimary
            horizontalAlignment: Text.AlignHCenter
            renderType: Text.NativeRendering
        }

        Text {
            Layout.fillWidth: true
            text: qsTr("A library is one folder of books. Avid reads EPUB, KEPUB, MOBI, AZW3, FB2 and CBZ, and never moves or changes your files.")
            font: Theme.fontUiNote
            lineHeightMode: Text.FixedHeight
            lineHeight: Math.round(Theme.fontUiNote.pixelSize * Theme.fontUiNoteLineHeight)
            color: Theme.textSecondary
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
        }

        Button {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: Theme.space2
            kind: "primary"
            text: qsTr("Add library")
            iconName: "folder"
            onClicked: root.addLibraryRequested()
        }
    }
}
