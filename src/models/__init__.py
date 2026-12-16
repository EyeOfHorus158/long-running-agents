"""Data shapes shared by every layer: Pydantic v2 models with `extra="forbid"`, plus a few
frozen dataclasses for values that live only in memory (SPEC section 7).

This package is the bottom layer: it imports nothing else from `src` except `src.config`.
"""
