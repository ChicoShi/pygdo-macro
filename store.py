"""Use the current PyGDO connection, including when a module instance is shared."""
import json
import re
import shlex
from contextlib import closing, contextmanager

from gdo.base.Application import Application

MAX_STEPS = 20


def owner_id(value):
    # Do not let MySQL coerce names, exponents or numeric prefixes to user IDs.
    if not re.fullmatch(r'[1-9][0-9]{0,9}', str(value)) or int(value) > 4294967295:
        raise ValueError('Invalid owner ID.')
    return int(value)


def flag(value):
    # PyGDO's converter returns '0'/'1', ordinary DB-API cursors may return ints.
    return value in (1, '1', b'1')


@contextmanager
def transaction(db):
    outer = db.is_in_transaction()
    with closing(db.cursor()) as cur:
        if outer:
            cur.execute('SAVEPOINT macro_write')
        else:
            db.begin()
        try:
            yield cur
            if outer:
                cur.execute('RELEASE SAVEPOINT macro_write')
            else:
                db.commit()
        except BaseException:
            if outer:
                cur.execute('ROLLBACK TO SAVEPOINT macro_write')
                cur.execute('RELEASE SAVEPOINT macro_write')
            else:
                db.rollback()
            raise


class Store:
    def saved(self, owner, name):
        # The unknown-command path is a single read. Never open legacy files.
        with closing(Application.db().cursor()) as cur:
            cur.execute('SELECT macro_steps, macro_enabled FROM gdo_macro '
                        'WHERE macro_owner=%s AND macro_name=%s', (owner_id(owner), name))
            row = cur.fetchone()
            return (json.loads(row['macro_steps']), flag(row['macro_enabled'])) if row else None

    def manage(self, owner, verb, args):
        owner = owner_id(owner)
        db = Application.db()
        if verb in ('list', 'show', 'preview'):
            with closing(db.cursor()) as cur:
                return self._read(cur, owner, verb, args)
        with transaction(db) as cur:
            # Even the first load (no draft row yet) serializes per user.
            cur.execute('SELECT user_id FROM gdo_user WHERE user_id=%s FOR UPDATE', (owner,))
            if not cur.fetchone():
                raise ValueError('Unknown owner.')
            return self._edit(cur, owner, verb, args)

    @staticmethod
    def _read(cur, owner, verb, args):
        if verb == 'list':
            cur.execute('SELECT macro_name FROM gdo_macro WHERE macro_owner=%s '
                        'ORDER BY macro_name', (owner,))
            return ', '.join(r['macro_name'] for r in cur.fetchall()) or 'No saved macros.'
        if verb == 'show':
            target = owner_id(args[1]) if len(args) > 1 else owner
            cur.execute('SELECT macro_steps FROM gdo_macro WHERE macro_owner=%s '
                        'AND macro_name=%s AND (macro_owner=%s OR macro_visible=1)',
                        (target, args[0], owner))
            row = cur.fetchone()
            if not row:
                raise ValueError('No visible saved macro with that name.')
            return format_steps(args[0], json.loads(row['macro_steps']))
        cur.execute('SELECT draft_name, draft_steps FROM gdo_macrodraft WHERE draft_owner=%s', (owner,))
        draft = cur.fetchone()
        if not draft:
            raise ValueError('Load a macro first.')
        return format_steps(draft['draft_name'], json.loads(draft['draft_steps']))

    @staticmethod
    def _edit(cur, owner, verb, args):
        cur.execute('SELECT draft_name, draft_steps, draft_dirty FROM gdo_macrodraft '
                    'WHERE draft_owner=%s FOR UPDATE', (owner,))
        draft = cur.fetchone()
        if verb == 'load':
            name, = args
            if draft and draft['draft_name'] == name:
                return f'Editing {name}.'
            if draft and flag(draft['draft_dirty']):
                raise ValueError('Save or discard your current draft first.')
            cur.execute('SELECT macro_steps FROM gdo_macro WHERE macro_owner=%s '
                        'AND macro_name=%s FOR UPDATE', (owner, name))
            row = cur.fetchone()
            cur.execute('INSERT INTO gdo_macrodraft (draft_owner,draft_name,draft_steps,draft_dirty) '
                        'VALUES (%s,%s,%s,0) ON DUPLICATE KEY UPDATE draft_name=VALUES(draft_name), '
                        'draft_steps=VALUES(draft_steps), draft_dirty=0',
                        (owner, name, row['macro_steps'] if row else '[]'))
            return f'Editing {name}.'
        if verb in ('visible', 'enabled', 'del'):
            name = args[0]
            key = (owner, name)
            cur.execute('SELECT macro_owner FROM gdo_macro WHERE macro_owner=%s '
                        'AND macro_name=%s FOR UPDATE', key)
            if not cur.fetchone():
                raise ValueError('No saved macro with that name.')
            if verb == 'del':
                if draft and draft['draft_name'] == name and flag(draft['draft_dirty']):
                    raise ValueError('Save or discard your current draft first.')
                cur.execute('DELETE FROM gdo_macro WHERE macro_owner=%s AND macro_name=%s', key)
                cur.execute('DELETE FROM gdo_macrodraft WHERE draft_owner=%s AND draft_name=%s', key)
            else:
                column = {'visible': 'macro_visible', 'enabled': 'macro_enabled'}[verb]
                cur.execute(f'UPDATE gdo_macro SET {column}=%s WHERE macro_owner=%s AND macro_name=%s',
                            (int(args[1]), *key))
            return f'{name}: {verb}.'
        if not draft:
            raise ValueError('Load a macro first.')
        name = draft['draft_name']
        steps = json.loads(draft['draft_steps'])
        if verb == 'add':
            if len(steps) >= MAX_STEPS:
                raise ValueError('Maximum 20 steps.')
            steps.append(args)
            cur.execute('UPDATE gdo_macrodraft SET draft_steps=%s, draft_dirty=1 WHERE draft_owner=%s',
                        (json.dumps(steps), owner))
            return f'{name}: added step {len(steps)}.'
        if verb == 'save':
            if not steps:
                raise ValueError('An empty macro cannot be saved.')
            cur.execute('INSERT INTO gdo_macro (macro_owner,macro_name,macro_steps) '
                        'VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE macro_steps=VALUES(macro_steps)',
                        (owner, name, draft['draft_steps']))
        elif verb != 'discard':
            raise ValueError('Unknown editor command.')
        cur.execute('DELETE FROM gdo_macrodraft WHERE draft_owner=%s', (owner,))
        return f'{name}: ' + ('saved.' if verb == 'save' else 'draft discarded.')


def format_steps(name, steps):
    return '\n'.join([name] + [f'{i}. {shlex.join(step)}' for i, step in enumerate(steps, 1)])
