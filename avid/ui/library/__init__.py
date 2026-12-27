"""The book libraries, as the sidebar and the library view show them.

- ``manager``: which libraries there are, and each one's options
- ``browser``: the library or shelf on screen: its books, searched, sorted and grouped
- ``scans``: reading the folders into the index, on request or when they change
- ``rows``: how libraries, shelves and books become the list models' rows

Changes flow one way: ``scans`` → ``manager`` → ``browser``.
"""
