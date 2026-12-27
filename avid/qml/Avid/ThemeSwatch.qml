import QtQuick

// A paper theme to pick: its page, ink and link colours, over its name.
Column {
    id: root

    required property var theme  // one of ReaderSettings.themeChoices
    property bool selected: false

    signal clicked

    spacing: Theme.space1

    Rectangle {
        width: 66
        height: 44
        radius: Theme.radiusSmall
        color: root.theme.page
        border.width: root.selected ? 2 : 1
        border.color: root.selected ? Theme.accent
                    : swatchMouse.containsMouse ? Theme.textSecondary : Theme.borderStrong
        Accessible.role: Accessible.RadioButton
        Accessible.name: root.theme.text
        Accessible.checked: root.selected

        Row {
            anchors.centerIn: parent
            spacing: 3

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Aa"
                font.family: "Avid Serif"
                font.pixelSize: 15
                color: root.theme.ink
            }

            // The theme's link colour, where it has one.
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                visible: (root.theme.link ?? "").length > 0
                width: 5
                height: 5
                radius: 2.5
                color: root.theme.link ?? "transparent"
            }
        }

        MouseArea {
            id: swatchMouse

            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.clicked()
        }
    }

    UiText {
        width: 66
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        text: root.theme.text
        font: Theme.fontUiCaption
        color: root.selected ? Theme.textPrimary : Theme.textMuted
    }
}
