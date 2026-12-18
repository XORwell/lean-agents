# 1. SQLite for orders

Status: accepted

## Context

Orders must survive a restart. See #3.

## Decision

Orders live in one SQLite file, written by `src/shop/store.py`. No ORM.

## Consequences

- One writer at a time.
