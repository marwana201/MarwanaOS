"""MarwanAI provider abstraction layer (G3.2).

Local Ollama and optional cloud providers (Google Gemini) behind one
small contract. The chat UI consumes the same event tuples it already
uses today; providers never see UI code and never log secrets or
request content.
"""
