pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Dialogs

Window {
    id: appWindow

    required property string startPage   // "library" | "gallery"
    property string page: startPage
    property bool sidebarCollapsed: Backend.app.setting("sidebar.collapsed", "false") === "true"
    property bool useSystemTitleBar: Backend.app.setting("window.systemTitleBar", "false") === "true"

    readonly property bool frameless: !useSystemTitleBar
    readonly property bool edgeToEdge: visibility === Window.Maximized || visibility === Window.FullScreen

    width: 1440
    height: 944
    minimumWidth: 960
    minimumHeight: 600
    visible: true
    title: page === "gallery" ? qsTr("Components — Avid")
                              : qsTr("%1 — Avid").arg(Backend.app.reader.active ? Backend.app.reader.title
                                                       : Backend.app.catalogs.active ? (Backend.app.catalogs.page.catalogName ?? "")
                                                       : (Backend.app.current.title ?? qsTr("Library")))

    onSidebarCollapsedChanged: Backend.app.setSetting("sidebar.collapsed", sidebarCollapsed ? "true" : "false")
    onUseSystemTitleBarChanged: Backend.app.setSetting("window.systemTitleBar", useSystemTitleBar ? "true" : "false")
    color: Theme.bgWindow
    flags: frameless ? (Qt.Window | Qt.FramelessWindowHint) : Qt.Window

    TitleBar {
        id: titleBar

        window: appWindow
        visible: appWindow.frameless
        width: parent.width
        height: visible ? Theme.titleBarHeight : 0
    }

    Item {
        id: body

        anchors.top: titleBar.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom

        Item {
            id: sidebarHost

            objectName: "sidebarHost"
            visible: !Backend.app.reader.active

            width: appWindow.sidebarCollapsed ? Theme.railWidth : Theme.sidebarWidth
            height: parent.height
            clip: true

            Behavior on width {
                NumberAnimation { duration: Theme.animationDuration; easing.type: Easing.OutCubic }
            }

            Sidebar {
                width: Theme.sidebarWidth
                height: parent.height
                opacity: appWindow.sidebarCollapsed ? 0 : 1
                visible: opacity > 0
                onCollapseRequested: appWindow.sidebarCollapsed = true
                onAddLibraryRequested: addLibraryDialog.open()
                onRemoveLibraryRequested: (libraryId, name) => appWindow.confirmRemove(libraryId, name)
                onAddCatalogRequested: addCatalogDialog.open()
                onSignInRequested: (catalogId) => appWindow.signIn(catalogId)
                onSettingsRequested: settingsDialog.open()

                Behavior on opacity {
                    NumberAnimation { duration: Theme.animationDuration }
                }
            }

            SidebarRail {
                width: Theme.railWidth
                height: parent.height
                opacity: appWindow.sidebarCollapsed ? 1 : 0
                visible: opacity > 0
                onExpandRequested: appWindow.sidebarCollapsed = false
                onSettingsRequested: settingsDialog.open()

                Behavior on opacity {
                    NumberAnimation { duration: Theme.animationDuration }
                }
            }
        }

        Loader {
            anchors.left: sidebarHost.right
            anchors.right: parent.right
            height: parent.height
            visible: !Backend.app.reader.active
            sourceComponent: appWindow.page === "gallery" ? galleryPage
                           : Backend.app.catalogs.active ? catalogPage : libraryPage
        }

        Loader {
            anchors.fill: parent
            active: Backend.app.reader.active
            z: 10
            sourceComponent: ReaderView {
                onFullScreenRequested: appWindow.visibility === Window.FullScreen
                    ? appWindow.showNormal() : appWindow.showFullScreen()
            }
        }
    }

    Component {
        id: libraryPage

        Loader {
            sourceComponent: Backend.app.libraries.count > 0 ? libraryView : noLibraries
        }
    }

    Component {
        id: noLibraries

        LibraryPlaceholder {
            onAddLibraryRequested: addLibraryDialog.open()
        }
    }

    Component {
        id: libraryView

        LibraryView {
            onRemoveRequested: (libraryId, name) => appWindow.confirmRemove(libraryId, name)
            onLocateRequested: (libraryId) => {
                locateDialog.libraryId = libraryId
                locateDialog.open()
            }
            onShowFilesRequested: (libraryId) => {
                unreadableDialog.files = Backend.app.unreadableFiles(libraryId)
                unreadableDialog.open()
            }
            onBrowseCatalogsRequested: appWindow.browseCatalogs()
        }
    }

    Component {
        id: catalogPage

        CatalogView {
            onSignInRequested: (catalogId) => appWindow.signIn(catalogId)
        }
    }

    // The first catalog, or adding one when there is none yet.
    function browseCatalogs() {
        const catalogs = Backend.app.catalogs
        if (catalogs.catalogs.count > 0)
            catalogs.selectCatalog(catalogs.catalogs.get(0).catalogId)
        else
            addCatalogDialog.open()
    }

    function signIn(catalogId: int) {
        const rows = Backend.app.catalogs.catalogs
        for (let i = 0; i < rows.count; ++i) {
            const row = rows.get(i)
            if (row.catalogId === catalogId) {
                signInDialog.catalogId = catalogId
                signInDialog.catalogName = row.name
                signInDialog.username = row.username
                signInDialog.open()
                return
            }
        }
    }

    function confirmRemove(libraryId: int, name: string) {
        removeDialog.libraryId = libraryId
        removeDialog.libraryName = name
        removeDialog.open()
    }

    AddLibraryDialog {
        id: addLibraryDialog

        objectName: "addLibraryDialog"
    }

    AddCatalogDialog {
        id: addCatalogDialog

        objectName: "addCatalogDialog"
    }

    SignInDialog {
        id: signInDialog

        objectName: "signInDialog"
    }

    RemoveLibraryDialog {
        id: removeDialog
    }

    UnreadableFilesDialog {
        id: unreadableDialog
    }

    FolderDialog {
        id: locateDialog

        property int libraryId: -1

        title: qsTr("Locate the library's folder")
        onAccepted: Backend.app.relocateLibrary(libraryId, selectedFolder.toString())
    }

    Component {
        id: galleryPage

        Gallery {}
    }

    // 1 px window border from the design, hidden when the window fills the screen.
    Rectangle {
        anchors.fill: parent
        visible: appWindow.frameless && !appWindow.edgeToEdge
        color: "transparent"
        border.width: 1
        border.color: Theme.borderStrong
        z: 999
    }

    ResizeHandles {
        window: appWindow
        enabled: appWindow.frameless && !appWindow.edgeToEdge
        visible: enabled
    }

    SettingsDialog {
        id: settingsDialog

        useSystemTitleBar: appWindow.useSystemTitleBar
        onSystemTitleBarToggled: (on) => appWindow.useSystemTitleBar = on
    }

    Shortcut {
        sequence: "Ctrl+,"
        enabled: !Backend.app.reader.active
        onActivated: settingsDialog.open()
    }

    Shortcut {
        sequence: "Ctrl+Shift+G"
        onActivated: appWindow.page = appWindow.page === "gallery" ? "library" : "gallery"
    }

    Shortcut {
        sequence: "Ctrl+\\"
        onActivated: appWindow.sidebarCollapsed = !appWindow.sidebarCollapsed
    }

    Shortcut {
        sequences: [StandardKey.FullScreen]
        enabled: !Backend.app.reader.active   // the reader has its own; two would cancel out
        onActivated: appWindow.visibility === Window.FullScreen ? appWindow.showNormal() : appWindow.showFullScreen()
    }
}
