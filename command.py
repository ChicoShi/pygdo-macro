"""Chat editor and bounded execution of resolved Dog methods."""
import re
import shlex
from gdo.base.Application import Application
from gdo.base.Message import Message
from gdo.base.Method import Method
from gdo.base.ModuleLoader import ModuleLoader
from gdo.core.GDT_Name import GDT_Name
from gdo.ui.GDT_Error import GDT_Error
from gdo.macro.module_macro import module_macro


def bind(tokens, values):
    bound=[]
    for token in tokens:
        if re.fullmatch(r'\$[1-9][0-9]?',token):
            index=int(token[1:])-1
            if index>=len(values):
                raise ValueError('Missing argument '+token)
            bound.append(values[index])
        else:
            bound.append(token)
    return bound


class MacroCommand(Method):
    def gdo_transactional(self):
        return False

    def gdo_locks_session(self):
        return False

    @classmethod
    def gdo_trigger(cls):
        return 'macro.'+cls.__name__

    async def gdo_execute(self):
        msg=getattr(self,'_message',None)
        request=getattr(msg,'_macro_input',None)
        if not request or request[0]!=self.gdo_trigger()[6:]:
            return self.empty('Use the macro command through Dog.')
        op,tail=request
        owner=str(self._env_user.get_id())
        if op!='run':
            msg.reply_privately()
        try:
            if len(tail)>4000:
                raise ValueError('Input is too long.')
            args=shlex.split(tail)
            limits={'load':(1,1),'show':(1,2),'visible':(2,2),'enabled':(2,2),
                    'del':(1,1),'add':(1,64),'run':(1,64)}
            lo,hi=limits.get(op,(0,0))
            if not lo<=len(args)<=hi:
                raise ValueError(f'Wrong number of arguments for macro.{op}.')
            loader=ModuleLoader.instance()
            if args and op!='add':
                args[0]=args[0].lower()
                if not args[0] or not GDT_Name('name').validate(args[0]):
                    raise ValueError('Invalid macro name.')
                if op in ('load','run') and loader.get_method_type(args[0]):
                    raise ValueError('A Dog command already uses this name.')
            if op in ('visible','enabled') and args[1] not in ('0','1'):
                raise ValueError('Use 0 or 1.')
            if op=='add':
                trigger=msg._env_channel.get_trigger() if msg._env_channel else msg._env_server.get_trigger()
                args[0]=args[0].removeprefix(trigger).lower()
                target=loader.get_method(args[0])
                if not target or isinstance(target,MacroCommand):
                    raise ValueError('Choose an installed ordinary Dog command.')
            store=module_macro.instance().store
            if op=='run':
                saved=store.saved(owner,args[0])
                if not saved or not saved[1]:
                    raise ValueError('Macro missing or disabled.')
                return self.empty(await self.run_steps(msg,saved[0],args[1:]))
            return self.empty(store.manage(owner,op,args))
        except ValueError as exc:
            msg.reply_privately()
            return self.empty(str(exc))

    async def run_steps(self, msg, steps, values):
        # Validate all required argument slots before the first side effect.
        plan=[(name,bind(tokens,values)) for name,*tokens in steps]
        for index,(name,argv) in enumerate(plan,1):
            target=ModuleLoader.instance().get_method(name)
            failed=f'Stopped at step {index} ({name}). Completed: {index-1}. Later steps skipped.'
            if target is None or isinstance(target,MacroCommand):
                return failed
            output=msg.message_copy().message(name)
            try:
                target.env_copy(self)
                target._message=output
                output._method=target
                # Every value is a positional CLI argument, including dash-prefixed values.
                target._raw_args.pargs.extend(argv)
                # Core caches successful checks by user; channel and permissions can change.
                target.CACHE.get(type(target), {}).pop(self._env_user, None)
                if not target.has_permission(self._env_user,False):
                    return failed
                bar=Application.get_page()._top_bar
                before={id(x) for x in bar._fields}
                result=await target.execute()
                error=target.has_error() or isinstance(result,GDT_Error) or any(
                    isinstance(x,GDT_Error) and id(x) not in before for x in bar._fields)
                output.result_gdt(result)
                mode=self._env_server.get_render_mode()
                output.result(output.render_response(mode),mode)
                self._env_session.save()
                await output.deliver()
                if error:
                    return failed
            except Exception:
                return f'Step {index} ({name}) was interrupted. Earlier steps completed: {index-1}. Check its effect before retrying.'
            finally:
                Message.CURRENT=msg
        return f'Completed {len(plan)} steps.'
