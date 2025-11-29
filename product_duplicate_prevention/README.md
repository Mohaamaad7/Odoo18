# Product Duplicate Prevention for Odoo 18

**Author:** Dr Muhammad - Reyada  
**Website:** https://www.areyada.com  
**Version:** 18.0.1.0.0  
**License:** LGPL-3

---

## 📋 Overview

A comprehensive solution for preventing and managing duplicate products in Odoo 18. This module provides intelligent duplicate detection for product names and internal references, with configurable validation modes, pre-import validation, and powerful audit tools.

---

## ✨ Key Features

### 🔍 Duplicate Detection
- **Product Name Validation:** Case-insensitive, whitespace-normalized duplicate checking
- **Internal Reference Validation:** Unique internal reference (default_code) enforcement
- **Variant Name Validation:** Optional variant display name checking
- **Multi-Company Support:** Global or per-company duplicate checking

### ⚙️ Configurable Validation Modes
- **Block:** Prevent creation/update of duplicates (default)
- **Warn:** Show warning but allow operation
- **Ignore:** No duplicate checking

### 📊 Pre-Import Validation Wizard
- Upload CSV or Excel (.xlsx) files
- Detect duplicates **within the file** before import
- Detect duplicates **against existing database** records
- Export problematic rows for correction
- Create/update products from validated rows
- Integration with Odoo's standard import

### 📈 Duplicate Audit Tools
- Comprehensive audit reports
- Severity classification (Low/Medium/High)
- Smart recommendations for fixing duplicates
- Export audit results to CSV
- Category filtering
- Historical audit tracking

### 🛠️ Quick Fix Tools
- Automated bulk rename (version suffixes)
- Custom prefix/suffix application
- Archive duplicates
- Manual fix guidance
- Preview mode (dry run)

---

## 🚀 Installation

1. Copy the module to your Odoo addons directory:
   ```bash
   cp -r product_duplicate_prevention /path/to/odoo/addons/
   ```

2. Update the addons list:
   ```bash
   odoo-bin -u all -d your_database
   ```
   Or through the UI: Apps > Update Apps List

3. Install the module:
   - Go to Apps
   - Search for "Product Duplicate Prevention"
   - Click Install

---

## ⚙️ Configuration

### Initial Setup

1. Navigate to: **Settings > Inventory > Product Duplicate Prevention**

2. Configure the following options:

   **Enable/Disable Feature:**
   - Master switch to enable or disable duplicate prevention

   **Product Name Duplicate Check:**
   - Block: Prevent duplicates (recommended)
   - Warn: Show warning but allow
   - Ignore: No checking

   **Internal Reference Duplicate Check:**
   - Block: Prevent duplicates (recommended)
   - Warn: Show warning but allow
   - Ignore: No checking

   **Duplicate Check Scope:**
   - Global: Check across all companies
   - Per Company: Check within current company only

   **Check Variant Names:**
   - Enable to also validate product variant names

3. Click **Save** to apply settings

---

## 📖 Usage Guide

### Running a Duplicate Audit

#### Quick Audit (One-Click)
1. Go to: **Inventory > Duplicate Prevention > Duplicate Audit**
2. Click **Quick Audit (Default Settings)**
3. View results automatically

#### Custom Audit
1. Go to: **Inventory > Duplicate Prevention > Duplicate Audit**
2. Configure options:
   - Select what to check (names/codes/variants)
   - Choose scope (global/company/current settings)
   - Set minimum duplicate count filter
   - Select product categories (optional)
3. Click **Run Audit with Options**
4. Review results in the audit report

#### Audit Results
- **View Products:** See all duplicate products
- **Fix:** Open quick fix wizard
- **Auto-Fix:** Automatic rename with version suffixes
- **Mark Resolved:** Remove from audit
- **Export CSV:** Download results for analysis

---

### Importing Products (Pre-Validation)

#### Step 1: Upload File
1. Go to: **Inventory > Duplicate Prevention > Import Validation**
2. Upload CSV or Excel file
3. Select import type (Templates or Variants)
4. (Optional) Specify column names if auto-detection fails

#### Step 2: Validate
1. Click **Validate File**
2. Review validation results:
   - ✓ Valid rows (green)
   - ⚠ Duplicates in file (yellow)
   - ⓘ Duplicates in database (blue)
   - ✗ Errors (red)

#### Step 3: Handle Issues
- **Export Issues:** Download problematic rows to fix
- **Edit Inline:** Fix issues directly in the wizard
- **Skip Duplicates:** Enable to skip duplicate rows during import
- **Update Existing:** Enable to update existing products instead of creating duplicates

#### Step 4: Create Products
1. Click **Create Products** to import valid rows
2. Or click **Use Standard Import** to use Odoo's import interface

---

### Fixing Duplicates

#### Using Quick Fix Wizard

