// Selecting text, highlights and notes: what is selected, what is drawn over the text, and
// the blink that shows a place just gone to.

import { Overlayer } from './foliate-js/overlayer.js'
import { sleep, send, state } from './state.js'
import * as XPointer from './xpointer.js'

// -- highlights --------------------------------------------------------------------------

// Multiplied into light paper, laid over dark paper; the theme has the shades for its own.
const highlightColor = color => {
    const shades = state.theme?.highlights ?? {}
    return shades[color] ?? shades.yellow
}

export const styleHighlights = () => {
    const view = state.view
    if (!view) return
    const dark = !!state.theme?.dark
    view.style.setProperty('--overlayer-highlight-opacity', dark ? '.45' : '.5')
    view.style.setProperty('--overlayer-highlight-blend-mode', dark ? 'normal' : 'multiply')
}

export const drawAll = () => {
    const view = state.view
    if (!view?.renderer) return
    for (const a of state.annotations.values())
        view.addAnnotation({ value: a.cfi, color: a.color }).catch(() => {})
}

export const setAnnotations = items => {
    const next = new Map()
    for (const item of items ?? []) if (item?.cfi) next.set(item.cfi, { cfi: item.cfi, color: item.color })
    const view = state.view
    if (view?.renderer) {
        for (const [cfi] of state.annotations)
            if (!next.has(cfi)) view.deleteAnnotation({ value: cfi }).catch(() => {})
        for (const [cfi, a] of next) {
            const old = state.annotations.get(cfi)
            if (!old || old.color !== a.color)
                view.addAnnotation({ value: cfi, color: a.color }).catch(() => {})
        }
    }
    state.annotations = next
}

// -- selection ---------------------------------------------------------------------------

// Where a range in a section's document is on this page, in the page's CSS pixels.
const pageRect = (doc, range) => {
    const r = range.getBoundingClientRect()
    const frame = doc.defaultView?.frameElement?.getBoundingClientRect() ?? { left: 0, top: 0 }
    return { x: r.left + frame.left, y: r.top + frame.top, width: r.width, height: r.height }
}

const visible = rect => rect.width > 0 && rect.height > 0
    && rect.x + rect.width > 0 && rect.x < window.innerWidth
    && rect.y + rect.height > 0 && rect.y < window.innerHeight

// Which menu Avid is showing over the page ('selection', 'highlight' or ''): while there
// is one, some keys belong to it.
const setMenu = kind => { state.menu = kind }

let selectionToken = 0

// Nothing is selected any more, or it no longer counts: close the menu, and forget a
// report that is still waiting.
export const dropSelection = () => {
    selectionToken++
    setMenu('')
    send('selected', {})
}

// Tell Python what is selected, once the browser has settled the selection (a double
// click selects on mouseup).
const reportSelection = (doc, index) => {
    const token = ++selectionToken
    setTimeout(() => {
        if (token !== selectionToken) return
        const selection = doc.getSelection()
        const range = selection?.rangeCount ? selection.getRangeAt(0) : null
        const text = range ? selection.toString().replace(/\s+/g, ' ').trim() : ''
        if (!range || range.collapsed || !text || state.view?.isFixedLayout) {
            dropSelection()
            return
        }
        let cfi = '', ends = null
        try { cfi = state.view.getCFI(index, range) } catch { /* no CFI: can't keep it */ }
        try { ends = XPointer.fromRangeEnds(doc, index, range) } catch { /* fine without */ }
        const rect = pageRect(doc, range)
        if (!cfi || !visible(rect)) { dropSelection(); return }
        setMenu('selection')
        send('selected', {
            cfi, xpointer: ends?.start ?? '', xpointerEnd: ends?.end ?? '',
            text: text.slice(0, 4000), ...rect,
        })
    }, 10)
}

export const clearSelection = () => {
    for (const { doc } of state.view?.renderer?.getContents?.() ?? [])
        doc?.getSelection()?.removeAllRanges()
    selectionToken++
    setMenu('')
}

