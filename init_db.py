"""Create the seven business tables in the local PostgreSQL database."""
from db import initialize, DatabaseUnavailable

if __name__ == "__main__":
    try:
        initialize()
        print("PostgreSQL business tables initialized.")
    except DatabaseUnavailable as exc:
        print("Could not initialize PostgreSQL:", exc)
        raise SystemExit(1)
