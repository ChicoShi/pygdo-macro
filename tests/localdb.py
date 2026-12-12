"""Private, disposable MariaDB for this suite. Never read a PyGDO config."""
import getpass
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import mysql.connector
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Database import Database, NopeConverter
from gdo.base.Render import Mode
from gdo.install.Installer import Installer


class LocalDB(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from gdo.macro.module_macro import module_macro
        for cmd in ('mariadb-install-db', 'mariadbd'):
            if not shutil.which(cmd):
                raise unittest.SkipTest(f'Missing {cmd} for socket-only integration tests')
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        base = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        cls.socket = str(base / 'db.sock')
        args = ['--no-defaults', f'--datadir={base}/data']
        subprocess.run(['mariadb-install-db', *args, '--skip-test-db',
                        '--auth-root-authentication-method=socket',
                        '--auth-root-socket-user=' + getpass.getuser()],
                       check=True, stdout=subprocess.DEVNULL)
        server = subprocess.Popen(['mariadbd', *args, '--skip-networking',
                                   '--socket=' + cls.socket, f'--pid-file={base}/pid',
                                   '--innodb-buffer-pool-size=32M', f'--log-error={base}/db.log'])
        def stop():
            server.terminate()
            server.wait(timeout=20)
        stack.callback(stop)
        for _ in range(200):
            if not Path(cls.socket).exists():
                time.sleep(.05)
                continue
            try:
                cls.db = cls.connection()
                break
            except mysql.connector.Error:
                if server.poll() is not None:
                    raise RuntimeError('Test server stopped') from None
                time.sleep(.05)
        else:
            raise RuntimeError('Local database timeout')
        stack.callback(cls.disconnect, cls.db)
        stack.enter_context(patch.object(Application, 'CONFIG', {'debug': {'db': '0'}, 'db': {'name': 'macro_test'}}))
        Application.config.cache_clear()
        stack.callback(Application.config.cache_clear)
        stack.enter_context(patch.object(Application, 'db', return_value=cls.db))
        Cache.init()
        Application.mode(Mode.render_txt)
        cls.db.query('CREATE DATABASE macro_test')
        cls.db.link.database = 'macro_test'
        cls.db.query('CREATE TABLE gdo_user (user_id INT UNSIGNED PRIMARY KEY) ENGINE=InnoDB')
        for table in module_macro().gdo_classes():
            Installer.install_gdo(table)
            Installer.install_gdo_fk(table)

    @classmethod
    def connection(cls):
        db = Database(None, 'macro_test', None, None)
        db.link = mysql.connector.connect(unix_socket=cls.socket, user=getpass.getuser(),
                                          autocommit=True, converter_class=NopeConverter)
        return db

    @staticmethod
    def disconnect(db):
        db.link.close()
        db.link = None

    def setUp(self):
        super().setUp()
        self.db.query('DELETE FROM gdo_user')
        self.db.query('INSERT INTO gdo_user VALUES (42), (43)')
