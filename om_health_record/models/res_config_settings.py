from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    health_unit_system = fields.Selection(related='company_id.health_unit_system', readonly=False, required=True)
