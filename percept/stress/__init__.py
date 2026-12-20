"""Lean, app-agnostic deterministic UI stress gate."""

from .runner import diff_reports, load_spec, run_spec

__all__ = ["diff_reports", "load_spec", "run_spec"]
