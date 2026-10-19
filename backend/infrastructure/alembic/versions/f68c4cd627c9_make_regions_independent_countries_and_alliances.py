"""make regions independent: countries and alliances

Revision ID: f68c4cd627c9
Revises: b7d3e9a1c2f4
Create Date: 2026-10-18 20:00:00.000000

KER-149. Region preferences stop inheriting down a parent tree: a
preference on a country or an alliance applies only to entries tagged with
that exact region, and areas (Europe, Africa, ...) only group countries.

Data:
- `regionkind` becomes `country | alliance | area` (`bloc` -> `alliance`,
  `broad_region` -> `area`, `global` removed).
- Global and Nordics are deleted, with every tag and preference on them.
- Every entry tag on an area or an alliance is deleted: alliance tags were
  assigned under the old rule ("a story from a member country"), so only
  entries classified from now on get alliance tags under the new one
  ("the alliance itself acts").
- Preferences on areas, and every explicit `normal` row, are deleted --
  `normal` is the absence of a row again, as for tags.
- Countries under the EU move to the EU's area (Europe); alliances get no
  parent.
- New `alliance_memberships` table. When the catalog is already seeded,
  NATO is added and EU/NATO memberships are filled in by name; a fresh
  database (migrations run before the seed script) gets them from
  scripts/data/regions.json instead.

The downgrade restores the schema and the parent tree, and re-creates the
Global and Nordics rows, but not the tags and preferences deleted above.
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f68c4cd627c9"
down_revision: str | Sequence[str] | None = "b7d3e9a1c2f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EU_MEMBERS = (
    "Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czech Republic",
    "Denmark", "Estonia", "Finland", "France", "Germany", "Greece", "Hungary",
    "Ireland", "Italy", "Latvia", "Lithuania", "Luxembourg", "Malta",
    "Netherlands", "Poland", "Portugal", "Romania", "Slovakia", "Slovenia",
    "Spain", "Sweden",
)  # fmt: skip
_NATO_MEMBERS = (
    "Albania", "Belgium", "Bulgaria", "Canada", "Croatia", "Czech Republic",
    "Denmark", "Estonia", "Finland", "France", "Germany", "Greece", "Hungary",
    "Iceland", "Italy", "Latvia", "Lithuania", "Luxembourg", "Montenegro",
    "Netherlands", "North Macedonia", "Norway", "Poland", "Portugal",
    "Romania", "Slovakia", "Slovenia", "Spain", "Sweden", "Turkey",
    "United Kingdom", "United States",
)  # fmt: skip

# Regions removed outright, compared on the pre-migration enum's text.
_REMOVED = "SELECT id FROM regions WHERE kind = 'global' OR name = 'Nordics'"


def _execute(sql: str, **params) -> None:
    statement = sa.text(sql)
    for name, value in params.items():
        if isinstance(value, tuple):
            statement = statement.bindparams(sa.bindparam(name, expanding=True))
    op.get_bind().execute(statement, params)


def _swap_kind_enum(values: Sequence[str], mapping: dict[str, str]) -> None:
    """Replaces `regionkind` with an enum of `values`, converting each
    existing value through `mapping` (unmapped values are kept as-is)."""
    cases = " ".join(f"WHEN '{old}' THEN '{new}'" for old, new in mapping.items())
    labels = ", ".join(f"'{value}'" for value in values)
    op.execute("ALTER TYPE regionkind RENAME TO regionkind_old")
    op.execute(f"CREATE TYPE regionkind AS ENUM ({labels})")
    op.execute(
        "ALTER TABLE regions ALTER COLUMN kind TYPE regionkind "
        f"USING (CASE kind::text {cases} ELSE kind::text END)::regionkind"
    )
    op.execute("DROP TYPE regionkind_old")


def _add_members(alliance: str, members: Sequence[str]) -> None:
    _execute(
        "INSERT INTO alliance_memberships (alliance_id, country_id) "
        "SELECT alliance.id, country.id FROM regions AS alliance, regions AS country "
        "WHERE alliance.name = :alliance AND country.name IN :members "
        "ON CONFLICT DO NOTHING",
        alliance=alliance,
        members=tuple(members),
    )


def upgrade() -> None:
    """Upgrade schema."""
    _execute(
        "DELETE FROM news_entry_regions WHERE region_id IN ("
        "SELECT id FROM regions WHERE kind IN ('broad_region', 'bloc') "
        f"UNION {_REMOVED})"
    )
    _execute(
        "DELETE FROM selected_regions WHERE preference = 'normal' OR region_id IN ("
        f"SELECT id FROM regions WHERE kind = 'broad_region' UNION {_REMOVED})"
    )
    # A country under a bloc moves to that bloc's own parent (its area).
    _execute(
        "UPDATE regions AS country SET parent_id = bloc.parent_id "
        "FROM regions AS bloc "
        "WHERE country.parent_id = bloc.id AND bloc.kind = 'bloc'"
    )
    _execute(f"UPDATE regions SET parent_id = NULL WHERE parent_id IN ({_REMOVED})")
    _execute("UPDATE regions SET parent_id = NULL WHERE kind = 'bloc'")
    _execute(f"DELETE FROM regions WHERE id IN ({_REMOVED})")

    _swap_kind_enum(
        ("country", "alliance", "area"),
        {"bloc": "alliance", "broad_region": "area"},
    )

    op.create_table(
        "alliance_memberships",
        sa.Column("alliance_id", sa.String(length=36), nullable=False),
        sa.Column("country_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["alliance_id"], ["regions.id"]),
        sa.ForeignKeyConstraint(["country_id"], ["regions.id"]),
        sa.PrimaryKeyConstraint("alliance_id", "country_id"),
    )
    op.create_index(
        op.f("ix_alliance_memberships_country_id"),
        "alliance_memberships",
        ["country_id"],
        unique=False,
    )

    # Only on an already-seeded catalog; a fresh one gets NATO from the seed.
    _execute(
        "INSERT INTO regions (id, name, kind, parent_id) "
        "SELECT :id, 'NATO', 'alliance', NULL "
        "WHERE EXISTS (SELECT 1 FROM regions WHERE kind = 'country') "
        "AND NOT EXISTS (SELECT 1 FROM regions WHERE name = 'NATO')",
        id=str(uuid.uuid4()),
    )
    _add_members("EU", _EU_MEMBERS)
    _add_members("NATO", _NATO_MEMBERS)


def downgrade() -> None:
    """Downgrade schema."""
    # EU members go back under the EU, and the EU back under Europe.
    _execute(
        "UPDATE regions AS country SET parent_id = eu.id "
        "FROM alliance_memberships AS m JOIN regions AS eu ON eu.id = m.alliance_id "
        "WHERE country.id = m.country_id AND eu.name = 'EU'"
    )
    _execute(
        "UPDATE regions SET parent_id = (SELECT id FROM regions WHERE name = 'Europe') "
        "WHERE name = 'EU'"
    )
    nato = "SELECT id FROM regions WHERE name = 'NATO'"
    _execute(f"DELETE FROM news_entry_regions WHERE region_id IN ({nato})")
    _execute(f"DELETE FROM selected_regions WHERE region_id IN ({nato})")
    op.drop_index(
        op.f("ix_alliance_memberships_country_id"), table_name="alliance_memberships"
    )
    op.drop_table("alliance_memberships")
    _execute(f"DELETE FROM regions WHERE id IN ({nato})")

    _swap_kind_enum(
        ("country", "bloc", "broad_region", "global"),
        {"alliance": "bloc", "area": "broad_region"},
    )

    _execute(
        "INSERT INTO regions (id, name, kind, parent_id) "
        "SELECT :id, 'Global', 'global', NULL "
        "WHERE EXISTS (SELECT 1 FROM regions WHERE kind = 'country')",
        id=str(uuid.uuid4()),
    )
    _execute(
        "INSERT INTO regions (id, name, kind, parent_id) "
        "SELECT :id, 'Nordics', 'bloc', europe.id FROM regions AS europe "
        "WHERE europe.name = 'Europe'",
        id=str(uuid.uuid4()),
    )
