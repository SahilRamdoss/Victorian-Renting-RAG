"""update models

Revision ID: dc5b6546a8f2
Revises: 
Create Date: 2026-12-17 00:22:42.596946

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'dc5b6546a8f2'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_account_and_chat_tables() -> None:
    op.create_table('users',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('username', sa.String(64), nullable=False, unique=True),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_table('conversations',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_conversations_user_id', 'conversations', ['user_id'])
    op.create_table('messages',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('conversation_id', sa.String(), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', postgresql.ENUM('HUMAN', 'AI', name='role', create_type=False), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_messages_conversation_id', 'messages', ['conversation_id'])
    op.create_table('message_sources',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('message_id', sa.Integer(), sa.ForeignKey('messages.id', ondelete='CASCADE'), nullable=False),
        sa.Column('source', sa.String(), nullable=False),
    )
    op.create_index('ix_message_sources_message_id', 'message_sources', ['message_id'])


def _create_document_tables() -> None:
    op.create_table('documents',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('url', sa.String(), nullable=False),
        sa.Column('lastmod', sa.Date(), nullable=False),
        sa.Column('fetched_last', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_documents_url', 'documents', ['url'], unique=True)
    op.create_table('chunks',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('doc_id', sa.Integer(), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('content', sa.String(), nullable=False),
        sa.Column('embedding', pgvector.sqlalchemy.Vector(1536), nullable=False),
        sa.Column('metadata', postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
    )
    op.create_index('ix_chunks_doc_id', 'chunks', ['doc_id'])
    op.create_index('ix_chunks_embedding_hnsw', 'chunks', ['embedding'],
                    postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})


def _upgrade_from_old_schema() -> None:
    # Remove old tables (children first)
    op.drop_table('userconversationhistorymessages')
    op.drop_table('userconversationhistory')
    op.drop_table('Cache')
    op.drop_table('users')

    _create_account_and_chat_tables()

    op.alter_column('chunks', 'embedding',
                    existing_type=pgvector.sqlalchemy.vector.VECTOR(dim=1536),
                    nullable=False)
    op.alter_column('chunks', 'metadata', server_default=sa.text("'{}'::jsonb"))
    op.create_index('ix_chunks_doc_id', 'chunks', ['doc_id'])


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    inspector = sa.inspect(op.get_bind())

    if inspector.has_table('userconversationhistory'):
        _upgrade_from_old_schema()
    elif not inspector.has_table('users'):
        # Empty database: build everything.
        postgresql.ENUM('HUMAN', 'AI', name='role').create(op.get_bind(), checkfirst=True)
        _create_document_tables()
        _create_account_and_chat_tables()
    # Otherwise the app's startup (create_all) has already built the tables.


def downgrade() -> None:
    raise NotImplementedError("Restore from backup.dump instead")