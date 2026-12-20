import QtQuick

// One of the design's 16 px icons, recoloured by the "icon" image provider.
Image {
    id: root

    property string name
    property color color: Theme.textSecondary
    property int size: 16

    width: size
    height: size
    sourceSize: Qt.size(size * Screen.devicePixelRatio, size * Screen.devicePixelRatio)
    source: name.length > 0 ? "image://icon/" + name + "/" + root.color.toString().slice(1) : ""
    fillMode: Image.PreserveAspectFit
    smooth: true
}
