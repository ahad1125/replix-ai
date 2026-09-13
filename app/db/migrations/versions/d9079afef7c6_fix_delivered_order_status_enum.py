"""fix delivered order status enum

Revision ID: d9079afef7c6
Revises: 73c1b115746b
Create Date: 2026-09-12 16:33:21.353546

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "d9079afef7c6"
down_revision: Union[str, Sequence[str], None] = "73c1b115746b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Rename the incorrectly-cased enum value."""
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_enum
                WHERE enumtypid = 'orderstatus'::regtype
                AND enumlabel = 'DELIVERED'
            ) THEN
                ALTER TYPE orderstatus
                RENAME VALUE 'DELIVERED' TO 'delivered';
            END IF;
        END
        $$;
    """)


def downgrade() -> None:
    """Restore the original enum value."""
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_enum
                WHERE enumtypid = 'orderstatus'::regtype
                AND enumlabel = 'delivered'
            ) THEN
                ALTER TYPE orderstatus
                RENAME VALUE 'delivered' TO 'DELIVERED';
            END IF;
        END
        $$;
    """)