// -- going to a note -----------------------------------------------------------------------

// Two blinks, so the eye finds a place that was just gone to.
const FLASH = { duration: 450, iterations: 2, delay: 80, easing: 'ease-in-out' }

// The text a standalone note points at: from its place on, within one paragraph. The place
// itself can be an empty element or an image.
const BLOCKS = 'p, li, h1, h2, h3, h4, h5, h6, blockquote, pre, td, dd, dt, div, section, body'
const noteRange = (doc, at) => {
    const range = doc.createRange()
    range.setStart(at.startContainer, at.startOffset)
    range.collapse(true)
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT)
    let block = null
    let left = 200
    while (left > 0 && walker.nextNode()) {
        const node = walker.currentNode
        const from = node === at.startContainer ? at.startOffset : 0
        if (at.comparePoint(node, node.length) < 0 || !node.data.slice(from).trim()) continue
        const its = node.parentElement?.closest(BLOCKS)
        if (!block) {
            block = its
            range.setStart(node, from)
        } else if (its !== block) break
        const to = Math.min(node.length, from + left)
        range.setEnd(node, to)
        left -= to - from
    }
    return range
}

// The first line of a range, as one box.
const firstLine = range => {
    const rects = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0)
    const line = rects.filter(r => r.top < rects[0].bottom - rects[0].height / 2
        && r.bottom > rects[0].top + rects[0].height / 2)
    if (!line.length) return []
    const left = Math.min(...line.map(r => r.left)), right = Math.max(...line.map(r => r.right))
    const top = Math.min(...line.map(r => r.top)), bottom = Math.max(...line.map(r => r.bottom))
    return [{ left: left - 3, top, width: right - left + 6, height: bottom - top }]
}

export const flash = async cfi => {
    const view = state.view
    if (!view?.renderer) return
    const mark = state.annotations.get(cfi)
    let element = null
    // Only the first drawing blinks: a resize draws it again.
    const once = draw => rects => {
        const drawn = draw(rects)
        if (!element) {
            element = drawn
            drawn.animate([{}, { opacity: 0.05 }, {}], FLASH)
        }
        return drawn
    }
    if (mark) {
        await view.addAnnotation({ value: cfi, color: mark.color, once })
        return
    }
    await view.addAnnotation({ value: cfi, note: true, once })
    if (!element) return
    await sleep(FLASH.delay + FLASH.duration * FLASH.iterations + 300)
    if (state.view === view && !state.annotations.has(cfi)) await view.deleteAnnotation({ value: cfi })
}

// -- the open book -------------------------------------------------------------------------

// Draw this book's highlights and notes, and hear clicks on them.
export const watchAnnotations = view => {
    view.addEventListener('draw-annotation', ({ detail: { draw, annotation, doc, range } }) => {
        const { color, note, once = f => f } = annotation
        if (note) {
            const place = noteRange(doc, range)
            draw(once(() => Overlayer.outline(firstLine(place), { color: state.theme?.accent, width: 2 })))
        } else draw(once(rects => Overlayer.highlight(rects, { color: highlightColor(color) })))
    })
    view.addEventListener('create-overlay', () => drawAll())
    view.addEventListener('show-annotation', ({ detail: { value, range } }) => {
        const doc = range?.startContainer?.ownerDocument
        if (!doc || !state.annotations.has(value)) return
        selectionToken++  // the click's own pointerup must not clear what this opens
        doc.getSelection()?.removeAllRanges()
        setMenu('highlight')
        send('annotationClicked', { cfi: value, ...pageRect(doc, range) })
    })
}

export const watchSelection = (doc, index) => {
    doc.addEventListener('pointerup', () => reportSelection(doc, index))
    doc.addEventListener('keyup', e => { if (e.shiftKey || e.key === 'Shift') reportSelection(doc, index) })
    doc.addEventListener('pointerdown', dropSelection)
}
