from alembic import context
from sqlalchemy import create_engine
import os

config = context.config
url = (config.attributes.get("sqlalchemy_url")
       or os.environ.get("CHANGE_GUARD_DB_URL")
       or config.get_main_option("sqlalchemy.url"))
engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=None, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
