"""One-off offline import into already installed GDO tables. No runtime fallback."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from gdo.base.Application import Application
from gdo.macro.store import MAX_STEPS, owner_id, transaction


def _steps(raw, draft):
    steps = json.loads(raw)
    if (not isinstance(steps, list) or len(steps) > MAX_STEPS or (not steps and not draft)
            or any(not isinstance(s, list) or not 1 <= len(s) <= 64
                   or any(not isinstance(arg, str) for arg in s) or not s[0] for s in steps)):
        raise ValueError('Invalid macro steps.')
    return json.dumps(steps)


def _records(rows, draft):
    result = {}
    for owner, name, raw, *flags in rows:
        if not isinstance(name, str) or not re.fullmatch('[a-z0-9][-a-z0-9_]{1,63}', name):
            raise ValueError('Invalid name.')
        if any(f not in (0, 1, '0', '1') for f in flags):
            raise ValueError('Invalid flag.')
        uid = owner_id(owner)
        key = uid if draft else (uid, name)
        if key in result:
            raise ValueError('Duplicate key.')
        result[key] = (uid, name, _steps(raw, draft), *map(int, flags))
    return result


def _current(cur):
    cur.execute('SELECT macro_owner,macro_name,macro_steps,macro_visible,macro_enabled '
                'FROM gdo_macro FOR UPDATE')
    saved = _records(cur.fetchall(), False)
    cur.execute('SELECT draft_owner,draft_name,draft_steps,draft_dirty FROM gdo_macrodraft FOR UPDATE')
    return saved, _records(cur.fetchall(), True)


def migrate(source, *, apply=False):
    uri = Path(source).resolve(strict=True).as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as old:
        old.execute('BEGIN')
        saved = _records(old.execute('SELECT owner,name,steps,visible,enabled FROM macro'), False)
        drafts = _records(old.execute('SELECT owner,name,steps,dirty FROM draft'), True)
    db = Application.db()
    # Read by ordinal, since source and destination use different field names.
    with transaction(db), closing(db.cursor(False)) as cur:
        current = _current(cur)
        if current == (saved, drafts):
            return 'unchanged', len(saved), len(drafts)
        if any(current):
            raise ValueError('Target already contains different data.')
        owners = {uid for uid, name in saved} | drafts.keys()
        for uid in sorted(owners):
            cur.execute('SELECT user_id FROM gdo_user WHERE user_id=%s FOR UPDATE', (uid,))
            if not cur.fetchone():
                raise ValueError('Unknown owner.')
        if not apply:
            return 'ready', len(saved), len(drafts)
        for row in saved.values():
            cur.execute('INSERT INTO gdo_macro '
                        '(macro_owner,macro_name,macro_steps,macro_visible,macro_enabled) '
                        'VALUES (%s,%s,%s,%s,%s)', row)
        for row in drafts.values():
            cur.execute('INSERT INTO gdo_macrodraft '
                        '(draft_owner,draft_name,draft_steps,draft_dirty) VALUES (%s,%s,%s,%s)', row)
        if _current(cur) != (saved, drafts):
            raise ValueError('Read-back failed.')
    return 'imported', len(saved), len(drafts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Write after successful validation')
    opts = parser.parse_args()
    root = Path.cwd()
    if not (root / 'protected/config.toml').is_file():
        parser.error('Run in the configured PyGDO root.')
    Application.init(str(root))
    try:
        state, macros, drafts = migrate(root / 'protected/macro/macros.sqlite', apply=opts.apply)
    except Exception as exc:
        # Connector errors may contain private arguments. Do not print queries.
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        parser.exit(1, f'Migration stopped: {reason}\n')
    print(f'{state}: {macros} macros, {drafts} drafts')


if __name__ == '__main__':
    main()
