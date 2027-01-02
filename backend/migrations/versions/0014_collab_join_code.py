"""wp-collab-e: korte join-code op collab_documents

De UUID-doc-id is onhandig voor APIs maar onleesbaar om hardop te
delen in een klas. join_code is een korte uppercase code
(bv. K7F2QM9X) die typed wordt i.p.v. de UUID — overal waar doc_id
geaccepteerd wordt werkt de code ook (_doc_or_404 resolved beide).
Bestaande rijen krijgen hier direct een code (uniek per document).

Revision ID: 0014_collab_join_code
Revises: 0013_collab_guest_actor
Create Date: 2027-01-02
"""

import secrets

from alembic import op
import sqlalchemy as sa

revision = "0014_collab_join_code"
down_revision = "0013_collab_guest_actor"
branch_labels = None
depends_on = None

_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # geen 0/O/1/I/L


def _code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(8))


def upgrade() -> None:
    op.add_column(
        "collab_documents",
        sa.Column("join_code", sa.String(12), nullable=True))
    op.create_unique_constraint(
        "uq_collab_doc_join_code", "collab_documents", ["join_code"])
    op.create_index("ix_collab_documents_join_code",
                    "collab_documents", ["join_code"])
    # Backfill: elke bestaande doc een eigen code. SQLite+Postgres
    #Compatibel via parameterized UPDATE per rij.
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id FROM collab_documents WHERE join_code IS NULL")
    ).fetchall()
    used = set()
    for (doc_id,) in rows:
        code = _code()
        while code in used:
            code = _code()
        used.add(code)
        bind.execute(
            sa.text("UPDATE collab_documents SET join_code = :c "
                    "WHERE id = :i"),
            {"c": code, "i": doc_id})


def downgrade() -> None:
    op.drop_index("ix_collab_documents_join_code",
                  table_name="collab_documents")
    op.drop_constraint("uq_collab_doc_join_code",
                       "collab_documents", type_="unique")
    op.drop_column("collab_documents", "join_code")
