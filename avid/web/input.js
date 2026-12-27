// Keys and the wheel, in the page and in each book document.

import { jump, turn } from './moves.js'
import { send, state } from './state.js'

// The shortcut a key press stands for, or undefined. Shift may only be how the character
// is typed (Ctrl and + on many keyboards), so without a Shift shortcut it is ignored.
const shortcutFor = (key, mod, shift) => {
    const prefix = mod ? 'ctrl+' : ''
    const name = key.toLowerCase()
    return [shift ? `${prefix}shift+${name}` : '', prefix + name].find(k => state.keys.has(k))
}

// Page keys are handled here so the book document never scrolls on its own; the rest go
// to Python, which decides what they mean.
const onKey = event => {
    const view = state.view
    const { key, ctrlKey, metaKey, altKey, shiftKey } = event
    const mod = ctrlKey || metaKey
    if (event.target?.closest?.('input, textarea, [contenteditable]')) return
    const scroll = state.layout === 'scroll'
    let handled = true
    // With text selected, H highlights it and N opens a note on it; Tab goes to the menu.
    const menuKey = !state.menu || mod || altKey ? ''
        : key === 'Tab' ? 'tab'
        : key.toLowerCase() === 'n' || (key.toLowerCase() === 'h' && state.menu === 'selection') ? key.toLowerCase()
        : ''
    if (menuKey) {
        event.preventDefault()
        event.stopPropagation()
        send('key', menuKey)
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
    else if (!mod && !altKey && key === 'Home') jump(() => view.goToFraction(0))
    else if (!mod && !altKey && key === 'End') jump(() => view.goToFraction(1))
    else handled = false
    if (handled) {
        event.preventDefault()
        event.stopPropagation()
        return
    }
    const shortcut = shortcutFor(key, mod, shiftKey)
    if (shortcut) {
        event.preventDefault()
        event.stopPropagation()
        send('key', shortcut)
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
    turn(() => down ? state.view.next() : state.view.prev())
}

export const watchInput = target => {
    target.addEventListener('keydown', onKey, true)
    target.addEventListener('wheel', onWheel, { passive: false })
}
