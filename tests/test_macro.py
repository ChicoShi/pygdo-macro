"""Exercise the Dog message/parser boundary with an isolated store and connector."""
import importlib.util
from pathlib import Path
import sys
from localdb import LocalDB
from types import SimpleNamespace
from unittest.mock import patch, Mock
from contextlib import ExitStack, nullcontext
from gdo.base.Application import Application
from gdo.base.Message import Message
from gdo.base.Method import Method
from gdo.base.ModuleLoader import ModuleLoader
from gdo.base.Render import Mode
from gdo.base.Trans import Trans
from gdo.base.Events import Events

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gdo.macro',root/'__init__.py',
                                                submodule_search_locations=[str(root)])
module = importlib.util.module_from_spec(spec)
sys.modules['gdo.macro'] = module
spec.loader.exec_module(module)
from gdo.macro.module_macro import module_macro, OPERATIONS
from gdo.macro.store import Store
from importlib import import_module


class Echo(Method):
    calls = []
    def gdo_transactional(self):
        return False
    def has_permission(self,user,display_error=True):
        return True
    def gdo_execute(self):
        self.calls.append(tuple(self._raw_args.pargs))
        return self.empty('ok')


class Denied(Echo):
    def has_permission(self,user,display_error=True):
        return False


class TestMacro(LocalDB):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        super().setUp()
        self.mod = module_macro()
        self.mod.store = Store()
        self.loader = ModuleLoader()
        stack.enter_context(patch.object(Application,"LOADER",self.loader,create=True))
        classes = {'echo':Echo,'denied':Denied}
        for op in OPERATIONS:
            name='delete' if op=='del' else op
            classes['macro.'+op]=getattr(import_module('gdo.macro.method.'+name),name)
        stack.enter_context(patch.dict(self.loader._methods,classes))
        stack.enter_context(patch.dict(self.loader._cache,macro=self.mod))
        stack.enter_context(patch.object(Application,'EVENTS',Events(),create=True))
        self.mod.gdo_subscribe_events()
        stack.enter_context(patch.object(Trans,'message_context',return_value=nullcontext()))
        stack.enter_context(patch.object(Application,'fresh_page'))
        stack.enter_context(patch.object(Application,'set_current_user'))
        stack.enter_context(patch.object(Application,'IS_HTTP',False,create=True))
        stack.enter_context(patch.object(Application,'EVENT_COUNT',0,create=True))
        stack.enter_context(patch.object(Application,'get_page',return_value=SimpleNamespace(
            _top_bar=SimpleNamespace(_fields=[],render=lambda mode:''))))
        stack.enter_context(patch.object(Method,'gdo_session_lock',return_value=None))
        from gdo.macro.command import MacroCommand
        stack.enter_context(patch.object(MacroCommand,'has_permission',return_value=True))
        self.replies=[]
        async def deliver(msg,*args,**kwargs):
            self.replies.append((msg._reply_privately,msg._result))
        stack.enter_context(patch.object(Message,'deliver',deliver))
        self.user=Mock()
        self.user.get_id.return_value='42'
        self.user.get_effective_user.return_value=self.user
        self.user.get_setting_value.return_value=False
        self.server=Mock()
        self.server.get_render_mode.return_value=Mode.render_txt
        self.channel=Mock()
        self.channel.get_trigger.return_value='!'
        self.session=Mock()
        Echo.calls.clear()
        Application.mode(Mode.render_txt)

    async def say(self,text):
        before=len(self.replies)
        msg=Message('!'+text,Mode.render_txt).env_user(self.user).env_server(self.server)
        msg.env_channel(self.channel).env_session(self.session).env_mode(Mode.render_txt)
        await msg.execute()
        self.assertGreater(len(self.replies),before,text)
        return self.replies[-1][1]

    async def test_edit_bind_run_and_clash(self):
        await self.say('macro.load morning')
        await self.say('macro.add echo $1')
        self.assertIn('Save or discard',await self.say('macro.load other'))
        await self.say('macro.save')
        await self.say("""morning 'Team "Chico" && friends'""")
        self.assertEqual(Echo.calls,[('Team "Chico" && friends',)])
        await self.say('macro.enabled morning 0')
        self.assertIn('disabled',await self.say('morning name'))
        await self.say('macro.visible morning 1')
        self.user.get_id.return_value='43'
        self.assertIn('echo',await self.say('macro.show morning 42'))
        self.assertTrue(self.replies[-1][0])
        self.assertIn('No saved',await self.say('macro.enabled morning 1'))
        self.user.get_id.return_value='42'
        with patch.dict(self.loader._methods,morning=Echo):
            await self.say('morning ordinary')
            self.assertEqual(Echo.calls[-1],('ordinary',))

    async def test_error_stops_later_steps(self):
        for command in ['macro.load steps','macro.add echo first','macro.add denied',
                        'macro.add echo last','macro.save']:
            await self.say(command)
        self.assertIn('Stopped at step 2',await self.say('steps'))
        self.assertEqual(Echo.calls,[('first',)])
        self.user.get_id.return_value='43'
        self.assertIn('No visible',await self.say('macro.show steps 42'))

    async def test_saved_version_and_editor_persistence(self):
        for cmd in ('macro.load morning','macro.add echo one','macro.save',
                    'macro.load morning','macro.add echo two'):
            await self.say(cmd)
        self.mod.store=Store()
        await self.say('morning')
        self.assertEqual(Echo.calls,[('one',)])
        self.assertIn('2. echo two',await self.say('macro.preview'))
        await self.say('macro.discard')
        self.assertIn('No saved',await self.say('macro.del absent'))
        await self.say('macro.del morning')
        self.assertIn('No saved',await self.say('macro.list'))

    async def test_missing_argument_limit_and_nested_macro(self):
        await self.say('macro.load limited')
        self.assertIn('ordinary',await self.say('macro.add macro.run other'))
        for _ in range(19):
            await self.say('macro.add echo first')
        await self.say('macro.add echo $2')
        self.assertIn('Maximum',await self.say('macro.add echo overflow'))
        await self.say('macro.save')
        self.assertIn('Missing argument',await self.say('limited only-one'))
        self.assertEqual(Echo.calls,[])

    async def test_unknown_command_two_connections_no_legacy_access(self):
        other = self.connection()
        self.addCleanup(self.disconnect, other)
        other.link.database = 'macro_test'
        with patch('sqlite3.connect', side_effect=AssertionError('legacy file access')):
            for db in (self.db, other):
                with patch.object(Application, 'db', return_value=db):
                    msg = Message('!unknown', Mode.render_txt).env_user(self.user).env_channel(self.channel)
                    await self.mod.route(msg)
                    self.assertEqual('!unknown', msg._message)
                    self.assertFalse(hasattr(msg, '_macro_input'))
            await self.say('macro.load example')
            await self.say('macro.add echo "100% ✓"')
            await self.say('macro.save')
            with patch.object(Application, 'db', return_value=other):
                self.assertEqual(self.mod.store.saved('42', 'example'), ([['echo', '100% ✓']], True))
                self.assertIsNone(self.mod.store.saved('43', 'example'))
                self.assertIsNone(self.mod.store.saved('42', "example' OR '1'='1"))
                with self.assertRaises(ValueError):
                    self.mod.store.manage('43', 'show', ['example', '42x'])

    async def test_outer_transaction(self):
        self.db.begin()
        try:
            self.mod.store.manage('42', 'load', ['example'])
            with self.assertRaises(ValueError):
                self.mod.store.manage('42', 'save', [])
            self.assertTrue(self.db.is_in_transaction())
            self.assertEqual('example', self.mod.store.manage('42', 'preview', []))
        finally:
            self.db.rollback()
        with self.assertRaises(ValueError):
            self.mod.store.manage('42', 'preview', [])

    def legacy(self):
        import sqlite3
        import tempfile
        from contextlib import closing
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'macros.sqlite'
        with closing(sqlite3.connect(path)) as old, old:
            old.execute('CREATE TABLE macro(owner TEXT,name TEXT,steps TEXT,visible INTEGER,enabled INTEGER)')
            old.execute('CREATE TABLE draft(owner TEXT,name TEXT,steps TEXT,dirty INTEGER)')
            old.execute("""INSERT INTO macro VALUES('42','example','[["echo","saved"]]',1,0)""")
            old.execute("""INSERT INTO draft VALUES('42','example','[["echo","draft"]]',1)""")
            old.execute("""INSERT INTO draft VALUES('43','empty','[]',0)""")
        return path

    async def test_import_idempotence_and_conflict(self):
        from gdo.macro.migrate_sqlite import migrate
        path = self.legacy()
        before = path.read_bytes()
        self.assertEqual(('ready', 1, 2), migrate(path))
        self.assertIsNone(self.mod.store.saved('42', 'example'))
        self.assertEqual(('imported', 1, 2), migrate(path, apply=True))
        self.assertEqual(('unchanged', 1, 2), migrate(path, apply=True))
        self.assertEqual(([['echo', 'saved']], False), self.mod.store.saved('42', 'example'))
        self.assertIn('draft', await self.say('macro.preview'))
        self.assertIn('Save or discard', await self.say('macro.load other'))
        self.assertIn('saved', self.mod.store.manage('43', 'show', ['example', '42']))
        self.assertEqual('empty', self.mod.store.manage('43', 'preview', []))
        await self.say('macro.save')
        self.assertEqual(([['echo', 'draft']], False), self.mod.store.saved('42', 'example'))
        self.assertIn('draft', self.mod.store.manage('43', 'show', ['example', '42']))
        with self.assertRaisesRegex(ValueError, 'different data'):
            migrate(path, apply=True)
        self.assertEqual(before, path.read_bytes())

    async def test_import_rolls_back_after_first_insert(self):
        import mysql.connector
        from gdo.macro.migrate_sqlite import migrate
        path = self.legacy()
        self.db.query("CREATE TRIGGER stop_draft BEFORE INSERT ON gdo_macrodraft "
                      "FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='forced failure'")
        self.addCleanup(self.db.query, 'DROP TRIGGER stop_draft')
        with self.assertRaises(mysql.connector.Error):
            migrate(path, apply=True)
        self.assertIsNone(self.mod.store.saved('42', 'example'))
        self.assertFalse(self.db.is_in_transaction())

    async def test_invalid_source_and_orphan_are_rejected(self):
        import sqlite3
        from contextlib import closing
        from gdo.macro.migrate_sqlite import migrate
        path = self.legacy()
        for change in ("UPDATE draft SET owner='99' WHERE owner='43'",
                       "UPDATE macro SET steps='[[]]'",
                       "UPDATE macro SET steps='bad json'"):
            with closing(sqlite3.connect(path)) as old, old:
                old.execute(change)
            with self.assertRaises(ValueError):
                migrate(path, apply=True)
            self.assertIsNone(self.mod.store.saved('42', 'example'))
            self.assertFalse(self.db.is_in_transaction())

    async def test_flags_and_delete_cascade(self):
        store = self.mod.store
        for uid in ('42', '43'):
            store.manage(uid, 'load', ['example'])
            store.manage(uid, 'add', ['echo', uid])
            store.manage(uid, 'save', [])
            store.manage(uid, 'enabled', ['example', '1'])
            store.manage(uid, 'load', ['example'])
        with self.assertRaises(ValueError):
            store.manage('43', 'show', ['example', '42'])
        self.db.query('DELETE FROM gdo_user WHERE user_id=42')
        self.assertIsNone(store.saved('42', 'example'))
        with self.assertRaises(ValueError):
            store.manage('42', 'preview', [])
        self.assertIn('43', store.manage('43', 'preview', []))
        self.assertEqual(([['echo', '43']], True), store.saved('43', 'example'))
