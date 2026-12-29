from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import ENTRY, LINE, EntryCommon


@tagged('post_install', '-at_install')
class TestEntry(EntryCommon):

    def _sign(self, entry=None, user=None):
        entry = entry or self.entry
        self._as(user or self.doctor, entry).action_sign()
        return entry

    def _correct(self, entry, user=None, sign=True, **vals):
        action = self._as(user or self.doctor, entry).action_correct()
        correction = self.Entry.browse(action['res_id'])
        self._as(user or self.doctor, correction).write({'correction_reason': "Wrong value", **vals})
        return self._sign(correction, user) if sign else correction

    # ------------------------------------------------------------------
    # Draft
    # ------------------------------------------------------------------

    def test_a_new_entry_is_a_draft_of_its_author(self):
        self.assertEqual(self.entry.state, 'draft')
        self.assertEqual(self.entry.author_id, self.doctor)
        self.assertEqual(self.entry.patient_id, self.patient)
        self.assertEqual(self.entry.company_id, self.visit.company_id)
        self._as(self.doctor, self.entry).write({'body': "Changed", 'line_ids': [Command.create({'value': 2})]})
        self._as(self.doctor, self.entry).unlink()

    def test_the_signature_is_not_written_by_hand(self):
        given = {
            'state': 'signed',
            'author_id': self.nurse.id,
            'signed_by_id': self.nurse.id,
            'date_signed': '2020-01-01',
            'replaces_id': self.entry.id,
            'replaced_by_id': self.entry.id,
        }
        for fname, value in given.items():
            with self.subTest(field=fname):
                with self.assertRaises(UserError):
                    self.entry.write({fname: value})
                with self.assertRaises(UserError):
                    self._write_entry(self.doctor, self.visit, **{fname: value})
        defaults = {f'default_{fname}': value for fname, value in given.items()}
        entry = self.Entry.with_user(self.doctor).with_context(**defaults).create({'encounter_id': self.visit.id})
        self.assertEqual((entry.state, entry.author_id), ('draft', self.doctor))
        self.assertFalse(entry.date_signed or entry.signed_by_id or entry.replaces_id or entry.replaced_by_id)

    def test_the_visit_is_the_one_of_the_patient(self):
        with self.assertRaises(ValidationError):
            self._write_entry(self.env.user, self.visit, patient_id=self.other_patient.id)
        other_company = self.env['res.company'].create({'name': "Other Clinic"})
        with self.assertRaises(ValidationError):
            self._write_entry(self.env.user, self.visit, company_id=other_company.id)
        # an allergy, for example, is written without a visit
        self.assertTrue(self.Entry.create({'patient_id': self.patient.id}))

    # ------------------------------------------------------------------
    # Signed
    # ------------------------------------------------------------------

    def test_sign(self):
        self._sign(user=self.nurse_in_team())
        self.assertEqual(self.entry.state, 'signed')
        self.assertEqual(self.entry.author_id, self.doctor)
        self.assertEqual(self.entry.signed_by_id, self.nurse)
        self.assertTrue(self.entry.date_signed)
        with self.assertRaises(UserError):
            self._sign()

    def nurse_in_team(self):
        self.visit.team_ids = self.nurse_card
        return self.nurse

    def test_a_signed_entry_is_never_changed(self):
        self._sign()
        line = self.entry.line_ids
        other = self._write_entry(self.doctor, self.visit)
        for user in (self.doctor, self.env.user):
            entry = self._as(user, self.entry).sudo(user == self.env.user)
            attempts = {
                'write': lambda entry=entry: entry.write({'body': "Changed"}),
                'back to draft': lambda entry=entry: entry.write({'state': 'draft'}),
                'other patient': lambda entry=entry: entry.write({'patient_id': self.other_patient.id}),
                'reason': lambda entry=entry: entry.write({'correction_reason': "No"}),
                'delete': entry.unlink,
                'with a draft': lambda entry=entry: (entry | other.with_env(entry.env)).write({'body': "Changed"}),
                'line from the entry': lambda entry=entry: entry.write({'line_ids': [Command.clear()]}),
                'line changed': lambda entry=entry: line.with_env(entry.env).write({'value': 3}),
                'line deleted': lambda entry=entry: line.with_env(entry.env).unlink(),
                'line added': lambda entry=entry: entry.env[LINE].create({'entry_id': entry.id}),
                'line moved in': lambda entry=entry: other.line_ids.with_env(entry.env).write({'entry_id': entry.id}),
                'line moved out': lambda entry=entry: line.with_env(entry.env).write({'entry_id': other.id}),
            }
            for name, attempt in attempts.items():
                with self.subTest(attempt=name, user=user.login), self.assertRaises(UserError):
                    attempt()
        self.env.invalidate_all()
        self.assertEqual((self.entry.state, self.entry.body, line.value), ('signed', "First", 1.25))

    def test_a_copy_is_a_new_draft(self):
        self._sign()
        copy = self._as(self.doctor, self.entry).copy()
        self.assertEqual((copy.state, copy.body, copy.line_ids.value), ('draft', "First", 1.25))
        self.assertFalse(copy.signed_by_id or copy.date_signed or copy.replaces_id)

    # ------------------------------------------------------------------
    # Correction
    # ------------------------------------------------------------------

    def test_correcting_twice_keeps_three_versions(self):
        first = self._sign()
        draft = self._correct(first, sign=False, body="Second")
        self.assertEqual(first.state, 'signed', "it counts until the correction is signed")
        self.assertEqual(draft.line_ids.value, 1.25)
        second = self._sign(draft)
        third = self._correct(second, body="Third")
        self.assertEqual((first | second | third).mapped('state'), ['replaced', 'replaced', 'signed'])
        self.assertEqual((first | second | third).mapped('body'), ["First", "Second", "Third"])
        self.assertEqual((first.replaced_by_id, second.replaced_by_id), (second, third))
        self.assertEqual((third.replaces_id, second.replaces_id), (second, first))
        self.assertEqual(third.signed_by_id, self.doctor)
        for old in (first, second):
            with self.assertRaises(UserError):
                old.write({'body': "Changed"})
            with self.assertRaises(UserError):
                old.unlink()
            with self.assertRaises(UserError):
                old.action_correct()

    def test_a_correction_needs_a_reason(self):
        self._sign()
        draft = self._correct(self.entry, sign=False, correction_reason="  ")
        with self.assertRaises(UserError):
            self._sign(draft)
        self.assertEqual(self.entry.state, 'signed')

    def test_a_correction_stays_with_the_patient(self):
        self._sign()
        draft = self._correct(self.entry, sign=False)
        draft.write({'encounter_id': self.other_visit.id, 'patient_id': self.other_patient.id})
        with self.assertRaises(UserError):
            draft.action_sign()

    def test_one_correction_at_a_time(self):
        with self.assertRaises(UserError):
            self.entry.action_correct()  # a draft is changed, not corrected
        self._sign()
        draft = self._correct(self.entry, sign=False)
        self.assertEqual(self.entry.action_correct()['res_id'], draft.id)
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            self.entry.copy()._write_signature({'replaces_id': self.entry.id})
        # a correction that was given up leaves the entry as it was
        draft.unlink()
        self.assertEqual(self.entry.state, 'signed')
        self.assertTrue(self._correct(self.entry))

    # ------------------------------------------------------------------
    # Merged files
    # ------------------------------------------------------------------

    def test_a_signed_entry_follows_a_merged_file(self):
        first = self._sign()
        second = self._correct(first)
        draft = self._write_entry(self.doctor, self.visit)
        self.patient._merge_into(self.other_patient)
        self.env.invalidate_all()
        entries = first | second | draft
        self.assertEqual(entries.patient_id, self.other_patient)
        self.assertEqual(entries.mapped('state'), ['replaced', 'signed', 'draft'])
        with self.assertRaises(UserError):
            second.write({'patient_id': self.patient.id})
        with self.assertRaises(ValidationError):
            self.Entry.create({'patient_id': self.patient.id})

    # ------------------------------------------------------------------
    # Roles
    # ------------------------------------------------------------------

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_who_sees_the_entries(self):
        self._sign()
        self.assertEqual(self._seen(self.doctor, ENTRY), self.entry)
        self.assertFalse(self._seen(self.other_doctor, ENTRY))
        self.assertFalse(self._seen(self.nurse, ENTRY))
        self.nurse_in_team()
        self.assertEqual(self._seen(self.nurse, ENTRY), self.entry)
        for user in (self.other_doctor, self.reception, self.billing, self.manager, self.employee):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError):
                    self._as(user, self.entry).read(['body'])
                with self.assertRaises(AccessError):
                    self._as(user, self.entry).action_correct()
                with self.assertRaises(AccessError):
                    self._as(user, self._write_entry(self.doctor, self.visit)).action_sign()

    def test_opening_is_logged(self):
        before = len(self._logs(self.patient))
        self._as(self.doctor, self.entry).web_read({'body': {}})
        self._as(self.doctor, self.entry.line_ids).web_read({'value': {}})
        self.assertEqual(
            set(self._logs(self.patient)[:-before or None].mapped('res_model')), {ENTRY, LINE}
        )
