"""add user track (programmer/designer)

Revision ID: b7d4e2a9c1f3
Revises: 7c2e4b9a1d60
Create Date: 2026-12-20

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d4e2a9c1f3"
down_revision: Union[str, None] = "7c2e4b9a1d60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enum names (not values) to match SQLAlchemy's default Enum storage.
    op.add_column(
        "users",
        sa.Column(
            "track",
            sa.Enum("PROGRAMMER", "DESIGNER", name="membertrack"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "track")
