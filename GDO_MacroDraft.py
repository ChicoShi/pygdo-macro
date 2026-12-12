from gdo.base.GDO import GDO
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_Name import GDT_Name
from gdo.core.GDT_Text import GDT_Text
from gdo.core.GDT_User import GDT_User


class GDO_MacroDraft(GDO):
    def gdo_cached(self):
        return False

    def gdo_columns(self):
        return [
            GDT_User('draft_owner').primary().cascade_delete(),
            GDT_Name('draft_name').case_s().not_null(),
            GDT_Text('draft_steps').maxlen(1048576).not_null(),
            GDT_Bool('draft_dirty').not_null().initial('0'),
        ]
