from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0002_paper_error_message"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("papers")}
    if "error_message" not in columns:
        op.add_column("papers", sa.Column("error_message", sa.Text(), nullable=True))


def downgrade():
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("papers")}
    if "error_message" in columns:
        op.drop_column("papers", "error_message")
