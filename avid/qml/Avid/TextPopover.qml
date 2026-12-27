import QtQuick

// The text settings: font, size, spacing, column width.
Popover {
    id: root

    required property var settings  // ReaderSettings

    objectName: "fontsPopover"
    title: qsTr("TEXT")
    width: 320

    contentItem: Column {
        spacing: Theme.space3

        Select {
            objectName: "fontFamilySelect"
            width: parent.width
            label: qsTr("Font")
            model: root.settings.fontChoices
            textRole: "text"
            valueRole: "value"
            currentIndex: count > 0 ? indexOfValue(root.settings.fontFamily) : -1
            onActivated: root.settings.setFontFamily(currentValue)
        }

        StepperRow {
            objectName: "fontSizeStepper"
            width: parent.width
            label: qsTr("Size")
            valueText: qsTr("%1 px").arg(Math.round(root.settings.fontSize * 10) / 10)
            canDecrease: root.settings.fontSize > root.settings.minFontSize
            canIncrease: root.settings.fontSize < root.settings.maxFontSize
            onDecreased: root.settings.stepFontSize(-1)
            onIncreased: root.settings.stepFontSize(1)
        }

        StepperRow {
            width: parent.width
            label: qsTr("Line spacing")
            valueText: (Math.round(root.settings.lineHeight * 100) / 100).toFixed(2)
            canDecrease: root.settings.lineHeight > root.settings.minLineHeight
            canIncrease: root.settings.lineHeight < root.settings.maxLineHeight
            onDecreased: root.settings.stepLineHeight(-1)
            onIncreased: root.settings.stepLineHeight(1)
        }

        StepperRow {
            objectName: "columnWidthStepper"
            width: parent.width
            label: qsTr("Column width")
            valueText: qsTr("%1 px").arg(root.settings.columnWidth)
            canDecrease: root.settings.columnWidth > root.settings.minColumnWidth
            canIncrease: root.settings.columnWidth < root.settings.maxColumnWidth
            onDecreased: root.settings.stepColumnWidth(-1)
            onIncreased: root.settings.stepColumnWidth(1)
        }

        Switch {
            objectName: "overrideFonts"
            width: parent.width
            text: qsTr("Use these settings over the book's own")
            checked: root.settings.overrideFonts
            onToggled: root.settings.setOverrideFonts(checked)
        }
    }
}
