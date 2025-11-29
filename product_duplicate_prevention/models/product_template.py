# -*- coding: utf-8 -*-
# Author: Dr Muhammad - Reyada
# https://www.areyada.com

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
import logging

_logger = logging.getLogger(__name__)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model
    def _normalize_value(self, value):
        """Normalize a value for comparison (trim and lowercase)"""
        if not value:
            return ''
        return str(value).strip().lower()

    @api.model
    def _get_duplicate_check_config(self):
        """Get current configuration for duplicate checking"""
        ICP = self.env['ir.config_parameter'].sudo()
        return {
            'enabled': ICP.get_param('product_duplicate_prevention.enabled', 'True') == 'True',
            'name_mode': ICP.get_param('product_duplicate_prevention.name_duplicate_mode', 'block'),
            'code_mode': ICP.get_param('product_duplicate_prevention.code_duplicate_mode', 'block'),
            'scope': ICP.get_param('product_duplicate_prevention.duplicate_scope', 'global'),
            'check_variants': ICP.get_param('product_duplicate_prevention.check_variant_names', 'False') == 'True',
        }

    def _build_duplicate_domain(self, field_name, normalized_value, exclude_id=None):
        """Build domain for duplicate checking"""
        config = self._get_duplicate_check_config()
        
        # Base domain - using SQL for case-insensitive comparison
        domain = []
        
        # Exclude current record if updating
        if exclude_id:
            domain.append(('id', '!=', exclude_id))
        
        # Company scope
        if config['scope'] == 'company' and self.env.company:
            domain.append(('company_id', 'in', [False, self.env.company.id]))
        
        return domain

    def _check_duplicate_name(self, name, exclude_id=None):
        """Check for duplicate product names"""
        config = self._get_duplicate_check_config()
        
        if not config['enabled'] or config['name_mode'] == 'ignore':
            return None
        
        if not name or not name.strip():
            return None
        
        normalized_name = self._normalize_value(name)
        domain = self._build_duplicate_domain('name', normalized_name, exclude_id)
        
        # Use SQL for case-insensitive search
        query = """
            SELECT id, name
            FROM product_template
            WHERE LOWER(TRIM(CAST(name AS text))) = %s
        """
        params = [normalized_name]
        
        if exclude_id:
            query += " AND id != %s"
            params.append(exclude_id)
        
        if config['scope'] == 'company' and self.env.company:
            query += " AND (company_id IS NULL OR company_id = %s)"
            params.append(self.env.company.id)
        
        query += " LIMIT 1"
        
        self.env.cr.execute(query, params)
        duplicate = self.env.cr.fetchone()
        
        if duplicate:
            existing_product = self.browse(duplicate[0])
            return {
                'id': duplicate[0],
                'name': duplicate[1],
                'display_name': existing_product.display_name,
            }
        
        return None

    @api.constrains('name')
    def _check_name_uniqueness(self):
        """Validate product name uniqueness based on configuration"""
        config = self._get_duplicate_check_config()
        
        if not config['enabled'] or config['name_mode'] == 'ignore':
            return
        
        for template in self:
            if not template.name or not template.name.strip():
                continue
            
            duplicate = template._check_duplicate_name(template.name, template.id)
            
            if duplicate and config['name_mode'] == 'block':
                raise ValidationError(_(
                    "Product Name Duplicate Detected!\n\n"
                    "The product name '%s' already exists.\n"
                    "Conflicting Product: %s (ID: %s)\n\n"
                    "Please use a different name or check the duplicate prevention settings."
                ) % (template.name, duplicate['display_name'], duplicate['id']))

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to check for duplicates before creation and pass default_code via context"""
        config = self._get_duplicate_check_config()
        
        if config['enabled'] and config['name_mode'] == 'block':
            for vals in vals_list:
                if 'name' in vals and vals.get('name'):
                    duplicate = self._check_duplicate_name(vals['name'])
                    if duplicate:
                        raise ValidationError(_(
                            "Product Name Duplicate Detected!\n\n"
                            "The product name '%s' already exists.\n"
                            "Conflicting Product: %s (ID: %s)\n\n"
                            "Please use a different name or check the duplicate prevention settings."
                        ) % (vals['name'], duplicate['display_name'], duplicate['id']))
        
        # Prepare context with default_code if provided
        ctx = dict(self.env.context)
        for vals in vals_list:
            if 'default_code' in vals and vals.get('default_code'):
                code = vals['default_code']
                if code and str(code).strip():
                    # Pass the code via context so variants can inherit it immediately
                    ctx['template_default_code'] = code
                    _logger.info("Setting template_default_code in context: %s", code)
                    break  # Only first one matters for single creation
        
        # Create the templates with context
        templates = super(ProductTemplate, self.with_context(**ctx)).create(vals_list)
        
        # Force flush to database to ensure template data is persisted
        templates.flush_recordset()
        _logger.info("Flushed template recordset to database")
        
        # After creation and flush, propagate default_code to any placeholder variants
        for template, vals in zip(templates, vals_list):
            if 'default_code' in vals and vals.get('default_code'):
                code = vals['default_code']
                if code and str(code).strip():
                    # Update any variants that were auto-created with placeholder codes
                    placeholder_variants = template.product_variant_ids.filtered(lambda v: v.is_placeholder_code)
                    if placeholder_variants:
                        _logger.info("Propagating default_code '%s' from new template %s to %d placeholder variants", 
                                   code, template.id, len(placeholder_variants))
                        placeholder_variants.write({
                            'default_code': code,
                            'is_placeholder_code': False
                        })
        
        return templates

    def write(self, vals):
        """Override write to check for duplicates before update and propagate default_code to variants"""
        config = self._get_duplicate_check_config()
        
        if config['enabled'] and 'name' in vals and vals.get('name'):
            if config['name_mode'] == 'block':
                for template in self:
                    duplicate = template._check_duplicate_name(vals['name'], template.id)
                    if duplicate:
                        raise ValidationError(_(
                            "Product Name Duplicate Detected!\n\n"
                            "The product name '%s' already exists.\n"
                            "Conflicting Product: %s (ID: %s)\n\n"
                            "Please use a different name or check the duplicate prevention settings."
                        ) % (vals['name'], duplicate['display_name'], duplicate['id']))
            elif config['name_mode'] == 'warn':
                for template in self:
                    duplicate = template._check_duplicate_name(vals['name'], template.id)
                    if duplicate:
                        _logger.warning(
                            "Product name duplicate warning: '%s' already exists in product %s (ID: %s)",
                            vals['name'], duplicate['display_name'], duplicate['id']
                        )
        
        # Pass default_code via context if being updated
        ctx = dict(self.env.context)
        if 'default_code' in vals and vals.get('default_code'):
            code = vals['default_code']
            if code and str(code).strip():
                ctx['template_default_code'] = code
                _logger.info("Setting template_default_code in context for write: %s", code)
        
        # Execute the write with context
        result = super(ProductTemplate, self.with_context(**ctx)).write(vals)
        
        # Force flush to database
        self.flush_recordset()
        _logger.info("Flushed template recordset after write")
        
        # If default_code was updated, propagate to variants with placeholder codes
        if 'default_code' in vals:
            new_code = vals.get('default_code')
            if new_code and str(new_code).strip():
                for template in self:
                    # Update variants that have placeholder codes
                    placeholder_variants = template.product_variant_ids.filtered(lambda v: v.is_placeholder_code)
                    if placeholder_variants:
                        _logger.info("Propagating default_code '%s' from template %s to %d placeholder variants", 
                                   new_code, template.id, len(placeholder_variants))
                        placeholder_variants.write({
                            'default_code': new_code,
                            'is_placeholder_code': False
                        })
        
        return result
