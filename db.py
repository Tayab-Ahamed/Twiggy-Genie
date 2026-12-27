import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./twiggy.db")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


url = database_url()
options = {}
if url.startswith("postgresql"):
    # Neon pools on the server. Do not retain TCP connections across function freezes.
    options = {"poolclass": NullPool, "connect_args": {
        "connect_timeout": 10, "keepalives": 1, "keepalives_idle": 5,
        "keepalives_interval": 5, "keepalives_count": 2, "tcp_user_timeout": 15000,
    }}
engine = create_engine(url, pool_pre_ping=True, **options)
if url.startswith("postgresql"):
    @event.listens_for(engine, "begin")
    def transaction_limits(connection):
        # Transaction-local settings work with Neon's transaction pooler and do not
        # leak to the next borrower or rely on unsupported startup parameters.
        connection.exec_driver_sql(
            "SELECT set_config('statement_timeout', '15000', true), "
            "set_config('lock_timeout', '5000', true)"
        ).close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass

