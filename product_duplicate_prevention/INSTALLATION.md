# Installation & Testing Guide
## Product Duplicate Prevention Module for Odoo 18

**Author:** Dr Muhammad - Reyada  
**Website:** https://www.areyada.com

---

## 📦 Pre-Installation Checklist

### System Requirements
- ✅ Odoo 18.0
- ✅ Python 3.10 or higher
- ✅ PostgreSQL 12 or higher
- ✅ openpyxl library (optional, for Excel import support)

### Dependencies
- `product` (core Odoo module)
- `stock` (core Odoo module)
- `base_setup` (core Odoo module)

---

## 🚀 Installation Steps

### Step 1: Install openpyxl (Optional but Recommended)

```bash
pip install openpyxl --break-system-packages
```

**Note:** This enables Excel (.xlsx) file import support. Without it, only CSV imports are available.

---

### Step 2: Update Apps List & Install

1. Login as Administrator
2. Go to **Apps**
3. Click **Update Apps List**
4. Search for "Product Duplicate Prevention"
5. Click **Install**

---

### Step 3: Configure Permissions

1. Go to **Settings > Users & Companies > Users**
2. Select a user
3. Go to **Access Rights** tab
4. Assign group: **Product Duplicate Prevention Manager**

---

### Step 4: Configure Settings

1. Go to **Settings > Inventory**
2. Find **Product Duplicate Prevention** section
3. Configure validation modes
4. Click **Save**

---

## 🧪 Quick Testing Checklist

### ✅ Test 1: Duplicate Name Prevention
- Create product: "Test Product A"
- Try to create another with same name
- Expected: Error message preventing duplicate

### ✅ Test 2: Duplicate Code Prevention
- Create product with code "TEST-001"
- Try to create another with same code
- Expected: Error message preventing duplicate

### ✅ Test 3: Run Audit
- Go to Inventory > Duplicate Prevention > Duplicate Audit
- Click "Quick Audit"
- Expected: Audit report showing any duplicates

### ✅ Test 4: Import Validation
- Go to Inventory > Duplicate Prevention > Import Validation
- Upload CSV file
- Click "Validate File"
- Expected: Validation results showing status of each row

---

## 🔧 Troubleshooting

### Module Not Appearing
- Run: `odoo-bin -u all -d database_name`
- Check module is in addons path
- Restart Odoo server

### Permission Issues
- Verify user has correct group assigned
- Check security rules in Settings > Technical > Security

### Excel Import Not Working
- Install openpyxl: `pip install openpyxl --break-system-packages`
- Restart Odoo

---

## 📞 Support

**Website:** https://www.areyada.com  
**Author:** Dr Muhammad - Reyada

---

**Installation Complete! 🎉**
