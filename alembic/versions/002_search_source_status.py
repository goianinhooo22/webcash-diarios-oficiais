from alembic import op
import sqlalchemy as sa

revision = "002_search_source_status"
down_revision = "001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("search_sources") as batch_op:
        batch_op.add_column(sa.Column("status", sa.String(), nullable=False, server_default="PENDING"))
        batch_op.add_column(sa.Column("error_type", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("error_message", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("processed_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("search_sources") as batch_op:
        batch_op.drop_column("processed_at")
        batch_op.drop_column("error_message")
        batch_op.drop_column("error_type")
        batch_op.drop_column("status")
