from alembic import op
import sqlalchemy as sa


revision = "004_source_verification_status"
down_revision = "003_search_resume_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("search_sources") as batch_op:
        batch_op.add_column(sa.Column("verification_status", sa.String(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "verification_processed",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "verification_total",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(sa.Column("verification_message", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("search_sources") as batch_op:
        batch_op.drop_column("verification_message")
        batch_op.drop_column("verification_total")
        batch_op.drop_column("verification_processed")
        batch_op.drop_column("verification_status")
