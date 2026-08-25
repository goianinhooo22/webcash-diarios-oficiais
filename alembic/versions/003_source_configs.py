"""Add configurable source definitions without changing existing sources."""

from alembic import op
import sqlalchemy as sa


revision = "003_source_configs"
down_revision = "002_search_source_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "source_configs",
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("transport", sa.String(), nullable=False),
        sa.Column("parser", sa.String(), nullable=False),
        sa.Column("behavior", sa.String(), nullable=False, server_default="generic"),
        sa.Column("base_url", sa.String(), nullable=False),
        sa.Column("search_path", sa.String(), nullable=False),
        sa.Column("list_path", sa.String(), nullable=True),
        sa.Column("download_path_template", sa.String(), nullable=False),
        sa.Column("download_base_url", sa.String(), nullable=True),
        sa.Column("request_config", sa.JSON(), nullable=False),
        sa.Column("parser_config", sa.JSON(), nullable=False),
        sa.Column("normalization_config", sa.JSON(), nullable=False),
        sa.Column("last_validation_status", sa.String(), nullable=True),
        sa.Column("last_validation_error", sa.Text(), nullable=True),
        sa.Column("last_validated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("source_id"),
    )


def downgrade() -> None:
    op.drop_table("source_configs")
