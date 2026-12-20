import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import QtQuick.Templates as T

// Modal dialog from the design (frames 07 and 10): heading, note, content,
// and a footer of actions right-aligned under a divider.
T.Dialog {
    id: control

    property string note: ""
    default property alias content: body.data
    property alias actions: actionRow.data

    parent: T.Overlay.overlay
    anchors.centerIn: parent
    width: 520
    implicitHeight: Math.max(implicitBackgroundHeight + topInset + bottomInset,
                             contentHeight + topPadding + bottomPadding
                             + (implicitHeaderHeight > 0 ? implicitHeaderHeight + spacing : 0)
                             + (implicitFooterHeight > 0 ? implicitFooterHeight + spacing : 0))
    modal: true
    focus: true
    padding: Theme.space6
    topPadding: Theme.space4
    bottomPadding: Theme.space6
    closePolicy: T.Popup.CloseOnEscape

    T.Overlay.modal: Scrim {}

    header: ColumnLayout {
        spacing: Theme.space1

        Text {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space6
            Layout.leftMargin: Theme.space6
            Layout.rightMargin: Theme.space6
            text: control.title
            font: Theme.fontUiHeading
            color: Theme.textPrimary
            renderType: Text.NativeRendering
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: Theme.space6
            Layout.rightMargin: Theme.space6
            visible: control.note.length > 0
            text: control.note
            font: Theme.fontUiNote
            lineHeightMode: Text.FixedHeight
            lineHeight: Math.round(Theme.fontUiNote.pixelSize * Theme.fontUiNoteLineHeight)
            color: Theme.textSecondary
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
        }
    }

    contentItem: ColumnLayout {
        id: body

        spacing: Theme.space4
    }

    footer: Item {
        implicitHeight: 72

        Rectangle {
            width: parent.width
            height: 1
            color: Theme.borderDefault
        }

        Row {
            id: actionRow

            anchors.right: parent.right
            anchors.rightMargin: Theme.space6
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: 0.5
            spacing: Theme.space2
        }
    }

    background: Item {
        RectangularShadow {
            anchors.fill: frame
            offset.y: 16
            blur: 48
            radius: frame.radius
            color: "#80000000"
        }

        Rectangle {
            id: frame

            anchors.fill: parent
            radius: Theme.radiusMedium
            color: Theme.bgSurface
            border.width: 1
            border.color: Theme.borderStrong
        }
    }

    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.animationDuration }
    }

    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.animationDuration }
    }
}
