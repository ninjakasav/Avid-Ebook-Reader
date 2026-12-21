import QtQuick
import QtWebChannel
import QtWebEngine

// The page that shows EPUB, MOBI, AZW3, FB2 and CBZ books (avid/web/reader.html, on
// foliate-js). It may load only avid://app; RequestGuard in avid/ui/web.py blocks
// every request to anywhere else, and the page's content security policy refuses
// a book's own scripts.
WebEngineView {
    id: view

    required property var reader

    objectName: "readerWebView"
    url: "avid://app/web/reader.html"
    backgroundColor: Theme.bgWindow
    webChannel: channel
    zoomFactor: 1

    settings.javascriptEnabled: true
    settings.javascriptCanOpenWindows: false
    settings.javascriptCanAccessClipboard: false
    settings.javascriptCanPaste: false
    settings.localContentCanAccessRemoteUrls: false
    settings.localContentCanAccessFileUrls: false
    settings.localStorageEnabled: false
    settings.pluginsEnabled: false
    settings.pdfViewerEnabled: false
    settings.webGLEnabled: false
    settings.errorPageEnabled: false
    settings.navigateOnDropEnabled: false
    settings.screenCaptureEnabled: false
    settings.allowRunningInsecureContent: false
    settings.autoLoadIconsForPage: false
    settings.dnsPrefetchEnabled: false
    settings.hyperlinkAuditingEnabled: false
    settings.unknownUrlSchemePolicy: WebEngineSettings.DisallowUnknownUrlSchemes
    settings.focusOnNavigationEnabled: true

    // Only the reader page itself may load here; books' links go through the bridge.
    // New windows are never opened: the request is ignored by not handling it.
    // Book sections are blob: frames inside it.
    onNavigationRequested: (request) => {
        const url = request.url.toString()
        const allowed = request.isMainFrame ? url.startsWith("avid://app/web/reader.html")
                                            : url.startsWith("blob:") || url.startsWith("about:")
        if (!allowed)
            request.reject()
    }
    onLoadingChanged: (info) => {
        if (info.status === WebEngineLoadingInfo.LoadSucceededStatus)
            forceActiveFocus()
    }
    onContextMenuRequested: (request) => request.accepted = true
    onFileDialogRequested: (request) => request.accepted = true
    onPermissionRequested: (permission) => permission.deny()
    onJavaScriptDialogRequested: (request) => {
        request.accepted = true
        request.dialogReject()
    }
    onJavaScriptConsoleMessage: (level, message, lineNumber, sourceID) => {
        // Chromium reports a ResizeObserver that settles over two frames as an error;
        // paginating does that on every resize, and nothing is wrong.
        if (level === WebEngineView.ErrorMessageLevel && !message.startsWith("ResizeObserver loop"))
            console.debug("reader page error:", message, sourceID + ":" + lineNumber)
    }
    onRenderProcessTerminated: (status, exitCode) => {
        if (status !== WebEngineView.NormalTerminationStatus)
            view.reload()
    }

    WebChannel {
        id: channel

        Component.onCompleted: registerObject("bridge", view.reader.channel)
    }

    Component.onDestruction: reader.pageUnloaded()
}
