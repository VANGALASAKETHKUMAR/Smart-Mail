"""session registry + password-reset nonce

Revision ID: b2f1a3c4d5e6
Revises: 3820e7a8db00
Create Date: 2026-10-13 22:40:00.000000

Adds the server-side session table (bound to JWT ``jti`` claims) and the
single-use password-reset nonce columns on ``users``.

Downgrade drops the new table and columns; existing tokens issued before this
revision (no ``jti``) are rejected by ``get_current_user`` and clients re-login.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2f1a3c4d5e6'
down_revision: Union[str, None] = '3820e7a8db00'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('password_reset_nonce_hash', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('password_reset_nonce_expires_at', sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        'user_sessions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('label', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('user_sessions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_user_sessions_user_id'), ['user_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('user_sessions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_user_sessions_user_id'))

    op.drop_table('user_sessions')

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('password_reset_nonce_expires_at')
        batch_op.drop_column('password_reset_nonce_hash')