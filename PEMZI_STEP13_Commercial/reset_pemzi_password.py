"""Trusted local operator password reset for PEMZI STEP 13 RC1.
Run from the application directory with its original key. No web endpoint.
"""
import argparse
import getpass
import os
from pathlib import Path


def reset_password(g, username, password):
    from pemzi_security.core import PH, validate_id
    validate_id(username)
    if not isinstance(password, str) or not 14 <= len(password) <= 128:
        raise ValueError('Password must contain 14 to 128 characters.')
    hashed = PH.hash(password)
    with g.db() as db:
        db.execute('BEGIN IMMEDIATE')
        g._verify(db)
        u = db.execute('SELECT tenant, project, enabled FROM users WHERE username=?', (username,)).fetchone()
        if u is None:
            raise ValueError('Account not found. No changes made.')
        if not u['enabled']:
            raise ValueError('Account disabled. Reset does not enable accounts.')
        db.execute('UPDATE users SET password_hash=? WHERE username=?', (hashed, username))
        db.execute('DELETE FROM sessions WHERE username=?', (username,))
        db.execute('DELETE FROM attempts WHERE username=?', (username,))
        g._event(db, 'PASSWORD_RESET', 'OPERATOR', u['tenant'], u['project'], username, 'OK')


def main():
    from pemzi_commercial import ROOT
    from pemzi_commercial.cli import paths
    from pemzi_commercial.core import Commercial
    from pemzi_security.core import key_file
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('username')
    args = p.parse_args()
    key = os.environ.get('PEMZI_COMMERCIAL_KEY_FILE')
    if not key:
        p.error('Set PEMZI_COMMERCIAL_KEY_FILE to the existing key path.')
    try:
        root, key = paths(argparse.Namespace(root=os.environ.get('PEMZI_COMMERCIAL_ROOT', str(ROOT/'outputs'/'commercial')), key_file=key, cmd='reset-password'))
        if not (root/'security.sqlite3').is_file() or not key.is_file():
            raise ValueError('Existing database or original key missing. No new store created.')
        g = Commercial(root, key_file(key))
        with g.db() as db:
            row = db.execute('SELECT enabled FROM users WHERE username=?', (args.username,)).fetchone()
        if row is None or not row['enabled']:
            raise ValueError('Account missing or disabled. No password changed.')
        pw = getpass.getpass('New password (14-128 characters): ')
        if pw != getpass.getpass('Confirm new password: '):
            raise ValueError('Passwords differ. No password changed.')
        reset_password(g, args.username, pw)
        print('PASSWORD RESET SUCCESSFUL. Old sessions revoked; account lockout cleared.')
        return 0
    except ValueError as e:
        print(str(e))
        return 1
    except Exception as e:
        print(f'Reset failed ({type(e).__name__}). Verify original key and database. No secrets printed.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
