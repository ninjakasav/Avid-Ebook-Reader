import QtQuick
import QtQuick.Layouts

// The version, and the licenses of what Avid bundles.
SettingsSection {
    title: qsTr("ABOUT")

    UiText {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space3
        text: qsTr("Avid %1").arg(Backend.app.version)
    }

    SettingsNote {
        Layout.topMargin: Theme.space1
        text: qsTr("Free software under the GNU GPL, version 3 or later. Reading uses foliate-js (MIT). Fonts: Inter, Avid Serif (made from Merriweather by Eben Sorkin), Literata, EB Garamond, Atkinson Hyperlegible and OpenDyslexic, under the SIL Open Font License.")
    }
}
