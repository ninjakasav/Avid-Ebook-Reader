// What the page's modules share: the open book and its settings, and the way to Python.

export const state = {
    bridge: null,
    view: null,
    layout: 'two',
    theme: null,
    font: {},                // from Python's `font` command, sent before any book
    keys: new Set(),         // shortcuts to pass on, as 'ctrl+b'
    title: '',
    bookmarks: [],
    annotations: new Map(),  // cfi → { cfi, color }
    menu: '',
    location: null,
    searching: null,
    opening: Promise.resolve(),
}

export const send = (slot, value) => {
    if (!state.bridge) return
    state.bridge[slot](typeof value === 'string' ? value : JSON.stringify(value ?? {}))
}

export const fail = message => {
    console.error(message)
    const el = $('message')
    el.textContent = message
    el.hidden = false
    send('failed', String(message))
}

export const $ = id => document.getElementById(id)
export const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
