import QtQuick

// The scrollbar of a page's grid or list: at the window's edge, not the view's, so it is
// parented to the view's parent. It must then follow the view's visibility itself, since
// two views can share a place with one hidden.
ScrollBar {
    required property Flickable view

    parent: view.parent
    x: (parent?.width ?? 0) - 16
    y: view.y
    height: view.height - 32
    visible: view.visible && size < 1
}
