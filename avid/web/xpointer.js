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

// -- highlights: a pair of XPointers, the end one just past the last character -------------

// Spaces between words differ between the apps (and paragraphs have none between them
// here), and soft hyphens come and go, so texts are compared without either.
const DROPPED = /[\s\u00AD]+/g
export const squeeze = text => String(text ?? '').replace(DROPPED, '')
const kept = char => !/[\s\u00AD]/.test(char)

// KOReader cuts a very long highlight's text short, and so does Avid; what there is must
// still match.
const CUT_SHORT = 3000

const textNodes = doc => {
    const nodes = []
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_CDATA_SECTION)
    while (walker.nextNode())
        if (!walker.currentNode.parentElement?.closest('script, style')) nodes.push(walker.currentNode)
    return nodes
}

// The parts of a range's text: [{ node, from, to }], without blank ones.
const partsOf = (doc, range) => textNodes(doc)
    .filter(node => range.intersectsNode(node))
    .map(node => ({
        node,
        from: node === range.startContainer ? range.startOffset : 0,
        to: node === range.endContainer ? range.endOffset : node.nodeValue.length,
    }))
    .filter(({ node, from, to }) => /\S/.test(node.nodeValue.slice(from, to)))

const textOf = (doc, range) =>
    squeeze(partsOf(doc, range).map(({ node, from, to }) => node.nodeValue.slice(from, to)).join(''))

const between = (doc, [startNode, startOffset], [endNode, endOffset]) => {
    const range = doc.createRange()
    range.setStart(startNode, startOffset)
    range.setEnd(endNode, endOffset)
    return range
}

// The XPointers of a highlight's two ends, on its first and last letters: { start, end },
// or null when the range holds no text.
export const fromRangeEnds = (doc, index, range) => {
    const parts = partsOf(doc, range)
    if (!parts.length) return null
    const first = parts[0], last = parts[parts.length - 1]
    let from = first.from, to = last.to
    while (/\s/.test(first.node.nodeValue[from])) from++
    while (/\s/.test(last.node.nodeValue[to - 1])) to--
    const at = (node, offset) => fromRange(doc, index, between(doc, [node, offset], [node, offset]))
    return { start: at(first.node, from), end: at(last.node, to) }
}

// How far into the document's text a range starts, from 0 to 1.
export const fractionOf = (doc, range) => {
    let before = 0, total = 0
    for (const node of textNodes(doc)) {
        if (range.comparePoint(node, 0) < 0)
            before += node === range.startContainer ? range.startOffset : node.length
        total += node.length
    }
    return total ? before / total : 0
}

// The one place in the document that reads `wanted` (squeezed), or null when there is none
// or more than one.
const findText = (doc, wanted) => {
    const nodes = textNodes(doc)
    const starts = []
    let all = ''
    for (const node of nodes) {
        starts.push(all.length)
        all += squeeze(node.nodeValue)
    }
    const at = all.indexOf(wanted)
    if (at < 0 || all.indexOf(wanted, at + 1) >= 0) return null
    // Where the nth kept character is.
    const locate = n => {
        let i = starts.length - 1
        while (starts[i] > n) i--
        let left = n - starts[i]
        const text = nodes[i].nodeValue
        for (let offset = 0; offset < text.length; offset++)
            if (kept(text[offset]) && left-- === 0) return [nodes[i], offset]
        return [nodes[i], text.length]
    }
    const [startNode, startOffset] = locate(at)
    const [endNode, endOffset] = locate(at + wanted.length - 1)
    return between(doc, [startNode, startOffset], [endNode, endOffset + 1])
}

// Where a highlight from elsewhere is in `doc`: { range, how }. `how` is 'exact' when its
// XPointers hold its text, 'found' when only the text itself was found, once, and '' (with
// no range) when neither: better no place than a wrong one.
export const placeRange = (doc, start, end, text) => {
    const wanted = squeeze(text)
    if (!wanted) return { range: null, how: '' }
    const a = toRange(doc, start), b = toRange(doc, end)
    if (a.exact && b.exact) {
        const range = between(doc, [a.range.startContainer, a.range.startOffset],
            [b.range.startContainer, b.range.startOffset])
        const here = textOf(doc, range)
        if (here === wanted || (wanted.length >= CUT_SHORT && here.startsWith(wanted)))
            return { range, how: 'exact' }
    }
    const range = findText(doc, wanted)
    return range ? { range, how: 'found' } : { range: null, how: '' }
}