1. From audit results, click **Fix** on any duplicate
2. Select fix method:
   - **Add Version Suffix:** Product → Product (v2), Product (v3)
   - **Add Prefix:** Product → OLD-Product, DUP-Product
   - **Custom Rename:** Add custom prefix and/or suffix
   - **Archive:** Archive all but first product
   - **Manual:** Open products for manual editing

3. Configure options:
   - **Keep First:** Keep first product unchanged
   - **Preview Only:** See changes before applying (recommended)

4. Click **Preview Changes** to see what will happen
5. Disable "Preview Only" and click **Apply Fix**

---

## 🔐 Security & Permissions

### User Groups

**Product Duplicate Prevention Manager:**
- Full access to all features
- Can modify system settings
- Can run audits and import validation
- Can fix duplicates
- Inherits from Stock Manager

**Product Duplicate Prevention User:**
- Can run audits
- Can use import validation
- Cannot modify system settings
- Can view and fix duplicates
- Inherits from Stock User

### Assigning Permissions

1. Go to: **Settings > Users & Companies > Users**
2. Select a user
3. Go to **Access Rights** tab
4. Under **Inventory**, assign appropriate group:
   - Product Duplicate Prevention Manager
   - Product Duplicate Prevention User

---

## 📊 Database Indexes (Performance)

For optimal performance on large catalogs, create functional indexes:

```sql
-- Index for normalized product names
CREATE INDEX idx_product_template_name_normalized 
ON product_template (LOWER(TRIM(name)));

-- Index for normalized internal references
CREATE INDEX idx_product_product_code_normalized 
ON product_product (LOWER(TRIM(default_code)));

-- Index for normalized variant names (if enabled)
CREATE INDEX idx_product_product_display_name_normalized 
ON product_product (LOWER(TRIM(display_name)));
```

**Note:** Coordinate with your DBA before creating indexes on production databases.

---

## 🔄 Automated Audits

### Schedule Regular Audits

1. Go to: **Inventory > Duplicate Prevention > Duplicate Audit**
2. Configure audit options
3. Click **Schedule Audit**
4. Set schedule (daily/weekly/monthly)
5. Activate the scheduled action

### Pre-configured Weekly Audit

A weekly audit scheduled action is created (inactive) during installation:
- Name: "Product Duplicate Prevention: Weekly Audit"
- Location: Settings > Technical > Automation > Scheduled Actions
- Default: Inactive (must be activated manually)
- Frequency: Weekly
- Action: Runs audit and logs results

To activate:
1. Go to scheduled actions
2. Find "Product Duplicate Prevention: Weekly Audit"
3. Click Edit > Activate

---

## 🐛 Troubleshooting

### Import Validation Issues

**Problem:** Excel files not supported
**Solution:** Install openpyxl library:
```bash
pip install openpyxl --break-system-packages
```

**Problem:** Column auto-detection fails
**Solution:** Manually specify column names in the wizard

**Problem:** Encoding errors with CSV
**Solution:** Ensure file is UTF-8 or Latin-1 encoded

### Performance Issues

**Problem:** Slow duplicate checking on large catalogs
**Solution:** 
1. Create database indexes (see Performance section)
2. Use category filters in audits
3. Run audits during off-peak hours

### Permission Issues

**Problem:** Users cannot run audits
**Solution:** Assign "Product Duplicate Prevention User" or "Manager" group

---

## 📝 Technical Details

### Models

- `product.template` - Enhanced with name validation
- `product.product` - Enhanced with code and variant name validation
- `product.duplicate.audit` - Audit report storage
- `product.duplicate.audit.line` - Audit result details
- `product.import.validation.wizard` - Import validation
- `product.import.validation.line` - Validation results
- `product.duplicate.audit.wizard` - Audit launcher
- `product.duplicate.fix.wizard` - Quick fix tool

### Configuration Parameters

- `product_duplicate_prevention.enabled`
- `product_duplicate_prevention.name_duplicate_mode`
- `product_duplicate_prevention.code_duplicate_mode`
- `product_duplicate_prevention.duplicate_scope`
- `product_duplicate_prevention.check_variant_names`

---

## 📞 Support

For support, customization requests, or bug reports:
- **Website:** https://www.areyada.com
- **Author:** Dr Muhammad - Reyada

---

## 📜 License

LGPL-3

---

## 🙏 Credits

**Author:** Dr Muhammad - Reyada  
**Website:** https://www.areyada.com

---

## 📋 Changelog

### Version 18.0.1.0.0
- Initial release for Odoo 18
- Product name duplicate prevention
- Internal reference duplicate prevention
- Variant name duplicate prevention (optional)
- Pre-import validation wizard
- Comprehensive audit tools
- Quick fix wizard with multiple strategies
- Configurable validation modes (Block/Warn/Ignore)
- Multi-company support
- Scheduled audits
- CSV export functionality

---

**Made with ❤️ by Dr Muhammad - Reyada**
