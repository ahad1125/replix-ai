"""update_paymentstatus_enum

Revision ID: a1b2c3d4e5f6
Revises: 363957c24925
Create Date: 2026-11-26 01:45:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '363957c24925'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Update paymentstatus enum to include unpaid and refunded."""
    with op.get_context().autocommit_block():
        op.execute("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_enum e
                    JOIN pg_type t ON e.enumtypid = t.oid
                    WHERE t.typname = 'paymentstatus' AND e.enumlabel = 'pending'
                ) THEN
                    ALTER TYPE paymentstatus RENAME VALUE 'pending' TO 'unpaid';
                END IF;
            END $$;
        """)
        op.execute("ALTER TYPE paymentstatus ADD VALUE IF NOT EXISTS 'refunded'")


def downgrade() -> None:
    """Revert paymentstatus enum value name."""
    with op.get_context().autocommit_block():
        op.execute("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_enum e
                    JOIN pg_type t ON e.enumtypid = t.oid
                    WHERE t.typname = 'paymentstatus' AND e.enumlabel = 'unpaid'
                ) THEN
                    ALTER TYPE paymentstatus RENAME VALUE 'unpaid' TO 'pending';
                END IF;
            END $$;
        """)

