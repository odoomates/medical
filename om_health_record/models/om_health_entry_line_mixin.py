from odoo import api, models
from odoo.exceptions import UserError


class OmHealthEntryLineMixin(models.AbstractModel):
    """A line of a clinical entry, as fixed as the entry once that is signed.

    The model gives the name of its link to the entry in ``_health_entry_field``. The one2many of the
    entry needs ``copy=True``, or a correction starts without its lines.
    """
    _name = 'om.health.entry.line.mixin'
    _description = "Line of a Clinical Entry"
    _inherit = ['om.health.audit.mixin']

    _health_entry_field = 'entry_id'

    def _health_get_patient(self):
        return self[self._health_entry_field].patient_id

    def _check_entry_is_draft(self):
        if any(entry.state != 'draft' for entry in self.sudo()[self._health_entry_field]):
            raise UserError(self.env._("A signed entry cannot be changed. Correct it instead."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_entry_is_draft()
        return lines

    def write(self, vals):
        self._check_entry_is_draft()
        result = super().write(vals)
        # a line may have been moved to another entry
        self._check_entry_is_draft()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        self._check_entry_is_draft()
