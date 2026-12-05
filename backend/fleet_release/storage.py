import json
import sqlite3
from contextlib import closing, contextmanager


class Storage:
    def __init__(self, path, initial):
        self.path = path
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS fleet (id INTEGER PRIMARY KEY, state TEXT NOT NULL)"
            )
            connection.execute("INSERT OR IGNORE INTO fleet VALUES (1, ?)", (json.dumps(initial),))

    @staticmethod
    def _read(connection):
        return json.loads(connection.execute("SELECT state FROM fleet WHERE id = 1").fetchone()[0])

    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as connection:
            return self._read(connection)

    @contextmanager
    def update(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            state = self._read(connection)
            yield state
            connection.execute("UPDATE fleet SET state = ? WHERE id = 1", (json.dumps(state),))
