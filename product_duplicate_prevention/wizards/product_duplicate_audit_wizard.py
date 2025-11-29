# -*- coding: utf-8 -*-
# Author: Dr Muhammad - Reyada
# https://www.areyada.com

from odoo import api, fields, models, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class ProductDuplicateAuditWizard(models.TransientModel):
    _name = 'product.duplicate.audit.wizard'
    _description = 'Product Duplicate Audit Wizard - Quick Launcher'
    _rec_name = 'name'

    name = fields.Char(
        string='Report Name', 
        default=lambda self: _('Duplicate Audit %s') % fields.Date.today().strftime('%Y-%m-%d'),
        required=True,
        help='Name for this audit report'
    )
    
    # Audit options
    check_names = fields.Boolean(
        string='Check Product Names',
        default=True,
        help='Scan for duplicate product names in product.template'
    )
    
    check_codes = fields.Boolean(
        string='Check Internal References',
        default=True,
        help='Scan for duplicate internal references in product.product'
    )
    
    check_variant_names = fields.Boolean(
        string='Check Variant Names',
        default=False,
        help='Scan for duplicate variant display names (requires variant checking enabled in settings)'
    )
    
    # Scope
    scope = fields.Selection([
        ('current', 'Use Current Settings'),
        ('global', 'Global - All Companies'),
        ('company', 'Current Company Only')
    ], string='Audit Scope', default='current', required=True,
       help='Define the scope for this audit run')
    
    # Filters
    min_duplicate_count = fields.Integer(
        string='Minimum Duplicates',
        default=2,
        help='Only report items with at least this many duplicates'
    )
    
    category_ids = fields.Many2many(
        'product.category',
        string='Product Categories',
        help='Limit audit to specific product categories (leave empty for all)'
    )
    
    # Display options
    auto_open_results = fields.Boolean(
        string='Auto-Open Results',
        default=True,
        help='Automatically open audit results after completion'
    )
    
    show_recommendations = fields.Boolean(
        string='Include Recommendations',
        default=True,
        help='Generate fix recommendations for each duplicate'
    )
    
    # Info fields
    estimated_products = fields.Integer(
        string='Products to Scan',
        compute='_compute_estimated_products',
        help='Estimated number of products that will be scanned'
    )
    
    last_audit_date = fields.Datetime(
        string='Last Audit Date',
        compute='_compute_last_audit_info',
        help='Date of the most recent audit'
    )
    
    last_audit_duplicates = fields.Integer(
        string='Last Audit Found',
        compute='_compute_last_audit_info',
        help='Number of duplicates found in last audit'
    )

    @api.depends('category_ids')
    def _compute_estimated_products(self):
        """Estimate number of products to be scanned"""
        for wizard in self:
            domain = []
            if wizard.category_ids:
                domain.append(('categ_id', 'in', wizard.category_ids.ids))
            
            # Count templates
            template_count = self.env['product.template'].search_count(domain)
            
            # Count variants if checking codes or variant names
            if wizard.check_codes or wizard.check_variant_names:
                if domain:
                    # Adjust domain for product.product
                    variant_domain = [('product_tmpl_id.categ_id', 'in', wizard.category_ids.ids)]
                else:
                    variant_domain = []
                variant_count = self.env['product.product'].search_count(variant_domain)
            else:
                variant_count = 0
            
            wizard.estimated_products = template_count + variant_count

    def _compute_last_audit_info(self):
        """Get information about the last audit"""
        for wizard in self:
            last_audit = self.env['product.duplicate.audit'].search([], order='audit_date desc', limit=1)
            if last_audit:
                wizard.last_audit_date = last_audit.audit_date
                wizard.last_audit_duplicates = last_audit.total_duplicates
            else:
                wizard.last_audit_date = False
                wizard.last_audit_duplicates = 0

    def action_run_audit(self):
        """Create audit record and run the audit with selected options"""
        self.ensure_one()
        
        # Validate options
        if not self.check_names and not self.check_codes and not self.check_variant_names:
            raise UserError(_('Please select at least one check type (names, codes, or variant names).'))
        
        _logger.info("Starting duplicate audit: %s", self.name)
        _logger.info("Options - Names: %s, Codes: %s, Variants: %s, Scope: %s",
                     self.check_names, self.check_codes, self.check_variant_names, self.scope)
        
        # Store current configuration
        ICP = self.env['ir.config_parameter'].sudo()
        original_scope = ICP.get_param('product_duplicate_prevention.duplicate_scope', 'global')
        original_check_variants = ICP.get_param('product_duplicate_prevention.check_variant_names', 'False')
        
        # Temporarily override configuration if needed
        if self.scope != 'current':
            ICP.set_param('product_duplicate_prevention.duplicate_scope', self.scope)
        
        if self.check_variant_names:
            ICP.set_param('product_duplicate_prevention.check_variant_names', 'True')
        
        try:
            # Create audit record
            audit = self.env['product.duplicate.audit'].create({
                'name': self.name,
                'filter_field_type': 'all',
                'min_duplicate_count': self.min_duplicate_count,
            })
            
            # Run the audit
            audit.action_run_audit()
            
            # Filter results if needed
            if not self.check_names:
                audit.line_ids.filtered(lambda l: l.field_type == 'name').unlink()
            
            if not self.check_codes:
                audit.line_ids.filtered(lambda l: l.field_type == 'code').unlink()
            
            if not self.check_variant_names:
                audit.line_ids.filtered(lambda l: l.field_type == 'variant_name').unlink()
            
            # Apply category filter if specified
            if self.category_ids:
                self._apply_category_filter(audit)
            
            _logger.info("Audit completed: %d duplicate items found", len(audit.line_ids))
            
            # Restore original configuration
            if self.scope != 'current':
                ICP.set_param('product_duplicate_prevention.duplicate_scope', original_scope)
            
            ICP.set_param('product_duplicate_prevention.check_variant_names', original_check_variants)
            
            # Return appropriate action
            if self.auto_open_results:
                return {
                    'type': 'ir.actions.act_window',
                    'name': _('Audit Results: %s') % self.name,
                    'res_model': 'product.duplicate.audit',
                    'res_id': audit.id,
                    'view_mode': 'form',
                    'target': 'current',
                }
            else:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Audit Complete'),
                        'message': _('Audit "%s" completed successfully.\n%d duplicate items found.') % (
                            self.name, len(audit.line_ids)),
                        'type': 'success',
                        'sticky': False,
                    }
                }
                
        except Exception as e:
            # Restore configuration on error
            if self.scope != 'current':
                ICP.set_param('product_duplicate_prevention.duplicate_scope', original_scope)
            ICP.set_param('product_duplicate_prevention.check_variant_names', original_check_variants)
            
            _logger.error("Audit failed: %s", str(e))
            raise

    def _apply_category_filter(self, audit):
        """Apply category filter to audit results"""
        if not self.category_ids:
            return
        
        lines_to_remove = self.env['product.duplicate.audit.line']
        
        for line in audit.line_ids:
            try:
                product_ids = [int(pid.strip()) for pid in line.product_ids.split(',') if pid.strip()]
                
                if line.field_type == 'name':
                    # Check product templates
                    products = self.env['product.template'].browse(product_ids)
                    # Keep line only if any product is in the selected categories
                    if not any(p.categ_id.id in self.category_ids.ids for p in products):
                        lines_to_remove |= line
                        
                elif line.field_type in ['code', 'variant_name']:
                    # Check product variants
                    products = self.env['product.product'].browse(product_ids)
                    # Keep line only if any product's template is in the selected categories
                    if not any(p.product_tmpl_id.categ_id.id in self.category_ids.ids for p in products):
                        lines_to_remove |= line
                        
            except Exception as e:
                _logger.warning("Error filtering line %s: %s", line.id, str(e))
                continue
        
        if lines_to_remove:
            _logger.info("Removing %d lines not matching category filter", len(lines_to_remove))
            lines_to_remove.unlink()

    def action_quick_audit(self):
        """Run audit with default settings - one-click audit"""
        self.ensure_one()
        
        # Set quick defaults
        self.write({
            'check_names': True,
            'check_codes': True,
            'check_variant_names': False,
            'scope': 'current',
            'min_duplicate_count': 2,
            'auto_open_results': True,
            'show_recommendations': True,
        })
        
        return self.action_run_audit()

    def action_view_previous_audits(self):
        """View all previous audit reports"""
        return {
            'type': 'ir.actions.act_window',
            'name': _('Previous Audit Reports'),
            'res_model': 'product.duplicate.audit',
            'view_mode': 'list,form',
            'domain': [],
            'context': {'create': False},
            'target': 'current',
        }

    def action_view_settings(self):
        """Open duplicate prevention settings"""
        return {
            'type': 'ir.actions.act_window',
            'name': _('Duplicate Prevention Settings'),
            'res_model': 'res.config.settings',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'module': 'product_duplicate_prevention',
            }
        }

    def action_schedule_audit(self):
        """Open scheduler to create automated audit"""
        self.ensure_one()
        
        # Create a scheduled action for this audit
        cron_vals = {
            'name': _('Scheduled Audit: %s') % self.name,
            'model_id': self.env.ref('product.model_product_template').id,
            'state': 'code',
            'code': '''
# Automated Duplicate Audit
wizard = env['product.duplicate.audit.wizard'].create({
    'name': '%s',
    'check_names': %s,
    'check_codes': %s,
    'check_variant_names': %s,
    'scope': '%s',
    'auto_open_results': False,
})
wizard.action_run_audit()
''' % (self.name, self.check_names, self.check_codes, self.check_variant_names, self.scope),
            'interval_number': 1,
            'interval_type': 'weeks',
            'active': False,  # Created inactive - user must activate
        }
        
        cron = self.env['ir.cron'].create(cron_vals)
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Schedule Audit'),
            'res_model': 'ir.cron',
            'res_id': cron.id,
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'form_view_initial_mode': 'edit',
            }
        }

    def action_export_config(self):
        """Export current audit configuration for reuse"""
        self.ensure_one()
        
        config_text = _(
            "Duplicate Audit Configuration\n"
            "=" * 50 + "\n"
            "Report Name: %s\n"
            "Check Names: %s\n"
            "Check Codes: %s\n"
            "Check Variants: %s\n"
            "Scope: %s\n"
            "Min Duplicates: %s\n"
            "Categories: %s\n"
            "Auto-Open Results: %s\n"
            "Show Recommendations: %s\n"
        ) % (
            self.name,
            _('Yes') if self.check_names else _('No'),
            _('Yes') if self.check_codes else _('No'),
            _('Yes') if self.check_variant_names else _('No'),
            dict(self._fields['scope'].selection).get(self.scope),
            self.min_duplicate_count,
            ', '.join(self.category_ids.mapped('name')) if self.category_ids else _('All'),
            _('Yes') if self.auto_open_results else _('No'),
            _('Yes') if self.show_recommendations else _('No'),
        )
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Configuration'),
                'message': config_text,
                'type': 'info',
                'sticky': True,
            }
        }


