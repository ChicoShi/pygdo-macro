"""Personal macro definitions and persistent per-user edit slots."""
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

MAX_STEPS = 20


class Store:
    def __init__(self, directory):
        directory = Path(directory)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / 'macros.sqlite'
        self.path.touch(mode=0o600, exist_ok=True)
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS macro(
                owner TEXT, name TEXT, steps TEXT NOT NULL, visible INTEGER DEFAULT 0,
                enabled INTEGER DEFAULT 1, PRIMARY KEY(owner,name))""")
            db.execute("""CREATE TABLE IF NOT EXISTS draft(
                owner TEXT PRIMARY KEY, name TEXT, steps TEXT NOT NULL, dirty INTEGER NOT NULL)""")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def manage(self, owner, verb, args):
        with self.transaction() as db:
            draft = db.execute('SELECT * FROM draft WHERE owner=?',(owner,)).fetchone()
            if verb == 'load':
                name, = args
                if draft and draft['name'] == name:
                    return f'Editing {name}.'
                if draft and draft['dirty']:
                    raise ValueError('Save or discard your current draft first.')
                saved = db.execute('SELECT steps FROM macro WHERE owner=? AND name=?',(owner,name)).fetchone()
                db.execute('INSERT OR REPLACE INTO draft VALUES(?,?,?,0)',(owner,name,saved[0] if saved else '[]'))
                return f'Editing {name}.'
            if verb == 'list':
                return ', '.join(row[0] for row in db.execute(
                    'SELECT name FROM macro WHERE owner=? ORDER BY name',(owner,))) or 'No saved macros.'
            if verb == 'show':
                name = args[0]
                target = args[1] if len(args)>1 else owner
                row = db.execute('SELECT * FROM macro WHERE owner=? AND name=? AND (owner=? OR visible=1)',
                                 (target,name,owner)).fetchone()
                if row is None:
                    raise ValueError('No visible saved macro with that name.')
                return format_steps(name,json.loads(row['steps']))
            if verb in ('visible','enabled','del'):
                name = args[0]
                if verb == 'del':
                    if draft and draft['name']==name and draft['dirty']:
                        raise ValueError('Save or discard your current draft first.')
                    changed = db.execute('DELETE FROM macro WHERE owner=? AND name=?',(owner,name))
                    db.execute('DELETE FROM draft WHERE owner=? AND name=?',(owner,name))
                else:
                    changed = db.execute(f'UPDATE macro SET {verb}=? WHERE owner=? AND name=?',
                                         (int(args[1]),owner,name))
                if not changed.rowcount:
                    raise ValueError('No saved macro with that name.')
                return f'{name}: {verb}.'
            if not draft:
                raise ValueError('Load a macro first.')
            name,steps = draft['name'],json.loads(draft['steps'])
            if verb == 'add':
                if len(steps)>=MAX_STEPS:
                    raise ValueError('Maximum 20 steps.')
                steps.append(args)
                db.execute('UPDATE draft SET steps=?,dirty=1 WHERE owner=?',(json.dumps(steps),owner))
                return f'{name}: added step {len(steps)}.'
            if verb == 'preview':
                return format_steps(name,steps)
            if verb == 'save':
                if not steps:
                    raise ValueError('An empty macro cannot be saved.')
                db.execute("""INSERT INTO macro(owner,name,steps) VALUES(?,?,?)
                    ON CONFLICT(owner,name) DO UPDATE SET steps=excluded.steps""",(owner,name,draft['steps']))
            elif verb != 'discard':
                raise ValueError('Unknown editor command.')
            db.execute('DELETE FROM draft WHERE owner=?',(owner,))
            return f'{name}: '+('saved.' if verb=='save' else 'draft discarded.')

    def saved(self, owner, name):
        with closing(sqlite3.connect(self.path)) as db:
            row=db.execute('SELECT steps,enabled FROM macro WHERE owner=? AND name=?',(owner,name)).fetchone()
        return (json.loads(row[0]),bool(row[1])) if row else None


def format_steps(name, steps):
    import shlex
    return '\n'.join([name]+[f'{i}. {shlex.join(step)}' for i,step in enumerate(steps,1)])
