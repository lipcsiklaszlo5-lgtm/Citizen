"""Atomic security mutations, including a caller's enclosing receipt transaction."""
from contextlib import contextmanager
import secrets
@contextmanager
def transaction(db):
    if db.in_transaction:
        name='security_'+secrets.token_hex(8)
        db.execute('SAVEPOINT '+name)
        try: yield
        except BaseException:
            db.execute('ROLLBACK TO '+name); db.execute('RELEASE '+name); raise
        else: db.execute('RELEASE '+name)
    else:
        with db:
            db.execute('BEGIN IMMEDIATE'); yield
