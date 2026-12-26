from contextlib import contextmanager
from psycopg.rows import dict_row

from .database import get_connection


class CompatibleRow(dict):

    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]

        return super().__getitem__(key)


def compatible_row_factory(cursor):

    make_dict = dict_row(cursor)

    def make_row(values):
        return CompatibleRow(make_dict(values))

    return make_row


class PostgresAdapter:

    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=None):

        # Convert existing SQLite positional placeholders.
        query = query.replace("?", "%s")

        return self.connection.execute(query, params)

    def executemany(self, query, params):

        query = query.replace("?", "%s")

        with self.connection.cursor() as cursor:
            cursor.executemany(query, params)


@contextmanager
def postgres_db(write=False):

    with get_connection() as connection:

        if connection.autocommit:
            raise RuntimeError(
                "Database autocommit must be disabled."
            )

        connection.row_factory = compatible_row_factory

        if write:

            connection.execute(
                """
                SET TRANSACTION
                ISOLATION LEVEL READ COMMITTED,
                READ WRITE
                """
            )

            # Serialize application writes to protect
            # checkout, recovery and cart transactions.
            connection.execute(
                "SELECT pg_advisory_xact_lock(%s::bigint)",
                (872345001,)
            )

        else:

            connection.execute(
                """
                SET TRANSACTION
                ISOLATION LEVEL REPEATABLE READ,
                READ ONLY
                """
            )

        yield PostgresAdapter(connection)