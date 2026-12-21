pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts

// Every base component in every variant: the QML side of the design file's
// Components page. Open with --gallery or Ctrl+Shift+G.
Item {
    id: root

    readonly property var iconNames: ["plus", "refresh", "panel-collapse", "panel-expand", "bookmark", "bookmark-filled", "library", "minimize", "maximize", "close", "search", "palette", "fonts", "chevron-left", "chevron-right", "chevron-down", "folder", "catalog", "warning", "download", "check", "lock", "settings", "notes"]

    component SectionTitle: Text {
        Layout.topMargin: Theme.space8
        font: Theme.fontUiOverline
        color: Theme.textLabel
        renderType: Text.NativeRendering
    }

    component Caption: Text {
        font: Theme.fontUiCaption
        color: Theme.textMuted
        renderType: Text.NativeRendering
    }

    Flickable {
        id: flick

        anchors.fill: parent
        contentWidth: width
        contentHeight: column.implicitHeight + 2 * Theme.space10
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        ScrollBar.vertical: ScrollBar {
            x: flick.width - width - 12
        }

        ColumnLayout {
            id: column

            x: Theme.space10
            y: 36
            width: flick.width - 2 * Theme.space10
            spacing: Theme.space3

            Text {
                text: qsTr("Components")
                font: Theme.fontUiDisplay
                color: Theme.textPrimary
                renderType: Text.NativeRendering
            }

            Text {
                text: qsTr("Base controls from the design file, in every variant.")
                font: Theme.fontUiSmall
                color: Theme.textMuted
                renderType: Text.NativeRendering
            }

            SectionTitle { text: qsTr("BUTTON") }

            GridLayout {
                columns: 4
                columnSpacing: Theme.space5
                rowSpacing: Theme.space4

                Caption { text: "" }
                Caption { text: "Primary" }
                Caption { text: "Secondary" }
                Caption { text: "Ghost" }

                Caption { text: "Regular" }
                Button { kind: "primary"; text: "Button" }
                Button { kind: "secondary"; text: "Button" }
                Button { kind: "ghost"; text: "Button" }

                Caption { text: "Small" }
                Button { kind: "primary"; size: "small"; text: "Button" }
                Button { kind: "secondary"; size: "small"; text: "Button" }
                Button { kind: "ghost"; size: "small"; text: "Button" }

                Caption { text: "With icon" }
                Button { kind: "primary"; text: "Open folder"; iconName: "folder" }
                Button { kind: "secondary"; text: "Rescan"; iconName: "refresh" }
                Button { kind: "secondary"; size: "small"; text: "Download"; iconName: "download" }

                Caption { text: "Disabled" }
                Button { kind: "primary"; text: "Button"; enabled: false }
                Button { kind: "secondary"; text: "Button"; enabled: false }
                Button { kind: "ghost"; text: "Button"; enabled: false }
            }

            SectionTitle { text: qsTr("ICON BUTTON") }

            Row {
                spacing: Theme.space5

                IconButton { size: 28; iconName: "refresh" }
                IconButton { size: 28; iconName: "refresh"; forceHover: true }
                IconButton { size: 24; iconName: "minimize" }
                IconButton { size: 24; iconName: "close"; forceHover: true }
                IconButton { size: 32; iconName: "chevron-left" }
                IconButton { size: 28; iconName: "library"; active: true }
            }

            SectionTitle { text: qsTr("TEXT FIELD") }

            GridLayout {
                columns: 2
                columnSpacing: Theme.space5
                rowSpacing: Theme.space3

                TextField { text: "Value" }
                Caption { text: "Default" }
                TextField { placeholderText: "Value" }
                Caption { text: "Placeholder" }
                TextField { text: "Value"; showFocus: true }
                Caption { text: "Focus" }
                TextField { text: "Value"; error: true }
                Caption { text: "Error" }
                TextField { placeholderText: "Search Standard Ebooks"; iconName: "search" }
                Caption { text: "Leading icon" }
                TextField { text: "~/Comics"; iconName: "folder"; enabled: false }
                Caption { text: "Disabled" }
            }

            SectionTitle { text: qsTr("SELECT") }

            Row {
                spacing: Theme.space5

                Select { label: "Save to"; model: ["Books", "Comics", "NAS · Calibre"] }
                Select { label: "Sort"; width: 180; model: ["Popular", "Newest", "Title", "Author"] }
            }

            SectionTitle { text: qsTr("SWITCH") }

            Row {
                spacing: Theme.space8

                Switch { checked: true }
                Switch { checked: false }
                Switch { checked: true; text: "Use subfolders as shelves" }
                Switch { checked: false; text: "Watch the folder for changes" }
            }

            SectionTitle { text: qsTr("BANNER") }

            Banner {
                Layout.fillWidth: true
                Layout.maximumWidth: 1080
                kind: "warning"
                title: "This library's folder can't be reached"
                body: "/mnt/nas/books is offline. Books stay listed and your reading progress is kept; they open again when the folder is back."
                actionText: "Locate folder…"
                secondaryText: "Remove library"
            }

            Banner {
                Layout.fillWidth: true
                Layout.maximumWidth: 1080
                kind: "error"
                title: "3 files couldn't be read"
                body: "Damaged or DRM-protected files are skipped. They stay in the folder."
                actionText: "Show files"
            }

            Banner {
                Layout.fillWidth: true
                Layout.maximumWidth: 1080
                kind: "info"
                title: "Signed out of Home server"
                body: "The server rejected the saved password."
                actionText: "Sign in…"
                secondaryText: "Not now"
            }

            SectionTitle { text: qsTr("SIDEBAR SECTION HEADER") }

            SectionHeader { label: "LIBRARIES" }

            SectionTitle { text: qsTr("DIALOG") }

            Button {
                text: "Open sample dialog"
                onClicked: sampleDialog.open()
            }

            SectionTitle { text: qsTr("ICONS") }

            Flow {
                Layout.fillWidth: true
                spacing: Theme.space4

                Repeater {
                    model: root.iconNames

                    Column {
                        required property string modelData

                        width: 96
                        spacing: Theme.space2

                        Icon {
                            anchors.horizontalCenter: parent.horizontalCenter
                            name: parent.modelData
                        }

                        Caption {
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            text: parent.modelData
                        }
                    }
                }
            }

            SectionTitle { text: qsTr("TYPE") }

            Repeater {
                model: [
                    { name: "UI/Display", font: Theme.fontUiDisplay },
                    { name: "UI/Heading", font: Theme.fontUiHeading },
                    { name: "UI/Body strong", font: Theme.fontUiBodyStrong },
                    { name: "UI/Body", font: Theme.fontUiBody },
                    { name: "UI/Small", font: Theme.fontUiSmall },
                    { name: "UI/Caption", font: Theme.fontUiCaption },
                    { name: "UI/Overline", font: Theme.fontUiOverline },
                    { name: "Reading/Body", font: Theme.fontReadingBody },
                    { name: "Cover/Title", font: Theme.fontCoverTitle }
                ]

                RowLayout {
                    required property var modelData

                    spacing: Theme.space5

                    Caption {
                        Layout.preferredWidth: 120
                        text: parent.modelData.name
                    }

                    Text {
                        text: parent.modelData.name.startsWith("UI/Overline") ? "CONTINUE READING" : "The quick brown fox jumps over the lazy dog"
                        font: parent.modelData.font
                        color: Theme.textPrimary
                        renderType: Text.NativeRendering
                    }
                }
            }
        }
    }

    Dialog {
        id: sampleDialog

        objectName: "sampleDialog"

        title: "Add library"
        note: "A library is one folder. Avid indexes the books in it and in its subfolders. Files are never moved, renamed or changed."

        Text {
            text: "Folder"
            font: Theme.fontUiSmall
            color: Theme.textSecondary
            renderType: Text.NativeRendering
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: -Theme.space3
            spacing: Theme.space2

            TextField {
                Layout.fillWidth: true
                text: "~/Comics"
                iconName: "folder"
            }

            Button { text: "Browse…" }
        }

        Switch {
            checked: true
            text: "Use subfolders as shelves"
        }

        actions: [
            Button { kind: "ghost"; text: "Cancel"; onClicked: sampleDialog.reject() },
            Button { kind: "primary"; text: "Add library"; onClicked: sampleDialog.accept() }
        ]
    }
}
