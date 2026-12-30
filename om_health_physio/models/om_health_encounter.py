from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.om_health.models.om_health_encounter import OmHealthEncounter as Encounter


class OmHealthEncounter(models.Model):
    _inherit = 'om.health.encounter'

    _health_identity_fields = Encounter._health_identity_fields | {'series_id', 'session_number'}

    state = fields.Selection(selection_add=[('missed', "Missed")], ondelete={'missed': 'set cancelled'})
    series_id = fields.Many2one(
        'om.health.session.series', string="Series", index='btree_not_null', ondelete='restrict', copy=False
    )
    # set once: a session that is moved keeps its number
    session_number = fields.Integer(string="Session", readonly=True, copy=False)

    _session_number_unique = models.Constraint(
        'UNIQUE (series_id, session_number)', "This series already has a session with this number."
    )

    def _get_next_session_number(self, series_id):
        # sudo: the numbers of all the sessions count, also of those the user does not see
        last = self.sudo().search([('series_id', '=', series_id)], order='session_number desc', limit=1)
        return last.session_number + 1

    @api.model_create_multi
    def create(self, vals_list):
        numbers = {}
        for vals in vals_list:
            if series_id := vals.get('series_id', self.env.context.get('default_series_id')):
                numbers[series_id] = numbers.get(series_id) or self._get_next_session_number(series_id)
                vals['session_number'] = numbers[series_id]
                numbers[series_id] += 1
        return super().create(vals_list)

    def write(self, vals):
        if 'series_id' not in vals:
            return super().write(vals)
        for encounter in self:
            changes = dict(vals)
            if encounter.series_id.id != vals['series_id']:
                changes['session_number'] = (
                    self._get_next_session_number(vals['series_id']) if vals['series_id'] else 0
                )
            super(OmHealthEncounter, encounter).write(changes)
        return True

    @api.constrains('series_id', 'patient_id', 'company_id', 'state')
    def _check_series(self):
        # sudo: the rules hold for the whole series, whoever saves
        for encounter in self.sudo():
            series = encounter.series_id
            if not series:
                if encounter.state == 'missed':
                    raise ValidationError(self.env._("Only a session of a series can be missed."))
                continue
            patient, other = encounter.patient_id, series.patient_id
            # while two files are merged, one record can still point to the old file
            if (patient.merged_into_id or patient) != (other.merged_into_id or other):
                raise ValidationError(self.env._("A session is of the patient of its series."))
            if encounter.company_id != series.company_id:
                raise ValidationError(self.env._("A session is of the company of its series."))
        self.sudo().series_id._check_extra_sessions()

    @api.constrains('series_id')
    def _check_series_active(self):
        if any(encounter.series_id and encounter.series_id.state != 'active' for encounter in self.sudo()):
            raise ValidationError(self.env._("Sessions are added to an active series only."))

    def action_miss(self):
        self._check_step('planned')
        if not all(encounter.series_id for encounter in self):
            raise UserError(self.env._("Only a session of a series can be missed."))
        self.write({'state': 'missed'})

    def action_plan_again(self):
        # a session marked as missed by mistake
        missed = self.filtered(lambda encounter: encounter.state == 'missed')
        missed.write({'state': 'planned'})
        return super(OmHealthEncounter, self - missed).action_plan_again()
