Alembic migrations for the Mercado Pago PIX module

Usage:

1. Install Alembic in your environment:

   pip install alembic

2. Configure the database URL in `alembic.ini` or ensure the Flask app
   `example_app.py` sets `SQLALCHEMY_DATABASE_URI`.

3. Create an autogenerate revision:

   alembic revision --autogenerate -m "initial"

4. Apply migrations:

   alembic upgrade head

Notes:
- The `env.py` imports `example_app.app` and uses its app context to
  access `db.metadata`. Ensure the app loads configuration (env vars)
  before running Alembic.
