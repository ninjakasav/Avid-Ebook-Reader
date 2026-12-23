pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects
import QtQuick.Templates as T

// Design frame 14, "Selection menu": over a text selection, the four highlight colours,
// Note and Copy; over a highlight that was clicked, the same with its colour ringed and
// Delete. Placed above the text, or below it when there is no room above.
FocusScope {
    id: root

    required property var notes
    readonly property var menu: notes.menu
    readonly property bool onHighlight: menu.kind === "highlight"

    // The highlight colours as the sidebar draws them (reader.js has the page's).
    readonly property var swatches: ({
        yellow: "#E8C34A", green: "#7FBF6A", blue: "#6FA8DC", pink: "#E08AB0"
    })

    // Tab in the page: the keyboard goes to the first colour.
    function focusFirst() {
        const first = swatchRepeater.itemAt(0)
        if (first)
            first.forceActiveFocus(Qt.TabFocusReason)
    }

    signal finished  // it closed while it had the keyboard

    property bool hadFocus: false

    onActiveFocusChanged: {
        if (activeFocus)
            hadFocus = true
        else if (visible)
            hadFocus = false   // tabbed away, not closed
    }
    onVisibleChanged: {
        if (!visible && hadFocus)
            finished()
        hadFocus = false
    }

    objectName: "selectionMenu"
    visible: (menu.kind ?? "").length > 0
    width: row.implicitWidth + 2 * Theme.space3
    height: 44
    x: Math.round(Math.max(Theme.space2, Math.min(parent.width - width - Theme.space2,
                  (menu.x ?? 0) + (menu.width ?? 0) / 2 - width / 2)))
    y: {
        const above = (menu.y ?? 0) - height - Theme.space2
        const below = (menu.y ?? 0) + (menu.height ?? 0) + Theme.space2
        return Math.round(above >= Theme.space2 ? above : Math.min(below, parent.height - height - Theme.space2))
    }

    RectangularShadow {
        anchors.fill: parent
        radius: surface.radius
        blur: 18
        offset.y: 6
        color: "#66000000"
    }

    Rectangle {
        id: surface

        anchors.fill: parent
        radius: 6
        color: Theme.bgSurfaceHover
        border.width: 1
        border.color: Theme.borderSubtle
    }

    Row {
        id: row

        x: Theme.space3
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space2

        Repeater {
            id: swatchRepeater

            model: root.notes.colors

            delegate: T.AbstractButton {
                id: swatch

                required property string modelData

                objectName: "swatch-" + modelData
                width: 26
                height: 26
                y: parent ? (parent.height - height) / 2 : 0
                focusPolicy: Qt.TabFocus
                Accessible.role: Accessible.Button
                Accessible.name: qsTr("Highlight %1").arg(modelData)
                onClicked: root.notes.highlight(modelData)

                contentItem: Item {}
                background: Item {
                    Rectangle {
                        anchors.centerIn: parent
                        width: 26
                        height: 26
                        radius: 13
                        color: "transparent"
                        border.width: 1.5
                        border.color: Theme.accent
                        visible: swatch.visualFocus || swatch.hovered || root.menu.color === swatch.modelData
                    }

                    Rectangle {
                        anchors.centerIn: parent
                        width: 20
                        height: 20
                        radius: 10
                        color: root.swatches[swatch.modelData]
                    }
                }
            }
        }

        Rectangle {
            width: 1
            height: 24
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.borderSubtle
        }

        Repeater {
            model: [
                { name: "note", text: qsTr("Note"), shown: true },
                { name: "copy", text: qsTr("Copy"), shown: true },
                { name: "delete", text: qsTr("Delete"), shown: root.onHighlight },
            ]

            delegate: TextLink {
                required property var modelData

                objectName: "menu-" + modelData.name
                y: parent ? (parent.height - height) / 2 : 0
                visible: modelData.shown
                leftPadding: Theme.space1
                rightPadding: Theme.space1
                text: modelData.text
                font: Theme.fontUiSmall
                color: Theme.textPrimary
                hoverColor: Theme.accent
                onClicked: {
                    if (modelData.name === "note")
                        root.notes.noteOnMenu()
                    else if (modelData.name === "copy")
                        root.notes.copyMenu()
                    else
                        root.notes.removeMenu()
                }
            }
        }
    }
}
