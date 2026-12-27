"""OPDS catalogs: the sidebar's list and the catalog view (design frames 10–13).

- ``controller``: browsing, and downloading from the page on screen; owns the others
- ``accounts``: the saved catalogs: adding, testing, signing in, their status
- ``clients``: one HTTP client per catalog, shared with the downloads
- ``covers``: fetching covers into a cache folder
- ``rows``: the list models and how feed entries become their rows
"""
