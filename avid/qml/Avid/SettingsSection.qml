import QtQuick
import QtQuick.Layouts

// One part of the settings dialog: a heading, and its controls below.
ColumnLayout {
    id: section

    property alias title: heading.text
    property int topMargin: Theme.space5

    Layout.fillWidth: true
    spacing: 0

    UiText {
        id: heading

        Layout.fillWidth: true
        Layout.topMargin: section.topMargin
        font: Theme.fontUiOverline
        color: Theme.textLabel
    }
}
