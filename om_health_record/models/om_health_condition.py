from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmHealthCondition(models.Model):
    """A diagnosis or a health problem, in the words of the practitioner."""
    _name = 'om.health.condition'
    _description = "Condition"
    _inherit = ['om.health.entry.mixin']

    replaces_id = fields.Many2one('om.health.condition')
    replaced_by_id = fields.Many2one('om.health.condition')
    description = fields.Char(string="Condition", required=True)
    status = fields.Selection(
        [('active', "Active"), ('resolved', "Resolved")], string="Condition Status", required=True, default='active'
    )
    date_since = fields.Date(string="Since")
    date_until = fields.Date(string="Until")
    details = fields.Text()

    @api.constrains('status', 'date_since', 'date_until')
    def _check_dates(self):
        for condition in self:
            if condition.date_until and condition.status == 'active':
                raise ValidationError(self.env._("An active condition has no end date."))
            if condition.date_since and condition.date_until and condition.date_until < condition.date_since:
                raise ValidationError(self.env._("A condition cannot end before it starts."))

    @api.onchange('status')
    def _onchange_status(self):
        if self.status == 'active':
            self.date_until = False
