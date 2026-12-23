// Host page for EPUB, MOBI/AZW3, FB2 and CBZ books, on foliate-js.
//
// Python drives the page through the web channel object `bridge` (ReaderBridge in
// avid/ui/reader.py): it emits `command(name, json)` and the page answers through the
// bridge's slots: ready, opened, relocated, searched, resolved, failed, key, openExternal,
// selected, annotationClicked.

import './foliate-js/view.js'
import { Overlayer } from './foliate-js/overlayer.js'
import * as CFI from './foliate-js/epubcfi.js'
import * as XPointer from './xpointer.js'

const ORIGIN = 'avid://app'
const $ = id => document.getElementById(id)

// All three layouts are one seamless surface in the page colour: two columns, one
// column with page breaks, or one scrolling column. The column width (state.font.width)
// is the user's; `margin` is the band above and below for running heads and folios,
// `gapPx` the space between columns (half of it also pads the outer edges).
const LAYOUTS = {
    two:    { flow: 'paginated', columns: 2, margin: 72, gapPx: 96 },
    single: { flow: 'paginated', columns: 1, margin: 72, gapPx: 96 },
    scroll: { flow: 'scrolled',  columns: 1, margin: 0,  gapPx: 0 },
}
const FADE_MS = 70           // page turns: fade out, turn, fade in
const MAX_MARKERS = 80

const state = {
    bridge: null,
    view: null,
    layout: 'two',
    theme: null,
    font: { family: 'book', size: 16.5, lineHeight: 1.62, override: false, width: 720 },
    title: '',
    bookmarks: [],
    annotations: new Map(),  // cfi → { cfi, color }
    menu: '',
    location: null,
    searching: null,
    opening: Promise.resolve(),
}

const send = (slot, value) => {
    if (!state.bridge) return
    state.bridge[slot](typeof value === 'string' ? value : JSON.stringify(value ?? {}))
}

const fail = message => {
    console.error(message)
    const el = $('message')
    el.textContent = message
    el.hidden = false
    send('failed', String(message))
}

// -- styles injected into each book document -------------------------------------------

const fontFaces = () => [
    ['Avid Serif', 'AvidSerif-Regular.ttf', 400, 'normal'],
    ['Avid Serif', 'AvidSerif-Bold.ttf', 700, 'normal'],
    ['Avid Serif', 'AvidSerif-Italic.ttf', 400, 'italic'],
    ['Inter', 'Inter-Regular.ttf', 400, 'normal'],
    ['Inter', 'Inter-Medium.ttf', 500, 'normal'],
    ['Inter', 'Inter-SemiBold.ttf', 600, 'normal'],
    ['Inter', 'Inter-Bold.ttf', 700, 'normal'],
    // Variable fonts: one file covers a range of weights.
    ['Literata', 'Literata.ttf', '200 900', 'normal'],
    ['Literata', 'Literata-Italic.ttf', '200 900', 'italic'],
    ['EB Garamond', 'EBGaramond.ttf', '400 800', 'normal'],
    ['EB Garamond', 'EBGaramond-Italic.ttf', '400 800', 'italic'],
    ['Atkinson Hyperlegible', 'AtkinsonHyperlegible-Regular.ttf', 400, 'normal'],
    ['Atkinson Hyperlegible', 'AtkinsonHyperlegible-Bold.ttf', 700, 'normal'],
    ['Atkinson Hyperlegible', 'AtkinsonHyperlegible-Italic.ttf', 400, 'italic'],
    ['Atkinson Hyperlegible', 'AtkinsonHyperlegible-BoldItalic.ttf', 700, 'italic'],
    ['OpenDyslexic', 'OpenDyslexic-Regular.otf', 400, 'normal'],
    ['OpenDyslexic', 'OpenDyslexic-Bold.otf', 700, 'normal'],
    ['OpenDyslexic', 'OpenDyslexic-Italic.otf', 400, 'italic'],
    ['OpenDyslexic', 'OpenDyslexic-BoldItalic.otf', 700, 'italic'],
].map(([family, file, weight, style]) => `@font-face { font-family: "${family}";
    src: url("${ORIGIN}/fonts/${file}"); font-weight: ${weight}; font-style: ${style}; }`).join('\n')

const SANS = new Set(['Inter', 'Atkinson Hyperlegible', 'OpenDyslexic'])

// null for "book": keep the publisher's fonts.
const familyStack = family => !family || family === 'book' ? null
    : `"${family}", ${SANS.has(family) ? 'sans-serif' : 'serif'}`

