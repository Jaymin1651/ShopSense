"""Milestone 4: user acceptance testing responses.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    if 'uat_responses' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'uat_responses',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('role', sa.String(20), nullable=False),
        sa.Column('tester', sa.String(120), nullable=False, server_default=''),
        sa.Column('tasks_completed', sa.Integer, nullable=False, server_default='0'),
        sa.Column('tasks_total', sa.Integer, nullable=False, server_default='0'),
        *[sa.Column(c, sa.Integer, nullable=False) for c in
          ('q_overall', 'q_ease', 'q_dashboards', 'q_accuracy', 'q_insights', 'q_speed', 'would_recommend')],
        sa.Column('comments', sa.Text, nullable=False, server_default=''),
        sa.Column('source', sa.String(20), nullable=False, server_default='in_app'),
        sa.Column('created_at', sa.DateTime(timezone=True)),
    )
    op.create_index('ix_uat_responses_role', 'uat_responses', ['role'])
    op.create_index('ix_uat_responses_created_at', 'uat_responses', ['created_at'])


def downgrade():
    op.drop_table('uat_responses')
