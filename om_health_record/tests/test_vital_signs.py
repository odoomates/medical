from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.om_health.tests.common import HealthCommon


@tagged('post_install', '-at_install')
class TestVitalSigns(HealthCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.visit.team_ids = cls.nurse_card
        cls.env.company.health_unit_system = 'metric'

    def _measure(self, user=None, visit=None, **vals):
        return self.env['om.health.vital.signs'].with_user(user or self.nurse).create(
            {'encounter_id': (visit or self.visit).id, **vals}
        ).with_env(self.env)

    def test_a_nurse_measures_and_signs(self):
        context = self._as(self.nurse, self.visit).action_new_vital_signs()['context']
        with Form(self.env['om.health.vital.signs'].with_user(self.nurse).with_context(**context)) as form:
            form.temperature = 37.2
            form.pulse = 72
        signs = form.record.with_env(self.env)
        self._as(self.nurse, signs).action_sign()
        self.assertEqual((signs.state, signs.signed_by_id, signs.encounter_id), ('signed', self.nurse, self.visit))
        with self.assertRaises(UserError):
            signs.pulse = 80
        self.assertEqual(self.patient.vital_signs_ids, signs)
        self.assertEqual(self.visit.vital_signs_ids, signs)

    def test_what_was_not_measured_is_empty_and_never_zero(self):
        signs = self._measure(systolic=120, weight=3.25)
        self.assertEqual((signs.pressure_text, signs.weight_text), ("120/– mmHg", "3.25 kg"))
        self.assertFalse(signs.temperature_text or signs.pulse_text or signs.oxygen_text or signs.height_text)
        signs.write({'diastolic': 80, 'temperature': 37, 'pulse': 72, 'oxygen_saturation': 98})
        signs.write({'height': 50.5, 'weight': 100})
        for fname, text in (
            ('pressure_text', "120/80 mmHg"),
            ('temperature_text', "37.0 °C"),
            ('pulse_text', "72 /min"),
            ('oxygen_text', "98 %"),
            ('height_text', "50.5 cm"),
            ('weight_text', "100 kg"),
        ):
            self.assertEqual(signs[fname], text)

    def test_nothing_measured_is_not_signed(self):
        with self.assertRaises(UserError):
            self._measure().action_sign()

    def test_the_unit_stays_with_the_value(self):
        old = self._measure(temperature=37.2)
        self.env.company.health_unit_system = 'us'
        new = self._measure(temperature=99, weight=150, height=70)
        self.assertEqual((new.temperature_text, new.weight_text, new.height_text), ("99.0 °F", "150 lb", "70.0 in"))
        self.assertEqual(old.temperature_text, "37.2 °C")
        old.action_sign()
        correction = old.browse(old.action_correct()['res_id'])
        self.assertEqual(correction.temperature_text, "37.2 °C", "a correction keeps the unit too")

    @mute_logger('odoo.sql_db')
    def test_impossible_values(self):
        for vals in ({'temperature': -1}, {'pulse': -1}, {'oxygen_saturation': 101}, {'weight': -2}):
            with self.subTest(vals=vals), self.assertRaises(IntegrityError), self.env.cr.savepoint():
                self._measure(**vals)

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_what_each_role_sees(self):
        signs = self._measure(pulse=72)
        for user in (self.nurse, self.doctor):
            self.assertEqual(self._as(user, signs).pulse, 72)
        for user in (self.other_doctor, self.reception, self.billing, self.manager, self.employee):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._as(user, signs).read(['pulse'])
        for user in (self.reception, self.billing, self.manager):
            for record in (self.patient, self.visit):
                with self.subTest(user=user.login, model=record._name), self.assertRaises(AccessError):
                    self._as(user, record).read(['vital_signs_ids'])

    def test_companies(self):
        mine = self._measure(pulse=72)
        company = self.env['res.company'].create({'name': "Other Clinic"})
        visit = self.env['om.health.encounter'].create(
            {'patient_id': self.patient.id, 'practitioner_id': self.doctor_card.id, 'company_id': company.id}
        )
        self._measure(self.env.user, visit, pulse=60)
        self.assertEqual(self._seen(self.doctor, 'om.health.vital.signs'), mine)
