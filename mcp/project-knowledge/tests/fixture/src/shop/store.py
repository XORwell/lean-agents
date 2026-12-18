import sqlite3


def open_store(path):
    """Open the order store (see ADR 1)."""
    return sqlite3.connect(path)
