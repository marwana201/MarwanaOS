"""MarwanAI Reimagined — R4a web foundation (feature-flagged).

Isolated HTML/JS + pywebview presentation layer. All AI services remain
in ``core/*`` and are reached only through :mod:`bridge`, which enforces
Bridge Contract v1 (envelopes, validation, typed errors, read-only/mock
ops for this phase). Nothing here mutates provider, consent, tool-policy
or session state beyond explicitly allowlisted read operations.
"""
