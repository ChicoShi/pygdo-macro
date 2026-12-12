"""Saved definitions are independent of the owner's current editor slot."""
from gdo.base.GDO import GDO
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_Name import GDT_Name
from gdo.core.GDT_Text import GDT_Text
from gdo.core.GDT_User import GDT_User


class GDO_Macro(GDO):
    def gdo_cached(self):
        return False

    def gdo_columns(self):
        return [
            GDT_User('macro_owner').primary().cascade_delete(),
            GDT_Name('macro_name').case_s().primary(),
            GDT_Text('macro_steps').maxlen(1048576).not_null(),
            GDT_Bool('macro_visible').not_null().initial('0'),
            GDT_Bool('macro_enabled').not_null().initial('1'),
        ]
