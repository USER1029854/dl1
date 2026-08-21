"""targetsel — upstream target selection for a two-stage audit pipeline.

This stage decides *what gets audited*. It does not look for bugs; it selects
addresses where a bug, if present, would be worth finding and still unclaimed.
Everything here is READ-ONLY: query state, read code, read events, read history.
Never send a transaction or call a state-changing function against live state.
"""
__version__ = "0.1.0"
