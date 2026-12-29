from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.om_health.tests.common import HealthCommon


@tagged('post_install', '-at_install')
class TestNote(HealthCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.visit.team_ids = cls.nurse_card
        cls.note = cls.env['om.health.note'].with_user(cls.doctor).create(
            {'encounter_id': cls.visit.id, 'body': "<p>Better today</p>"}
        ).with_env(cls.env)
        cls.env.flush_all()

    def _new_note(self, user):
        action = self._as(user, self.visit).action_new_note()
        return Form(self.env['om.health.note'].with_user(user).with_context(**action['context']))

    def test_write_and_sign_from_the_visit(self):
        template = self.env['om.health.note.template'].create({'name': "Visit", 'body': "<h3>Plan</h3>"})
        with self._new_note(self.doctor) as form:
            form.body = "<p>Mine</p>"
            form.template_id = template
        note = form.record.with_env(self.env)
        self.assertEqual(note.body, "<p>Mine</p><h3>Plan</h3>")
        self.assertEqual((note.patient_id, note.encounter_id), (self.patient, self.visit))
        self._as(self.doctor, note).action_sign()
        self.assertEqual((note.state, note.signed_by_id), ('signed', self.doctor))
        with self.assertRaises(UserError):
            note.body = "<p>Changed</p>"
        self.assertEqual(self.visit.note_ids, self.note | note)
        self.assertEqual(self.patient.note_ids, self.note | note)

    def test_an_empty_note_is_not_signed(self):
        self.note.body = "<p><br></p>"
        with self.assertRaises(UserError):
            self.note.action_sign()

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_what_each_role_sees(self):
        self.assertEqual(self._as(self.doctor, self.note).body, "<p>Better today</p>")
        # a nurse of the care team reads, and does not write
        nurse_note = self._as(self.nurse, self.note)
        self.assertEqual(nurse_note.body, "<p>Better today</p>")
        for attempt in (
            lambda: nurse_note.write({'body': "x"}), nurse_note.unlink, nurse_note.action_sign, nurse_note.copy
        ):
            with self.assertRaises(AccessError):
                attempt()
        for user in (self.other_doctor, self.reception, self.billing, self.manager, self.employee):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError):
                    self._as(user, self.note).read(['body'])
        for user in (self.reception, self.billing, self.manager):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError):
                    self._as(user, self.visit).read(['note_ids'])
                with self.assertRaises(AccessError):
                    self._as(user, self.patient).read(['note_ids'])

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_templates_are_for_the_care_roles(self):
        template = self.env['om.health.note.template'].with_user(self.manager).create({'name': "T", 'body': "<p>T</p>"})
        self.assertEqual(self._as(self.doctor, template).name, "T")
        with self.assertRaises(AccessError):
            self._as(self.doctor, template).write({'name': "x"})
        with self.assertRaises(AccessError):
            self._as(self.reception, template).read(['name'])

    def test_the_list_is_not_an_opening(self):
        before = self._logs(self.patient)
        self._as(self.doctor, self.note).web_read({'display_name': {}, 'patient_id': {}, 'author_id': {}, 'state': {}})
        self.assertEqual(self._logs(self.patient), before)
        self._as(self.doctor, self.note).web_read({'body': {}})
        self.assertEqual((self._logs(self.patient) - before).res_model, 'om.health.note')

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_companies(self):
        company = self.env['res.company'].create({'name': "Other Clinic"})
        visit = self.env['om.health.encounter'].create(
            {'patient_id': self.patient.id, 'practitioner_id': self.doctor_card.id, 'company_id': company.id}
        )
        note = self.env['om.health.note'].create({'encounter_id': visit.id, 'body': "<p>x</p>"})
        self.assertEqual(note.company_id, company)
        self.assertEqual(self._seen(self.doctor, 'om.health.note'), self.note)
