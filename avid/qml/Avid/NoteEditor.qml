import QtQuick
import QtQuick.Templates as T

// A note being written: grows with its text, Ctrl+Return saves, Escape cancels.
Column {
    id: root

    property alias text: area.text
    property string placeholder: ""
    property string hint: ""
    property bool active: false

    signal saved(string text)
    signal cancelled

    function clear() {
        area.text = ""
        area.focus = false
    }

    spacing: Theme.space2

    onActiveChanged: if (active) {
        area.forceActiveFocus()
        area.cursorPosition = area.length
    }

    Rectangle {
        width: parent.width
        height: Math.max(64, area.implicitHeight + (root.hint.length > 0 ? 22 : 0))
        radius: Theme.radiusSmall
        color: Theme.bgWindow
        border.width: 1
        border.color: area.activeFocus ? Theme.accent : Theme.borderStrong

        T.TextArea {
            id: area

            width: parent.width
            // The bare template doesn't size itself to its text.
            implicitHeight: Math.max(contentHeight, font.pixelSize * 1.4) + topPadding + bottomPadding
            padding: Theme.space3
            wrapMode: TextEdit.Wrap
            font: Theme.fontUiBody
            color: Theme.textPrimary
            selectionColor: Theme.accent
            selectedTextColor: Theme.onAccent
            selectByMouse: true
            Accessible.name: root.placeholder

            Keys.onPressed: (event) => {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                        && (event.modifiers & Qt.ControlModifier)) {
                    if (area.text.trim().length > 0 || root.active)
                        root.saved(area.text)
                    event.accepted = true
                } else if (event.key === Qt.Key_Escape) {
                    root.cancelled()
                    event.accepted = true
                }
            }
        }

        UiText {
            x: Theme.space3
            y: Theme.space3
            width: parent.width - 2 * Theme.space3
            visible: area.length === 0 && area.preeditText.length === 0
            elide: Text.ElideRight
            text: root.placeholder
            color: Theme.textMuted
        }

        UiText {
            x: Theme.space3
            y: parent.height - height - Theme.space2
            visible: root.hint.length > 0
            text: root.hint
            font: Theme.fontUiCaption
            color: Theme.textMuted
        }
    }

    Row {
        anchors.right: parent.right
        spacing: Theme.space3
        visible: root.active || area.text.length > 0

        TextLink {
            objectName: "cancelNote"
            anchors.verticalCenter: parent.verticalCenter
            text: qsTr("Cancel")
            font: Theme.fontUiSmall
            onClicked: root.cancelled()
        }

        Button {
            objectName: "saveNote"
            kind: "primary"
            size: "small"
            text: root.active ? qsTr("Save") : qsTr("Add note")
            onClicked: root.saved(area.text)
        }
    }
}