// Monospaced text keeps the book's font even when "Override book fonts" is on: code
// elements and everything in them, and whatever the book's CSS sets in a monospaced
// face (marked by markMonospace when a section loads).
const MONO_TAGS = ['code', 'pre', 'kbd', 'samp', 'tt', '[data-avid-mono]']
const MONO_SELECTOR = MONO_TAGS.flatMap(t => [t, `${t} *`]).join(', ')
const MONO_FAMILY = /mono(?!type)|courier|consolas|monaco|menlo|inconsolata|lucida console|andale|fixedsys|\bcode\b/i

const isMonospace = family => MONO_FAMILY.test(family ?? '')

// Mark the elements the book sets in a monospaced font: by its stylesheets (rules in
// @media and @supports included) and by style attributes. Read from the CSS itself,
// since the computed style already carries the override.
const markMonospace = doc => {
    const selectors = []
    const walk = rules => {
        for (const rule of rules ?? []) {
            if (rule.selectorText && isMonospace(rule.style?.fontFamily)) selectors.push(rule.selectorText)
            else if (rule.cssRules) walk(rule.cssRules)
        }
    }
    for (const sheet of doc.styleSheets) {
        try { walk(sheet.cssRules) } catch { /* unreadable sheet: skip it */ }
    }
    for (const selector of selectors) {
        try {
            for (const el of doc.querySelectorAll(selector)) el.setAttribute('data-avid-mono', '')
        } catch { /* a selector this engine can't match */ }
    }
    for (const el of doc.querySelectorAll('[style*="font-family"]'))
        if (isMonospace(el.style.fontFamily)) el.setAttribute('data-avid-mono', '')
}

// [before, after]: `before` loses to the publisher's CSS, `after` wins over it.
const bookStyles = () => {
    const t = state.theme ?? {}
    const f = state.font
    const scroll = state.layout === 'scroll'
    const before = `${fontFaces()}
html {
    font-size: ${f.size}px;
    line-height: ${f.lineHeight};
}
${familyStack(f.family) ? `body { font-family: ${familyStack(f.family)}; }` : ''}
p, li, blockquote, dd {
    line-height: ${f.lineHeight};
    text-align: justify;
    -webkit-hyphens: auto;
    hyphens: auto;
    widows: 2;
    orphans: 2;
}
`
    const after = `
html {
    color-scheme: normal;
    background: transparent !important;
    color: ${t.ink ?? '#2B2723'} !important;
}
body {
    color: ${t.ink ?? '#2B2723'} !important;
    background: transparent !important;
    ${scroll ? 'padding-top: 56px !important; padding-bottom: 64px !important;' : ''}
}
body *:not(a, a *) {
    color: inherit !important;
    background-color: transparent !important;
}
a, a * { color: ${t.link ?? t.ink ?? '#2B2723'} !important; }
/* Nothing may stick out of its column: long words wrap, and fixed-width blocks,
   images, tables and code shrink to fit. */
body { overflow-wrap: break-word; }
body *:not(svg *) { max-width: 100% !important; }
img, video { height: auto !important; object-fit: contain; }
pre { white-space: pre-wrap !important; }
table { table-layout: auto !important; }
::selection { background: ${t.selection ?? 'rgba(217, 160, 60, .35)'}; }
hr { border-color: ${t.rule ?? '#D5CDBE'} !important; }
${f.override ? `
html { font-size: ${f.size}px !important; }
${familyStack(f.family) ? `body, body *:not(${MONO_SELECTOR}) {
    font-family: ${familyStack(f.family)} !important;
}` : ''}
p, li, blockquote, dd, div {
    line-height: ${f.lineHeight} !important;
}` : ''}
`
    return [before, after]
}

const applyStyles = () => {
    if (!state.view?.renderer) return
    state.view.renderer.setStyles?.(bookStyles())
}

// -- theme and layout ------------------------------------------------------------------

const applyTheme = theme => {
    state.theme = theme
    const root = document.documentElement.style
    for (const [name, value] of Object.entries({
        window: theme.window, page: theme.page, ink: theme.ink, muted: theme.muted,
        chrome: theme.chrome,
        'chrome-hover': theme.accent,
    })) if (value) root.setProperty(`--${name}`, value)
    if (theme.strip) root.setProperty('--strip-bg', theme.strip)
    else root.removeProperty('--strip-bg')
    document.body.classList.toggle('dark', !!theme.dark)
    applyStyles()
    styleMarginals()
    styleHighlights()
    drawAll()
}

