// Moving through the book: page turns and jumps, one at a time.
//
// foliate ignores a jump while a page is turning, and for a moment after, so everything
// that moves the book goes through turn() or jump(), which wait for the move before.

import { $, sleep, state } from './state.js'

const FADE_MS = 70           // page turns: fade out, turn, fade in

let last = Promise.resolve() // settles when the moves so far are done
let latestJump = null

const queue = move => {
    const view = state.view
    const done = last.then(() => state.view === view ? move() : undefined)
    last = done.catch(() => {})
    return done
}

// A new book does not wait for the old one's moves.
export const forgetMoves = () => {
    last = Promise.resolve()
    $('book').classList.remove('fading')
}

// Page turns in the paged layouts: a quick fade out and in instead of a slide.
const fadeTurn = async f => {
    const book = $('book')
    book.classList.add('fading')
    await sleep(FADE_MS)
    try { await f() } finally {
        requestAnimationFrame(() => book.classList.remove('fading'))
    }
}

export const turn = f => {
    if (!state.view) return
    if (state.layout !== 'scroll')
        return queue(() => fadeTurn(f)).catch(e => console.error('page turn failed', e))
    // Scrolling answers at once, and foliate drops what comes too fast (a held key).
    const done = Promise.resolve(f()).catch(e => console.error('page turn failed', e))
    last = Promise.all([last, done]).then(() => {})
    return done
}

// Go straight to a place. Of several jumps that are waiting only the last one happens;
// resolves to whether this one did.
export const jump = f => {
    const token = latestJump = {}
    return queue(async () => {
        if (token !== latestJump) return false
        await f()
        return true
    })
}
