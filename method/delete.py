from gdo.macro.command import MacroCommand


class delete(MacroCommand):
    @classmethod
    def gdo_trigger(cls):
        return 'macro.del'
