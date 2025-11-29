# -*- coding: utf-8 -*-
# Author: Dr Muhammad - Reyada
# https://www.areyada.com

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Enable/disable feature (master switch)
    product_duplicate_prevention_enabled = fields.Boolean(
        string='Enable Duplicate Prevention',
        default=True,
        config_parameter='product_duplicate_prevention.enabled',
        help="Master switch to enable/disable the entire duplicate prevention feature")

    # Product name duplicate prevention
    product_duplicate_prevention_name_mode = fields.Selection([
        ('block', 'Block - Prevent duplicates'),
        ('warn', 'Warn - Show warning but allow'),
        ('ignore', 'Ignore - No checking')
    ], string='Product Name Duplicate Check',
        default='block',
        config_parameter='product_duplicate_prevention.name_duplicate_mode',
        help="Control how duplicate product names are handled:\n"
             "• Block: Prevent creation/update of duplicate names\n"
             "• Warn: Show warning but allow operation\n"
             "• Ignore: No duplicate checking")

    # Internal reference duplicate prevention
    product_duplicate_prevention_code_mode = fields.Selection([
        ('block', 'Block - Prevent duplicates'),
        ('warn', 'Warn - Show warning but allow'),
        ('ignore', 'Ignore - No checking')
    ], string='Internal Reference Duplicate Check',
        default='block',
        config_parameter='product_duplicate_prevention.code_duplicate_mode',
        help="Control how duplicate internal references are handled:\n"
             "• Block: Prevent creation/update of duplicate codes\n"
             "• Warn: Show warning but allow operation\n"
             "• Ignore: No duplicate checking")

    # Scope configuration
    product_duplicate_prevention_scope = fields.Selection([
        ('global', 'Global - Check across all companies'),
        ('company', 'Per Company - Check within company only')
    ], string='Duplicate Check Scope',
        default='global',
        config_parameter='product_duplicate_prevention.duplicate_scope',
        help="Define the scope for duplicate checking:\n"
             "• Global: Check duplicates across all companies\n"
             "• Per Company: Check duplicates within the current company only")

    # Check variant names
    product_duplicate_prevention_check_variants = fields.Boolean(
        string='Check Variant Names',
        default=False,
        config_parameter='product_duplicate_prevention.check_variant_names',
        help="If enabled, product variant names will also be checked for duplicates")
