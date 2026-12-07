"""S2 — Connected desktop/GUI E2E harness.

Drives the REAL customtkinter Connected windows against a REAL isolated
backend (uvicorn subprocess + temp SQLite DB). Automation happens at the
Tk widget level (find/invoke/insert) inside the live event loop — actual
rendered windows, real HTTP, real DB — plus PIL screenshots for visual
evidence. No mocks of the product path.
"""
