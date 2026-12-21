pragma ComponentBehavior: Bound

import QtQuick

// An OPDS catalog (frames 11–13): breadcrumb, title, search and facets, then the
// feed's navigation rows and NEWEST shelf, or its books in a grid that loads the
// next page as you reach the end.
Item {
    id: root

    readonly property var catalogs: Backend.app.catalogs
    readonly property var page: catalogs.page
    readonly property bool loading: page.loading ?? false
    readonly property string errorKind: page.errorKind ?? ""
    readonly property bool authError: errorKind === "auth"
    readonly property int depth: page.depth ?? 0
    readonly property var facetGroups: page.facetGroups ?? []
    readonly property int bookColumns: Math.max(1, Math.floor((width - 2 * margin + columnGap) / (cardWidth + columnGap)))
    property bool bannerDismissed: false

    readonly property int cardWidth: 168
    readonly property int columnGap: 60
    readonly property int rowPitch: 360
    readonly property int margin: 40
    readonly property int contentWidth: width - 2 * margin

    signal signInRequested(int catalogId)

    onErrorKindChanged: bannerDismissed = false

    // -- header ---------------------------------------------------------------------------

    Row {
        id: breadcrumb

        objectName: "catalogBreadcrumb"
        x: root.margin
        y: 14
        spacing: 6
        visible: root.depth > 0

        Repeater {
            model: root.page.breadcrumb ?? []

            Row {
                id: crumb

                required property int index
                required property string modelData

                spacing: 6

                Text {
                    text: crumb.modelData
                    font: Theme.fontUiSmall
                    color: crumbMouse.containsMouse ? Theme.textPrimary : Theme.textSecondary
                    renderType: Text.NativeRendering

                    MouseArea {
                        id: crumbMouse

                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.catalogs.goBack(crumb.index)
                    }
                }

                Text {
                    text: "›"
                    font: Theme.fontUiSmall
                    color: Theme.textMuted
                    renderType: Text.NativeRendering
                }
            }
        }
    }

    Text {
        objectName: "catalogTitle"
        x: root.margin
        y: 36
        width: Math.max(0, tools.x - x - Theme.space4)
        text: root.page.title ?? ""
        font: Theme.fontUiDisplay
        color: Theme.textPrimary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Text {
        objectName: "catalogMeta"
        x: root.margin
        y: 70
        width: Math.max(0, tools.x - x - Theme.space4)
        text: root.depth === 0 && root.page.kind !== "acquisition" ? (root.page.subtitle ?? "")
            : (root.page.meta ?? "")
        font: Theme.fontUiSmall
        color: Theme.textSecondary
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    Row {
        id: tools

        x: root.width - root.margin - width
        y: 36
        spacing: Theme.space2

        Repeater {
            model: root.facetGroups

            Select {
                id: facetSelect

                required property var modelData

                width: 180
                label: facetSelect.modelData.group
                model: facetSelect.modelData.options
                textRole: "text"
                valueRole: "value"
                currentIndex: count > 0 ? Math.max(0, indexOfValue(facetSelect.modelData.current)) : -1
                onActivated: root.catalogs.openFacet(currentValue)
            }
        }

        SearchField {
            id: searchField

            objectName: "catalogSearch"
            width: root.facetGroups.length > 0 ? 240 : 320
            visible: root.page.canSearch ?? false
            placeholderText: qsTr("Search %1").arg(root.page.catalogName ?? "")
            onSearched: (query) => {
                if (query.length > 0)
                    root.catalogs.search(query)
                else if ((root.page.query ?? "").length > 0)
                    root.catalogs.clearSearch()
            }

            Connections {
                target: root.catalogs

                function onPageChanged() {
                    const query = root.catalogs.page.query ?? ""
                    if (query !== searchField.text && !searchField.activeFocus)
                        searchField.text = query
                }
            }
        }
    }

    Shortcut {
        sequences: [StandardKey.Find]
        enabled: searchField.visible
        onActivated: {
            searchField.forceActiveFocus()
            searchField.selectAll()
        }
    }

    Shortcut {
        sequences: [StandardKey.Back, "Alt+Left"]
        enabled: root.depth > 0
        onActivated: root.catalogs.goBack(root.depth - 1)
    }

    Shortcut {
        sequences: [StandardKey.Refresh]
        onActivated: root.catalogs.refresh()
    }

    // -- states ---------------------------------------------------------------------------

    Banner {
        id: banner

        objectName: "catalogBanner"
        x: root.margin
        y: 112
        width: Math.min(root.contentWidth, 720)
        visible: root.errorKind.length > 0 && !root.loading && !root.bannerDismissed
                 && root.catalogs.publications.count === 0
        kind: root.authError ? "info" : "warning"
        title: root.authError ? qsTr("Signed out of %1").arg(root.page.catalogName ?? "")
                              : qsTr("Couldn't open this catalog")
        body: root.page.error ?? ""
        actionText: root.authError ? qsTr("Sign in…") : qsTr("Try again")
        secondaryText: qsTr("Not now")
        onActionClicked: root.authError ? root.signInRequested(root.page.catalogId) : root.catalogs.refresh()
        onSecondaryClicked: root.bannerDismissed = true
    }

    Text {
        objectName: "catalogLoading"
        anchors.horizontalCenter: parent.horizontalCenter
        y: 220
        visible: root.loading
        text: qsTr("Loading…")
        font: Theme.fontUiBody
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }

    Text {
        x: root.margin
        y: 140
        visible: !root.loading && root.errorKind.length === 0 && root.page.kind === "acquisition"
                 && root.catalogs.publications.count === 0
        text: (root.page.query ?? "").length > 0 ? qsTr("No books match “%1”.").arg(root.page.query)
                                                 : qsTr("This list is empty.")
        font: Theme.fontUiBody
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }

    // -- content --------------------------------------------------------------------------

    GridView {
        id: grid

        objectName: "catalogGrid"
        x: root.margin
        y: 128
        width: root.bookColumns * (root.cardWidth + root.columnGap)
        height: parent.height - y
        visible: !root.loading && (root.errorKind.length === 0 || count > 0)
        clip: true
        cellWidth: root.cardWidth + root.columnGap
        cellHeight: root.rowPitch
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: root.rowPitch * 2
        model: root.catalogs.publications

        // Load the next page a little before the end is reached.
        onContentYChanged: maybeLoadMore()
        onCountChanged: Qt.callLater(maybeLoadMore)
        onHeightChanged: Qt.callLater(maybeLoadMore)

        function maybeLoadMore() {
            if (root.page.hasMore && !root.page.loadingMore && !root.loading
                    && contentY + height > contentHeight - 2 * root.rowPitch)
                root.catalogs.loadMore()
        }

        ScrollBar.vertical: ScrollBar {
            parent: root
            x: root.width - 16
            y: grid.y
            height: grid.height - 32
            visible: grid.visible && size < 1
        }

        header: Column {
            width: root.contentWidth

            Repeater {
                model: root.catalogs.navigation

                NavRow {
                    required property string href
                    required title
                    required summary
                    required countText

                    width: root.contentWidth
                    onClicked: root.catalogs.openFeed(href, title)
                }
            }

            Item {
                width: parent.width
                height: shelf.visible ? 48 : 0
                visible: shelf.visible

                Text {
                    y: 36
                    text: root.page.shelfTitle ?? ""
                    font: Theme.fontUiOverline
                    color: Theme.textLabel
                    renderType: Text.NativeRendering
                }

                Text {
                    anchors.right: parent.right
                    anchors.rightMargin: Theme.space3
                    y: 36
                    visible: (root.page.shelfHref ?? "").length > 0
                    text: qsTr("See all")
                    font: Theme.fontUiCaption
                    color: seeAll.containsMouse ? Theme.textPrimary : Theme.textSecondary
                    renderType: Text.NativeRendering

                    MouseArea {
                        id: seeAll

                        anchors.fill: parent
                        anchors.margins: -4
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.catalogs.openFeed(root.page.shelfHref, root.page.shelfTitle.charAt(0) + root.page.shelfTitle.slice(1).toLowerCase())
                    }
                }
            }

            Row {
                id: shelf

                objectName: "catalogShelf"
                topPadding: Theme.space4
                spacing: root.columnGap
                visible: root.catalogs.shelf.count > 0 && root.catalogs.navigation.count > 0

                Repeater {
                    model: root.catalogs.shelf

                    CatalogBookCard {
                        required property int index
                        required property string pageUrl
                        required title
                        required authors
                        required coverSource
                        required paletteIndex
                        required action
                        required formatText

                        visible: index < root.bookColumns
                        onPurchaseClicked: root.catalogs.openExternal(pageUrl)
                    }
                }
            }

            Item {
                width: 1
                height: root.catalogs.publications.count > 0 && root.catalogs.navigation.count > 0 ? 40 : 0
            }
        }

        delegate: CatalogBookCard {
            required property string pageUrl
            required title
            required authors
            required coverSource
            required paletteIndex
            required action
            required formatText

            onPurchaseClicked: root.catalogs.openExternal(pageUrl)
        }

        footer: Item {
            width: root.contentWidth
            height: footerText.visible ? 64 : 24

            Text {
                id: footerText

                anchors.horizontalCenter: parent.horizontalCenter
                y: Theme.space4
                visible: (root.page.loadingMore ?? false) || (root.errorKind.length > 0 && grid.count > 0)
                text: (root.page.loadingMore ?? false) ? qsTr("Loading more…") : (root.page.error ?? "")
                font: Theme.fontUiSmall
                color: (root.page.loadingMore ?? false) ? Theme.textMuted : Theme.statusError
                renderType: Text.NativeRendering
            }
        }
    }
}