const applyLayout = () => {
    const r = state.view?.renderer
    document.body.classList.toggle('single', state.layout === 'single')
    document.body.classList.toggle('scroll', state.layout === 'scroll')
    if (!r || state.view.isFixedLayout) {
        if (r && state.view.isFixedLayout)
            r.setAttribute('spread', state.layout === 'two' ? 'auto' : 'none')
        return
    }
    const l = LAYOUTS[state.layout]
    r.setAttribute('flow', l.flow)
    r.setAttribute('max-column-count', String(l.columns))
    // foliate pads each column with half the gap on both sides; the setting is the text.
    r.setAttribute('max-inline-size', `${columnWidth() + l.gapPx}px`)
    r.setAttribute('margin', `${l.margin}px`)
    // No sliding between pages; turn() fades instead.
    r.removeAttribute('animated')
    updateGap()
    applyStyles()
}

const columnWidth = () => Math.min(Math.max(Number(state.font.width) || 720, 360), 1400)

// foliate sets the column gap as a share of the view; keep it at a fixed width.
const updateGap = () => {
    const r = state.view?.renderer
    if (!r || state.view.isFixedLayout) return
    const l = LAYOUTS[state.layout]
    if (!l.gapPx) { r.setAttribute('gap', '0%'); return }
    const width = $('book').clientWidth
    const size = Math.min(width, (columnWidth() + l.gapPx) * l.columns)
    const pct = 100 * l.gapPx / (size + l.gapPx)
    r.setAttribute('gap', `${pct.toFixed(3)}%`)
}

// Page turns in the paged layouts: a quick fade out and in instead of a slide.
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
let turning = Promise.resolve()
const turn = f => {
    if (state.layout === 'scroll' || !state.view) return f()
    turning = turning.then(async () => {
        const book = $('book')
        book.classList.add('fading')
        await sleep(FADE_MS)
        try { await f() } finally {
            requestAnimationFrame(() => book.classList.remove('fading'))
        }
    }).catch(e => console.error('page turn failed', e))
    return turning
}

const styleMarginals = () => {
    const r = state.view?.renderer
    if (!r) return
    const two = (r.heads ?? []).length > 1
    for (const [i, el] of (r.heads ?? []).entries()) Object.assign(el.style, {
        font: '400 10px/1.2 "Inter", sans-serif', letterSpacing: '1.2px',
        textTransform: 'uppercase', opacity: '1', color: 'var(--muted)',
        textAlign: two ? (i === 0 ? 'left' : 'right') : 'right',
    })
    for (const el of r.feet ?? []) Object.assign(el.style, {
        font: '500 11px/1.2 "Inter", sans-serif', opacity: '1', color: 'var(--muted)',
        textAlign: 'center',
    })
}

const fillMarginals = () => {
    const r = state.view?.renderer
    const loc = state.location
    if (!r?.heads || !loc) return
    const chapter = loc.chapter || state.title
    const heads = r.heads
    if (heads.length > 1) {
        heads[0].textContent = state.title
        heads[1].textContent = chapter
    } else if (heads[0]) heads[0].textContent = chapter
    const feet = r.feet ?? []
    feet.forEach((el, i) => {
        const n = loc.page + i
        el.textContent = loc.pages && n <= loc.pages ? String(n) : ''
    })
    styleMarginals()
}

// -- highlights --------------------------------------------------------------------------

// The four highlight colours, a light and a dark shade: multiplied into light paper,
// laid over dark paper.
const HIGHLIGHTS = {
    yellow: ['#E8C34A', '#C9A53A'],
    green:  ['#7FBF6A', '#5E9A4E'],
    blue:   ['#6FA8DC', '#4F86BC'],
    pink:   ['#E08AB0', '#B8668C'],
}
const highlightColor = color => (HIGHLIGHTS[color] ?? HIGHLIGHTS.yellow)[state.theme?.dark ? 1 : 0]

const styleHighlights = () => {
    const view = state.view
    if (!view) return
    const dark = !!state.theme?.dark
    view.style.setProperty('--overlayer-highlight-opacity', dark ? '.45' : '.5')
    view.style.setProperty('--overlayer-highlight-blend-mode', dark ? 'normal' : 'multiply')
}

const drawAll = () => {
    const view = state.view
    if (!view?.renderer) return
    for (const a of state.annotations.values())
        view.addAnnotation({ value: a.cfi, color: a.color }).catch(() => {})
}

