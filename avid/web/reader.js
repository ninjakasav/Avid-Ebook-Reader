// Host page for EPUB, MOBI/AZW3, FB2 and CBZ books, on foliate-js.
//
// Python drives the page through the web channel object `bridge` (ReaderBridge in
// avid/ui/reader/page.py): it emits `command(name, json)`, which `commands` below carries
// out, and the page answers through the bridge's slots with send() (state.js).
//
//   state.js        what the modules share, and send()
//   styles.js       book styles, layouts, running heads
//   moves.js        page turns and jumps
//   annotations.js  selection, highlights, notes
//   input.js        keys and the wheel
//   session.js      the open book: opening, position, search

import { clearSelection, drawAll, flash, setAnnotations, styleHighlights } from './annotations.js'
import { watchInput } from './input.js'
import { jump, turn } from './moves.js'
import { afterOpen, locateHighlights, onRelocate, open, placeHighlights, resolveXPointer, search } from './session.js'
import { $, fail, state } from './state.js'
import { applyLayout, applyStyles, applyTheme, LAYOUTS, updateGap } from './styles.js'

export const commands = {
    open,
    layout: ({ mode }) => {
        if (!LAYOUTS[mode]) return
        state.layout = mode
        applyLayout()
    },
    theme: theme => {
        state.theme = theme
        applyTheme()
        styleHighlights()
        drawAll()
    },
    font: font => {
        const width = state.font.width
        state.font = { ...state.font, ...font }
        if (state.font.width !== width) applyLayout()
        else applyStyles()
    },
    keys: ({ items }) => { state.keys = new Set(items) },
    annotations: ({ items }) => setAnnotations(items),
    clearSelection,
    bookmarks: ({ items }) => {
        state.bookmarks = items ?? []
        if (state.view?.lastLocation) onRelocate({ detail: state.view.lastLocation })
    },
    next: afterOpen(() => turn(() => state.view?.next())),
    prev: afterOpen(() => turn(() => state.view?.prev())),
    goTo: afterOpen(async ({ target, flash: mark }) => {
        const there = await jump(() => state.view?.goTo(target))
        if (there && mark) await flash(target)
    }),
    goToFraction: afterOpen(({ fraction }) =>
        jump(() => state.view?.goToFraction(Math.min(Math.max(fraction, 0), 1)))),
    goToPage: afterOpen(({ page }) => jump(() => {
        const pages = state.location?.pages
        if (!pages) return
        const n = Math.min(Math.max(Math.round(page), 1), pages)
        return state.view?.goToFraction((n - 1) / pages + 0.5 / pages)
    })),
    search,
    resolveXPointer: afterOpen(resolveXPointer),
    placeHighlights: afterOpen(placeHighlights),
    locateHighlights: afterOpen(locateHighlights),
    clearSearch: () => {
        state.searching = null
        state.view?.clearSearch()
    },
    focus: () => state.view?.renderer?.focusView?.(),
}

const onCommand = (name, payload) => {
    const command = commands[name]
    if (!command) { console.warn(`unknown command ${name}`); return }
    let args = {}
    try { args = payload ? JSON.parse(payload) : {} } catch (e) { console.error(e) }
    Promise.resolve(command(args)).catch(e => console.error(`${name} failed`, e))
}

// -- start -----------------------------------------------------------------------------

watchInput(document)
$('prev').addEventListener('click', () => turn(() => state.view?.goLeft()))
$('next').addEventListener('click', () => turn(() => state.view?.goRight()))
new ResizeObserver(() => updateGap()).observe($('book'))

// Qt puts both of these in the page: qt itself, and QWebChannel from qwebchannel.js.
const { qt, QWebChannel } = /** @type {any} */ (window)
if (!qt || !QWebChannel) {
    fail('The reader could not reach Avid (no web channel).')
} else {
    new QWebChannel(qt.webChannelTransport, channel => {
        state.bridge = channel.objects.bridge
        state.bridge.command.connect(onCommand)
        state.bridge.ready()
    })
}
