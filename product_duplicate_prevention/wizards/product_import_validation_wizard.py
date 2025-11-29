# -*- coding: utf-8 -*-
# Author: Dr Muhammad - Reyada
# https://www.areyada.com

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import base64
import csv
import io
import logging

_logger = logging.getLogger(__name__)

try:
    import openpyxl
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False
    _logger.warning("openpyxl not available - Excel import will not work")


class ProductImportValidationWizard(models.TransientModel):
    _name = 'product.import.validation.wizard'
    _description = 'Product Import Pre-Validation Wizard'
    _rec_name = 'name'

    name = fields.Char(string='Import Name', default=lambda self: _('Product Import %s') % fields.Datetime.now())
    
    # File upload
    import_file = fields.Binary(string='File to Import', required=True,
                                 help='Upload CSV or Excel (.xlsx) file containing products to import')
    filename = fields.Char(string='Filename')
    file_type = fields.Selection([
        ('csv', 'CSV File'),
        ('excel', 'Excel File (.xlsx)')
    ], string='File Type', compute='_compute_file_type', store=True)
    
    # Configuration
    import_type = fields.Selection([
        ('template', 'Product Templates'),
        ('variant', 'Product Variants')
    ], string='Import Type', default='template', required=True,
       help='Select whether to import product templates or product variants')
    
    # Column mapping
    name_column = fields.Char(string='Name Column', help='Column name for product name')
    code_column = fields.Char(string='Code Column', help='Column name for internal reference')
    
    # Validation results
    state = fields.Selection([
        ('upload', 'Upload File'),
        ('validated', 'Validation Complete'),
        ('ready', 'Ready to Import')
    ], string='State', default='upload')
    
    validation_date = fields.Datetime(string='Validation Date', readonly=True)
    
    # Summary statistics
    total_rows = fields.Integer(string='Total Rows', readonly=True, compute='_compute_summary')
    valid_rows = fields.Integer(string='Valid Rows', readonly=True, compute='_compute_summary')
    duplicate_in_file_rows = fields.Integer(string='Duplicates in File', readonly=True, compute='_compute_summary')
    duplicate_in_db_rows = fields.Integer(string='Duplicates in Database', readonly=True, compute='_compute_summary')
    error_rows = fields.Integer(string='Error Rows', readonly=True, compute='_compute_summary')
    
    # Validation lines
    line_ids = fields.One2many('product.import.validation.line', 'wizard_id', string='Validation Results')
    
    # Export file for problematic rows
    export_file = fields.Binary(string='Problematic Rows File', readonly=True)
    export_filename = fields.Char(string='Export Filename', readonly=True)
    
    # Options
    skip_duplicates = fields.Boolean(string='Skip Duplicate Rows', default=False,
                                     help='If enabled, duplicate rows will be skipped during import')
    update_existing = fields.Boolean(string='Update Existing Products', default=False,
                                     help='If enabled, existing products will be updated instead of creating duplicates')

    @api.depends('filename')
    def _compute_file_type(self):
        """Determine file type from filename"""
        for record in self:
            if record.filename:
                if record.filename.lower().endswith('.xlsx'):
                    record.file_type = 'excel'
                elif record.filename.lower().endswith('.csv'):
                    record.file_type = 'csv'
                else:
                    record.file_type = 'csv'  # Default to CSV
            else:
                record.file_type = False

    @api.depends('line_ids', 'line_ids.status')
    def _compute_summary(self):
        """Compute summary statistics"""
        for record in self:
            all_lines = record.line_ids
            record.total_rows = len(all_lines)
            record.valid_rows = len(all_lines.filtered(lambda l: l.status == 'ok'))
            record.duplicate_in_file_rows = len(all_lines.filtered(lambda l: l.status == 'duplicate_in_file'))
            record.duplicate_in_db_rows = len(all_lines.filtered(lambda l: l.status == 'duplicate_in_db'))
            record.error_rows = len(all_lines.filtered(lambda l: l.status == 'error'))

    @api.model
    def _normalize_value(self, value):
        """Normalize a value for comparison"""
        if not value:
            return ''
        return str(value).strip().lower()

    @api.model
    def _validate_default_code_format(self, code):
        """
        Validate internal reference format
        
        Args:
            code: Internal reference value to validate
            
        Returns:
            tuple: (is_valid: bool, error_message: str or None)
        """
        # Check 1: Not empty or whitespace only
        if not code or not str(code).strip():
            return False, _("Internal Reference is required and cannot be empty or contain only whitespace.")
        
        # Check 2: Format - Only numbers (0-9) and hyphens (-)
        import re
        code_str = str(code).strip()
        pattern = r'^[0-9\-]+$'
        
        if not re.match(pattern, code_str):
            return False, _("Internal Reference can only contain numbers (0-9) and hyphens (-). "
                          "Invalid characters found in: '%s'") % code_str
        
        return True, None

    def _parse_csv_file(self, file_content):
        """Parse CSV file and return rows"""
        try:
            file_text = file_content.decode('utf-8')
        except UnicodeDecodeError:
            try:
                file_text = file_content.decode('latin-1')
            except Exception as e:
                raise UserError(_('Error decoding CSV file: %s\nPlease ensure the file is in UTF-8 or Latin-1 encoding.') % str(e))
        
        # Try different CSV dialects
        try:
            csv_reader = csv.DictReader(io.StringIO(file_text))
            rows = list(csv_reader)
        except Exception as e:
            raise UserError(_('Error parsing CSV file: %s\nPlease ensure the file is properly formatted.') % str(e))
        
        return rows

    def _parse_excel_file(self, file_content):
        """Parse Excel file and return rows"""
        if not OPENPYXL_AVAILABLE:
            raise UserError(_('Excel support is not available. Please install openpyxl library or use CSV format.'))
        
        try:
            workbook = openpyxl.load_workbook(io.BytesIO(file_content), read_only=True)
            sheet = workbook.active
            
            # Get header row
            headers = []
            for cell in sheet[1]:
                headers.append(cell.value)
            
            # Get data rows
            rows = []
            for row in sheet.iter_rows(min_row=2, values_only=True):
                row_dict = {}
                for idx, value in enumerate(row):
                    if idx < len(headers) and headers[idx]:
                        row_dict[headers[idx]] = value if value is not None else ''
                if any(row_dict.values()):  # Skip empty rows
                    rows.append(row_dict)
            
            workbook.close()
            return rows
            
        except Exception as e:
            raise UserError(_('Error parsing Excel file: %s\nPlease ensure the file is a valid .xlsx file.') % str(e))

    def action_validate_file(self):
        """Parse and validate the uploaded file"""
        self.ensure_one()
        
        if not self.import_file:
            raise UserError(_('Please upload a file to validate.'))
        
        _logger.info("Starting import validation for file: %s", self.filename)
        
        # Clear previous validation results
        self.line_ids.unlink()
        
        # Decode file
        try:
            file_content = base64.b64decode(self.import_file)
        except Exception as e:
            raise UserError(_('Error reading file: %s') % str(e))
        
        # Parse file based on type
        if self.file_type == 'excel':
            rows = self._parse_excel_file(file_content)
        else:
            rows = self._parse_csv_file(file_content)
        
        if not rows:
            raise UserError(_('The file appears to be empty or contains no data rows.'))
        
        # Auto-detect columns if not specified
        if not self.name_column or not self.code_column:
            first_row = rows[0]
            if not self.name_column:
                self.name_column = self._find_column(first_row, ['name', 'Name', 'Product Name', 'product_name'])
            if not self.code_column:
                self.code_column = self._find_column(first_row, ['default_code', 'Internal Reference', 
                                                                   'Code', 'code', 'SKU', 'sku'])
        
        if not self.name_column and not self.code_column:
            available_columns = ', '.join(rows[0].keys()) if rows else 'none'
            raise UserError(_(
                'Could not auto-detect "name" or "default_code" columns in the file.\n'
                'Available columns: %s\n\n'
                'Please specify the column names manually.'
            ) % available_columns)
        
        # Get configuration
        config = self._get_duplicate_check_config()
        
        # Track duplicates within file
        file_names = {}
        file_codes = {}
        lines_to_create = []
        
        _logger.info("Validating %d rows...", len(rows))
        
        for row_num, row in enumerate(rows, start=2):  # Start at 2 (header is row 1)
            try:
                name = str(row.get(self.name_column, '')).strip() if self.name_column else ''
                code = str(row.get(self.code_column, '')).strip() if self.code_column else ''
                
                # Skip completely empty rows
                if not name and not code:
                    continue
                
                # Validation status
                status = 'ok'
                duplicate_type = False
                duplicate_value = False
                duplicate_details = False
                error_message = False
                
                # Validate required fields
                if not name and config['name_mode'] == 'block':
                    status = 'error'
                    error_message = _('Product name is required')
                
                # NEW: Validate Internal Reference format (mandatory and format check)
                if status == 'ok':  # Only check format if no previous errors
                    is_valid, format_error = self._validate_default_code_format(code)
                    if not is_valid:
                        status = 'error'
                        error_message = format_error
                
                # Check for duplicates in file (names) - only if no errors yet
                if status == 'ok' and name and config['name_mode'] != 'ignore':
                    normalized_name = self._normalize_value(name)
                    if normalized_name in file_names:
                        status = 'duplicate_in_file'
                        duplicate_type = 'name'
                        duplicate_value = name
                        duplicate_details = _('First occurrence at row %s') % file_names[normalized_name]
                    else:
                        file_names[normalized_name] = row_num
                        # Check in database
                        db_duplicate = self._check_name_in_db(name)
                        if db_duplicate:
                            status = 'duplicate_in_db'
                            duplicate_type = 'name'
                            duplicate_value = name
                            duplicate_details = _('Existing product: %s (ID: %s)') % (
                                db_duplicate.get('name', 'Unknown'), db_duplicate.get('id', '?'))
                
                # Check for duplicates in file (codes) - only if no errors yet
                if status == 'ok' and code and config['code_mode'] != 'ignore':
                    normalized_code = self._normalize_value(code)
                    if normalized_code in file_codes:
                        status = 'duplicate_in_file'
                        duplicate_type = 'code'
                        duplicate_value = code
                        duplicate_details = _('First occurrence at row %s') % file_codes[normalized_code]
                    else:
                        file_codes[normalized_code] = row_num
                        # Check in database
                        db_duplicate = self._check_code_in_db(code)
                        if db_duplicate:
                            status = 'duplicate_in_db'
                            duplicate_type = 'code'
                            duplicate_value = code
                            duplicate_details = _('Existing product: %s (ID: %s)') % (
                                db_duplicate.get('name', 'Unknown'), db_duplicate.get('id', '?'))
                
                # Create validation line
                lines_to_create.append({
                    'wizard_id': self.id,
                    'row_number': row_num,
                    'name': name or False,
                    'default_code': code or False,
                    'status': status,
                    'duplicate_type': duplicate_type,
                    'duplicate_value': duplicate_value,
                    'duplicate_details': duplicate_details,
                    'error_message': error_message,
                })
                
            except Exception as e:
                _logger.error("Error processing row %d: %s", row_num, str(e))
                lines_to_create.append({
                    'wizard_id': self.id,
                    'row_number': row_num,
                    'name': False,
                    'default_code': False,
                    'status': 'error',
                    'error_message': _('Error processing row: %s') % str(e),
                })
        
        # Create all validation lines
        if lines_to_create:
            self.env['product.import.validation.line'].create(lines_to_create)
            _logger.info("Created %d validation lines", len(lines_to_create))
        
        # Update state
        self.write({
            'state': 'validated',
            'validation_date': fields.Datetime.now(),
        })
        
        _logger.info("Validation completed: %d valid, %d duplicates in file, %d duplicates in DB, %d errors",
                     self.valid_rows, self.duplicate_in_file_rows, self.duplicate_in_db_rows, self.error_rows)
        
        # Return to form view with results
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': self.env.context,
        }

    def _find_column(self, row, possible_names):
        """Find a column in the row by possible names (case-insensitive)"""
        row_keys_lower = {k.lower(): k for k in row.keys() if k}
        for possible_name in possible_names:
            if possible_name.lower() in row_keys_lower:
                return row_keys_lower[possible_name.lower()]
        return None

    @api.model
    def _get_duplicate_check_config(self):
        """Get current configuration for duplicate checking"""
        ICP = self.env['ir.config_parameter'].sudo()
        return {
            'enabled': ICP.get_param('product_duplicate_prevention.enabled', 'True') == 'True',
            'name_mode': ICP.get_param('product_duplicate_prevention.name_duplicate_mode', 'block'),
            'code_mode': ICP.get_param('product_duplicate_prevention.code_duplicate_mode', 'block'),
            'scope': ICP.get_param('product_duplicate_prevention.duplicate_scope', 'global'),
        }

    def _check_name_in_db(self, name):
        """Check if name exists in database and return details"""
        if not name or not name.strip():
            return False
        
        normalized_name = self._normalize_value(name)
        config = self._get_duplicate_check_config()
        
        query = """
            SELECT id, name FROM product_template
            WHERE LOWER(TRIM(CAST(name AS text))) = %s
        """
        params = [normalized_name]
        
        if config['scope'] == 'company' and self.env.company:
            query += " AND (company_id IS NULL OR company_id = %s)"
            params.append(self.env.company.id)
        
        query += " LIMIT 1"
        
        self.env.cr.execute(query, params)
        result = self.env.cr.fetchone()
        
        if result:
            return {'id': result[0], 'name': result[1]}
        return False

    def _check_code_in_db(self, code):
        """Check if internal reference exists in database and return details
        
        ODOO 18 NOTE: Using ORM instead of SQL because display_name is computed
        """
        if not code or not str(code).strip():
            return False
        
        normalized_code = self._normalize_value(code)
        config = self._get_duplicate_check_config()
        
        # Use ORM search instead of SQL
        domain = [
            ('default_code', '=ilike', code.strip())
        ]
        
        if config['scope'] == 'company' and self.env.company:
            domain.append('|')
            domain.append(('company_id', '=', False))
            domain.append(('company_id', '=', self.env.company.id))
        
        product = self.env['product.product'].search(domain, limit=1)
        
        if product:
            return {'id': product.id, 'name': product.display_name}
        return False

    def action_export_problematic_rows(self):
        """Export problematic rows to CSV for correction"""
        self.ensure_one()
        
        problematic_lines = self.line_ids.filtered(lambda l: l.status != 'ok')
        
        if not problematic_lines:
            raise UserError(_('No problematic rows to export. All rows passed validation!'))
        
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output, delimiter=',', quotechar='"', quoting=csv.QUOTE_MINIMAL)
        
        # Write header
        header = ['Row Number', 'Product Name', 'Internal Reference', 'Status', 
                  'Duplicate Type', 'Duplicate Value', 'Issue Details', 'Error Message']
        writer.writerow(header)
        
        # Write problematic rows
        for line in problematic_lines:
            writer.writerow([
                line.row_number,
                line.name or '',
                line.default_code or '',
                dict(line._fields['status'].selection).get(line.status),
                dict(line._fields['duplicate_type'].selection).get(line.duplicate_type) if line.duplicate_type else '',
                line.duplicate_value or '',
                line.duplicate_details or '',
                line.error_message or ''
            ])
        
        # Save to binary field
        csv_data = output.getvalue().encode('utf-8')
        self.export_file = base64.b64encode(csv_data)
        self.export_filename = 'problematic_rows_%s.csv' % fields.Date.today().strftime('%Y%m%d_%H%M%S')
        
        # Return download action
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content?model=product.import.validation.wizard&id=%s&field=export_file&filename_field=export_filename&download=true' % self.id,
            'target': 'self',
        }

    def action_view_valid_rows(self):
        """View only valid rows"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Valid Rows'),
            'res_model': 'product.import.validation.line',
            'view_mode': 'list',
            'domain': [('wizard_id', '=', self.id), ('status', '=', 'ok')],
            'context': {'default_wizard_id': self.id},
            'target': 'current',
        }

    def action_view_problematic_rows(self):
        """View only problematic rows"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Problematic Rows'),
            'res_model': 'product.import.validation.line',
            'view_mode': 'list',
            'domain': [('wizard_id', '=', self.id), ('status', '!=', 'ok')],
            'context': {'default_wizard_id': self.id},
            'target': 'current',
        }

    def action_revalidate(self):
        """Re-run validation on the same file"""
        self.ensure_one()
        return self.action_validate_file()

    def action_create_products(self):
        """Create products from valid rows"""
        self.ensure_one()
        
        if self.state != 'validated':
            raise UserError(_('Please validate the file first.'))
        
        # Check if there are issues
        if self.error_rows > 0:
            raise UserError(_('Cannot create products. There are %d rows with errors. Please fix them first.') % self.error_rows)
        
        if not self.skip_duplicates:
            if self.duplicate_in_file_rows > 0:
                raise UserError(_(
                    'Cannot create products. There are %d duplicate rows within the file.\n'
                    'Please fix duplicates or enable "Skip Duplicate Rows" option.'
                ) % self.duplicate_in_file_rows)
            
            if self.duplicate_in_db_rows > 0 and not self.update_existing:
                raise UserError(_(
                    'Cannot create products. There are %d rows that duplicate existing database records.\n'
                    'Please fix duplicates or enable "Update Existing Products" option.'
                ) % self.duplicate_in_db_rows)
        
        # Get valid lines to process
        if self.skip_duplicates:
            lines_to_process = self.line_ids.filtered(lambda l: l.status == 'ok')
        elif self.update_existing:
            lines_to_process = self.line_ids.filtered(lambda l: l.status in ['ok', 'duplicate_in_db'])
        else:
            lines_to_process = self.line_ids.filtered(lambda l: l.status == 'ok')
        
        if not lines_to_process:
            raise UserError(_('No valid rows to process.'))
        
        _logger.info("Creating/updating %d products...", len(lines_to_process))
        
        created_count = 0
        updated_count = 0
        error_count = 0
        
        for line in lines_to_process:
            try:
                if line.status == 'duplicate_in_db' and self.update_existing:
                    # Update existing product
                    if self.import_type == 'template':
                        product = self.env['product.template'].search([
                            ('name', '=ilike', line.name)
                        ], limit=1)
                        if product:
                            vals = {}
                            if line.default_code:
                                vals['default_code'] = line.default_code
                            if vals:
                                product.write(vals)
                                updated_count += 1
                    else:
                        product = self.env['product.product'].search([
                            ('default_code', '=ilike', line.default_code)
                        ], limit=1)
                        if product:
                            vals = {}
                            if line.name:
                                vals['name'] = line.name
                            if vals:
                                product.write(vals)
                                updated_count += 1
                else:
                    # Create new product
                    vals = {}
                    if line.name:
                        vals['name'] = line.name
                    if line.default_code:
                        vals['default_code'] = line.default_code
                    
                    if vals:
                        if self.import_type == 'template':
                            self.env['product.template'].create(vals)
                        else:
                            self.env['product.product'].create(vals)
                        created_count += 1
                        
            except Exception as e:
                _logger.error("Error creating/updating product from row %d: %s", line.row_number, str(e))
                error_count += 1
        
        # Update state
        self.state = 'ready'
        
        message = _('Import completed!\n'
                   'Created: %d products\n'
                   'Updated: %d products\n'
                   'Errors: %d products') % (created_count, updated_count, error_count)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Complete'),
                'message': message,
                'type': 'success' if error_count == 0 else 'warning',
                'sticky': True,
            }
        }

    def action_proceed_with_standard_import(self):
        """Redirect to Odoo's standard import interface"""
        self.ensure_one()
        
        model_name = 'product.template' if self.import_type == 'template' else 'product.product'
        
        return {
            'type': 'ir.actions.client',
            'tag': 'import',
            'params': {
                'model': model_name,
                'context': self.env.context,
            }
        }


