import QtQuick

// A feed's book, on the front page's shelf or in the grid: a card whose data comes from
// the model and whose actions go to the catalogs and downloads.
CatalogBookCard {
    id: root

    readonly property var catalogs: Backend.app.catalogs
    readonly property var downloads: Backend.app.downloads

    required property string pubId
    required property string pageUrl
    required title
    required authors
    required coverSource
    required paletteIndex
    required action
    required formatText
    required downloadState
    required downloadFraction

    signal refused(string problem)   // why the download couldn't be queued

    function report(problem: string) {
        if (problem.length > 0)
            refused(problem)
    }

    onDownloadClicked: report(catalogs.download(pubId))
    onDownloadAgainClicked: report(catalogs.downloadAgain(pubId))
    onPurchaseClicked: catalogs.openExternal(pageUrl)
    onCancelClicked: downloads.cancelEntry(catalogs.currentCatalogId, pubId)
    onRetryClicked: downloads.retryEntry(catalogs.currentCatalogId, pubId)
}
