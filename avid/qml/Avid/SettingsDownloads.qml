import QtQuick
import QtQuick.Layouts

// Where books from catalogs are saved.
SettingsSection {
    id: section

    readonly property var downloads: Backend.app.downloads

    title: qsTr("DOWNLOADS")

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        spacing: Theme.space3

        SettingsNote {
            text: qsTr("The library that books downloaded from catalogs go into, in its OPDS folder.")
            color: Theme.textSecondary
        }

        Select {
            objectName: "settingsSaveToSelect"
            Layout.preferredWidth: 200
            enabled: count > 0
            label: qsTr("Save to")
            model: section.downloads.libraryChoices
            textRole: "text"
            valueRole: "value"
            currentIndex: count > 0 ? Math.max(0, indexOfValue(section.downloads.libraryId)) : -1
            onActivated: section.downloads.setLibrary(currentValue)
        }
    }
}
