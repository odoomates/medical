from odoo import Command, fields, models

from odoo.addons.om_health.tests.common import HealthCommon

ENTRY = 'om.health.test.entry'
LINE = 'om.health.test.entry.line'


class EntryCommon(HealthCommon):
    """A model that exists only for these tests, used as an app uses the mixins."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._add_test_models()
        cls._add_access(ENTRY, "[('patient_id', 'any', [('in_my_care', '=', True)])]")
        cls._add_access(LINE, "[('entry_id', 'any', [])]")
        cls.Entry = cls.env[ENTRY]
        cls.entry = cls._write_entry(cls.doctor, cls.visit)
        cls.env.flush_all()

    @classmethod
    def _add_test_models(cls):
        from odoo.orm.model_classes import add_to_registry  # noqa: PLC0415

        class TestEntry(models.Model):
            _module = None
            _name = ENTRY
            _description = "Entry of the Tests"
            _inherit = ['om.health.entry.mixin']

            replaces_id = fields.Many2one(ENTRY)
            replaced_by_id = fields.Many2one(ENTRY)
            body = fields.Text()
            line_ids = fields.One2many(LINE, 'entry_id', copy=True)

        class TestEntryLine(models.Model):
            _module = None
            _name = LINE
            _description = "Line of the Tests"
            _inherit = ['om.health.entry.line.mixin']

            entry_id = fields.Many2one(ENTRY, required=True, ondelete='cascade')
            value = fields.Float()

        cls.addClassCleanup(cls._remove_test_models)
        for model in (TestEntry, TestEntryLine):
            add_to_registry(cls.registry, model)
        cls.registry._setup_models__(cls.env.cr, [])
        cls.registry.init_models(cls.env.cr, [ENTRY, LINE], {'module': 'om_health_record'})

    @classmethod
    def _remove_test_models(cls):
        for name in (ENTRY, LINE):
            del cls.registry.models[name]
        cls.registry._setup_models__(cls.env.cr)

    @classmethod
    def _add_access(cls, model, domain):
        cls.env['ir.access'].create(
            {
                'name': model,
                'model_id': cls.env['ir.model']._get_id(model),
                'group_id': cls.env.ref('om_health.group_health_clinical').id,
                'operation': 'crud',
                'domain': domain,
            }
        )

    @classmethod
    def _write_entry(cls, user, visit, **vals):
        entry = cls.env[ENTRY].with_env(cls.env(user=user, su=False)).create(
            {'encounter_id': visit.id, 'body': "First", 'line_ids': [Command.create({'value': 1.25})], **vals}
        )
        return entry.with_env(cls.env)
