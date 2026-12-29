from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import is_html_empty


class OmHealthNote(models.Model):
    """What the practitioner writes down about a visit."""
    _name = 'om.health.note'
    _description = "Note"
    _inherit = ['om.health.entry.mixin']

    encounter_id = fields.Many2one(required=True)
    replaces_id = fields.Many2one('om.health.note')
    replaced_by_id = fields.Many2one('om.health.note')
    template_id = fields.Many2one(
        'om.health.note.template', string="Template", ondelete='set null', store=False,
        help="Its text is added to the note.",
    )
    body = fields.Html(string="Note")

    @api.onchange('template_id')
    def _onchange_template_id(self):
        if self.template_id:
            # what is already written is never lost
            written = Markup() if is_html_empty(self.body) else self.body
            self.body = written + self.template_id.body

    def action_sign(self):
        if any(is_html_empty(note.body) for note in self):
            raise UserError(self.env._("Write the note before you sign it."))
        return super().action_sign()
