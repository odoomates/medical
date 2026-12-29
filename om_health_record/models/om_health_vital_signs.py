from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import formatLang

UNITS = {
    'temperature_unit': {'metric': 'c', 'us': 'f'},
    'weight_unit': {'metric': 'kg', 'us': 'lb'},
    'height_unit': {'metric': 'cm', 'us': 'in'},
}


class OmHealthVitalSigns(models.Model):
    """What is measured at one moment, signed once. A value that was not measured is 0, and shown empty.

    The unit is kept with the value: nothing is converted, also not when the setting changes later.
    """
    _name = 'om.health.vital.signs'
    _description = "Vital Signs"
    _inherit = ['om.health.entry.mixin']
    _order = 'date desc, id desc'

    encounter_id = fields.Many2one(required=True)
    replaces_id = fields.Many2one('om.health.vital.signs')
    replaced_by_id = fields.Many2one('om.health.vital.signs')
    date = fields.Datetime(string="Measured On", required=True, default=lambda self: fields.Datetime.now())
    temperature = fields.Float(digits=(16, 1))
    temperature_unit = fields.Selection(
        [('c', "°C"), ('f', "°F")], required=True, default=lambda self: self._default_unit('temperature_unit')
    )
    pulse = fields.Integer()
    systolic = fields.Integer(string="Systolic Pressure")
    diastolic = fields.Integer(string="Diastolic Pressure")
    oxygen_saturation = fields.Integer()
    weight = fields.Float(digits=(16, 3))
    weight_unit = fields.Selection(
        [('kg', "kg"), ('lb', "lb")], required=True, default=lambda self: self._default_unit('weight_unit')
    )
    height = fields.Float(digits=(16, 1))
    height_unit = fields.Selection(
        [('cm', "cm"), ('in', "in")], required=True, default=lambda self: self._default_unit('height_unit')
    )

    temperature_text = fields.Char(string="Temperature with Unit", compute='_compute_texts')
    pulse_text = fields.Char(string="Pulse per Minute", compute='_compute_texts')
    pressure_text = fields.Char(string="Blood Pressure", compute='_compute_texts')
    oxygen_text = fields.Char(string="Oxygen", compute='_compute_texts')
    weight_text = fields.Char(string="Weight with Unit", compute='_compute_texts')
    height_text = fields.Char(string="Height with Unit", compute='_compute_texts')

    _values_positive = models.Constraint(
        'CHECK (COALESCE(temperature, 0) >= 0 AND COALESCE(pulse, 0) >= 0 AND COALESCE(systolic, 0) >= 0'
        ' AND COALESCE(diastolic, 0) >= 0 AND COALESCE(weight, 0) >= 0 AND COALESCE(height, 0) >= 0)',
        "A measurement cannot be negative.",
    )
    _oxygen_percentage = models.Constraint(
        'CHECK (COALESCE(oxygen_saturation, 0) BETWEEN 0 AND 100)', "The oxygen saturation is a percentage."
    )

    @api.model
    def _default_unit(self, fname):
        company = self.env['res.company'].browse(self.env.context.get('default_company_id')) or self.env.company
        return UNITS[fname][company.sudo().health_unit_system]

    @api.model
    def _get_measured_fields(self):
        """The fields that count as a measurement. Other apps add theirs."""
        return ['temperature', 'pulse', 'systolic', 'diastolic', 'oxygen_saturation', 'weight', 'height']

    @api.depends(
        'temperature', 'temperature_unit', 'pulse', 'systolic', 'diastolic', 'oxygen_saturation', 'weight',
        'weight_unit', 'height', 'height_unit',
    )
    @api.depends_context('lang')
    def _compute_texts(self):
        for signs in self:
            signs.temperature_text = signs._get_text('temperature', signs._get_unit('temperature_unit'))
            signs.pulse_text = signs._get_text('pulse', "/min")
            signs.oxygen_text = signs._get_text('oxygen_saturation', "%")
            signs.weight_text = signs._get_text('weight', signs._get_unit('weight_unit'))
            signs.height_text = signs._get_text('height', signs._get_unit('height_unit'))
            # one of the two can be missing: it is never shown as 0
            signs.pressure_text = (signs.systolic or signs.diastolic) and (
                f'{signs.systolic or "–"}/{signs.diastolic or "–"} mmHg'
            )

    def _get_unit(self, fname):
        return dict(self._fields[fname].selection)[self[fname]]

    def _get_text(self, fname, unit):
        """The value as it was written, with its unit, or nothing when it was not measured."""
        value = self[fname]
        if not value:
            return False
        precision = self._fields[fname].get_digits(self.env)[1] if self._fields[fname].type == 'float' else 0
        # 3.25 kg and not 3.250 kg, 37.0 °C stays as exact as the thermometer
        digits = precision if precision < 2 else len(f'{value:.{precision}f}'.rstrip('0').partition('.')[2])
        return f'{formatLang(self.env, value, digits=digits)} {unit}'

    def action_sign(self):
        if any(not any(signs[fname] for fname in signs._get_measured_fields()) for signs in self):
            raise UserError(self.env._("Enter at least one measurement before you sign."))
        return super().action_sign()
