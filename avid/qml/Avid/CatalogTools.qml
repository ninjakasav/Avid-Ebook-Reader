pragma ComponentBehavior: Bound

import QtQuick

// The controls beside a catalog's title: the feed's facets, where downloads go, and search.
Row {
    id: root

    readonly property var catalogs: Backend.app.catalogs
    readonly property var downloads: Backend.app.downloads
    readonly property var page: catalogs.page
    readonly property var facetGroups: page.facetGroups ?? []
    readonly property bool canSearch: page.canSearch ?? false

    function focusSearch() {
        searchField.forceActiveFocus()
        searchField.selectAll()
    }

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

    // Where downloaded books go (frame 12); remembered between catalogs.
    Select {
        objectName: "saveToSelect"
        width: 200
        visible: root.page.kind === "acquisition" || root.catalogs.shelf.count > 0
        label: qsTr("Save to")
        model: root.downloads.libraryChoices
        textRole: "text"
        valueRole: "value"
        currentIndex: count > 0 ? Math.max(0, indexOfValue(root.downloads.libraryId)) : -1
        onActivated: root.downloads.setLibrary(currentValue)
    }

    SearchField {
        id: searchField

        objectName: "catalogSearch"
        width: root.facetGroups.length > 0 ? 240 : 320
        visible: root.canSearch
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
