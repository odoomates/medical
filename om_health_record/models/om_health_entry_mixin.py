from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_date


class OmHealthEntryMixin(models.AbstractModel):
    """What a practitioner writes about a patient: a note, an exam, a measurement.

    A draft can be changed. A signed entry is never changed or deleted: a correction is a new entry,
    and the old one stays readable. A model that inherits this mixin points the two links to itself::

        class OmHealthEyeExam(models.Model):
            _name = 'om.health.eye.exam'
            _inherit = ['om.health.entry.mixin']

            replaces_id = fields.Many2one('om.health.eye.exam')
            replaced_by_id = fields.Many2one('om.health.eye.exam')

    It also gives its access rows: the care roles for the patients in their care, and the companies.
    """
    _name = 'om.health.entry.mixin'
    _description = "Clinical Entry"
    _inherit = ['om.health.audit.mixin']
    _order = 'create_date desc, id desc'

    # a list of entries tells that they exist, not what is in them
    _health_identity_fields = frozenset(
        {
            'id', 'display_name', 'create_date', 'write_date', 'patient_id', 'encounter_id', 'company_id', 'author_id',
            'state', 'date_signed', 'signed_by_id', 'replaces_id', 'replaced_by_id',
        }
    )
    # set by the steps of the entry only, whoever asks and also as superuser
    _health_signature_fields = frozenset(
        {'state', 'author_id', 'date_signed', 'signed_by_id', 'replaces_id', 'replaced_by_id'}
    )

    patient_id = fields.Many2one('om.health.patient', required=True, index=True, ondelete='restrict')
    encounter_id = fields.Many2one('om.health.encounter', string="Visit", index=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True, index=True, default=lambda self: self.env.company)
    author_id = fields.Many2one(
        'res.users', string="Written By", required=True, readonly=True, copy=False, ondelete='restrict',
        default=lambda self: self.env.uid,
    )
    state = fields.Selection(
        [
            ('draft', "Draft"),
            ('signed', "Signed"),
            ('replaced', "Replaced"),
        ],
        string="Status",
        required=True,
        readonly=True,
        default='draft',
        index=True,
        copy=False,
    )
    date_signed = fields.Datetime(string="Signed On", readonly=True, copy=False)
    signed_by_id = fields.Many2one('res.users', readonly=True, copy=False, ondelete='restrict')
    replaces_id = fields.Many2one(
        'om.health.entry.mixin', string="Correction Of", readonly=True, copy=False, index='btree_not_null',
        ondelete='restrict',
    )
    replaced_by_id = fields.Many2one(
        'om.health.entry.mixin', readonly=True, copy=False, index='btree_not_null', ondelete='restrict'
    )
    correction_reason = fields.Text(string="Reason for the Correction", copy=False)

    _replaces_unique = models.Constraint('UNIQUE (replaces_id)', "This entry already has a correction.")

    @api.depends_context('lang', 'tz')
    def _compute_display_name(self):
        # nothing clinical: the name shows up in links, titles and messages
        label = self.env['ir.model']._get(self._name).name
        for entry in self:
            entry.display_name = f'{label}, {format_date(self.env, entry.create_date)}' if entry.create_date else label

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.constrains('patient_id', 'encounter_id', 'company_id')
    def _check_visit(self):
        for entry in self.sudo():
            patient, visit = entry.patient_id, entry.encounter_id
            if patient.merged_into_id:
                raise ValidationError(self.env._("This file was merged into another one. Use that one."))
            # while two files are merged, the visit can follow a moment after the entry
            if visit and (visit.patient_id.merged_into_id or visit.patient_id) != patient:
                raise ValidationError(self.env._("The visit is the one of another patient."))
            if visit and visit.company_id != entry.company_id:
                raise ValidationError(self.env._("The visit is the one of another company."))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_signature_fields(*vals_list)
        entries_vals = []
        for vals in vals_list:
            visit = self.env['om.health.encounter'].browse(vals.get('encounter_id'))
            if visit:
                vals = {'patient_id': visit.patient_id.id, 'company_id': visit.company_id.id, **vals}
            # given here, so that a default of the context cannot sign an entry
            unsigned = dict.fromkeys(self._health_signature_fields, False)
            entries_vals.append({**vals, **unsigned, 'state': 'draft', 'author_id': self.env.uid})
        return super().create(entries_vals)

    def write(self, vals):
        self._check_signature_fields(vals)
        if vals and any(entry.state != 'draft' for entry in self) and not self._is_file_merge(vals):
            raise UserError(self.env._("A signed entry cannot be changed. Correct it instead."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(entry.state != 'draft' for entry in self):
            raise UserError(self.env._("A signed entry cannot be deleted. Correct it instead."))

    @api.model
    def _check_signature_fields(self, *vals_list):
        if any(vals.get(fname) for vals in vals_list for fname in self._health_signature_fields - {'state'}) or any(
            vals.get('state', 'draft') != 'draft' for vals in vals_list
        ):
            raise UserError(self.env._("An entry is signed or corrected with its buttons only."))

    def _is_file_merge(self, vals):
        """Whether the entries only follow their patient into the file that theirs was merged into."""
        return set(vals) == {'patient_id'} and all(
            patient.merged_into_id.id == vals['patient_id'] for patient in self.sudo().patient_id
        )

    # ------------------------------------------------------------------
    # Steps of an entry
    # ------------------------------------------------------------------

    def action_open(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'views': [(False, 'form')],
        }

    def action_sign(self):
        if any(entry.state != 'draft' for entry in self):
            raise UserError(self.env._("This entry is already signed. Please refresh the page."))
        for entry in self:
            old = entry.replaces_id
            if old and old.state != 'signed':
                raise UserError(self.env._("The entry you correct was replaced in the meantime."))
            if old and old.patient_id != entry.patient_id:
                raise UserError(self.env._("A correction stays in the file of the same patient."))
            if old and not (entry.correction_reason or '').strip():
                raise UserError(self.env._("Give the reason for the correction before you sign."))
            entry._write_signature(
                {'state': 'signed', 'date_signed': fields.Datetime.now(), 'signed_by_id': self.env.uid}
            )
            if old:
                old._write_signature({'state': 'replaced', 'replaced_by_id': entry.id})

    def action_correct(self):
        """Open a new draft with the same content. The signed entry counts until the draft is signed."""
        self.ensure_one()
        if self.state != 'signed':
            raise UserError(self.env._("Only a signed entry that was not replaced can be corrected."))
        correction = self.search([('replaces_id', '=', self.id)])
        if not correction:
            correction = self.copy()
            correction._write_signature({'replaces_id': self.id})
        return correction.action_open()

    def _write_signature(self, vals):
        """Private, so that nobody can call it from outside. It goes past the checks of ``write``."""
        return super().write(vals)
