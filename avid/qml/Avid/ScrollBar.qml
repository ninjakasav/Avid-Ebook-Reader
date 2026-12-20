import QtQuick
import QtQuick.Templates as T

// The design's 4 px scroll bar: a track with a rounded thumb.
T.ScrollBar {
    id: control

    implicitWidth: orientation === Qt.Vertical ? 4 + leftPadding + rightPadding : 100
    implicitHeight: orientation === Qt.Horizontal ? 4 + topPadding + bottomPadding : 100
    padding: 0
    minimumSize: 0.08
    visible: policy !== T.ScrollBar.AlwaysOff && size < 1

    contentItem: Rectangle {
        radius: 2
        color: control.pressed ? Theme.borderMarker : Theme.scrollbarThumb
    }

    background: Rectangle {
        radius: 2
        color: Theme.scrollbarTrack
    }
}
