"""Identify named-person and monthly-retirement searches."""

from alembic import op
import sqlalchemy as sa


revision = "004_monthly_retirement_search"
down_revision = "003_source_configs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("searches") as batch_op:
        batch_op.add_column(
            sa.Column(
                "search_type",
                sa.String(),
                nullable=False,
                server_default="NAMED_PERSON",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("searches") as batch_op:
        batch_op.drop_column("search_type")
