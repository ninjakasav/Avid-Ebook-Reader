// CREngine XPointers, the positions KOReader stores, to and from DOM ranges.
//
//   /body/DocFragment[14]/body/div/p[3]/text().52
//
// DocFragment[n] is the book's nth spine item. The rest is a path from that document's
// <body>: an element step carries [k] only when its parent has more than one child of
// that name, and text() counts the parent's text nodes the same way, then ".offset" in
// characters. CREngine drops blank text between elements, so blank text nodes don't
// count here either.

const isText = node => node.nodeType === Node.TEXT_NODE || node.nodeType === Node.CDATA_SECTION_NODE
const isBlank = node => isText(node) && !/\S/.test(node.nodeValue)
const texts = parent => [...parent.childNodes].filter(n => isText(n) && !isBlank(n))
const named = (parent, name) => [...parent.children].filter(c => c.localName === name)

const step = (name, list, node) => list.length > 1 ? `${name}[${list.indexOf(node) + 1}]` : name

// The XPointer of the start of `range` in section `index` (0-based) of `doc`.
export const fromRange = (doc, index, range) => {
    const fragment = `/body/DocFragment[${index + 1}]`
    const body = doc.body
    if (!body || !range) return fragment
    let node = range.startContainer
    let offset = range.startOffset
    // An element boundary: point at the child there instead.
    if (node.nodeType === Node.ELEMENT_NODE) {
        let child = node.childNodes[offset] ?? null
        while (child && isBlank(child)) child = child.nextSibling
        if (child) { node = child; offset = 0 }
    } else if (isBlank(node)) {
        node = node.parentNode
        offset = 0
    }
    let tail = ''
    if (isText(node)) {
        const parent = node.parentNode
        tail = `/${step('text()', texts(parent), node)}.${offset}`
        node = parent
    }
    const path = []
    while (node && node !== body) {
        if (node.nodeType !== Node.ELEMENT_NODE || !node.parentElement) return `${fragment}/body`
        path.unshift(step(node.localName, named(node.parentElement, node.localName), node))
        node = node.parentElement
    }
    if (node !== body) return `${fragment}/body`
    return [fragment, 'body', ...path].join('/') + tail
}

const FRAGMENT = /^\/body\/DocFragment\[(\d+)\](.*)$/
const TEXT = /\/text\(\)(?:\[(\d+)\])?(?:\.(\d+))?$/
const STEP = /^([^\s/[\].]+)(?:\[(\d+)\])?(?:\.\d+)?$/

// { index (0-based), steps: [{ name, n }], text: { n, offset } | null }, or null.
export const parse = xpointer => {
    const match = FRAGMENT.exec(String(xpointer ?? '').trim())
    if (!match) return null
    const index = Number(match[1]) - 1
    if (!(index >= 0)) return null
    let rest = match[2]
    let text = null
    const t = TEXT.exec(rest)
    if (t) {
        text = { n: Number(t[1] ?? 1), offset: Number(t[2] ?? 0) }
        rest = rest.slice(0, t.index)
    }
    const steps = []
    for (const part of rest.split('/').filter(Boolean)) {
        const s = STEP.exec(part)
        if (!s) return null
        steps.push({ name: s[1].toLowerCase(), n: Number(s[2] ?? 1) })
    }
    return { index, steps, text }
}

// A collapsed range in `doc` for a parsed XPointer. When the path stops matching (the
// two apps' DOMs differ a little), it points at the deepest element that matched.
// `exact` says whether the whole path resolved.
export const toRange = (doc, { steps, text }) => {
    let node = doc.body
    let exact = !!node
    if (!node) return { range: null, exact: false }
    const [first, ...others] = steps
    if (first && first.name !== 'body') exact = false
    else for (const { name, n } of others) {
        const next = named(node, name)[n - 1]
        if (!next) { exact = false; break }
        node = next
    }
    const range = doc.createRange()
    if (text && exact) {
        const target = texts(node)[text.n - 1]
        if (target) {
            const offset = Math.min(Math.max(text.offset, 0), target.length)
            range.setStart(target, offset)
            range.collapse(true)
            return { range, exact }
        }
        exact = false
    }
    range.setStart(node, 0)
    range.collapse(true)
    return { range, exact }
}
