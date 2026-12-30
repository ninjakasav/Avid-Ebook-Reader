// The open book: opening it, where the reader is in it, and searching it.

import './foliate-js/view.js'
import * as CFI from './foliate-js/epubcfi.js'
import { dropSelection, styleHighlights, watchAnnotations, watchSelection } from './annotations.js'
import { watchInput } from './input.js'
import { forgetMoves } from './moves.js'
import { $, fail, send, state } from './state.js'
import { applyLayout, applyStyles, fillMarginals, markMonospace } from './styles.js'
import * as XPointer from './xpointer.js'

const MAX_MARKERS = 80

// -- where the reader is -----------------------------------------------------------------

const flatten = (items, depth = 0, out = []) => {
    for (const item of items ?? []) {
        out.push({ label: shorten(item.label ?? ''), href: item.href ?? '', depth })
        flatten(item.subitems, depth + 1, out)
    }
    return out
}

// The bookmark on the visible page, if any. `cfi` is a range CFI over the whole page.
const bookmarkOnPage = cfi => {
    if (!state.bookmarks.length || !cfi) return 0
    let start, end
    try {
        start = CFI.collapse(cfi)
        end = CFI.collapse(cfi, true)
    } catch { return 0 }
    for (const b of state.bookmarks) {
        try {
            if (CFI.compare(b.cfi, start) >= 0 && CFI.compare(b.cfi, end) <= 0) return b.id
        } catch { /* a bookmark this edition of the book cannot place */ }
    }
    return 0
}

// Some books (FB2 without titles, say) label sections with their first paragraph.
const shorten = (label, max = 90) => {
    const text = String(label).replace(/\s+/g, ' ').trim()
    return text.length <= max ? text : text.slice(0, max).replace(/\s+\S*$/, '') + '…'
}

// KOReader's form of the position, for KOReader sync. Fixed-layout books have none.
const xpointerOf = detail => {
    const index = detail.section?.current
    if (state.view?.isFixedLayout || !Number.isInteger(index) || !detail.range) return ''
    try {
        return XPointer.fromRange(detail.range.startContainer.ownerDocument, index, detail.range)
    } catch (e) {
        console.warn('no XPointer for this position', e)
        return ''
    }
}

// A KOReader position as a CFI in this book: '' when its section isn't there. `exact`
// is false when only part of the path matched, so the CFI is the nearest element.
export const resolveXPointer = async ({ xpointer, id }) => {
    let cfi = ''
    let exact = false
    try {
        const parsed = XPointer.parse(xpointer)
        const section = parsed && state.view?.book?.sections?.[parsed.index]
        if (section?.createDocument) {
            const doc = await section.createDocument()
            const found = XPointer.toRange(doc, parsed)
            if (found.range) {
                cfi = state.view.getCFI(parsed.index, found.range)
                exact = found.exact
            }
        }
    } catch (e) {
        console.warn('could not resolve a KOReader position', e)
    }
    send('resolved', { id, cfi, exact })
}

// Highlights from other devices ({ start, end, text }, the ends as XPointers) as CFIs in
// this book with their chapter and how far into the book they are, in the same order. See
// placeRange for `how`.
export const placeHighlights = async ({ id, items }) => {
    const view = state.view
    const docs = new Map()
    const placed = []
    for (const { start, end, text } of items ?? []) {
        let cfi = '', how = '', chapter = '', fraction = 0, ends = null
        try {
            const a = XPointer.parse(start), b = XPointer.parse(end)
            const section = a && b && a.index === b.index && view?.book?.sections?.[a.index]
            if (section?.createDocument) {
                if (!docs.has(a.index)) docs.set(a.index, await section.createDocument())
                const doc = docs.get(a.index)
                const found = XPointer.placeRange(doc, a, b, text)
                if (found.range) {
                    const [from = 0, to = 1] = view.getSectionFractions().slice(a.index, a.index + 2)
                    fraction = from + (to - from) * XPointer.fractionOf(doc, found.range)
                    chapter = shorten(view.getProgressOf(a.index, found.range).tocItem?.label ?? '')
                    cfi = view.getCFI(a.index, found.range)
                    how = found.how
                    ends = XPointer.fromRangeEnds(doc, a.index, found.range)
                }
            }
        } catch (e) {
            console.warn('could not place a highlight', e)
        }
        placed.push({ cfi, how, chapter, fraction, ...ends })
    }
    send('placed', { id, items: placed })
}

