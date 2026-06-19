"""Alembic env for Flask + Flask-SQLAlchemy integration.

This file loads the Flask app defined in `example_app` to access the
`SQLALCHEMY_DATABASE_URI` and the `db.metadata` for autogenerate support.
"""
from __future__ import with_statement

import os
import sys
from logging.config import fileConfig

from alembic import context

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
fileConfig(config.config_file_name)

# Import the Flask app and the SQLAlchemy db
try:
    from example_app import app
    from payments.mercadopago_pix.models import db
except Exception:
    raise

target_metadata = db.metadata


def run_migrations_offline():
    """Run migrations in 'offline' mode."""
    url = app.config.get('SQLALCHEMY_DATABASE_URI') or config.get_main_option('sqlalchemy.url')
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Run migrations in 'online' mode."""
    connectable = None
    # ensure Flask app context so Flask-SQLAlchemy has engine configured
    with app.app_context():
        connectable = db.engine

        with connectable.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)

            with context.begin_transaction():
                context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
