pragma ComponentBehavior: Bound

import QtQuick

Window {
    id: appWindow

    required property string startPage   // "library" | "gallery"
    property string page: startPage
    property bool sidebarCollapsed: false
    property bool useSystemTitleBar: false

    readonly property bool frameless: !useSystemTitleBar
    readonly property bool edgeToEdge: visibility === Window.Maximized || visibility === Window.FullScreen

    width: 1440
    height: 944
    minimumWidth: 960
    minimumHeight: 600
    visible: true
    title: page === "gallery" ? qsTr("Components — Avid") : qsTr("Library — Avid")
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

                Behavior on opacity {
                    NumberAnimation { duration: Theme.animationDuration }
                }
            }
        }

        Loader {
            anchors.left: sidebarHost.right
            anchors.right: parent.right
            height: parent.height
            sourceComponent: appWindow.page === "gallery" ? galleryPage : libraryPage
        }
    }

    Component {
        id: libraryPage

        LibraryPlaceholder {}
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
        onActivated: appWindow.visibility === Window.FullScreen ? appWindow.showNormal() : appWindow.showFullScreen()
    }
}