// The two ends of highlights made here ({ uid, cfi }), for the ones that are still missing
// them: '' for one that holds no text.
export const locateHighlights = async ({ id, items }) => {
    const view = state.view
    const docs = new Map()
    const located = []
    for (const { uid, cfi } of items ?? []) {
        let ends = null
        try {
            const { index, anchor } = view.resolveCFI(cfi)
            if (!docs.has(index)) docs.set(index, await view.book.sections[index].createDocument())
            const doc = docs.get(index)
            ends = XPointer.fromRangeEnds(doc, index, anchor(doc))
        } catch (e) {
            console.warn('could not locate a highlight', e)
        }
        located.push({ uid, start: ends?.start ?? '', end: ends?.end ?? '' })
    }
    send('located', { id, items: located })
}

export const onRelocate = ({ detail }) => {
    const loc = detail.location ?? {}
    // Before its first layout settles, foliate can report -1 or NaN here.
    const finite = (x, fallback = 0) => Number.isFinite(x) ? x : fallback
    const pages = finite(loc.total)
    const page = pages ? Math.min(Math.max(finite(loc.current) + 1, 1), pages) : 0
    state.location = {
        cfi: detail.cfi ?? '',
        start: (() => { try { return detail.cfi ? CFI.collapse(detail.cfi) : '' } catch { return '' } })(),
        fraction: finite(detail.fraction),
        page,
        pages,
        chapter: shorten(detail.tocItem?.label ?? ''),
        chapterHref: detail.tocItem?.href ?? '',
        pageLabel: detail.pageItem?.label ?? '',
        xpointer: xpointerOf(detail),
    }
    const r = state.view.renderer
    document.body.classList.toggle('at-start', !!r.atStart)
    document.body.classList.toggle('at-end', !!r.atEnd)
    fillMarginals()
    dropSelection()
    send('relocated', {
        ...state.location,
        bookmark: bookmarkOnPage(detail.cfi),
        atStart: !!r.atStart,
        atEnd: !!r.atEnd,
    })
}

// -- opening a book ------------------------------------------------------------------------

const openBook = async ({ url, position, fraction, title }) => {
    $('message').hidden = true
    state.title = title ?? ''
    state.annotations = new Map()  // the new book's come right after
    state.view?.close?.()
    state.view?.remove()
    /** @type {any} */  // foliate's own element, which has no types
    const view = document.createElement('foliate-view')
    state.view = view
    forgetMoves()
    $('book').replaceChildren(view)
    view.addEventListener('relocate', onRelocate)
    view.addEventListener('load', ({ detail: { doc, index } }) => {
        watchInput(doc)
        markMonospace(doc)
        watchSelection(doc, index)
    })
    watchAnnotations(view)
    styleHighlights()
    view.addEventListener('external-link', e => {
        e.preventDefault()
        send('openExternal', String(e.detail.href ?? e.detail.a?.href ?? ''))
    })
    try {
        await view.open(url)
    } catch (e) {
        fail(e?.message ?? String(e))
        return
    }
    if (view.book.metadata?.title && !state.title) state.title = String(view.book.metadata.title)
    applyLayout()
    applyStyles()
    const sections = view.getSectionFractions()
    send('opened', {
        toc: flatten(view.book.toc),
        sections: sections.length <= MAX_MARKERS ? sections : [],
        fixedLayout: !!view.isFixedLayout,
        dir: view.book.dir ?? 'ltr',
    })
    try {
        if (position) await view.init({ lastLocation: position })
        else if (fraction > 0) await view.goToFraction(fraction)
        else await view.init({ showTextStart: true })
    } catch (e) {
        console.warn('could not restore the position, starting at the beginning', e)
        await view.init({ showTextStart: false })
    }
}

// Navigation that arrives while a book is still opening waits for it, or foliate's
// first init() would undo it.
export const open = args => {
    state.opening = openBook(args)
    return state.opening
}

export const afterOpen = f => async args => {
    await state.opening.catch(() => {})
    return f(args)
}

// -- search ----------------------------------------------------------------------------------

export const search = async ({ query }) => {
    const view = state.view
    if (!view) return
    const token = {}
    state.searching = token
    view.clearSearch()
    if (!query?.trim()) { send('searched', { query: '', results: [], done: true }); return }
    const results = []
    let reported = 0
    try {
        for await (const result of view.search({ query, matchCase: false, matchDiacritics: false, matchWholeWords: false })) {
            if (state.searching !== token) return
            if (result === 'done') break
            if (result.subitems) {
                for (const item of result.subitems) {
                    results.push({ cfi: item.cfi, pre: item.excerpt?.pre ?? '', match: item.excerpt?.match ?? '', post: item.excerpt?.post ?? '' })
                    if (results.length >= 500) break
                }
            }
            if (results.length >= 500) break
            if (results.length - reported >= 20) {
                reported = results.length
                send('searched', { query, results, done: false, progress: result.progress ?? 0 })
            }
        }
    } catch (e) {
        console.error(e)
    }
    if (state.searching === token) send('searched', { query, results, done: true })
}
