from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.om_health.tests.common import HealthCommon


@tagged('post_install', '-at_install')
class TestCondition(HealthCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.visit.team_ids = cls.nurse_card
        cls.condition = cls.env['om.health.condition'].with_user(cls.doctor).create(
            {'patient_id': cls.patient.id, 'description': "Asthma", 'date_since': '2020-01-01'}
        ).with_env(cls.env)
        cls.env.flush_all()

    def test_a_condition_ends_by_a_correction(self):
        self._as(self.doctor, self.condition).action_sign()
        with self.assertRaises(UserError):
            self.condition.status = 'resolved'
        action = self._as(self.doctor, self.condition).action_correct()
        with Form(self.env['om.health.condition'].with_user(self.doctor).browse(action['res_id'])) as form:
            form.status = 'resolved'
            form.date_until = '2024-01-01'
            form.correction_reason = "No symptoms for a year"
        form.record.action_sign()
        self.assertEqual((self.condition.state, self.condition.status), ('replaced', 'active'))
        self.assertEqual(self.patient.condition_ids, self.condition | form.record.with_env(self.env))

    def test_dates(self):
        with self.assertRaises(ValidationError):
            self.condition.date_until = '2021-01-01'  # still active
        with self.assertRaises(ValidationError):
            self.condition.write({'status': 'resolved', 'date_until': '2019-01-01'})
        with Form(self.condition) as form:
            form.status = 'resolved'
            form.date_until = '2021-01-01'
            form.status = 'active'
        self.assertFalse(self.condition.date_until)

    def test_add_from_the_visit_and_from_the_patient(self):
        for record, visit in ((self.visit, self.visit), (self.patient, self.visit.browse())):
            context = self._as(self.doctor, record).action_new_condition()['context']
            with Form(self.env['om.health.condition'].with_user(self.doctor).with_context(**context)) as form:
                form.description = "Flu"
            self.assertEqual((form.record.patient_id, form.record.encounter_id), (self.patient, visit))

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_what_each_role_sees(self):
        self.assertEqual(self._as(self.doctor, self.condition).description, "Asthma")
        nurse_condition = self._as(self.nurse, self.condition)
        self.assertEqual(nurse_condition.description, "Asthma")
        for attempt in (
            lambda: nurse_condition.write({'details': "x"}), nurse_condition.unlink, nurse_condition.action_sign
        ):
            with self.assertRaises(AccessError):
                attempt()
        for user in (self.other_doctor, self.reception, self.billing, self.manager, self.employee):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._as(user, self.condition).read(['description'])
        for user in (self.reception, self.billing, self.manager):
            for record in (self.patient, self.visit):
                with self.subTest(user=user.login, model=record._name), self.assertRaises(AccessError):
                    self._as(user, record).read(['condition_ids'])

    def test_a_shared_file_shows_the_conditions_of_every_company(self):
        company = self.env['res.company'].create({'name': "Other Clinic"})
        other = self.env['om.health.condition'].create(
            {'patient_id': self.patient.id, 'description': "Diabetes", 'company_id': company.id}
        )
        self.assertEqual(self._seen(self.doctor, 'om.health.condition'), self.condition | other)
