"""The reader: what QML binds to while a book is open, and the Python side of its page.

- ``controller``: the open book, its place, contents and saving; owns the others
- ``page``: the web page, as signals and commands
- ``book``: the open book and the place in it
- ``settings``, ``themes``: layout, paper and text settings
- ``bookmarks``, ``search``, ``remote``: one job each, bound to by its popover or banner

Highlights and notes are in ``avid/ui/notes.py``.
"""
