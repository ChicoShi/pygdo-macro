"""Route ordinary connector input before the core parses nested commands."""
from functools import cached_property

from gdo.base.Application import Application
from gdo.base.GDO_Module import GDO_Module
from gdo.base.ModuleLoader import ModuleLoader
from gdo.macro.store import Store

OPERATIONS = {'load','add','save','discard','show','preview','list','del','visible','enabled','run'}


class module_macro(GDO_Module):
    @cached_property
    def store(self):
        return Store(Application.file_path('protected/macro'))

    def gdo_subscribe_events(self):
        self.subscribe('new_message',self.route)

    async def route(self, msg):
        trigger = msg._env_channel.get_trigger() if msg._env_channel else msg._env_server.get_trigger()
        if not trigger or not msg._message.startswith(trigger) or not msg._env_user:
            return
        words = msg._message[len(trigger):].split(maxsplit=1)
        if not words:
            return
        name = words[0].lower()
        tail = words[1] if len(words)>1 else ''
        owner = msg._env_user.get_id()
        if not owner or not msg._env_user.is_persisted():
            return
        if name.startswith('macro.') and name[6:] in OPERATIONS:
            op = name[6:]
        elif ModuleLoader.instance().get_method_type(name) is None and self.store.saved(str(owner),name):
            op,tail = 'run',name+' '+tail
        else:
            return
        msg._macro_input = (op,tail)
        msg.message(trigger+'macro.'+op)
