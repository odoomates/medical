from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    health_physio_missed_used = fields.Boolean(string="Missed Sessions Count as Used")
    health_physio_block_extra = fields.Boolean(string="Block Sessions beyond the Prescribed Number")
