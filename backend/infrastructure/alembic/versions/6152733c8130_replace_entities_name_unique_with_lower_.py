"""replace entities name unique with lower(name) index

Revision ID: 6152733c8130
Revises: 870223cbf537
Create Date: 2026-08-29 21:37:50.459646

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6152733c8130"
down_revision: str | Sequence[str] | None = "870223cbf537"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    Swap the plain (case-sensitive) unique constraint on `entities.name` for
    a unique functional index on `lower(name)`, so an entity extracted as
    "Manchester United" can never sit beside a lowercase "manchester united"
    as a separate row -- the alias problem the entity feature exists to avoid.
    """
    op.drop_constraint("entities_name_key", "entities", type_="unique")
    op.create_index(
        "uq_entities_lower_name",
        "entities",
        [sa.text("lower(name)")],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("uq_entities_lower_name", table_name="entities")
    op.create_unique_constraint("entities_name_key", "entities", ["name"])
