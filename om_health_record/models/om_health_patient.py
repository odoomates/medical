from odoo import api, fields, models

SEVERITY_ORDER = {'severe': 0, 'moderate': 1, False: 2, 'mild': 3}


class OmHealthPatient(models.Model):
    _inherit = 'om.health.patient'

    allergy_ids = fields.One2many(
        'om.health.allergy', 'patient_id', string="Allergies", groups='om_health.group_health_clinical'
    )
    note_ids = fields.One2many(
        'om.health.note', 'patient_id', string="Clinical Notes", groups='om_health.group_health_clinical'
    )
    condition_ids = fields.One2many(
        'om.health.condition', 'patient_id', string="Conditions", groups='om_health.group_health_clinical'
    )
    vital_signs_ids = fields.One2many(
        'om.health.vital.signs', 'patient_id', string="Vital Signs", groups='om_health.group_health_clinical'
    )
    allergy_summary = fields.Text(
        string="Allergies in Short", compute='_compute_allergy_summary', groups='om_health.group_health_clinical'
    )

    @api.depends(
        'allergy_ids.state', 'allergy_ids.status', 'allergy_ids.replaces_id', 'allergy_ids.substance',
        'allergy_ids.reaction', 'allergy_ids.severity',
    )
    @api.depends_context('lang')
    def _compute_allergy_summary(self):
        severities = dict(self.env['om.health.allergy']._fields['severity']._description_selection(self.env))
        for patient in self:
            # An allergy nobody signed yet is a warning too. The draft of a correction is not:
            # the signed one counts until then.
            allergies = patient.allergy_ids.filtered(
                lambda allergy: allergy.status == 'active'
                and (allergy.state == 'signed' or (allergy.state == 'draft' and not allergy.replaces_id))
            )
            lines = []
            for allergy in allergies.sorted(lambda allergy: SEVERITY_ORDER[allergy.severity]):
                details = [allergy.reaction, severities.get(allergy.severity)]
                if allergy.state == 'draft':
                    details.append(self.env._("not signed"))
                details = ', '.join(filter(None, details))
                lines.append(f'{allergy.substance} ({details})' if details else allergy.substance)
            patient.allergy_summary = '\n'.join(lines)

    def action_new_allergy(self):
        self.ensure_one()
        return self._get_new_entry_action('om.health.allergy')

    def action_new_condition(self):
        self.ensure_one()
        return self._get_new_entry_action('om.health.condition')

    def _get_new_entry_action(self, model, encounter=None):
        """Open the form of a new entry about this patient, of ``encounter`` if there is one."""
        context = {'default_patient_id': self.id}
        if encounter:
            context.update(default_encounter_id=encounter.id, default_company_id=encounter.company_id.id)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env['ir.model']._get(model).name,
            'res_model': model,
            'views': [(False, 'form')],
            'context': context,
        }
