import QtQuick
import QtQuick.Shapes

// The small filled triangle of tree rows: pointing down when open, right when closed.
Item {
    id: root

    property bool open: false
    property color color: Theme.textSecondary

    signal clicked

    // Positions inside a 28 px row, from the design: open 7×4.5 at (12, 11),
    // closed 4.5×8 at (13, 10).
    x: open ? 12 : 13
    y: open ? 11 : 10
    width: open ? 7 : 4.5
    height: open ? 4.5 : 8

    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            fillColor: root.color
            strokeColor: "transparent"
            startX: 0; startY: 0
            PathLine { x: root.open ? 7 : 4.5; y: root.open ? 0 : 4 }
            PathLine { x: root.open ? 3.5 : 0; y: root.open ? 4.5 : 8 }
            PathLine { x: 0; y: 0 }
        }
    }

    MouseArea {
        anchors.fill: parent
        anchors.margins: -6
        onClicked: root.clicked()
    }
}
