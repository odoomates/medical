from odoo.exceptions import AccessError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.om_health.tests.common import HealthCommon


@tagged('post_install', '-at_install')
class TestAllergy(HealthCommon):

    def _allergy(self, substance, user=None, sign=True, **vals):
        allergy = self.env['om.health.allergy'].with_user(user or self.doctor).create(
            {'patient_id': self.patient.id, 'substance': substance, **vals}
        )
        if sign:
            allergy.action_sign()
        return allergy.with_env(self.env)

    def _summary(self, user=None):
        return self._as(user or self.doctor, self.visit).allergy_summary

    def test_allergies_are_on_top_of_the_visit(self):
        self.assertFalse(self._summary())
        self._allergy("Pollen", severity='mild')
        self._allergy("Latex", reaction="Rash", severity='severe')
        self._allergy("Nuts")
        self.assertEqual(self._summary(), "Latex (Rash, Severe)\nNuts\nPollen (Mild)")
        self.assertEqual(self._as(self.doctor, self.patient).allergy_summary, self._summary())
        self.assertFalse(self._as(self.other_doctor, self.other_visit).allergy_summary)

    def test_an_allergy_nobody_signed_is_a_warning_too(self):
        self._allergy("Latex", sign=False)
        self.assertEqual(self._summary(), "Latex (not signed)")

    def test_the_signed_allergy_counts_until_the_correction_is_signed(self):
        allergy = self._allergy("Latex")
        draft = self.env['om.health.allergy'].browse(allergy.with_user(self.doctor).action_correct()['res_id'])
        self.assertEqual(self._summary(), "Latex", "not shown twice")
        draft.write({'status': 'resolved', 'correction_reason': "Tested"})
        self.assertEqual(self._summary(), "Latex")
        draft.with_user(self.doctor).action_sign()
        self.assertFalse(self._summary())
        self.assertEqual(self.patient.allergy_ids, allergy | draft, "both versions stay readable")

    def test_add_from_the_visit_and_from_the_patient(self):
        self.visit.team_ids = self.nurse_card
        for record, visit in ((self.visit, self.visit), (self.patient, self.visit.browse())):
            context = self._as(self.nurse, record).action_new_allergy()['context']
            with Form(self.env['om.health.allergy'].with_user(self.nurse).with_context(**context)) as form:
                form.substance = "Latex"
            self.assertEqual((form.record.patient_id, form.record.encounter_id), (self.patient, visit))
            form.record.action_sign()

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_what_each_role_sees(self):
        allergy = self._allergy("Latex")
        self.assertEqual(self._as(self.doctor, allergy).substance, "Latex")
        for user in (self.other_doctor, self.nurse, self.reception, self.billing, self.manager, self.employee):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._as(user, allergy).read(['substance'])
        for user in (self.reception, self.billing, self.manager):
            for fname in ('allergy_summary', 'allergy_ids'):
                with self.subTest(user=user.login, field=fname), self.assertRaises(AccessError):
                    self._as(user, self.patient).read([fname])
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._as(user, self.visit).read(['allergy_summary'])
        self.visit.team_ids = self.nurse_card
        self.assertEqual(self._summary(self.nurse), "Latex")

    def test_a_shared_file_shows_the_allergies_of_every_company(self):
        company = self.env['res.company'].create({'name': "Other Clinic"})
        self.env['om.health.allergy'].create(
            {'patient_id': self.patient.id, 'substance': "Latex", 'company_id': company.id}
        ).action_sign()
        self.assertEqual(self._summary(), "Latex")
        patient = self._as(self.doctor, self.patient)
        self.assertEqual(patient.allergy_summary, "Latex")
        self.assertEqual(patient.allergy_ids.substance, "Latex")

    def test_allergies_follow_a_merged_file(self):
        self._allergy("Latex")
        self.patient._merge_into(self.other_patient)
        self.assertEqual(self._as(self.other_doctor, self.other_patient).allergy_summary, "Latex")

    def test_the_forms_open_for_each_role(self):
        self._allergy("Latex")
        for user in (self.doctor, self.reception, self.billing, self.manager):
            with self.subTest(user=user.login):
                clinical = user == self.doctor
                for record in (self.patient, self.visit):
                    arch = record.with_user(user).get_view(view_type='form')['arch']
                    self.assertEqual('allergy_summary' in arch, clinical)
                    self.assertEqual('note_ids' in arch, clinical)
