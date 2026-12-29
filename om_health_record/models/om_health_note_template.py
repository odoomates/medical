from odoo import fields, models


class OmHealthNoteTemplate(models.Model):
    """The headings a practitioner starts a note from. This is configuration, not patient data."""
    _name = 'om.health.note.template'
    _description = "Note Template"
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    specialty_id = fields.Many2one('om.health.specialty', index='btree_not_null', ondelete='restrict')
    body = fields.Html(string="Text", required=True, translate=True)
    company_id = fields.Many2one('res.company', help="Empty: the template is for all the companies.")
    active = fields.Boolean(default=True)
