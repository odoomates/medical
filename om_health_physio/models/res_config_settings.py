from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    health_physio_missed_used = fields.Boolean(related='company_id.health_physio_missed_used', readonly=False)
    health_physio_block_extra = fields.Boolean(related='company_id.health_physio_block_extra', readonly=False)
