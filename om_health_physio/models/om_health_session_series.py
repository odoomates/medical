from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.om_health.models.om_health_encounter import OPEN_STATES


class OmHealthSessionSeries(models.Model):
    """A prescribed series of sessions. Each session is a visit."""
    _name = 'om.health.session.series'
    _description = "Series of Sessions"
    _inherit = ['om.health.audit.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = 'date_prescribed desc, id desc'

    # all but the goal
    _health_identity_fields = frozenset(
        {
            'id', 'display_name', 'create_date', 'write_date', 'patient_id', 'practitioner_id', 'company_id',
            'prescriber_id', 'prescriber_name', 'prescriber_registration', 'date_prescribed', 'session_count',
            'previous_series_id', 'state', 'count_missed', 'encounter_ids', 'done_count', 'planned_count',
            'missed_count', 'left_count', 'to_plan_count', 'is_over_prescribed', 'activity_ids', 'activity_state',
            'activity_exception_decoration', 'activity_exception_icon', 'message_needaction',
            'my_activity_date_deadline',
        }
    )

    patient_id = fields.Many2one(
        'om.health.patient', required=True, index=True, ondelete='restrict', tracking=True
    )
    practitioner_id = fields.Many2one(
        'om.health.practitioner', string="Therapist", index=True, ondelete='restrict', tracking=True
    )
    prescriber_id = fields.Many2one(
        'om.health.practitioner', string="Prescribed By", ondelete='restrict', tracking=True
    )
    prescriber_name = fields.Char(string="Outside Prescriber", tracking=True)
    prescriber_registration = fields.Char(string="Registration Number", tracking=True)
    date_prescribed = fields.Date(string="Prescribed On", required=True, default=fields.Date.context_today)
    session_count = fields.Integer(string="Sessions Prescribed", required=True, tracking=True)
    # not tracked: clinical data must not end up in a message
    goal = fields.Text(groups='om_health.group_health_clinical')
    previous_series_id = fields.Many2one(
        'om.health.session.series', string="Continues", index='btree_not_null', ondelete='restrict', copy=False
    )
    state = fields.Selection(
        [('active', "Active"), ('closed', "Closed"), ('cancelled', "Cancelled")],
        string="Status",
        required=True,
        default='active',
        copy=False,
        tracking=True,
    )
    count_missed = fields.Boolean(
        string="Missed Sessions Count as Used",
        compute='_compute_count_missed',
        store=True,
        readonly=False,
        tracking=True,
    )
    company_id = fields.Many2one('res.company', required=True, index=True, default=lambda self: self.env.company)
    encounter_ids = fields.One2many('om.health.encounter', 'series_id', string="Sessions")

    # never stored: a cancelled or a moved session cannot leave a wrong number behind
    done_count = fields.Integer(string="Done", compute='_compute_counts', compute_sudo=True)
    planned_count = fields.Integer(string="Planned", compute='_compute_counts', compute_sudo=True)
    missed_count = fields.Integer(string="Missed", compute='_compute_counts', compute_sudo=True)
    left_count = fields.Integer(string="Left", compute='_compute_counts', compute_sudo=True)
    to_plan_count = fields.Integer(string="Still to Plan", compute='_compute_counts', compute_sudo=True)
    is_over_prescribed = fields.Boolean(compute='_compute_counts', compute_sudo=True)

    _session_count_positive = models.Constraint(
        'CHECK (session_count > 0)', "A series has at least one session."
    )

    @api.depends('patient_id', 'session_count')
    @api.depends_context('lang')
    def _compute_display_name(self):
        for series in self:
            series.display_name = self.env._(
                "%(patient)s: %(count)s sessions", patient=series.patient_id.name or "", count=series.session_count
            )

    @api.depends('company_id')
    def _compute_count_missed(self):
        for series in self:
            series.count_missed = series.company_id.health_physio_missed_used

    @api.depends('session_count', 'count_missed', 'encounter_ids.state')
    def _compute_counts(self):
        for series in self:
            states = series.encounter_ids.mapped('state')
            done = states.count('finished')
            missed = states.count('missed')
            planned = sum(states.count(state) for state in OPEN_STATES)
            used = done + (missed if series.count_missed else 0)
            series.done_count = done
            series.missed_count = missed
            series.planned_count = planned
            series.left_count = max(series.session_count - used, 0)
            series.to_plan_count = max(series.session_count - used - planned, 0)
            series.is_over_prescribed = used + planned > series.session_count

    @api.constrains('patient_id', 'previous_series_id', 'encounter_ids')
    def _check_patient(self):
        for series in self.sudo():
            if series.patient_id.merged_into_id:
                raise ValidationError(self.env._("This file was merged into another one. Use that one."))
            others = series.previous_series_id.patient_id | series.encounter_ids.patient_id
            # while two files are merged, one record can still point to the old file
            if any((other.merged_into_id or other) != series.patient_id for other in others):
                raise ValidationError(self.env._("A series and all that belongs to it are of one patient."))

    @api.constrains('session_count', 'count_missed')
    def _check_extra_sessions(self):
        # sudo: the rule holds for all the sessions, whoever saves
        for series in self.sudo():
            if series.company_id.health_physio_block_extra and series.is_over_prescribed:
                raise ValidationError(
                    self.env._("This is more than the prescribed number. A longer treatment is a new series.")
                )

    @api.constrains('previous_series_id')
    def _check_chain(self):
        if self._has_cycle('previous_series_id'):
            raise ValidationError(self.env._("A series cannot continue itself."))
