from odoo import fields, models


class OmHealthAllergy(models.Model):
    """What a patient does not tolerate. It belongs to the patient, not to one visit."""
    _name = 'om.health.allergy'
    _description = "Allergy"
    _inherit = ['om.health.entry.mixin']

    replaces_id = fields.Many2one('om.health.allergy')
    replaced_by_id = fields.Many2one('om.health.allergy')
    substance = fields.Char(required=True, help="A medicine, a food, a material...")
    reaction = fields.Char(help="What happened, in plain words.")
    severity = fields.Selection([('mild', "Mild"), ('moderate', "Moderate"), ('severe', "Severe")])
    status = fields.Selection(
        [('active', "Active"), ('resolved', "Resolved")], string="Allergy Status", required=True, default='active'
    )