class ProductDuplicateQuickFixWizard(models.TransientModel):
    """Quick fix wizard for duplicate issues"""
    _name = 'product.duplicate.fix.wizard'
    _description = 'Product Duplicate Quick Fix Wizard'

    audit_line_id = fields.Many2one(
        'product.duplicate.audit.line',
        string='Audit Line',
        readonly=True
    )
    
    field_type = fields.Selection([
        ('name', 'Product Name'),
        ('code', 'Internal Reference'),
        ('variant_name', 'Variant Name')
    ], string='Field Type', readonly=True)
    
    field_value = fields.Char(string='Current Duplicate Value', readonly=True)
    product_ids = fields.Char(string='Product IDs', readonly=True)
    
    fix_method = fields.Selection([
        ('rename_suffix', 'Add Version Suffix (v1, v2, v3...)'),
        ('rename_prefix', 'Add Prefix'),
        ('rename_custom', 'Custom Rename'),
        ('merge', 'Merge Products'),
        ('archive', 'Archive Duplicates (Keep First)'),
        ('manual', 'Manual Fix (Open Products)')
    ], string='Fix Method', default='rename_suffix', required=True)
    
    custom_prefix = fields.Char(
        string='Custom Prefix',
        help='Prefix to add (e.g., "OLD-", "DUPLICATE-")'
    )
    
    custom_suffix = fields.Char(
        string='Custom Suffix',
        help='Suffix to add (e.g., "-OLD", "-DEPRECATED")'
    )
    
    keep_first = fields.Boolean(
        string='Keep First Product Unchanged',
        default=True,
        help='When using suffix/prefix, keep the first product with original name'
    )
    
    dry_run = fields.Boolean(
        string='Preview Only (Dry Run)',
        default=True,
        help='Show what would be changed without actually changing anything'
    )
    
    preview_text = fields.Text(
        string='Preview',
        readonly=True,
        compute='_compute_preview'
    )

    @api.depends('fix_method', 'custom_prefix', 'custom_suffix', 'keep_first', 'product_ids', 'field_value')
    def _compute_preview(self):
        """Generate preview of changes"""
        for wizard in self:
            if not wizard.product_ids or not wizard.field_value:
                wizard.preview_text = _('No preview available.')
                continue
            
            try:
                product_ids = [int(pid.strip()) for pid in wizard.product_ids.split(',') if pid.strip()]
                
                if wizard.field_type == 'name':
                    products = self.env['product.template'].browse(product_ids)
                    base_value = wizard.field_value
                else:
                    products = self.env['product.product'].browse(product_ids)
                    base_value = wizard.field_value
                
                preview_lines = [_('Proposed Changes:\n')]
                preview_lines.append('=' * 60)
                
                start_idx = 0 if not wizard.keep_first else 1
                
                for idx, product in enumerate(products):
                    current_val = product.name if wizard.field_type == 'name' else product.default_code
                    
                    if idx < start_idx:
                        preview_lines.append(_('\n%d. Product ID %s: %s') % (idx + 1, product.id, current_val))
                        preview_lines.append(_('   → No change (keeping original)'))
                    else:
                        if wizard.fix_method == 'rename_suffix':
                            new_val = '%s (v%d)' % (base_value, idx + 1)
                        elif wizard.fix_method == 'rename_prefix' and wizard.custom_prefix:
                            new_val = '%s%s' % (wizard.custom_prefix, current_val)
                        elif wizard.fix_method == 'rename_custom':
                            suffix = wizard.custom_suffix or ''
                            prefix = wizard.custom_prefix or ''
                            new_val = '%s%s%s' % (prefix, current_val, suffix)
                        elif wizard.fix_method == 'archive':
                            new_val = _('[ARCHIVED] %s') % current_val
                        elif wizard.fix_method == 'merge':
                            new_val = _('[WILL BE MERGED INTO FIRST]')
                        else:
                            new_val = _('[MANUAL FIX REQUIRED]')
                        
                        preview_lines.append(_('\n%d. Product ID %s: %s') % (idx + 1, product.id, current_val))
                        preview_lines.append(_('   → %s') % new_val)
                
                wizard.preview_text = '\n'.join(preview_lines)
                
            except Exception as e:
                wizard.preview_text = _('Error generating preview: %s') % str(e)

    def action_apply_fix(self):
        """Apply the selected fix method"""
        self.ensure_one()
        
        if not self.product_ids:
            raise UserError(_('No products to fix.'))
        
        try:
            product_ids = [int(pid.strip()) for pid in self.product_ids.split(',') if pid.strip()]
        except (ValueError, AttributeError):
            raise UserError(_('Invalid product IDs format.'))
        
        if self.dry_run:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Dry Run Mode'),
                    'message': _('This is a preview only. Disable "Preview Only" to apply changes.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }
        
        _logger.info("Applying fix method '%s' to %d products", self.fix_method, len(product_ids))
        
        if self.fix_method == 'manual':
            return self._open_products_for_manual_fix(product_ids)
        
        if self.fix_method == 'merge':
            return self._merge_products(product_ids)
        
        # Apply automated fixes
        success_count = 0
        error_count = 0
        
        if self.field_type == 'name':
            products = self.env['product.template'].browse(product_ids)
            base_value = self.field_value
        else:
            products = self.env['product.product'].browse(product_ids)
            base_value = self.field_value
        
        start_idx = 0 if not self.keep_first else 1
        
        for idx, product in enumerate(products):
            if idx < start_idx:
                continue  # Skip first if keeping original
            
            try:
                current_val = product.name if self.field_type == 'name' else product.default_code
                
                if self.fix_method == 'rename_suffix':
                    new_val = '%s (v%d)' % (base_value, idx + 1)
                elif self.fix_method == 'rename_prefix' and self.custom_prefix:
                    new_val = '%s%s' % (self.custom_prefix, current_val)
                elif self.fix_method == 'rename_custom':
                    suffix = self.custom_suffix or ''
                    prefix = self.custom_prefix or ''
                    new_val = '%s%s%s' % (prefix, current_val, suffix)
                elif self.fix_method == 'archive':
                    product.active = False
                    success_count += 1
                    _logger.info("Archived product %s", product.id)
                    continue
                else:
                    continue
                
                # Apply rename
                if self.field_type == 'name':
                    product.write({'name': new_val})
                else:
                    product.write({'default_code': new_val})
                
                success_count += 1
                _logger.info("Renamed product %s to %s", product.id, new_val)
                
            except Exception as e:
                error_count += 1
                _logger.error("Error fixing product %s: %s", product.id, str(e))
        
        # Mark audit line as resolved if available
        if self.audit_line_id:
            self.audit_line_id.unlink()
        
        message = _('Fix applied successfully!\n'
                   'Modified: %d products\n'
                   'Errors: %d products') % (success_count, error_count)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Fix Complete'),
                'message': message,
                'type': 'success' if error_count == 0 else 'warning',
                'sticky': True,
            }
        }

    def _open_products_for_manual_fix(self, product_ids):
        """Open products in tree view for manual fixing"""
        if self.field_type == 'name':
            model = 'product.template'
        else:
            model = 'product.product'
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Fix Duplicates Manually'),
            'res_model': model,
            'view_mode': 'list,form',
            'domain': [('id', 'in', product_ids)],
            'target': 'current',
        }

    def _merge_products(self, product_ids):
        """Merge duplicate products into the first one"""
        # This is a placeholder for merge functionality
        # Full merge logic would need to handle:
        # - Sales orders
        # - Purchase orders
        # - Stock moves
        # - Accounting entries
        # - etc.
        
        raise UserError(_(
            'Product merging is a complex operation that requires careful consideration.\n\n'
            'Recommended approach:\n'
            '1. Use the "Manual Fix" option to review products\n'
            '2. Manually transfer critical data (stock, orders, etc.)\n'
            '3. Archive or delete the duplicate products\n\n'
            'For automated merging, please install a dedicated product merge module.'
        ))
