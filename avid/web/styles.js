// How the page looks: the styles put into each book document, the layouts, and the running
// heads and folios around the text.

import { $, state } from './state.js'

const ORIGIN = 'avid://app'

// All three layouts are one seamless surface in the page colour: two columns, one
// column with page breaks, or one scrolling column. The column width (state.font.width)
// is the user's; `margin` is the band above and below for running heads and folios,
// `gapPx` the space between columns (half of it also pads the outer edges).
export const LAYOUTS = {
    two:    { flow: 'paginated', columns: 2, margin: 72, gapPx: 96 },
    single: { flow: 'paginated', columns: 1, margin: 72, gapPx: 96 },
    scroll: { flow: 'scrolled',  columns: 1, margin: 0,  gapPx: 0 },
}

// -- styles injected into each book document -------------------------------------------

// The fonts, colours and keys come from Python (fonts.py, notes.py, shortcuts.py).
const fontFaces = () => (state.font.faces ?? []).map(({ family, file, weight, style }) =>
    `@font-face { font-family: "${family}";
    src: url("${ORIGIN}/fonts/${file}"); font-weight: ${weight}; font-style: ${style}; }`).join('\n')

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
export const markMonospace = doc => {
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
${f.stack ? `body { font-family: ${f.stack}; }` : ''}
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
    color: ${t.ink} !important;
}
body {
    color: ${t.ink} !important;
    background: transparent !important;
    ${scroll ? 'padding-top: 56px !important; padding-bottom: 64px !important;' : ''}
}
body *:not(a, a *) {
    color: inherit !important;
    background-color: transparent !important;
}
a, a * { color: ${t.link ?? t.ink} !important; }
/* Nothing may stick out of its column: long words wrap, and fixed-width blocks,
   images, tables and code shrink to fit. */
body { overflow-wrap: break-word; }
body *:not(svg *) { max-width: 100% !important; }
img, video { height: auto !important; object-fit: contain; }
pre { white-space: pre-wrap !important; }
table { table-layout: auto !important; }
::selection { background: ${t.selection ?? 'rgba(217, 160, 60, .35)'}; }
hr { border-color: ${t.rule} !important; }
${f.override ? `
html { font-size: ${f.size}px !important; }
${f.stack ? `body, body *:not(${MONO_SELECTOR}) {
    font-family: ${f.stack} !important;
}` : ''}
p, li, blockquote, dd, div {
    line-height: ${f.lineHeight} !important;
}` : ''}
`
    return [before, after]
}

export const applyStyles = () => {
    if (!state.view?.renderer) return
    state.view.renderer.setStyles?.(bookStyles())
}

// -- theme and layout ------------------------------------------------------------------

// The page around the book, and the book itself, in the theme's colours.
export const applyTheme = () => {
    const theme = state.theme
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
}

export const applyLayout = () => {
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
    r.setAttribute('max-inline-size', `${state.font.width + l.gapPx}px`)
    r.setAttribute('margin', `${l.margin}px`)
    // No sliding between pages; turn() fades instead.
    r.removeAttribute('animated')
    updateGap()
    applyStyles()
}

// foliate sets the column gap as a share of the view; keep it at a fixed width.
export const updateGap = () => {
    const r = state.view?.renderer
    if (!r || state.view.isFixedLayout) return
    const l = LAYOUTS[state.layout]
    if (!l.gapPx) { r.setAttribute('gap', '0%'); return }
    const width = $('book').clientWidth
    const size = Math.min(width, (state.font.width + l.gapPx) * l.columns)
    const pct = 100 * l.gapPx / (size + l.gapPx)
    r.setAttribute('gap', `${pct.toFixed(3)}%`)
}

// -- running heads and folios ----------------------------------------------------------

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

export const fillMarginals = () => {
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
