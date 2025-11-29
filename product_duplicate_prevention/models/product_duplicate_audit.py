# -*- coding: utf-8 -*-
# Author: Dr Muhammad - Reyada
# https://www.areyada.com

from odoo import api, fields, models, _
from odoo.exceptions import UserError
import logging
import csv
import io
import base64

_logger = logging.getLogger(__name__)


class ProductDuplicateAudit(models.TransientModel):
    _name = 'product.duplicate.audit'
    _description = 'Product Duplicate Audit Report'
    _rec_name = 'audit_date'

    name = fields.Char(string='Report Name', default='Duplicate Audit Report')
    audit_date = fields.Datetime(string='Audit Date', default=fields.Datetime.now, readonly=True)
    
    # Summary fields
    total_products = fields.Integer(string='Total Products', readonly=True, compute='_compute_summary')
    total_variants = fields.Integer(string='Total Variants', readonly=True, compute='_compute_summary')
    duplicate_names_count = fields.Integer(string='Duplicate Names Found', readonly=True, compute='_compute_summary')
    duplicate_codes_count = fields.Integer(string='Duplicate Codes Found', readonly=True, compute='_compute_summary')
    total_duplicates = fields.Integer(string='Total Duplicate Issues', readonly=True, compute='_compute_summary')
    affected_products = fields.Integer(string='Affected Products', readonly=True, compute='_compute_summary')
    
    # Result lines
    line_ids = fields.One2many('product.duplicate.audit.line', 'audit_id', string='Duplicate Items')
    
    # Filter fields
    filter_field_type = fields.Selection([
        ('all', 'All Types'),
        ('name', 'Product Names Only'),
        ('code', 'Internal References Only')
    ], string='Filter by Type', default='all')
    
    min_duplicate_count = fields.Integer(string='Minimum Duplicates', default=2, 
                                         help='Show only items with at least this many duplicates')
    
    # Export file
    export_file = fields.Binary(string='Export File', readonly=True)
    export_filename = fields.Char(string='Export Filename', readonly=True)

    @api.depends('line_ids', 'line_ids.duplicate_count')
    def _compute_summary(self):
        """Compute summary statistics"""
        for record in self:
            record.total_products = self.env['product.template'].search_count([])
            record.total_variants = self.env['product.product'].search_count([])
            record.duplicate_names_count = len(record.line_ids.filtered(lambda l: l.field_type == 'name'))
            record.duplicate_codes_count = len(record.line_ids.filtered(lambda l: l.field_type == 'code'))
            record.total_duplicates = len(record.line_ids)
            record.affected_products = sum(record.line_ids.mapped('duplicate_count'))

    def _format_product_names_html(self, product_names, limit=5):
        """Format product names as HTML bulleted list
        
        Args:
            product_names: List of product names (strings)
            limit: Maximum number of names to display
        
        Returns:
            HTML formatted string with <ul><li> structure
        """
        if not product_names:
            return ''
        
        # Limit to first N names
        names_to_show = product_names[:limit]
        remaining = len(product_names) - limit
        
        # Build HTML list
        html_parts = ['<ul style="margin: 0; padding-left: 20px;">']
        for name in names_to_show:
            # Escape HTML characters in product names for safety
            from markupsafe import Markup, escape
            safe_name = escape(name)
            html_parts.append(f'<li>{safe_name}</li>')
        
        # Add "and X more..." if there are remaining items
        if remaining > 0:
            html_parts.append(f'<li><em>... and {remaining} more</em></li>')
        
        html_parts.append('</ul>')
        
        return ''.join(html_parts)

    @api.model
    def _normalize_value(self, value):
        """Normalize a value for comparison (trim and lowercase)
        
        Args:
            value: String value to normalize
        
        Returns:
            Normalized string (lowercase, trimmed)
        """
        if not value:
            return ''
        return str(value).strip().lower()

    def action_run_audit(self):
        """Run the duplicate audit and populate results"""
        self.ensure_one()
        
        _logger.info("Starting product duplicate audit...")
        
        # Clear previous results
        self.line_ids.unlink()
        
        # Get configuration
        ICP = self.env['ir.config_parameter'].sudo()
        scope = ICP.get_param('product_duplicate_prevention.duplicate_scope', 'global')
        check_variants = ICP.get_param('product_duplicate_prevention.check_variant_names', 'False') == 'True'
        
        lines_to_create = []
        
        # Check for duplicate names in product.template
        _logger.info("Scanning for duplicate product names...")
        # ODOO 18 FIX: name is translatable jsonb field
        # Fetch IDs only from SQL, then use ORM for translated names
        name_query = """
            SELECT 
                LOWER(TRIM(CAST(name AS text))) as normalized_name,
                MIN(CAST(name AS text)) as original_name,
                array_agg(id ORDER BY id) as product_ids,
                COUNT(*) as duplicate_count
            FROM product_template
            WHERE name IS NOT NULL AND TRIM(CAST(name AS text)) != ''
        """
        
        if scope == 'company' and self.env.company:
            name_query += " AND (company_id IS NULL OR company_id = %s)"
            name_params = [self.env.company.id]
        else:
            name_params = []
        
        name_query += """
            GROUP BY LOWER(TRIM(CAST(name AS text)))
            HAVING COUNT(*) > 1
            ORDER BY duplicate_count DESC, normalized_name
        """
        
        self.env.cr.execute(name_query, name_params)
        name_duplicates = self.env.cr.fetchall()
        
        for dup in name_duplicates:
            normalized_name, original_name, product_ids, dup_count = dup
            
            # Use ORM to get translated names
            templates = self.env['product.template'].browse(product_ids)
            product_names = [t.name for t in templates]
            
            lines_to_create.append({
                'audit_id': self.id,
                'field_type': 'name',
                'field_value': original_name if isinstance(original_name, str) and not original_name.startswith('{') else (product_names[0] if product_names else ''),
                'normalized_value': normalized_name,
                'product_ids': ','.join(map(str, product_ids)),
                'product_names': self._format_product_names_html(product_names, limit=5),
                'duplicate_count': dup_count,
                'severity': self._calculate_severity(dup_count),
            })
        
        # Check for duplicate internal references in product.product
        _logger.info("Scanning for duplicate internal references...")
        # ODOO 18 FIX: display_name is computed field + name is translatable jsonb
        # Fetch IDs only from SQL, then use ORM for translated display_name
        code_query = """
            SELECT 
                LOWER(TRIM(CAST(pp.default_code AS text))) as normalized_code,
                MIN(CAST(pp.default_code AS text)) as original_code,
                array_agg(pp.id ORDER BY pp.id) as product_ids,
                COUNT(*) as duplicate_count
            FROM product_product pp
            WHERE pp.default_code IS NOT NULL AND TRIM(CAST(pp.default_code AS text)) != ''
        """
        
        if scope == 'company' and self.env.company:
            code_query += " AND (pp.company_id IS NULL OR pp.company_id = %s)"
            code_params = [self.env.company.id]
        else:
            code_params = []
        
        code_query += """
            GROUP BY LOWER(TRIM(CAST(pp.default_code AS text)))
            HAVING COUNT(*) > 1
            ORDER BY duplicate_count DESC, normalized_code
        """
        
        self.env.cr.execute(code_query, code_params)
        code_duplicates = self.env.cr.fetchall()
        
        for dup in code_duplicates:
            normalized_code, original_code, product_ids, dup_count = dup
            
            # Use ORM to get translated display_name
            products = self.env['product.product'].browse(product_ids)
            product_names = [p.display_name for p in products]
            
            lines_to_create.append({
                'audit_id': self.id,
                'field_type': 'code',
                'field_value': original_code,
                'normalized_value': normalized_code,
                'product_ids': ','.join(map(str, product_ids)),
                'product_names': self._format_product_names_html(product_names, limit=5),
                'duplicate_count': dup_count,
                'severity': self._calculate_severity(dup_count),
            })
        
        # Check variant names if configured
        if check_variants:
            _logger.info("Scanning for duplicate variant names...")
            # ODOO 18 FIX: display_name is computed field + name is translatable jsonb
            # Fetch IDs only from SQL, then use ORM for translated display_name
            variant_query = """
                SELECT 
                    pp.id
                FROM product_product pp
                JOIN product_template pt ON pp.product_tmpl_id = pt.id
                WHERE pt.name IS NOT NULL AND TRIM(CAST(pt.name AS text)) != ''
            """
            
            if scope == 'company' and self.env.company:
                variant_query += " AND (pp.company_id IS NULL OR pp.company_id = %s)"
                variant_params = [self.env.company.id]
            else:
                variant_params = []
            
            variant_query += " ORDER BY pp.id"
            
            self.env.cr.execute(variant_query, variant_params)
            variant_ids = [row[0] for row in self.env.cr.fetchall()]
            
            # PERFORMANCE FIX: Browse all products at once (avoid N+1 queries)
            products = self.env['product.product'].browse(variant_ids)
            
            # Group by normalized display_name using ORM
            from collections import defaultdict
            variants_by_name = defaultdict(list)
            
            for product in products:
                normalized_name = self._normalize_value(product.display_name)
                variants_by_name[normalized_name].append(product)
            
            # Create audit lines for duplicates
            for normalized_name, products_list in variants_by_name.items():
                if len(products_list) >= 2:  # Only duplicates
                    dup_count = len(products_list)
                    product_ids = [p.id for p in products_list]
                    product_names = [p.display_name for p in products_list]
                    
                    lines_to_create.append({
                        'audit_id': self.id,
                        'field_type': 'variant_name',
                        'field_value': product_names[0] if product_names else '',
                        'normalized_value': normalized_name,
                        'product_ids': ','.join(map(str, product_ids)),
                        'product_names': self._format_product_names_html(product_names, limit=5),
                        'duplicate_count': dup_count,
                        'severity': self._calculate_severity(dup_count),
                    })
        
        # Create all lines at once
        if lines_to_create:
            self.env['product.duplicate.audit.line'].create(lines_to_create)
            _logger.info("Created %d audit lines", len(lines_to_create))
        
        _logger.info("Audit completed: %d duplicate names, %d duplicate codes found",
                     len(name_duplicates), len(code_duplicates))
        
        # Show notification
        message = _("Audit completed successfully!\n"
                   "Found %d duplicate names and %d duplicate internal references.") % (
                       len(name_duplicates), len(code_duplicates))
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Audit Complete'),
                'message': message,
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.act_window',
                    'name': _('Duplicate Audit Results'),
                    'res_model': 'product.duplicate.audit',
                    'res_id': self.id,
                    'view_mode': 'form',
                    'target': 'current',
                }
            }
        }

    def _calculate_severity(self, duplicate_count):
        """Calculate severity level based on duplicate count"""
        if duplicate_count >= 10:
            return 'high'
        elif duplicate_count >= 5:
            return 'medium'
        else:
            return 'low'

    def action_export_csv(self):
        """Export audit results to CSV file"""
        self.ensure_one()
        
        if not self.line_ids:
            raise UserError(_("No audit results to export. Please run the audit first."))
        
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output, delimiter=',', quotechar='"', quoting=csv.QUOTE_MINIMAL)
        
        # Write header
        writer.writerow([
            'Field Type',
            'Duplicate Value',
            'Normalized Value',
            'Duplicate Count',
            'Severity',
            'Product IDs',
            'Product Names',
            'Recommendation'
        ])
        
        # Write data rows
        for line in self.line_ids:
            writer.writerow([
                dict(line._fields['field_type'].selection).get(line.field_type),
                line.field_value,
                line.normalized_value,
                line.duplicate_count,
                dict(line._fields['severity'].selection).get(line.severity),
                line.product_ids,
                line.product_names,
                line.recommendation or ''
            ])
        
        # Save to binary field
        csv_data = output.getvalue().encode('utf-8')
        self.export_file = base64.b64encode(csv_data)
        self.export_filename = 'product_duplicate_audit_%s.csv' % fields.Date.today().strftime('%Y%m%d')
        
        # Return download action
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content?model=product.duplicate.audit&id=%s&field=export_file&filename_field=export_filename&download=true' % self.id,
            'target': 'self',
        }

    def action_view_all_duplicates(self):
        """View all duplicate items"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Audit Results'),
            'res_model': 'product.duplicate.audit.line',
            'view_mode': 'list,form',
            'domain': [('audit_id', '=', self.id)],
            'context': {'default_audit_id': self.id},
            'target': 'current',
        }

    def action_view_filtered_duplicates(self):
        """View filtered duplicate items"""
        self.ensure_one()
        
        domain = [('audit_id', '=', self.id)]
        
        if self.filter_field_type != 'all':
            domain.append(('field_type', '=', self.filter_field_type))
        
        if self.min_duplicate_count > 2:
            domain.append(('duplicate_count', '>=', self.min_duplicate_count))
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Filtered Audit Results'),
            'res_model': 'product.duplicate.audit.line',
            'view_mode': 'list,form',
            'domain': domain,
            'context': {'default_audit_id': self.id},
            'target': 'current',
        }

    def action_refresh_audit(self):
        """Refresh the audit by running it again"""
        self.action_run_audit()
        return True


class ProductDuplicateAuditLine(models.TransientModel):
    _name = 'product.duplicate.audit.line'
    _description = 'Product Duplicate Audit Line'
    _order = 'severity desc, duplicate_count desc, field_value'

    audit_id = fields.Many2one('product.duplicate.audit', string='Audit', required=True, ondelete='cascade')
    
    field_type = fields.Selection([
        ('name', 'Product Name'),
        ('code', 'Internal Reference'),
        ('variant_name', 'Variant Name')
    ], string='Field Type', required=True)
    
    field_value = fields.Char(string='Duplicate Value', required=True, index=True)
    normalized_value = fields.Char(string='Normalized Value', help='Lowercase and trimmed value used for comparison')
    
    product_ids = fields.Char(string='Product IDs', help='Comma-separated list of duplicate product IDs')
    product_names = fields.Html(string='Product Names', help='HTML formatted list of duplicate product names', sanitize=False)
    duplicate_count = fields.Integer(string='Duplicate Count', required=True)
    
    severity = fields.Selection([
        ('low', 'Low (2-4 duplicates)'),
        ('medium', 'Medium (5-9 duplicates)'),
        ('high', 'High (10+ duplicates)')
    ], string='Severity', default='low', required=True)
    
    recommendation = fields.Text(string='Recommendation', compute='_compute_recommendation', store=True)
    
    # Color coding for tree view
    color = fields.Integer(string='Color', compute='_compute_color')

    @api.depends('severity')
    def _compute_color(self):
        """Compute color for tree view based on severity"""
        color_map = {
            'high': 1,     # Red
            'medium': 3,   # Yellow
            'low': 10      # Green
        }
        for line in self:
            line.color = color_map.get(line.severity, 0)

    @api.depends('field_type', 'duplicate_count', 'field_value')
    def _compute_recommendation(self):
        """Generate recommendations for fixing duplicates"""
        for line in self:
            if line.field_type == 'name':
                if line.duplicate_count == 2:
                    line.recommendation = _("Review both products. Consider:\n"
                                          "• Renaming one to differentiate\n"
                                          "• Merging if they are truly the same product\n"
                                          "• Adding distinguishing details (model, version, etc.)")
                else:
                    line.recommendation = _("Multiple duplicates detected. Recommended actions:\n"
                                          "• Review all %d products with this name\n"
                                          "• Establish naming convention to prevent future duplicates\n"
                                          "• Add suffixes (v1, v2) or prefixes to differentiate\n"
                                          "• Consider archiving obsolete products") % line.duplicate_count
                    
            elif line.field_type == 'code':
                if line.duplicate_count == 2:
                    line.recommendation = _("Internal reference conflict. Actions:\n"
                                          "• Verify which product should use this code\n"
                                          "• Assign new unique code to other product(s)\n"
                                          "• Update related documents and integrations")
                else:
                    line.recommendation = _("Critical: %d products share the same internal reference.\n"
                                          "Required actions:\n"
                                          "• Immediately assign unique codes to each product\n"
                                          "• Review inventory transactions for data integrity\n"
                                          "• Implement code generation policy to prevent recurrence") % line.duplicate_count
                    
            else:  # variant_name
                line.recommendation = _("Variant name duplication detected.\n"
                                      "Suggested actions:\n"
                                      "• Review variant attributes to ensure uniqueness\n"
                                      "• Adjust attribute values or combinations\n"
                                      "• Consider if products should be merged")

    def action_view_products(self):
        """Open a view showing the duplicate products"""
        self.ensure_one()
        
        if not self.product_ids:
            raise UserError(_("No product IDs found for this duplicate entry."))
        
        try:
            product_ids = [int(pid.strip()) for pid in self.product_ids.split(',') if pid.strip()]
        except (ValueError, AttributeError):
            raise UserError(_("Invalid product IDs format."))
        
        if self.field_type in ['name']:
            # Product template duplicates
            return {
                'type': 'ir.actions.act_window',
                'name': _('Duplicate Products: %s') % self.field_value,
                'res_model': 'product.template',
                'domain': [('id', 'in', product_ids)],
                'view_mode': 'list,form',
                'target': 'current',
                'context': {
                    'search_default_group_by_categ': 1,
                }
            }
        else:
            # Product variant duplicates (code or variant_name)
            return {
                'type': 'ir.actions.act_window',
                'name': _('Duplicate Products: %s') % self.field_value,
                'res_model': 'product.product',
                'domain': [('id', 'in', product_ids)],
                'view_mode': 'list,form',
                'target': 'current',
                'context': {
                    'search_default_group_by_product_tmpl': 1,
                }
            }

    def action_open_fix_wizard(self):
        """Open wizard to help fix this duplicate"""
        self.ensure_one()
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Fix Duplicate: %s') % self.field_value,
            'res_model': 'product.duplicate.fix.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_audit_line_id': self.id,
                'default_field_type': self.field_type,
                'default_field_value': self.field_value,
                'default_product_ids': self.product_ids,
            }
        }

    def action_mark_resolved(self):
        """Mark this duplicate as resolved (remove from audit)"""
        self.ensure_one()
        
        # Log the resolution
        _logger.info("Duplicate marked as resolved: %s - %s (IDs: %s)",
                     self.field_type, self.field_value, self.product_ids)
        
        # Delete the line
        self.unlink()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Resolved'),
                'message': _('Duplicate marked as resolved.'),
                'type': 'success',
                'sticky': False,
            }
        }

    def action_bulk_rename(self):
        """Bulk rename products by adding suffixes"""
        self.ensure_one()
        
        if not self.product_ids:
            raise UserError(_("No products to rename."))
        
        try:
            product_ids = [int(pid.strip()) for pid in self.product_ids.split(',') if pid.strip()]
        except (ValueError, AttributeError):
            raise UserError(_("Invalid product IDs format."))
        
        if self.field_type == 'name':
            products = self.env['product.template'].browse(product_ids)
            base_name = self.field_value
            
            for idx, product in enumerate(products[1:], start=2):  # Keep first one unchanged
                new_name = f"{base_name} (v{idx})"
                product.write({'name': new_name})
                _logger.info("Renamed product %s to %s", product.id, new_name)
                
        elif self.field_type == 'code':
            products = self.env['product.product'].browse(product_ids)
            base_code = self.field_value
            
            for idx, product in enumerate(products[1:], start=2):
                new_code = f"{base_code}-{idx}"
                product.write({'default_code': new_code})
                _logger.info("Renamed product code %s to %s", product.id, new_code)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Bulk Rename Complete'),
                'message': _('%d products have been renamed with version suffixes.') % (len(product_ids) - 1),
                'type': 'success',
                'sticky': False,
            }
        }
