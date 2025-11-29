# -*- coding: utf-8 -*-
# Author: Dr Muhammad - Reyada
# https://www.areyada.com

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
import logging
import re

_logger = logging.getLogger(__name__)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    is_placeholder_code = fields.Boolean(
        string="Is Placeholder Code",
        default=False,
        help="Indicates if the internal reference is a system-generated placeholder that should be replaced by the user."
    )

    @api.model
    def _normalize_value(self, value):
        """Normalize a value for comparison (trim and lowercase)"""
        if not value:
            return ''
        return str(value).strip().lower()

    @api.model
    def _is_placeholder_pattern(self, code):
        """Check if code matches placeholder pattern (1810-XXXXX)"""
        if not code:
            return False
        return bool(re.match(r'^1810-\d{5}$', str(code).strip()))

    @api.model
    def _validate_default_code_format(self, code, skip_placeholder_check=False):
        """
        Validate internal reference format.
        Returns: (is_valid: bool, error_message: str or None)
        """
        _logger.info("--- DEBUG: Validating Internal Reference ---")
        _logger.info("Received code: %r (type: %s)", code, type(code))

        # Check 1: Not empty or whitespace only
        # Treat explicit False/None as empty; also reject whitespace-only strings.
        if code in (False, None) or not str(code).strip():
            _logger.warning("Validation FAILED: Code is empty or whitespace.")
            return False, _("Internal Reference cannot be empty or contain only whitespace.")

        code_str = str(code).strip()

        # Check 2: Allow placeholder pattern (1810-XXXXX) if not explicitly checking
        if not skip_placeholder_check and self._is_placeholder_pattern(code_str):
            _logger.info("Validation PASSED: Code is valid placeholder pattern: %r", code)
            return True, None

        # Check 3: Format - Only numbers (0-9) and hyphens (-)
        pattern = r'^[0-9\-]+$'

        if not re.match(pattern, code_str):
            _logger.warning("Validation FAILED: Code '%s' does not match pattern '%s'.", code_str, pattern)
            return False, _("Internal Reference can only contain numbers (0-9) and hyphens (-). "
                            "Invalid characters found in: '%s'") % code_str
        
        _logger.info("Validation PASSED for code: %r", code)
        return True, None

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

    def _check_duplicate_code(self, default_code, exclude_id=None):
        """Checks for duplicate internal references."""
        config = self._get_duplicate_check_config()
        if not config['enabled'] or config['code_mode'] == 'ignore' or not default_code:
            return None

        # Skip uniqueness check for placeholder codes (they're guaranteed unique by sequence)
        if self._is_placeholder_pattern(default_code):
            return None

        normalized_code = self._normalize_value(default_code)

        query = "SELECT id FROM product_product WHERE LOWER(TRIM(CAST(default_code AS text))) = %s"
        params = [normalized_code]

        if exclude_id:
            query += " AND id != %s"
            params.append(exclude_id)

        if config['scope'] == 'company' and self.env.company:
            query += " AND (company_id IS NULL OR company_id = %s)"
            params.append(self.env.company.id)

        query += " LIMIT 1"

        self.env.cr.execute(query, params)
        result = self.env.cr.fetchone()

        if result:
            product = self.browse(result[0])
            return {'id': product.id, 'display_name': product.display_name}

        return None

    def _check_duplicate_variant_name(self, name, exclude_id=None):
        """Check for duplicate variant names if configured."""
        config = self._get_duplicate_check_config()
        if not config['enabled'] or not config['check_variants'] or config['name_mode'] == 'ignore' or not name:
            return None

        normalized_name = self._normalize_value(name)
        domain = [('id', '!=', exclude_id or 0)]
        if config['scope'] == 'company' and self.env.company:
            domain.extend(['|', ('company_id', '=', False), ('company_id', '=', self.env.company.id)])

        products = self.search(domain, limit=1000)
        for product in products:
            if self._normalize_value(product.display_name) == normalized_name:
                return {'id': product.id, 'display_name': product.display_name}
        return None

    # ==============================================================================
    # FINAL VALIDATION LOGIC (Two-Layer Defense)
    # Layer 1: "The Guarantor" - A strict @api.constrains to guarantee data integrity.
    # Layer 2: "The Fail-Fast" - Lenient create/write overrides for better UX.
    # ==============================================================================

    @api.constrains('default_code', 'name', 'active')
    def _check_code_uniqueness_and_format(self):
        """
        GUARANTOR METHOD: This is the main validation entry point that ensures data integrity.
        It runs after any create or write operation involving the specified fields.

        EXCEPTION: Skips validation during module installation/data import to avoid conflicts
        with standard Odoo modules that create products without default_code.
        """
        # Skip validation during module data loading (installation/upgrade)
        if self.env.context.get('install_mode') or self.env.context.get('module'):
            _logger.info("Skipping default_code validation - module data import in progress")
            return

        # Skip validation if noupdate context is set (XML data import)
        if self.env.context.get('noupdate'):
            _logger.info("Skipping default_code validation - noupdate context detected")
            return

        for product in self:
            # All products must have a default_code (after normal operations)
            if product.default_code in (False, None, ''):
                raise ValidationError(_(
                    "Internal Reference cannot be empty. This should not happen - please contact support."
                ))

            # Check 1: The final state of the record MUST have a valid format
            is_valid, error_msg = self._validate_default_code_format(product.default_code)
            if not is_valid:
                raise ValidationError(error_msg)

            # Check 2: The final state MUST be unique if blocking is enabled
            # Note: Placeholder codes are skipped in _check_duplicate_code()
            config = self._get_duplicate_check_config()
            if config['enabled'] and config['code_mode'] == 'block':
                duplicate = product._check_duplicate_code(product.default_code, product.id)
                if duplicate:
                    raise ValidationError(_(
                        "Internal Reference Duplicate Detected!\n\n"
                        "The internal reference '%s' already exists for product %s (ID: %s)."
                    ) % (product.default_code, duplicate['display_name'], duplicate['id']))

    @api.model_create_multi
    def create(self, vals_list):
        """
        FAIL-FAST METHOD (CREATE): Override for better UX.
        Automatically generates placeholder codes for auto-created variants.
        Inherits default_code from template if available (via context or DB).
        The @api.constrains provides the final guarantee.
        """
        _logger.info("--- DEBUG: create method triggered ---")
        _logger.info("Received vals_list: %s", vals_list)
        _logger.info("Context: %s", dict(self.env.context))
        
        for vals in vals_list:
            # Check if this is automatic variant creation (has template but no default_code)
            if 'product_tmpl_id' in vals and 'default_code' not in vals:
                inherited_code = None
                
                # Strategy 1: Check context first (fastest - set by template during creation)
                context_code = self.env.context.get('template_default_code')
                if context_code and str(context_code).strip():
                    inherited_code = context_code
                    _logger.info("Found default_code in context: %s", inherited_code)
                
                # Strategy 2: Query DB directly (after template flush)
                if not inherited_code:
                    _logger.info("Context code not found, querying DB for template %s", vals['product_tmpl_id'])
                    query = "SELECT default_code FROM product_template WHERE id = %s"
                    self.env.cr.execute(query, [vals['product_tmpl_id']])
                    result = self.env.cr.fetchone()
                    if result and result[0] and str(result[0]).strip():
                        inherited_code = result[0]
                        _logger.info("Found default_code in DB: %s", inherited_code)
                
                # Strategy 3: Browse template (fallback)
                if not inherited_code:
                    template = self.env['product.template'].browse(vals['product_tmpl_id'])
                    if template and template.default_code and str(template.default_code).strip():
                        inherited_code = template.default_code
                        _logger.info("Found default_code via browse: %s", inherited_code)
                
                # Apply the inherited code or generate placeholder
                if inherited_code:
                    # Inherit from template - no placeholder needed
                    vals['default_code'] = inherited_code
                    vals['is_placeholder_code'] = False
                    _logger.info("Inherited default_code from template: %s", inherited_code)
                else:
                    # No code on template - generate unique placeholder
                    placeholder_code = self.env['ir.sequence'].next_by_code('product.default_code.placeholder')
                    if placeholder_code:
                        vals['default_code'] = placeholder_code
                        vals['is_placeholder_code'] = True
                        _logger.info("Generated placeholder code for auto-variant: %s", placeholder_code)
            
            # Pre-check only if default_code is explicitly provided and not empty
            elif 'default_code' in vals:
                code = vals.get('default_code')
                # Skip validation if code is False, None, or empty string
                if code not in (False, None, ''):
                    # Run the pre-check for immediate user feedback
                    is_valid, error_msg = self._validate_default_code_format(code)
                    if not is_valid:
                        raise ValidationError(error_msg)
                    # Mark as non-placeholder if user provided explicit code
                    vals['is_placeholder_code'] = False

        return super(ProductProduct, self).create(vals_list)

    def write(self, vals):
        """
        FAIL-FAST METHOD (WRITE): Override for better UX.
        This pre-check runs if the user is modifying the default_code field.
        Automatically removes placeholder flag when user provides real code.
        The @api.constrains provides the final guarantee.
        """
        if 'default_code' in vals:
            code = vals.get('default_code')
            # Skip validation if code is False, None, or empty string
            if code not in (False, None, ''):
                # Run the pre-check for immediate user feedback
                is_valid, error_msg = self._validate_default_code_format(code, skip_placeholder_check=True)
                if not is_valid:
                    raise ValidationError(error_msg)
                
                # If user is replacing placeholder with real code, remove the flag
                for product in self:
                    if product.is_placeholder_code and not self._is_placeholder_pattern(code):
                        vals['is_placeholder_code'] = False
                        _logger.info("Removing placeholder flag - user provided real code: %s", code)

        return super(ProductProduct, self).write(vals)

    # ==============================================================================
    # Other methods of the class continue below...
    # ==============================================================================

    @api.constrains('display_name')
    def _check_variant_name_uniqueness(self):
        config = self._get_duplicate_check_config()
        if not config['enabled'] or not config['check_variants'] or config['name_mode'] == 'ignore':
            return

        for product in self:
            if not product.display_name: continue
            duplicate = product._check_duplicate_variant_name(product.display_name, product.id)
            if duplicate and config['name_mode'] == 'block':
                raise ValidationError(_(
                    "Variant Name Duplicate Detected!\n\n"
                    "The name '%s' already exists for product %s (ID: %s)."
                ) % (product.display_name, duplicate['display_name'], duplicate['id']))

    @api.model
    def check_code_batch(self, codes_list):
        """
        Batch check multiple internal references for duplicates.
        Used by import wizard for efficient checking.
        """
        if not codes_list: return {}
        config = self._get_duplicate_check_config()
        if not config['enabled'] or config['code_mode'] == 'ignore': return {}

        results = {}
        normalized_codes = {self._normalize_value(c): c for c in codes_list if c and str(c).strip()}
        if not normalized_codes: return {}

        query = "SELECT LOWER(TRIM(CAST(default_code AS text))), id FROM product_product WHERE LOWER(TRIM(CAST(default_code AS text))) IN %s"
        params = [tuple(normalized_codes.keys())]
        if config['scope'] == 'company' and self.env.company:
            query += " AND (company_id IS NULL OR company_id = %s)"
            params.append(self.env.company.id)

        self.env.cr.execute(query, params)

        for norm_code, prod_id in self.env.cr.fetchall():
            original_code = normalized_codes.get(norm_code)
            if original_code:
                product = self.browse(prod_id)
                results[original_code] = {'id': prod_id, 'display_name': product.display_name}
        return results

    @api.model
    def find_all_duplicate_codes(self):
        """
        Find all duplicate internal references in the database.
        Used by audit wizard.
        
        :return: List of dictionaries containing duplicate information
        """
        config = self._get_duplicate_check_config()
        
        query = """
            SELECT 
                LOWER(TRIM(CAST(default_code AS text))) as normalized_code,
                default_code as original_code,
                COUNT(*) as count,
                ARRAY_AGG(id) as product_ids,
                ARRAY_AGG(display_name) as product_names
            FROM product_product
            WHERE default_code IS NOT NULL 
              AND TRIM(CAST(default_code AS text)) != ''
        """
        
        params = []
        
        if config['scope'] == 'company' and self.env.company:
            query += " AND (company_id IS NULL OR company_id = %s)"
            params.append(self.env.company.id)
        
        query += """
            GROUP BY LOWER(TRIM(CAST(default_code AS text))), default_code
            HAVING COUNT(*) > 1
            ORDER BY COUNT(*) DESC, default_code
        """
        
        self.env.cr.execute(query, params)
        
        results = []
        for row in self.env.cr.fetchall():
            normalized_code, original_code, count, product_ids, product_names = row
            results.append({
                'field': 'default_code',
                'normalized_value': normalized_code,
                'original_value': original_code,
                'count': count,
                'product_ids': product_ids,
                'product_names': product_names,
            })
        
        return results
