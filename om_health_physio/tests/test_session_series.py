from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.om_health.tests.common import HealthCommon

SERIES = 'om.health.session.series'


@tagged('post_install', '-at_install')
class TestSessionSeries(HealthCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.series = cls._series(cls.patient)
        cls.other_series = cls._series(cls.other_patient)

    @classmethod
    def _series(cls, patient, **vals):
        return cls.env[SERIES].create(
            {'patient_id': patient.id, 'session_count': 10, 'goal': "Bend the knee", **vals}
        )

    def _session(self, series=None, **vals):
        series = series or self.series
        return self.env['om.health.encounter'].create(
            {
                'patient_id': series.patient_id.id,
                'series_id': series.id,
                'practitioner_id': self.doctor_card.id,
                **vals,
            }
        )

    def _finish(self, session):
        session.action_start()
        session.action_finish()

    def _counts(self, series=None):
        series = series or self.series
        self.env.flush_all()
        self.env.invalidate_all()
        return (series.done_count, series.planned_count, series.left_count, series.to_plan_count)

    def test_counts_after_a_cancelled_and_a_moved_session(self):
        sessions = [self._session() for _i in range(7)]
        for session in sessions[:4]:
            self._finish(session)
        self.assertEqual(self._counts(), (4, 3, 6, 3))
        sessions[4].action_cancel()
        self.assertEqual(self._counts(), (4, 2, 6, 4))
        sessions[5].date = '2031-01-15 10:00:00'
        self.assertEqual(self._counts(), (4, 2, 6, 4))
        self.assertEqual(sessions[5].session_number, 6)

    def test_numbers(self):
        first, second = self._session(), self._session()
        first.action_cancel()
        third = self._session()
        self.assertEqual([first.session_number, second.session_number, third.session_number], [1, 2, 3])
        batch = self.env['om.health.encounter'].create(
            [{'patient_id': self.patient.id, 'series_id': self.series.id} for _i in range(2)]
        )
        self.assertEqual(batch.mapped('session_number'), [4, 5])
        # a visit that is added to a series later gets the next number
        self.visit.series_id = self.series
        self.assertEqual(self.visit.session_number, 6)
        self.visit.series_id = False
        self.assertFalse(self.visit.session_number)

    def test_missed(self):
        session = self._session()
        session.action_miss()
        self.assertEqual(self._counts(), (0, 0, 10, 10))
        self.series.count_missed = True
        self.assertEqual(self._counts(), (0, 0, 9, 9))
        session.action_plan_again()
        self.assertEqual(self._counts(), (0, 1, 10, 9))
        with self.assertRaises(UserError):
            self.visit.action_miss()
        with self.assertRaises(ValidationError):
            self.visit.state = 'missed'

    def test_missed_default_comes_from_the_clinic(self):
        self.assertFalse(self.series.count_missed)
        self.env.company.health_physio_missed_used = True
        self.assertTrue(self._series(self.patient).count_missed)

    def test_extra_sessions_warn_by_default(self):
        series = self._series(self.patient, session_count=1)
        self._session(series)
        self.assertFalse(series.is_over_prescribed)
        self._session(series)
        self.env.invalidate_all()
        self.assertTrue(series.is_over_prescribed)

    def test_extra_sessions_can_be_blocked(self):
        self.env.company.health_physio_block_extra = True
        series = self._series(self.patient, session_count=1)
        self._session(series)
        with self.assertRaises(ValidationError):
            self._session(series)

    def test_a_cancelled_session_frees_its_place(self):
        self.env.company.health_physio_block_extra = True
        series = self._series(self.patient, session_count=1)
        first = self._session(series)
        first.action_cancel()
        self._session(series)
        with self.assertRaises(ValidationError):
            first.action_plan_again()

    def test_one_patient_per_series(self):
        with self.assertRaises(ValidationError):
            self.visit.series_id = self.other_series
        with self.assertRaises(ValidationError):
            self.series.previous_series_id = self.other_series
        self._session()
        with self.assertRaises(ValidationError):
            self.series.patient_id = self.other_patient

    def test_a_closed_series_takes_no_session(self):
        self.series.state = 'closed'
        with self.assertRaises(ValidationError):
            self._session()

    def test_a_series_cannot_continue_itself(self):
        second = self._series(self.patient, previous_series_id=self.series.id)
        with self.assertRaises(ValidationError):
            self.series.previous_series_id = second

    @mute_logger('odoo.sql_db')
    def test_a_series_has_at_least_one_session(self):
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self._series(self.patient, session_count=0)

    def test_a_session_is_of_the_company_of_its_series(self):
        self.series.company_id = self.env['res.company'].create({'name': "Other Clinic"})
        with self.assertRaises(ValidationError):
            self._session()

    def test_merge_of_two_files(self):
        session = self._session(self.other_series)
        self.other_patient._merge_into(self.patient)
        self.assertEqual(self.other_series.patient_id, self.patient)
        self.assertEqual(session.patient_id, self.patient)

    def test_reception_sees_counts_and_dates_only(self):
        self._finish(self._session())
        series = self._as(self.reception, self.series)
        self.assertEqual((series.done_count, series.left_count, series.session_count), (1, 9, 10))
        with mute_logger('odoo.addons.base.models.ir_access', 'odoo.models'):
            with self.assertRaises(AccessError):
                series.read(['goal'])
            with self.assertRaises(AccessError):
                series.write({'session_count': 20})

    def test_who_sees_which_series(self):
        self._session(self.series)
        self._session(self.other_series, practitioner_id=self.other_doctor_card.id)
        both = self.series | self.other_series
        for user, expected in (
            (self.reception, both),
            (self.billing, both),
            (self.manager, both),
            (self.doctor, self.series),
            (self.other_doctor, self.other_series),
            (self.nurse, self.env[SERIES]),
        ):
            with self.subTest(user=user.login):
                self.assertEqual(self._seen(user, SERIES).sorted('id'), expected.sorted('id'))

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_who_writes_a_series(self):
        series = self._as(self.doctor, self.series)
        self.assertEqual(series.goal, "Bend the knee")
        series.write({'session_count': 12})
        for user, record in (
            (self.doctor, self.other_series),
            (self.nurse, self.series),
            (self.billing, self.series),
            (self.manager, self.series),
        ):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._as(user, record).write({'session_count': 3})
        for user in (self.billing, self.manager):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._as(user, self.series).read(['goal'])
        with self.assertRaises(AccessError):
            self.env[SERIES].with_user(self.employee).search([])

    def test_reception_can_plan_a_session(self):
        session = self.env['om.health.encounter'].with_user(self.reception).create(
            {'patient_id': self.patient.id, 'series_id': self.series.id}
        )
        self.assertEqual(session.session_number, 1)

    def test_only_the_goal_is_logged(self):
        self._session()
        before = len(self._logs(self.patient))
        self._as(self.doctor, self.series).web_read({'session_count': {}, 'left_count': {}})
        self.assertEqual(len(self._logs(self.patient)), before)
        self._as(self.doctor, self.series).web_read({'goal': {}})
        self.assertGreater(len(self._logs(self.patient)), before)

    @mute_logger('odoo.addons.base.models.ir_access', 'odoo.models')
    def test_companies(self):
        company = self.env['res.company'].create({'name': "Other Clinic"})
        self.series.company_id = company
        with self.assertRaises(AccessError):
            self._as(self.reception, self.series).read(['session_count'])
