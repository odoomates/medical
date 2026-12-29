from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    health_unit_system = fields.Selection(
        [('metric', "°C, kg, cm"), ('us', "°F, lb, in")], string="Units of the Vital Signs", required=True,
        default='metric',
    )
