import QtQuick
import QtQuick.Effects
import QtQuick.Templates as T

// Context menu in the app's surface style.
T.Menu {
    id: control

    implicitWidth: 200
    implicitHeight: contentItem.implicitHeight + topPadding + bottomPadding
    padding: Theme.space1
    margins: 0
    overlap: 1

    delegate: MenuItem {}

    contentItem: ListView {
        implicitHeight: contentHeight
        model: control.contentModel
        interactive: false
        clip: true
        currentIndex: control.currentIndex
    }

    background: Item {
        implicitWidth: 200

        RectangularShadow {
            anchors.fill: bg
            radius: bg.radius
            blur: 24
            offset.y: 6
            color: "#66000000"
        }

        Rectangle {
            id: bg

            anchors.fill: parent
            radius: Theme.radiusMedium
            color: Theme.bgSurface
            border.width: 1
            border.color: Theme.borderStrong
        }
    }
}
