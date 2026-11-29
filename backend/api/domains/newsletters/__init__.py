"""Newsletters: each reader's email newsletter -- the preference and send slot,
the hourly scheduling run, the summary (topic ranking and paragraphs), writing
and sending each delivery, one-click unsubscribe -- plus the email templates and
the admin's new-account notification.

Owned tables (only this domain writes them): `newsletter_preferences`,
`newsletter_deliveries`, `summaries`, `summary_topics`,
`summary_topic_entries`. The email client itself is `api.platform.email`.

Newsletters is the top domain: it imports any lower domain (service modules and
types) and `api.platform`.

Other code imports `api.domains.newsletters.service.<module>` or
`api.domains.newsletters.types`. `.crud` and `.rules` are private to the
domain.
"""
