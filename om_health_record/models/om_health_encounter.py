from odoo import fields, models


class OmHealthEncounter(models.Model):
    _inherit = 'om.health.encounter'

    note_ids = fields.One2many(
        'om.health.note', 'encounter_id', string="Notes", groups='om_health.group_health_clinical'
    )
    condition_ids = fields.One2many(
        'om.health.condition', 'encounter_id', string="Conditions", groups='om_health.group_health_clinical'
    )
    vital_signs_ids = fields.One2many(
        'om.health.vital.signs', 'encounter_id', string="Vital Signs", groups='om_health.group_health_clinical'
    )
    allergy_summary = fields.Text(related='patient_id.allergy_summary', groups='om_health.group_health_clinical')

    def action_new_note(self):
        self.ensure_one()
        return self.patient_id._get_new_entry_action('om.health.note', self)

    def action_new_allergy(self):
        self.ensure_one()
        return self.patient_id._get_new_entry_action('om.health.allergy', self)

    def action_new_condition(self):
        self.ensure_one()
        return self.patient_id._get_new_entry_action('om.health.condition', self)

    def action_new_vital_signs(self):
        self.ensure_one()
        return self.patient_id._get_new_entry_action('om.health.vital.signs', self)
