pragma ComponentBehavior: Bound

import QtQuick

// Search in the open book.
Popover {
    id: root

    required property var reader

    objectName: "searchPopover"
    width: 380
    onOpened: searchField.forceActiveFocus()

    readonly property int resultCount: root.reader.search.results.count

    contentItem: Column {
        spacing: Theme.space3

        SearchField {
            id: searchField

            objectName: "bookSearchField"
            width: parent.width
            placeholderText: qsTr("Search in this book")
            onSearched: (query) => root.reader.search.start(query)
            Keys.onReturnPressed: root.reader.search.start(text)
        }

        UiText {
            visible: root.reader.search.query.length > 0
            text: !root.reader.search.done
                ? qsTr("Searching… %n result(s) so far", "", root.resultCount)
                : root.resultCount === 0 ? qsTr("No matches")
                : qsTr("%n result(s)", "", root.resultCount)
            font: Theme.fontUiCaption
            color: Theme.textMuted
        }

        ListView {
            id: resultList

            objectName: "searchResults"
            width: parent.width
            height: Math.min(contentHeight, 360)
            visible: count > 0 && root.reader.search.query.length > 0
            clip: true
            model: root.reader.search.results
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

                UiText {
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
