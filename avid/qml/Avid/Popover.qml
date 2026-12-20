import QtQuick
import QtQuick.Effects
import QtQuick.Controls
import QtQuick.Templates as T

// A floating panel in the menu surface style, opened under (or over) a button.
T.Popup {
    id: control

    property string title: ""

    // The button that opened it. A press on that button closes the popover (as a press
    // outside), and the click that follows must not open it again.
    property Item opener: null
    property double closedAt: 0

    // Open against `item`, or close if it is already open from that item.
    function toggleAt(item: Item, edge: string, above: bool) {
        if (opened || (opener === item && Date.now() - closedAt < 300)) {
            close()
            return
        }
        openAt(item, edge, above)
    }

    // Where openAt last placed it, so it can be placed again when its size changes.
    property string edge: "left"
    property bool above: false

    // Open against `item`: below it, or above it when `above` is true, with its `edge`
    // ("left", "right" or "center") lined up with the item's.
    function openAt(item: Item, edge: string, above: bool) {
        opener = item
        control.edge = edge
        control.above = above
        place()
        open()
    }

    // The content (a list, say) may only know its height after the popover has opened,
    // so this runs again whenever the size changes. It keeps the popover in the window.
    function place() {
        if (!opener)
            return
        const host = parent ?? Overlay.overlay
        const p = opener.mapToItem(host, 0, 0)
        const w = width
        const h = height
        let x = edge === "right" ? p.x + opener.width - w
              : edge === "center" ? p.x + (opener.width - w) / 2 : p.x
        x = Math.max(Theme.space2, Math.min(x, host.width - w - Theme.space2))
        let y = above ? p.y - h - Theme.space2 : p.y + opener.height + Theme.space2
        y = Math.max(Theme.space2, Math.min(y, host.height - h - Theme.space2))
        control.x = x
        control.y = y
    }

    onHeightChanged: if (visible) place()
    onWidthChanged: if (visible) place()

    parent: Overlay.overlay
    implicitWidth: 300
    implicitHeight: implicitContentHeight + topPadding + bottomPadding
    padding: Theme.space4
    topPadding: title.length > 0 ? Theme.space4 + 28 : Theme.space4
    modal: false
    focus: true
    // Not CloseOnPressOutsideParent: the parent is the window-wide overlay, so no press
    // would ever be outside it.
    closePolicy: T.Popup.CloseOnEscape | T.Popup.CloseOnPressOutside

    onClosed: closedAt = Date.now()

    background: Item {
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

        Text {
            x: Theme.space4
            y: Theme.space4
            visible: control.title.length > 0
            text: control.title
            font: Theme.fontUiOverline
            color: Theme.textLabel
            renderType: Text.NativeRendering
        }
    }
}
