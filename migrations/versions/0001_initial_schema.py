from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    existing_tables = set(inspect(bind).get_table_names())

    if "papers" not in existing_tables:
        op.create_table(
            "papers",
            sa.Column("paper_id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("title", sa.String(length=500), nullable=False),
            sa.Column("authors", sa.String(), nullable=True),
            sa.Column("year", sa.Integer(), nullable=True),
            sa.Column("abstract", sa.Text(), nullable=True),
            sa.Column("doi", sa.String(length=200), nullable=True, unique=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("journal", sa.String(length=300), nullable=True),
            sa.Column("file_path", sa.String(length=500), nullable=True),
            sa.Column("status", sa.String(length=50), nullable=True),
            sa.Column("ingested_at", sa.DateTime(), nullable=True)
        )

    if "annotations" not in existing_tables:
        op.create_table(
            "annotations",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("paper_id", sa.String(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True)
        )
    annotation_indexes = {
        index["name"] for index in inspect(bind).get_indexes("annotations")
    }
    if "ix_annotations_paper_id" not in annotation_indexes:
        op.create_index("ix_annotations_paper_id", "annotations", ["paper_id"])

    if "question_history" not in existing_tables:
        op.create_table(
            "question_history",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("paper_id", sa.String(), nullable=True),
            sa.Column("answer_summary", sa.Text(), nullable=True),
            sa.Column("asked_at", sa.DateTime(), nullable=True)
        )
    history_indexes = {
        index["name"] for index in inspect(bind).get_indexes("question_history")
    }
    if "ix_question_history_asked_at" not in history_indexes:
        op.create_index("ix_question_history_asked_at", "question_history", ["asked_at"])


def downgrade():
    pass
