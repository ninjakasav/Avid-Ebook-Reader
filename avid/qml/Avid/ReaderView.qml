pragma ComponentBehavior: Bound

import QtQuick

// The open book (design frames 04, 05, 06): toolbar, page, bottom bar. The book shows
// in WebReaderPage. The popovers (bookmarks, layout and theme, search, text, contents)
// are not in the design; they use the menu surface and the existing controls.
Item {
    id: root

    readonly property var reader: Backend.app.reader
    readonly property var notes: reader.notesController
    readonly property bool popoverOpen: bookmarksPopover.opened || appearancePopover.opened
        || searchPopover.opened || fontsPopover.opened || tocPopover.opened
    readonly property int notesWidth: notes.open ? Math.min(360, Math.max(280, width * 0.3)) : 0

    signal fullScreenRequested

    objectName: "readerView"

    Rectangle {
        anchors.fill: parent
        color: Theme.bgWindow
    }

    function act(action: string) {
        switch (action) {
        case "back":
            if ((root.notes.menu.kind ?? "").length > 0)
                root.notes.dismissMenu()
            else
                root.reader.close()
            break
        case "selectionMenu":
            selectionMenu.focusFirst()
            break
        case "notes":
            root.notes.toggleOpen()
            break
        case "bookmark":
            root.reader.toggleBookmark()
            break
        case "bigger":
            root.reader.stepFontSize(1)
            break
        case "smaller":
            root.reader.stepFontSize(-1)
            break
        case "resetSize":
            root.reader.resetFontSize()
            break
        case "search":
            searchPopover.toggleAt(toolbar.searchButton, "right", false)
            break
        case "page":
            toolbar.pageField.forceActiveFocus()
            break
        case "fullScreen":
            root.fullScreenRequested()
            break
        }
    }

    function focusPage() {
        const page = webLoader.item as Item
        if (page) {
            page.forceActiveFocus()
            root.reader.focusPage()
        }
    }

    function seek(fraction: real) {
        root.reader.goToFraction(fraction)
        root.focusPage()
    }

    Connections {
        target: root.reader

        function onActionRequested(action: string) {
            root.act(action)
        }
    }

    ReaderToolbar {
        id: toolbar

        width: parent.width
        reader: root.reader
        onBackClicked: root.reader.close()
        onBookmarksClicked: bookmarksPopover.toggleAt(toolbar.bookmarksButton, "left", false)
        onAppearanceClicked: appearancePopover.toggleAt(toolbar.appearanceButton, "right", false)
        onSearchClicked: searchPopover.toggleAt(toolbar.searchButton, "right", false)
        onFontsClicked: fontsPopover.toggleAt(toolbar.fontsButton, "right", false)
        onNotesClicked: root.notes.toggleOpen()
    }

    Item {
        id: stage

        y: toolbar.height
        width: parent.width - root.notesWidth
        height: parent.height - toolbar.height - bottomBar.height
        clip: true

        Loader {
            id: webLoader

            anchors.fill: parent
            active: root.reader.active
            sourceComponent: WebReaderPage {
                reader: root.reader
            }
        }

        Rectangle {
            anchors.fill: parent
            visible: root.reader.error.length > 0
            color: Theme.bgWindow

            Column {
                anchors.centerIn: parent
                width: Math.min(parent.width - 64, 440)
                spacing: Theme.space4

                Icon {
                    anchors.horizontalCenter: parent.horizontalCenter
                    name: "warning"
                    size: 16
                    color: Theme.statusError
                }

                Text {
                    objectName: "readerError"
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: qsTr("“%1” could not be opened.").arg(root.reader.title)
                    font: Theme.fontUiHeading
                    color: Theme.textPrimary
                    renderType: Text.NativeRendering
                }

                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: root.reader.error
                    font: Theme.fontUiBody
                    color: Theme.textSecondary
                    renderType: Text.NativeRendering
                }

                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Back to the library")
                    onClicked: root.reader.close()
                }
            }
        }

        SelectionMenu {
            id: selectionMenu

            notes: root.notes
            onFinished: root.focusPage()
        }
    }

    NotesSidebar {
        id: notesSidebar

        x: parent.width - width
        y: toolbar.height
        width: root.notesWidth
        height: stage.height
        visible: root.notes.open && root.reader.active
        notes: root.notes
        onCloseRequested: {
            root.notes.setOpen(false)
            root.focusPage()
        }
        onNavigated: root.focusPage()
        onExportRequested: exportDialog.ask(root.reader.bookId)
    }

    ExportNotesDialog {
        id: exportDialog

        onClosed: root.focusPage()
    }

    // KOReader sync found this book further on (or back) on another device.
    Banner {
        objectName: "remoteBanner"
        anchors.horizontalCenter: parent.horizontalCenter
        y: toolbar.height + Theme.space3
        width: Math.min(560, parent.width - 2 * Theme.space5)
        visible: root.reader.hasRemote
        kind: "info"
        iconName: "refresh"
        title: qsTr("KOReader on %1 is at %2%").arg(root.reader.remoteDevice).arg(root.reader.remotePercent)
        body: qsTr("You're at %1% here.").arg(Math.round(root.reader.fraction * 100))
        actionText: qsTr("Go there")
        secondaryText: qsTr("Stay here")
        onActionClicked: {
            root.reader.goToRemote()
            root.focusPage()
        }
        onSecondaryClicked: {
            root.reader.dismissRemote()
            root.focusPage()
        }
    }

    ReaderBottomBar {
        id: bottomBar

        y: parent.height - height
        width: parent.width
        reader: root.reader
        onSeekRequested: (fraction) => root.seek(fraction)
        onChapterClicked: tocPopover.toggleAt(bottomBar.chapterLabel, "right", true)
    }

    // -- popovers ---------------------------------------------------------------------

    Popover {
        id: bookmarksPopover

        objectName: "bookmarksPopover"
        title: qsTr("BOOKMARKS")
        width: 320
        onClosed: root.focusPage()

        contentItem: Column {
            spacing: Theme.space3

            Button {
                objectName: "toggleBookmark"
                width: parent.width
                iconName: root.reader.bookmarked ? "bookmark-filled" : "bookmark"
                text: root.reader.bookmarked ? qsTr("Remove this page's bookmark")
                                             : qsTr("Bookmark this page")
                enabled: root.reader.page > 0
                onClicked: root.reader.toggleBookmark()
            }

            Text {
                width: parent.width
                visible: root.reader.bookmarks.count === 0
                wrapMode: Text.WordWrap
                text: qsTr("No bookmarks yet. Ctrl+B marks the page you are on.")
                font: Theme.fontUiSmall
                color: Theme.textMuted
                renderType: Text.NativeRendering
            }

            ListView {
                id: bookmarkList

                objectName: "bookmarkList"
                width: parent.width
                height: Math.min(contentHeight, 320)
                visible: count > 0
                clip: true
                model: root.reader.bookmarks
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}

                delegate: Rectangle {
                    id: mark

                    required property int bookmarkId
                    required property string label
                    required property string percent

                    width: bookmarkList.width
                    height: 36
                    color: markMouse.containsMouse ? Theme.bgSurfaceHover : "transparent"
                    radius: Theme.radiusSmall

                    MouseArea {
                        id: markMouse

                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.reader.goToBookmark(mark.bookmarkId)
                            bookmarksPopover.close()
                        }
                    }

                    Text {
                        x: Theme.space2
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - 100
                        elide: Text.ElideRight
                        text: mark.label.length > 0 ? mark.label : qsTr("Bookmark")
                        font: Theme.fontUiBody
                        color: Theme.textPrimary
                        renderType: Text.NativeRendering
                    }

                    Text {
                        anchors.right: removeMark.left
                        anchors.rightMargin: Theme.space2
                        anchors.verticalCenter: parent.verticalCenter
                        text: mark.percent
                        font: Theme.fontUiCaption
                        color: Theme.textMuted
                        renderType: Text.NativeRendering
                    }

                    IconButton {
                        id: removeMark

                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        size: 24
                        iconName: "close"
                        toolTip: qsTr("Remove bookmark")
                        visible: markMouse.containsMouse || hovered
                        onClicked: root.reader.removeBookmark(mark.bookmarkId)
                    }
                }
            }
        }
    }

    Popover {
        id: appearancePopover

        objectName: "appearancePopover"
        title: qsTr("LAYOUT")
        width: 320
        onClosed: root.focusPage()

        contentItem: Column {
            spacing: Theme.space3

            SegmentedChoice {
                objectName: "layoutChoice"
                width: parent.width
                choices: root.reader.layoutChoices
                value: root.reader.layout
                onChosen: (value) => root.reader.setLayout(value)
            }

            Item { width: 1; height: Theme.space1 }

            Flickable {
                id: themeScroll

                width: parent.width
                height: Math.min(themeColumn.implicitHeight, root.height * 0.55)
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

                            Text {
                                text: group.modelData.title
                                font: Theme.fontUiOverline
                                color: Theme.textLabel
                                renderType: Text.NativeRendering
                            }

                            Grid {
                                columns: 4
                                columnSpacing: Theme.space2
                                rowSpacing: Theme.space2

                                Repeater {
                                    model: root.reader.themeChoices.filter(t => t.dark === group.modelData.dark)

                                    delegate: Column {
                                        id: swatch

                                        required property var modelData

                                        readonly property bool selected: modelData.value === root.reader.themeName

                                        objectName: "theme_" + modelData.value
                                        spacing: Theme.space1

                                        Rectangle {
                                            width: 66
                                            height: 44
                                            radius: Theme.radiusSmall
                                            color: swatch.modelData.page
                                            border.width: swatch.selected ? 2 : 1
                                            border.color: swatch.selected ? Theme.accent
                                                        : swatchMouse.containsMouse ? Theme.textSecondary : Theme.borderStrong
                                            Accessible.role: Accessible.RadioButton
                                            Accessible.name: swatch.modelData.text
                                            Accessible.checked: swatch.selected

                                            Row {
                                                anchors.centerIn: parent
                                                spacing: 3

                                                Text {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    text: "Aa"
                                                    font.family: "Avid Serif"
                                                    font.pixelSize: 15
                                                    color: swatch.modelData.ink
                                                }

                                                // The theme's link colour, where it has one.
                                                Rectangle {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    visible: (swatch.modelData.link ?? "").length > 0
                                                    width: 5
                                                    height: 5
                                                    radius: 2.5
                                                    color: swatch.modelData.link ?? "transparent"
                                                }
                                            }

                                            MouseArea {
                                                id: swatchMouse

                                                anchors.fill: parent
                                                hoverEnabled: true
                                                cursorShape: Qt.PointingHandCursor
                                                onClicked: root.reader.setTheme(swatch.modelData.value)
                                            }
                                        }

                                        Text {
                                            width: 66
                                            horizontalAlignment: Text.AlignHCenter
                                            elide: Text.ElideRight
                                            text: swatch.modelData.text
                                            font: Theme.fontUiCaption
                                            color: swatch.selected ? Theme.textPrimary : Theme.textMuted
                                            renderType: Text.NativeRendering
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Popover {
        id: searchPopover

        objectName: "searchPopover"
        width: 380
        onOpened: searchField.forceActiveFocus()
        onClosed: root.focusPage()

        readonly property int resultCount: root.reader.searchResults.count

        contentItem: Column {
            spacing: Theme.space3

            SearchField {
                id: searchField

                objectName: "bookSearchField"
                width: parent.width
                placeholderText: qsTr("Search in this book")
                onSearched: (query) => root.reader.search(query)
                Keys.onReturnPressed: root.reader.search(text)
            }

            Text {
                visible: root.reader.searchQuery.length > 0
                text: !root.reader.searchDone
                    ? qsTr("Searching… %n result(s) so far", "", searchPopover.resultCount)
                    : searchPopover.resultCount === 0 ? qsTr("No matches")
                    : qsTr("%n result(s)", "", searchPopover.resultCount)
                font: Theme.fontUiCaption
                color: Theme.textMuted
                renderType: Text.NativeRendering
            }

            ListView {
                id: resultList

                objectName: "searchResults"
                width: parent.width
                height: Math.min(contentHeight, 360)
                visible: count > 0 && root.reader.searchQuery.length > 0
                clip: true
                model: root.reader.searchResults
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}

                delegate: Rectangle {
                    id: hit

                    required property string target
                    required property string pre
                    required property string match
                    required property string post

                    function htmlEscape(s: string): string {
                        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
                    }

                    width: resultList.width
                    height: excerpt.implicitHeight + Theme.space3
                    color: hitMouse.containsMouse ? Theme.bgSurfaceHover : "transparent"
                    radius: Theme.radiusSmall

                    Text {
                        id: excerpt

                        x: Theme.space2
                        y: Theme.space2 * 0.75
                        width: parent.width - Theme.space4
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        wrapMode: Text.WordWrap
                        textFormat: Text.StyledText
                        text: hit.htmlEscape(hit.pre.slice(-60)) + "<b><font color=\"" + Theme.accent + "\">"
                            + hit.htmlEscape(hit.match) + "</font></b>" + hit.htmlEscape(hit.post.slice(0, 80))
                        font: Theme.fontUiSmall
                        color: Theme.textSecondary
                        renderType: Text.NativeRendering
                    }

                    MouseArea {
                        id: hitMouse

                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.reader.goTo(hit.target)
                    }
                }
            }
        }
    }

    Popover {
        id: fontsPopover

        objectName: "fontsPopover"
        title: qsTr("TEXT")
        width: 320
        onClosed: root.focusPage()

        contentItem: Column {
            spacing: Theme.space3

            Select {
                objectName: "fontFamilySelect"
                width: parent.width
                label: qsTr("Font")
                model: root.reader.fontChoices
                textRole: "text"
                valueRole: "value"
                currentIndex: count > 0 ? indexOfValue(root.reader.fontFamily) : -1
                onActivated: root.reader.setFontFamily(currentValue)
            }

            StepperRow {
                objectName: "fontSizeStepper"
                width: parent.width
                label: qsTr("Size")
                valueText: qsTr("%1 px").arg(Math.round(root.reader.fontSize * 10) / 10)
                canDecrease: root.reader.fontSize > 12
                canIncrease: root.reader.fontSize < 28
                onDecreased: root.reader.stepFontSize(-1)
                onIncreased: root.reader.stepFontSize(1)
            }

            StepperRow {
                width: parent.width
                label: qsTr("Line spacing")
                valueText: (Math.round(root.reader.lineHeight * 100) / 100).toFixed(2)
                canDecrease: root.reader.lineHeight > 1.3
                canIncrease: root.reader.lineHeight < 2.0
                onDecreased: root.reader.stepLineHeight(-1)
                onIncreased: root.reader.stepLineHeight(1)
            }

            StepperRow {
                objectName: "columnWidthStepper"
                width: parent.width
                label: qsTr("Column width")
                valueText: qsTr("%1 px").arg(root.reader.columnWidth)
                canDecrease: root.reader.columnWidth > root.reader.minColumnWidth
                canIncrease: root.reader.columnWidth < root.reader.maxColumnWidth
                onDecreased: root.reader.stepColumnWidth(-1)
                onIncreased: root.reader.stepColumnWidth(1)
            }

            Switch {
                objectName: "overrideFonts"
                width: parent.width
                text: qsTr("Use these settings over the book's own")
                checked: root.reader.overrideFonts
                onToggled: root.reader.setOverrideFonts(checked)
            }
        }
    }

    Popover {
        id: tocPopover

        objectName: "tocPopover"
        title: qsTr("CONTENTS")
        width: 360
        onOpened: tocList.positionViewAtIndex(Math.max(0, tocList.currentRow), ListView.Center)
        onClosed: root.focusPage()

        contentItem: ListView {
            id: tocList

            readonly property int currentRow: root.reader.chapterIndex

            implicitHeight: Math.min(contentHeight, root.height * 0.6)
            clip: true
            model: root.reader.toc
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            delegate: Rectangle {
                id: entry

                required property string label
                required property string href
                required property int depth
                required property bool current

                width: tocList.width
                height: 32
                radius: Theme.radiusSmall
                color: entryMouse.containsMouse ? Theme.bgSurfaceHover : "transparent"

                Rectangle {
                    visible: entry.current
                    width: 2
                    height: parent.height - 8
                    y: 4
                    color: Theme.accent
                }

                Text {
                    x: Theme.space3 + Math.min(entry.depth, 4) * 14
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - x - Theme.space2
                    elide: Text.ElideRight
                    text: entry.label
                    font: entry.current ? Theme.fontUiBodyStrong : Theme.fontUiBody
                    color: entry.current ? Theme.textPrimary : Theme.textSecondary
                    renderType: Text.NativeRendering
                }

                MouseArea {
                    id: entryMouse

                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        root.reader.goTo(entry.href)
                        tocPopover.close()
                    }
                }
            }
        }
    }

    // -- keyboard (when the page itself does not have focus) ---------------------------

    Shortcut {
        sequence: "Escape"
        enabled: root.reader.active && !root.popoverOpen && !toolbar.pageField.activeFocus
        onActivated: root.act("back")
    }

    Shortcut {
        sequence: "Ctrl+B"
        enabled: root.reader.active
        onActivated: root.act("bookmark")
    }

    Shortcut {
        sequence: "Ctrl+Shift+N"
        enabled: root.reader.active
        onActivated: root.act("notes")
    }

    Shortcut {
        sequences: ["Ctrl+=", "Ctrl++", StandardKey.ZoomIn]
        enabled: root.reader.active
        onActivated: root.act("bigger")
    }

    Shortcut {
        sequences: ["Ctrl+-", StandardKey.ZoomOut]
        enabled: root.reader.active
        onActivated: root.act("smaller")
    }

    Shortcut {
        sequence: "Ctrl+0"
        enabled: root.reader.active
        onActivated: root.act("resetSize")
    }

    Shortcut {
        sequences: [StandardKey.Find]
        enabled: root.reader.active
        onActivated: root.act("search")
    }

    Shortcut {
        sequence: "Ctrl+G"
        enabled: root.reader.active
        onActivated: root.act("page")
    }

    Shortcut {
        sequence: "F11"
        enabled: root.reader.active
        onActivated: root.act("fullScreen")
    }
}
