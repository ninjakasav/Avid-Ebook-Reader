pragma Singleton
import QtQuick

// The tokens every component uses: the design's (DesignTokens.qml, generated) with the
// colours of the chosen appearance mode and accent (avid/ui/appearance.py). Changing
// them in Settings recolours the whole window at once. Without the app (the gallery
// tools, qmllint) it is the design's Dark palette.
DesignTokens {
    id: theme

    readonly property DesignTokens design: DesignTokens {}
    readonly property var colors: Backend.app ? Backend.app.appearance.colors : ({})
    readonly property bool light: Backend.app ? Backend.app.appearance.resolvedMode === "light" : false

    // Text and icons on an accent fill (primary buttons, a switched-on knob, selections).
    readonly property color onAccent: theme.colors.onAccent ?? theme.design.bgWindow

    bgWindow: theme.colors.bgWindow ?? theme.design.bgWindow
    bgSurface: theme.colors.bgSurface ?? theme.design.bgSurface
    bgSurfaceHover: theme.colors.bgSurfaceHover ?? theme.design.bgSurfaceHover
    bgTrack: theme.colors.bgTrack ?? theme.design.bgTrack
    borderDefault: theme.colors.borderDefault ?? theme.design.borderDefault
    borderStrong: theme.colors.borderStrong ?? theme.design.borderStrong
    borderSubtle: theme.colors.borderSubtle ?? theme.design.borderSubtle
    borderMarker: theme.colors.borderMarker ?? theme.design.borderMarker
    textPrimary: theme.colors.textPrimary ?? theme.design.textPrimary
    textSecondary: theme.colors.textSecondary ?? theme.design.textSecondary
    textLabel: theme.colors.textLabel ?? theme.design.textLabel
    textMuted: theme.colors.textMuted ?? theme.design.textMuted
    scrollbarTrack: theme.colors.scrollbarTrack ?? theme.design.scrollbarTrack
    scrollbarThumb: theme.colors.scrollbarThumb ?? theme.design.scrollbarThumb
    statusError: theme.colors.statusError ?? theme.design.statusError
    statusSuccess: theme.colors.statusSuccess ?? theme.design.statusSuccess
    accent: theme.colors.accent ?? theme.design.accent
}
