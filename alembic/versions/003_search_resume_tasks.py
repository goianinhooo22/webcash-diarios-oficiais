from hashlib import sha256

from alembic import op
import sqlalchemy as sa


revision = "003_search_resume_tasks"
down_revision = "002_search_source_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "search_tasks",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("search_id", sa.String(), nullable=False),
        sa.Column("person_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="PENDING"),
        sa.Column("error_type", sa.String(), nullable=True),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("total_candidates", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_candidates", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["person_id"], ["search_people.id"]),
        sa.ForeignKeyConstraint(["search_id"], ["searches.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "search_id",
            "person_id",
            "source_id",
            name="uq_search_task_person_source",
        ),
    )
    op.create_index("ix_search_tasks_search_status", "search_tasks", ["search_id", "status"])

    # Pesquisas já existentes ganham checkpoints. Fontes concluídas são
    # preservadas; fontes incompletas ficam disponíveis para retomada segura.
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            """
            SELECT people.search_id,
                   people.id AS person_id,
                   sources.source_id,
                   sources.status,
                   sources.processed_at
              FROM search_people AS people
              JOIN search_sources AS sources
                ON sources.search_id = people.search_id
             WHERE sources.selected = 1
            """
        )
    ).mappings()
    insert = sa.text(
        """
        INSERT INTO search_tasks (
            id, search_id, person_id, source_id, status,
            total_candidates, processed_candidates, processed_at
        ) VALUES (
            :id, :search_id, :person_id, :source_id, :status,
            0, 0, :processed_at
        )
        """
    )
    for row in rows:
        stable_key = f"{row['person_id']}:{row['source_id']}"
        task_id = f"task-{sha256(stable_key.encode('utf-8')).hexdigest()[:32]}"
        completed = str(row["status"]) in {"COMPLETED", "ZERO_RESULTS"}
        connection.execute(
            insert,
            {
                "id": task_id,
                "search_id": row["search_id"],
                "person_id": row["person_id"],
                "source_id": row["source_id"],
                "status": "COMPLETED" if completed else "PENDING",
                "processed_at": row["processed_at"] if completed else None,
            },
        )


def downgrade() -> None:
    op.drop_index("ix_search_tasks_search_status", table_name="search_tasks")
    op.drop_table("search_tasks")
