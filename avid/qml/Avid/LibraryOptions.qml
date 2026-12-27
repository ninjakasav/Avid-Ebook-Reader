import QtQuick

// How a library's books are listed and its shelves made, and which format its books
// open in. Each choice is saved with the library.
Row {
    id: root

    required property var library   // the current library's row
    readonly property var libraries: Backend.app.libraries

    component Option: Select {
        property string chosen

        textRole: "text"
        valueRole: "value"
        currentIndex: count > 0 ? indexOfValue(chosen) : -1
    }

    spacing: Theme.space2

    Option {
        objectName: "groupSelect"
        width: 164
        label: qsTr("Group")
        model: root.libraries.groupChoices
        chosen: root.library.groupBy ?? "none"
        onActivated: root.libraries.setGroupBy(root.library.libraryId, currentValue)
    }

    Option {
        objectName: "sortSelect"
        width: 148
        label: qsTr("Sort")
        model: root.libraries.sortChoices
        chosen: root.library.sortBy ?? "title"
        onActivated: root.libraries.setSortBy(root.library.libraryId, currentValue)
    }

    Option {
        objectName: "shelvesSelect"
        width: 164
        label: qsTr("Shelves")
        model: root.libraries.shelfSourceChoices
        chosen: root.library.shelfSource ?? "folders"
        onActivated: root.libraries.setShelfSource(root.library.libraryId, currentValue)
    }

    Option {
        objectName: "formatSelect"
        width: 148
        label: qsTr("Open as")
        model: root.libraries.formatChoices
        chosen: root.library.preferredFormat ?? "epub"
        onActivated: root.libraries.setPreferredFormat(root.library.libraryId, currentValue)
    }
}
