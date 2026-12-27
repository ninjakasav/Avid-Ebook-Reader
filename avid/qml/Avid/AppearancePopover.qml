pragma ComponentBehavior: Bound

import QtQuick

// The reader's layout and paper themes.
Popover {
    id: root

    required property var settings  // ReaderSettings
    required property real viewHeight

    objectName: "appearancePopover"
    title: qsTr("LAYOUT")
    width: 320

    contentItem: Column {
        spacing: Theme.space3

        SegmentedChoice {
            objectName: "layoutChoice"
            width: parent.width
            choices: root.settings.layoutChoices
            value: root.settings.layout
            onChosen: (value) => root.settings.setLayout(value)
        }

        Item { width: 1; height: Theme.space1 }

        Flickable {
            id: themeScroll

            width: parent.width
            height: Math.min(themeColumn.implicitHeight, root.viewHeight * 0.55)
            contentHeight: themeColumn.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            Column {
                id: themeColumn

                width: themeScroll.width
                spacing: Theme.space2

                Repeater {
                    model: [
                        { title: qsTr("LIGHT THEMES"), dark: false },
                        { title: qsTr("DARK THEMES"), dark: true },
                    ]

                    delegate: Column {
                        id: group

                        required property var modelData

                        width: themeColumn.width
                        spacing: Theme.space2

                        UiText {
                            text: group.modelData.title
                            font: Theme.fontUiOverline
                            color: Theme.textLabel
                        }

                        Grid {
                            columns: 4
                            columnSpacing: Theme.space2
                            rowSpacing: Theme.space2

                            Repeater {
                                model: root.settings.themeChoices.filter(t => t.dark === group.modelData.dark)

                                delegate: ThemeSwatch {
                                    required property var modelData

                                    objectName: "theme_" + modelData.value
                                    theme: modelData
                                    selected: modelData.value === root.settings.themeName
                                    onClicked: root.settings.setTheme(modelData.value)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
