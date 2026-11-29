"""Business domains, one package each, in a fixed dependency order (lowest first):

    taxonomy | users -> news -> stories -> engagement -> ranking -> newsletters

A domain imports only domains below it (users may import taxonomy, not the
reverse), through their service modules (`api.domains.<x>.service.<module>`)
or `api.domains.<x>.types`, never `.crud` or `.rules`. Each table is
written by exactly one owning domain; higher domains may read and join lower
domains' tables. See CLAUDE.md "Backend conventions".

Domains move here one at a time from `api/services` and `api/crud` (KER-251..258).
"""
