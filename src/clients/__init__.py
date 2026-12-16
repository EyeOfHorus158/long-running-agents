"""Lifecycle resources: one `ManagedClient` subclass per resource, each behind a cached getter.

`lifecycle.py` starts them in order and stops them in reverse (SPEC section 14.1).
"""
