from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import engine_from_config, pool

from freelancer_bot.config import Settings
from freelancer_bot.storage.project_repository import Base

load_dotenv(".env")

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

database_url = Settings.from_env().database_url
if not database_url:
    raise RuntimeError(
        "DATABASE_URL is not set. Add it to .env before running Alembic, for example:\n"
        "DATABASE_URL=postgresql+psycopg2://<user>@localhost:5432/freelancer_bot"
    )
config.set_main_option("sqlalchemy.url", database_url)

target_metadata = Base.metadata


def run_migrations_offline():
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
