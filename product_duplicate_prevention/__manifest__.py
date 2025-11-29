# -*- coding: utf-8 -*-
# Author: Dr Muhammad - Reyada
# https://www.areyada.com

{
    'name': 'Product Duplicate Prevention',
    'version': '18.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Prevent duplicate product names and internal references with configurable validation',

    'description': """
Product Duplicate Prevention
=============================

This module provides comprehensive duplicate prevention for products:

Key Features:
-------------
* Prevent duplicate product names (case-insensitive, normalized)
* Prevent duplicate internal references (default_code)
* Three validation modes: Block, Warn, or Ignore
* Pre-import validation wizard for CSV/Excel uploads
* Duplicate audit report for existing data
* Per-company or global scope configuration
* Clear, actionable error messages
* Performance-optimized with database indexes

Validation Modes:
-----------------
* **Block**: Prevents creation/update of duplicates (default)
* **Warn**: Shows warning but allows operation to continue
* **Ignore**: No duplicate checking

Import Handling:
----------------
The Pre-Import Validation Wizard:
* Detects duplicates within the uploaded file
* Checks against existing database records
* Shows detailed validation results per row
* Allows export of problematic rows for correction
* Integrates with Odoo's standard import process

Audit Tools:
------------
* Comprehensive duplicate audit report
* Exportable to CSV for data cleanup
* Shows all duplicate values with record details

Configuration:
--------------
* Settings > Inventory > Product Duplicate Prevention
* Requires System Administrator privileges
* Configurable per-company or globally

Author: Dr Muhammad - Reyada (https://www.areyada.com)
    """,
    'author': 'Dr Muhammad - Reyada',
    'website': 'https://www.areyada.com',
    'license': 'LGPL-3',
    'depends': [
        'product',
        'stock',
        'base_setup',
    ],
    'data': [
        # Security
        'security/product_duplicate_security.xml',
        'security/ir.model.access.csv',
        
        # Data
        'data/product_duplicate_config_data.xml',
        'data/ir_sequence_data.xml',
        
        # Wizards (MUST be loaded BEFORE views that reference them)
        'wizards/product_import_validation_wizard_views.xml',
        'wizards/product_duplicate_audit_wizard_views.xml',
        
        # Views
        'views/res_config_settings_views.xml',
        'views/product_template_views.xml',
        'views/product_product_views.xml',
        'views/product_duplicate_audit_views.xml',
        'views/menu_views.xml',
    ],
    'demo': [],
    'installable': True,
    'application': False,
    'auto_install': False,
    'images': ['static/description/banner.png'],
}