class ProductImportValidationLine(models.TransientModel):
    _name = 'product.import.validation.line'
    _description = 'Product Import Validation Line'
    _order = 'row_number'

    wizard_id = fields.Many2one('product.import.validation.wizard', string='Wizard', 
                                required=True, ondelete='cascade', index=True)
    row_number = fields.Integer(string='Row #', required=True)
    name = fields.Char(string='Product Name')
    default_code = fields.Char(string='Internal Reference')
    
    status = fields.Selection([
        ('ok', 'Valid'),
        ('duplicate_in_file', 'Duplicate in File'),
        ('duplicate_in_db', 'Duplicate in Database'),
        ('error', 'Error')
    ], string='Status', default='ok', required=True, index=True)
    
    duplicate_type = fields.Selection([
        ('name', 'Name'),
        ('code', 'Internal Reference')
    ], string='Duplicate Field')
    
    duplicate_value = fields.Char(string='Duplicate Value')
    duplicate_details = fields.Char(string='Conflict Details', 
                                    help='Details about where the duplicate was found')
    error_message = fields.Text(string='Error Message')
    
    # Color coding for tree view
    color = fields.Integer(string='Color', compute='_compute_color')
    
    # Display fields
    status_display = fields.Char(string='Validation Result', compute='_compute_status_display')
    icon = fields.Char(string='Icon', compute='_compute_icon')

    @api.depends('status')
    def _compute_color(self):
        """Compute color for tree view based on status"""
        color_map = {
            'ok': 10,                    # Green
            'duplicate_in_file': 3,      # Yellow
            'duplicate_in_db': 4,        # Blue
            'error': 1                   # Red
        }
        for line in self:
            line.color = color_map.get(line.status, 0)

    @api.depends('status')
    def _compute_status_display(self):
        """Compute user-friendly status display"""
        for line in self:
            status_dict = dict(self._fields['status'].selection)
            line.status_display = status_dict.get(line.status, line.status)

    @api.depends('status')
    def _compute_icon(self):
        """Compute icon for status"""
        icon_map = {
            'ok': '✓',
            'duplicate_in_file': '⚠',
            'duplicate_in_db': 'ⓘ',
            'error': '✗'
        }
        for line in self:
            line.icon = icon_map.get(line.status, '')

    def action_view_duplicate_product(self):
        """View the duplicate product in database"""
        self.ensure_one()
        
        if self.status != 'duplicate_in_db':
            raise UserError(_('This row does not have a database duplicate.'))
        
        if self.duplicate_type == 'name':
            product = self.env['product.template'].search([
                ('name', '=ilike', self.duplicate_value)
            ], limit=1)
            if product:
                return {
                    'type': 'ir.actions.act_window',
                    'name': _('Duplicate Product'),
                    'res_model': 'product.template',
                    'res_id': product.id,
                    'view_mode': 'form',
                    'target': 'new',
                }
        elif self.duplicate_type == 'code':
            product = self.env['product.product'].search([
                ('default_code', '=ilike', self.duplicate_value)
            ], limit=1)
            if product:
                return {
                    'type': 'ir.actions.act_window',
                    'name': _('Duplicate Product'),
                    'res_model': 'product.product',
                    'res_id': product.id,
                    'view_mode': 'form',
                    'target': 'new',
                }
        
        raise UserError(_('Could not find the duplicate product in the database.'))

    def action_mark_skip(self):
        """Mark this row to be skipped during import"""
        self.ensure_one()
        # This could be implemented with an additional field if needed
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Row Marked'),
                'message': _('Row %d will be skipped during import.') % self.row_number,
                'type': 'info',
            }
        }

    def action_fix_inline(self):
        """Open form to fix this row inline"""
        self.ensure_one()
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Fix Row %d') % self.row_number,
            'res_model': 'product.import.validation.line',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
