"""External systems behind swappable contracts: CMS, email, fax, voice, e-sign, payments, portal.

Everything here is a stub today. Each kind has a protocol in `base.py` shaped after the real API it
stands in for, and `REGISTRY` picks the implementation by name (A23). This package imports only
`src.models` and `src.config`.
"""