const setAnnotations = items => {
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
const reportSelection = (doc, index) => {
    const token = ++selectionToken
    // After the browser has settled the selection (a double click selects on mouseup).
    setTimeout(() => {
        if (token !== selectionToken) return
        const selection = doc.getSelection()
        const range = selection?.rangeCount ? selection.getRangeAt(0) : null
        const text = range ? selection.toString().replace(/\s+/g, ' ').trim() : ''
        if (!range || range.collapsed || !text || state.view?.isFixedLayout) {
            setMenu('')
            send('selected', {})
            return
        }
        let cfi = '', xpointer = ''
        try { cfi = state.view.getCFI(index, range) } catch { /* no CFI: can't keep it */ }
        try { xpointer = XPointer.fromRange(doc, index, range) } catch { /* fine without */ }
        const rect = pageRect(doc, range)
        if (!cfi || !visible(rect)) { setMenu(''); send('selected', {}); return }
        setMenu('selection')
        send('selected', { cfi, xpointer, text: text.slice(0, 4000), ...rect })
    }, 10)
}

const clearSelection = () => {
    for (const { doc } of state.view?.renderer?.getContents?.() ?? [])
        doc?.getSelection()?.removeAllRanges()
    selectionToken++
    setMenu('')
}

// Two blinks, so the eye finds a place that was just gone to.
const FLASH = { duration: 450, iterations: 2, delay: 80, easing: 'ease-in-out' }

// The text a standalone note points at: from its place on, within one paragraph. The place itself can be an empty element or an image.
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

const flash = async cfi => {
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

// -- navigation and progress -----------------------------------------------------------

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
const resolveXPointer = async ({ xpointer, id }) => {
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

const onRelocate = ({ detail }) => {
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
    selectionToken++
    setMenu('')
    send('selected', {})
    send('relocated', {
        ...state.location,
        bookmark: bookmarkOnPage(detail.cfi),
        atStart: !!r.atStart,
        atEnd: !!r.atEnd,
    })
}

const watchKeys = target => target.addEventListener('keydown', onKey, true)

// Page keys are handled here so the book document never scrolls on its own;
// the rest go to Python, which decides what they mean.
const onKey = event => {
    const view = state.view
    const { key, ctrlKey, metaKey, altKey, shiftKey } = event
    const mod = ctrlKey || metaKey
    if (event.target?.closest?.('input, textarea, [contenteditable]')) return
    const scroll = state.layout === 'scroll'
    let handled = true
    // With text selected, H highlights it and N opens a note on it; Tab goes to the menu.
    const menuKey = !state.menu || mod || altKey ? ''
        : key === 'Tab' ? key
        : key.toLowerCase() === 'n' || (key.toLowerCase() === 'h' && state.menu === 'selection') ? key.toLowerCase()
        : ''
    if (menuKey) {
        event.preventDefault()
        event.stopPropagation()
        send('key', { key: menuKey, ctrl: false, shift: shiftKey, alt: false })
        return
    }
    if (!view) handled = false
    else if (!mod && !altKey && (key === 'ArrowLeft' || key === 'h')) turn(() => view.goLeft())
    else if (!mod && !altKey && (key === 'ArrowRight' || key === 'l')) turn(() => view.goRight())
    else if (!mod && !altKey && !scroll && (key === 'ArrowUp')) turn(() => view.prev())
    else if (!mod && !altKey && !scroll && (key === 'ArrowDown')) turn(() => view.next())
    else if (!mod && !altKey && key === 'PageUp') turn(() => view.prev())
    else if (!mod && !altKey && key === 'PageDown') turn(() => view.next())
    else if (!mod && !altKey && key === ' ') turn(() => shiftKey ? view.prev() : view.next())
    else if (!mod && !altKey && key === 'Home') view.goToFraction(0)
    else if (!mod && !altKey && key === 'End') view.goToFraction(1)
    else handled = false
    if (handled) {
        event.preventDefault()
        event.stopPropagation()
        return
    }
    const forwarded = key === 'Escape' || key === 'F11'
        || (mod && ['b', 'B', '=', '+', '-', '_', '0', 'f', 'F', 'g', 'G'].includes(key))
        || (mod && shiftKey && (key === 'n' || key === 'N'))
    if (forwarded) {
        event.preventDefault()
        event.stopPropagation()
        send('key', { key, ctrl: mod, shift: shiftKey, alt: altKey })
    }
}

// -- commands from Python ---------------------------------------------------------------

// Navigation that arrives while a book is still opening waits for it, or foliate's
// first init() would undo it.
const open = args => {
    state.opening = openBook(args)
    return state.opening
}

const openBook = async ({ url, position, fraction, title }) => {
    $('message').hidden = true
    state.title = title ?? ''
    state.annotations = new Map()  // the new book's come right after
    state.view?.close?.()
    state.view?.remove()
    const view = document.createElement('foliate-view')
    state.view = view
    $('book').replaceChildren(view)
    view.addEventListener('relocate', onRelocate)
    view.addEventListener('load', ({ detail: { doc, index } }) => {
        watchKeys(doc)
        markMonospace(doc)
        doc.addEventListener('wheel', onWheel, { passive: false })
        doc.addEventListener('pointerup', () => reportSelection(doc, index))
        doc.addEventListener('keyup', e => { if (e.shiftKey || e.key === 'Shift') reportSelection(doc, index) })
        doc.addEventListener('pointerdown', () => { selectionToken++; setMenu(''); send('selected', {}) })
    })
    view.addEventListener('draw-annotation', ({ detail: { draw, annotation, doc, range } }) => {
        const { color, note, once = f => f } = annotation
        if (note) {
            const place = noteRange(doc, range)
            draw(once(() => Overlayer.outline(firstLine(place), { color: state.theme?.accent ?? '#D9A03C', width: 2 })))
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

let wheelLock = 0
const onWheel = event => {
    if (!state.view) return
    if (state.layout === 'scroll') return onScrollWheel(event)
    event.preventDefault()
    const now = Date.now()
    if (now - wheelLock < 250) return
    const delta = Math.abs(event.deltaY) > Math.abs(event.deltaX) ? event.deltaY : event.deltaX
    if (Math.abs(delta) < 4) return
    wheelLock = now
    turn(() => delta > 0 ? state.view.next() : state.view.prev())
}

// Continuous layout shows one section at a time and the browser scrolls it. At either
// end of a section the wheel moves on to the next or previous one; without this a
// short section (a cover, a title page) would leave nothing to scroll.
const onScrollWheel = event => {
    const r = state.view.renderer
    if (!r || state.view.isFixedLayout || event.ctrlKey) return
    const down = event.deltaY > 0
    const atBottom = r.viewSize - r.end <= 2
    const atTop = r.start <= 0
    if (!(down ? atBottom : atTop) || Math.abs(event.deltaY) < 1) return
    event.preventDefault()
    const now = Date.now()
    if (now - wheelLock < 600) return
    wheelLock = now
    down ? state.view.next() : state.view.prev()
}

const search = async ({ query }) => {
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

const afterOpen = f => async args => {
    await state.opening.catch(() => {})
    return f(args)
}

const commands = {
    open,
    layout: ({ mode }) => {
        if (!LAYOUTS[mode]) return
        state.layout = mode
        applyLayout()
    },
    theme: theme => applyTheme(theme),
    font: font => {
        const width = state.font.width
        state.font = { ...state.font, ...font }
        if (state.font.width !== width) applyLayout()
        else applyStyles()
    },
    annotations: ({ items }) => setAnnotations(items),
    clearSelection: () => clearSelection(),
    bookmarks: ({ items }) => {
        state.bookmarks = items ?? []
        if (state.view?.lastLocation) onRelocate({ detail: state.view.lastLocation })
    },
    next: afterOpen(() => turn(() => state.view?.next())),
    prev: afterOpen(() => turn(() => state.view?.prev())),
    goTo: afterOpen(async ({ target, flash: mark }) => {
        await state.view?.goTo(target)
        if (mark) await flash(target)
    }),
    goToFraction: afterOpen(({ fraction }) =>
        state.view?.goToFraction(Math.min(Math.max(fraction, 0), 1))),
    goToPage: afterOpen(({ page }) => {
        const pages = state.location?.pages
        if (!pages) return
        const n = Math.min(Math.max(Math.round(page), 1), pages)
        state.view?.goToFraction((n - 1) / pages + 0.5 / pages)
    }),
    search,
    resolveXPointer: afterOpen(resolveXPointer),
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

watchKeys(document)
document.addEventListener('wheel', onWheel, { passive: false })
$('prev').addEventListener('click', () => turn(() => state.view?.goLeft()))
$('next').addEventListener('click', () => turn(() => state.view?.goRight()))
new ResizeObserver(() => updateGap()).observe($('book'))

if (typeof qt === 'undefined' || !window.QWebChannel) {
    fail('The reader could not reach Avid (no web channel).')
} else {
    new window.QWebChannel(qt.webChannelTransport, channel => {
        state.bridge = channel.objects.bridge
        state.bridge.command.connect(onCommand)
        state.bridge.ready()
    })
}
