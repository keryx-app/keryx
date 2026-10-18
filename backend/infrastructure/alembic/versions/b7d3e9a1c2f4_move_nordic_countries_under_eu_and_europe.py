"""move nordic countries under eu and europe

Revision ID: b7d3e9a1c2f4
Revises: f81aa7638e24
Create Date: 2026-10-18 12:00:00.000000

KER-148. Denmark, Sweden and Finland were seeded under the Nordics bloc,
so an EU preference never reached them. Moves them under the EU, moves
Norway, Iceland and Greenland directly under Europe, and leaves Nordics as
a bloc with no children (a grouping that would need a second parent is a
sibling node, never an ancestor -- see the regional-context spec).

scripts/seed_regions.py never updates an existing region's parent, so
already-seeded databases need this migration; fresh databases get the new
shape from scripts/data/regions.json. Each UPDATE joins on the parent by
name, so it does nothing when the regions or the new parent aren't seeded
yet (migrations run before the seed script).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d3e9a1c2f4"
down_revision: str | Sequence[str] | None = "f81aa7638e24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EU_MEMBERS = ("Denmark", "Sweden", "Finland")
_NON_EU_NORDICS = ("Norway", "Iceland", "Greenland")


def _reparent(children: Sequence[str], parent: str) -> None:
    """Sets the parent of each region in `children` (by name) to the region
    named `parent`. No-op for names that don't exist, and for every child
    if `parent` doesn't exist."""
    op.get_bind().execute(
        sa.text(
            "UPDATE regions AS child SET parent_id = parent.id "
            "FROM regions AS parent "
            "WHERE parent.name = :parent AND child.name IN :children"
        ).bindparams(sa.bindparam("children", expanding=True)),
        {"parent": parent, "children": list(children)},
    )


def upgrade() -> None:
    """Upgrade schema."""
    _reparent(_EU_MEMBERS, "EU")
    _reparent(_NON_EU_NORDICS, "Europe")


def downgrade() -> None:
    """Downgrade schema."""
    _reparent(_EU_MEMBERS + _NON_EU_NORDICS, "Nordics")
