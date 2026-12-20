pragma ComponentBehavior: Bound

import QtQuick

// Edge and corner handles for the frameless window. They start the
// compositor's own resize, so this works on Wayland and X11.
Item {
    id: root

    required property Window window
    property int grip: 6

    anchors.fill: parent
    z: 1000

    component Handle: MouseArea {
        required property int edges

        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        onPressed: root.window.startSystemResize(edges)
    }

    Handle { edges: Qt.LeftEdge; cursorShape: Qt.SizeHorCursor; x: 0; y: root.grip; width: root.grip; height: root.height - 2 * root.grip }
    Handle { edges: Qt.RightEdge; cursorShape: Qt.SizeHorCursor; x: root.width - root.grip; y: root.grip; width: root.grip; height: root.height - 2 * root.grip }
    Handle { edges: Qt.TopEdge; cursorShape: Qt.SizeVerCursor; x: root.grip; y: 0; width: root.width - 2 * root.grip; height: root.grip }
    Handle { edges: Qt.BottomEdge; cursorShape: Qt.SizeVerCursor; x: root.grip; y: root.height - root.grip; width: root.width - 2 * root.grip; height: root.grip }
    Handle { edges: Qt.LeftEdge | Qt.TopEdge; cursorShape: Qt.SizeFDiagCursor; x: 0; y: 0; width: root.grip; height: root.grip }
    Handle { edges: Qt.RightEdge | Qt.BottomEdge; cursorShape: Qt.SizeFDiagCursor; x: root.width - root.grip; y: root.height - root.grip; width: root.grip; height: root.grip }
    Handle { edges: Qt.RightEdge | Qt.TopEdge; cursorShape: Qt.SizeBDiagCursor; x: root.width - root.grip; y: 0; width: root.grip; height: root.grip }
    Handle { edges: Qt.LeftEdge | Qt.BottomEdge; cursorShape: Qt.SizeBDiagCursor; x: 0; y: root.height - root.grip; width: root.grip; height: root.grip }
}
