"""Audit package (Stage 4): reference extraction, citation matching,
DOI verification, APA checks, and the analysis-run service.

All modules are deterministic and LLM-free; they emit Finding objects
for the risk engine, which remains unchanged.
"""
