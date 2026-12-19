"""Chat: readers asking questions about a story and getting answers grounded
in Keryx's coverage (KER-303 onwards) -- the daily and per-conversation
limits, and the log of every completed question and answer, kept 90 days to
check answer quality.

Owned tables (only this domain writes them): `chat_messages`.

Chat is the top domain: it imports any lower domain (service modules and
types) and `api.platform`.

Other code imports `api.domains.chat.service.<module>` or
`api.domains.chat.types`. `.crud` and `.rules` are private to the domain.
"""
