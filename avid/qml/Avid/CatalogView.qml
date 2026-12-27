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

                TextLink {
                    text: crumb.modelData
                    font: Theme.fontUiSmall
                    Accessible.name: qsTr("Back to %1").arg(crumb.modelData)
                    onClicked: root.catalogs.goBack(crumb.index)
                }

                UiText {
                    text: "›"
                    font: Theme.fontUiSmall
                    color: Theme.textMuted
                }
            }
        }
    }

    UiText {
        objectName: "catalogTitle"
        x: root.margin
        y: 36
        width: Math.max(0, tools.x - x - Theme.space4)
        text: root.page.title ?? ""
        font: Theme.fontUiDisplay
        elide: Text.ElideRight
    }

    UiText {
        objectName: "catalogMeta"
        x: root.margin
        y: 70
        width: Math.max(0, tools.x - x - Theme.space4)
        text: root.depth === 0 && root.page.kind !== "acquisition" ? (root.page.subtitle ?? "")
            : (root.page.meta ?? "")
        font: Theme.fontUiSmall
        color: Theme.textSecondary
        elide: Text.ElideRight
    }

    CatalogTools {
        id: tools

        x: root.width - root.margin - width
        y: 36
    }

    Shortcut {
        sequences: [StandardKey.Find]
        enabled: tools.canSearch
        onActivated: tools.focusSearch()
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

    // Why a download couldn't be queued (no library, the library is offline).
    Banner {
        id: downloadError

        objectName: "downloadError"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Theme.space6
        z: 2
        width: Math.min(root.contentWidth, 520)
        visible: body.length > 0
        kind: "warning"
        title: qsTr("Couldn't download")
        secondaryText: qsTr("Dismiss")
        onSecondaryClicked: body = ""
        onBodyChanged: if (body.length > 0) hideTimer.restart()

        Timer {
            id: hideTimer

            interval: 6000
            onTriggered: downloadError.body = ""
        }
    }

    UiText {
        objectName: "catalogLoading"
        anchors.horizontalCenter: parent.horizontalCenter
        y: 220
        visible: root.loading
        text: qsTr("Loading…")
        color: Theme.textMuted
    }

    UiText {
        x: root.margin
        y: 140
        visible: !root.loading && root.errorKind.length === 0 && root.page.kind === "acquisition"
                 && root.catalogs.publications.count === 0
        text: (root.page.query ?? "").length > 0 ? qsTr("No books match “%1”.").arg(root.page.query)
                                                 : qsTr("This list is empty.")
        color: Theme.textMuted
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

        ScrollBar.vertical: PageScrollBar { view: grid }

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

                UiText {
                    y: 36
                    text: root.page.shelfTitle ?? ""
                    font: Theme.fontUiOverline
                    color: Theme.textLabel
                }

                TextLink {
                    anchors.right: parent.right
                    anchors.rightMargin: Theme.space3
                    y: 36
                    visible: (root.page.shelfHref ?? "").length > 0
                    text: qsTr("See all")
                    onClicked: root.catalogs.openFeed(root.page.shelfHref, root.page.shelfTitle.charAt(0) + root.page.shelfTitle.slice(1).toLowerCase())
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

                    CatalogEntry {
                        required property int index

                        visible: index < root.bookColumns
                        onRefused: (problem) => downloadError.body = problem
                    }
                }
            }

            Item {
                width: 1
                height: root.catalogs.publications.count > 0 && root.catalogs.navigation.count > 0 ? 40 : 0
            }
        }

        delegate: CatalogEntry {
            onRefused: (problem) => downloadError.body = problem
        }

        footer: Item {
            width: root.contentWidth
            height: footerText.visible ? 64 : 24

            UiText {
                id: footerText

                anchors.horizontalCenter: parent.horizontalCenter
                y: Theme.space4
                visible: (root.page.loadingMore ?? false) || (root.errorKind.length > 0 && grid.count > 0)
                text: (root.page.loadingMore ?? false) ? qsTr("Loading more…") : (root.page.error ?? "")
                font: Theme.fontUiSmall
                color: (root.page.loadingMore ?? false) ? Theme.textMuted : Theme.statusError
            }
        }
    }
}
