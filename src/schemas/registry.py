"""
Schema Registry — Olist, Northwind, AdventureWorks
All 6 dependency types encoded:
  1. Foreign Key        — explicit FK references between tables
  2. Derived columns    — computed fields (revenue, margin, totals)
  3. Temporal           — date ordering rules
  4. Business rules     — domain logic not in schema
  5. Aggregation        — GROUP BY / aggregate hints
  6. Transitive         — multi-hop FK chains
"""

# ─────────────────────────────────────────────────────────────
# TABLE SCHEMAS
# ─────────────────────────────────────────────────────────────

SCHEMA_REGISTRY = {

    # ══════════════════════════════════════════
    # OLIST — Brazilian E-Commerce (9 tables)
    # ══════════════════════════════════════════

    "olist.customers": {
        "dataset": "olist",
        "description": "Customers who placed orders on the Olist marketplace.",
        "columns": {
            "customer_id":              {"type": "STRING",  "pk": True,  "description": "Unique customer key per order"},
            "customer_unique_id":       {"type": "STRING",  "description": "Unique identifier for the actual person across multiple orders"},
            "customer_zip_code_prefix": {"type": "STRING",  "description": "First 5 digits of customer zip code"},
            "customer_city":            {"type": "STRING",  "description": "Customer city name"},
            "customer_state":           {"type": "STRING",  "description": "Customer state — 2-letter Brazil state code"},
        },
        "foreign_keys": [],
        "business_rules": [
            "customer_id is unique per order — use customer_unique_id to track repeat buyers across orders",
            "One person can have multiple customer_ids if they placed multiple orders",
        ],
        "tags": ["customer", "location", "demographics", "brazil", "region", "state", "city"],
    },

    "olist.orders": {
        "dataset": "olist",
        "description": "All orders placed on Olist platform with full lifecycle timestamps.",
        "columns": {
            "order_id":                      {"type": "STRING",    "pk": True,  "description": "Unique order identifier"},
            "customer_id":                   {"type": "STRING",    "fk": "olist.customers.customer_id", "description": "FK to customers"},
            "order_status":                  {"type": "STRING",    "description": "Status: delivered, shipped, canceled, invoiced, processing, approved, unavailable"},
            "order_purchase_timestamp":      {"type": "TIMESTAMP", "description": "When customer placed the order"},
            "order_approved_at":             {"type": "TIMESTAMP", "description": "When payment was approved"},
            "order_delivered_carrier_date":  {"type": "TIMESTAMP", "description": "When order was handed to carrier"},
            "order_delivered_customer_date": {"type": "TIMESTAMP", "description": "When order was delivered to customer"},
            "order_estimated_delivery_date": {"type": "TIMESTAMP", "description": "Estimated delivery date shown to customer at purchase"},
        },
        "foreign_keys": [
            {"column": "customer_id", "references": "olist.customers.customer_id"},
        ],
        "temporal_dependencies": [
            "order_purchase_timestamp < order_approved_at < order_delivered_carrier_date < order_delivered_customer_date",
            "delivery_delay = order_delivered_customer_date - order_estimated_delivery_date",
            "is_late = order_delivered_customer_date > order_estimated_delivery_date",
        ],
        "derived_columns": [
            "delivery_time_days = TIMESTAMP_DIFF(order_delivered_customer_date, order_purchase_timestamp, DAY)",
            "is_late = order_delivered_customer_date > order_estimated_delivery_date",
            "delay_days = TIMESTAMP_DIFF(order_delivered_customer_date, order_estimated_delivery_date, DAY)",
        ],
        "business_rules": [
            "Only orders with order_status='delivered' have valid delivery timestamps",
            "Exclude order_status='canceled' from all revenue calculations",
            "order_approved_at can be NULL for canceled orders",
        ],
        "tags": ["orders", "delivery", "status", "timeline", "revenue", "late", "delay", "churn"],
    },

    "olist.order_items": {
        "dataset": "olist",
        "description": "Individual line items within each order. One order can have multiple items from different sellers.",
        "columns": {
            "order_id":            {"type": "STRING",    "fk": "olist.orders.order_id",       "description": "FK to orders"},
            "order_item_id":       {"type": "INTEGER",   "pk": True,                           "description": "Sequential item number within the order"},
            "product_id":          {"type": "STRING",    "fk": "olist.products.product_id",    "description": "FK to products"},
            "seller_id":           {"type": "STRING",    "fk": "olist.sellers.seller_id",      "description": "FK to sellers"},
            "shipping_limit_date": {"type": "TIMESTAMP", "description": "Deadline for seller to hand item to carrier"},
            "price":               {"type": "FLOAT",     "description": "Item price in BRL — this is the revenue field"},
            "freight_value":       {"type": "FLOAT",     "description": "Freight cost for this specific item in BRL"},
        },
        "foreign_keys": [
            {"column": "order_id",   "references": "olist.orders.order_id"},
            {"column": "product_id", "references": "olist.products.product_id"},
            {"column": "seller_id",  "references": "olist.sellers.seller_id"},
        ],
        "derived_columns": [
            "item_total = price + freight_value",
            "order_revenue = SUM(price) GROUP BY order_id",
            "order_total   = SUM(price + freight_value) GROUP BY order_id",
        ],
        "business_rules": [
            "price is the revenue field — NOT freight_value",
            "freight_value is per item not per order — SUM it per order_id",
            "One order can have items from multiple different sellers",
        ],
        "tags": ["items", "products", "price", "revenue", "sellers", "freight", "line_items"],
    },

    "olist.products": {
        "dataset": "olist",
        "description": "Product catalog with physical dimensions and category.",
        "columns": {
            "product_id":                 {"type": "STRING",  "pk": True,  "description": "Unique product identifier"},
            "product_category_name":      {"type": "STRING",  "fk": "olist.product_category_name_translation.product_category_name", "description": "Category name in Portuguese — join translation table for English"},
            "product_name_length":        {"type": "INTEGER", "description": "Character length of product name"},
            "product_description_length": {"type": "INTEGER", "description": "Character length of product description"},
            "product_photos_qty":         {"type": "INTEGER", "description": "Number of product photos"},
            "product_weight_g":           {"type": "INTEGER", "description": "Product weight in grams"},
            "product_length_cm":          {"type": "INTEGER", "description": "Product length in cm"},
            "product_height_cm":          {"type": "INTEGER", "description": "Product height in cm"},
            "product_width_cm":           {"type": "INTEGER", "description": "Product width in cm"},
        },
        "foreign_keys": [
            {"column": "product_category_name", "references": "olist.product_category_name_translation.product_category_name"},
        ],
        "business_rules": [
            "product_category_name is in Portuguese — always JOIN product_category_name_translation to get English name",
        ],
        "tags": ["products", "category", "dimensions", "catalog", "weight"],
    },

    "olist.sellers": {
        "dataset": "olist",
        "description": "Sellers registered on the Olist marketplace.",
        "columns": {
            "seller_id":              {"type": "STRING", "pk": True,  "description": "Unique seller identifier"},
            "seller_zip_code_prefix": {"type": "STRING", "description": "Seller zip code prefix — join geolocation for lat/lng"},
            "seller_city":            {"type": "STRING", "description": "Seller city"},
            "seller_state":           {"type": "STRING", "description": "Seller state — 2-letter Brazil state code"},
        },
        "foreign_keys": [],
        "tags": ["sellers", "vendor", "location", "marketplace", "state", "city"],
    },

    "olist.order_payments": {
        "dataset": "olist",
        "description": "Payment transactions for each order. One order can have multiple payment methods.",
        "columns": {
            "order_id":             {"type": "STRING",  "fk": "olist.orders.order_id", "description": "FK to orders"},
            "payment_sequential":   {"type": "INTEGER", "description": "Sequence when multiple payment methods used for same order"},
            "payment_type":         {"type": "STRING",  "description": "Payment type: credit_card, boleto, voucher, debit_card"},
            "payment_installments": {"type": "INTEGER", "description": "Number of installments chosen by customer"},
            "payment_value":        {"type": "FLOAT",   "description": "Transaction value in BRL"},
        },
        "foreign_keys": [
            {"column": "order_id", "references": "olist.orders.order_id"},
        ],
        "derived_columns": [
            "total_paid = SUM(payment_value) GROUP BY order_id",
        ],
        "business_rules": [
            "SUM(payment_value) GROUP BY order_id gives the total amount paid for an order",
            "payment_sequential=1 is the primary payment method",
            "An order can split payment across credit_card + voucher simultaneously",
        ],
        "tags": ["payments", "credit_card", "installments", "revenue", "finance", "boleto"],
    },

    "olist.order_reviews": {
        "dataset": "olist",
        "description": "Customer reviews and star ratings submitted after order delivery.",
        "columns": {
            "review_id":               {"type": "STRING",    "pk": True,  "description": "Unique review identifier"},
            "order_id":                {"type": "STRING",    "fk": "olist.orders.order_id", "description": "FK to orders"},
            "review_score":            {"type": "INTEGER",   "description": "Star rating 1 to 5"},
            "review_comment_title":    {"type": "STRING",    "description": "Short review title written by customer"},
            "review_comment_message":  {"type": "STRING",    "description": "Full review body text written by customer"},
            "review_creation_date":    {"type": "TIMESTAMP", "description": "When the review survey was sent to customer"},
            "review_answer_timestamp": {"type": "TIMESTAMP", "description": "When customer submitted the review"},
        },
        "foreign_keys": [
            {"column": "order_id", "references": "olist.orders.order_id"},
        ],
        "business_rules": [
            "review_score 1-2 = negative/unhappy customer",
            "review_score 3 = neutral",
            "review_score 4-5 = positive/happy customer",
            "Not all orders have reviews — use LEFT JOIN when joining to orders",
            "Use review_score <= 2 as a churn signal",
        ],
        "tags": ["reviews", "ratings", "satisfaction", "NPS", "feedback", "churn", "sentiment"],
    },

    "olist.geolocation": {
        "dataset": "olist",
        "description": "Brazil ZIP code to latitude/longitude mapping for geographic analysis.",
        "columns": {
            "geolocation_zip_code_prefix": {"type": "STRING", "pk": True,  "description": "ZIP code prefix (5 digits)"},
            "geolocation_lat":             {"type": "FLOAT",  "description": "Latitude coordinate"},
            "geolocation_lng":             {"type": "FLOAT",  "description": "Longitude coordinate"},
            "geolocation_city":            {"type": "STRING", "description": "City name"},
            "geolocation_state":           {"type": "STRING", "description": "State code"},
        },
        "foreign_keys": [],
        "tags": ["location", "geography", "coordinates", "map", "region", "zip", "lat", "lng"],
    },

    "olist.product_category_name_translation": {
        "dataset": "olist",
        "description": "Translates Portuguese product category names to English.",
        "columns": {
            "product_category_name":         {"type": "STRING", "pk": True,  "description": "Category name in Portuguese (FK source)"},
            "product_category_name_english": {"type": "STRING", "description": "Category name in English — use this in reports"},
        },
        "foreign_keys": [],
        "business_rules": [
            "Always join this table when showing product categories to users — product_category_name is Portuguese",
        ],
        "tags": ["category", "translation", "product", "english", "portuguese"],
    },

    # ══════════════════════════════════════════
    # NORTHWIND — Trading Company (11 tables)
    # ══════════════════════════════════════════

    "northwind.customers": {
        "dataset": "northwind",
        "description": "Companies that purchase products from Northwind Traders.",
        "columns": {
            "customer_id":   {"type": "STRING",  "pk": True,  "description": "5-character customer code e.g. ALFKI"},
            "company_name":  {"type": "STRING",  "description": "Company or organisation name"},
            "contact_name":  {"type": "STRING",  "description": "Primary contact person name"},
            "contact_title": {"type": "STRING",  "description": "Job title of contact person"},
            "address":       {"type": "STRING",  "description": "Street address"},
            "city":          {"type": "STRING",  "description": "City"},
            "region":        {"type": "STRING",  "description": "Region or state — can be NULL for some countries"},
            "postal_code":   {"type": "STRING",  "description": "Postal or ZIP code"},
            "country":       {"type": "STRING",  "description": "Country name"},
            "phone":         {"type": "STRING",  "description": "Phone number"},
            "fax":           {"type": "STRING",  "description": "Fax number"},
        },
        "foreign_keys": [],
        "tags": ["customers", "companies", "contact", "region", "country", "B2B"],
    },

    "northwind.orders": {
        "dataset": "northwind",
        "description": "Sales orders placed by customers, handled by employees, shipped by shippers.",
        "columns": {
            "order_id":         {"type": "INTEGER", "pk": True,  "description": "Unique order ID"},
            "customer_id":      {"type": "STRING",  "fk": "northwind.customers.customer_id",  "description": "FK to customers"},
            "employee_id":      {"type": "INTEGER", "fk": "northwind.employees.employee_id",  "description": "FK to employees — who handled this order"},
            "order_date":       {"type": "DATE",    "description": "Date order was placed by customer"},
            "required_date":    {"type": "DATE",    "description": "Date customer requested delivery by"},
            "shipped_date":     {"type": "DATE",    "description": "Date order was actually shipped — NULL if not yet shipped"},
            "ship_via":         {"type": "INTEGER", "fk": "northwind.shippers.shipper_id",    "description": "FK to shippers — which carrier was used"},
            "freight":          {"type": "FLOAT",   "description": "Freight/shipping cost in USD"},
            "ship_name":        {"type": "STRING",  "description": "Recipient name at ship address"},
            "ship_address":     {"type": "STRING",  "description": "Delivery street address"},
            "ship_city":        {"type": "STRING",  "description": "Delivery city"},
            "ship_region":      {"type": "STRING",  "description": "Delivery region"},
            "ship_postal_code": {"type": "STRING",  "description": "Delivery postal code"},
            "ship_country":     {"type": "STRING",  "description": "Delivery country"},
        },
        "foreign_keys": [
            {"column": "customer_id", "references": "northwind.customers.customer_id"},
            {"column": "employee_id", "references": "northwind.employees.employee_id"},
            {"column": "ship_via",    "references": "northwind.shippers.shipper_id"},
        ],
        "temporal_dependencies": [
            "order_date <= required_date",
            "shipped_date should be <= required_date for on-time delivery",
            "late_shipment = shipped_date > required_date",
        ],
        "derived_columns": [
            "days_to_ship = shipped_date - order_date",
            "is_late = shipped_date > required_date",
        ],
        "business_rules": [
            "shipped_date is NULL if the order has not been shipped yet",
            "Exclude NULL shipped_date when calculating delivery performance",
        ],
        "tags": ["orders", "sales", "freight", "shipping", "revenue", "delivery", "late"],
    },

    "northwind.order_details": {
        "dataset": "northwind",
        "description": "Line items for each order — which products, how many, at what price with discount.",
        "columns": {
            "order_id":   {"type": "INTEGER", "fk": "northwind.orders.order_id",      "description": "FK to orders"},
            "product_id": {"type": "INTEGER", "fk": "northwind.products.product_id",  "description": "FK to products"},
            "unit_price": {"type": "FLOAT",   "description": "Price per unit at the time of the order — may differ from current product price"},
            "quantity":   {"type": "INTEGER", "description": "Number of units ordered"},
            "discount":   {"type": "FLOAT",   "description": "Discount as a fraction — 0.05 means 5% off, 0.0 means no discount"},
        },
        "foreign_keys": [
            {"column": "order_id",   "references": "northwind.orders.order_id"},
            {"column": "product_id", "references": "northwind.products.product_id"},
        ],
        "derived_columns": [
            "line_total   = unit_price * quantity * (1 - discount)",
            "order_revenue = SUM(unit_price * quantity * (1 - discount)) GROUP BY order_id",
            "gross_revenue = SUM(unit_price * quantity) GROUP BY order_id  -- before discount",
        ],
        "business_rules": [
            "unit_price here is the HISTORICAL price at time of sale — NOT current products.unit_price",
            "discount=0.05 means 5% off — formula is unit_price * quantity * (1 - discount)",
            "Always use order_details.unit_price for revenue — not products.unit_price",
        ],
        "tags": ["order_details", "line_items", "quantity", "discount", "revenue", "products", "sales"],
    },

    "northwind.products": {
        "dataset": "northwind",
        "description": "Products sold by Northwind, each linked to a category and a supplier.",
        "columns": {
            "product_id":        {"type": "INTEGER", "pk": True,  "description": "Unique product ID"},
            "product_name":      {"type": "STRING",  "description": "Product name"},
            "supplier_id":       {"type": "INTEGER", "fk": "northwind.suppliers.supplier_id",  "description": "FK to suppliers"},
            "category_id":       {"type": "INTEGER", "fk": "northwind.categories.category_id", "description": "FK to categories"},
            "quantity_per_unit": {"type": "STRING",  "description": "Packaging description e.g. 10 boxes x 20 bags"},
            "unit_price":        {"type": "FLOAT",   "description": "Current list price — use order_details.unit_price for historical revenue"},
            "units_in_stock":    {"type": "INTEGER", "description": "Current inventory on hand"},
            "units_on_order":    {"type": "INTEGER", "description": "Units currently on order from supplier"},
            "reorder_level":     {"type": "INTEGER", "description": "Minimum stock level before reorder is triggered"},
            "discontinued":      {"type": "INTEGER", "description": "1 if product is discontinued and no longer sold, 0 if active"},
        },
        "foreign_keys": [
            {"column": "supplier_id", "references": "northwind.suppliers.supplier_id"},
            {"column": "category_id", "references": "northwind.categories.category_id"},
        ],
        "derived_columns": [
            "needs_reorder = units_in_stock < reorder_level",
            "stock_value   = units_in_stock * unit_price",
        ],
        "business_rules": [
            "discontinued=1 products should be EXCLUDED from active product queries",
            "units_in_stock < reorder_level means the product needs restocking",
            "Use order_details.unit_price NOT products.unit_price for revenue calculations",
        ],
        "tags": ["products", "inventory", "stock", "price", "catalog", "supplier", "discontinued"],
    },

    "northwind.employees": {
        "dataset": "northwind",
        "description": "Northwind sales employees with manager hierarchy via self-referencing FK.",
        "columns": {
            "employee_id":  {"type": "INTEGER", "pk": True,  "description": "Unique employee ID"},
            "last_name":    {"type": "STRING",  "description": "Employee last name"},
            "first_name":   {"type": "STRING",  "description": "Employee first name"},
            "title":        {"type": "STRING",  "description": "Job title e.g. Sales Representative, Vice President Sales"},
            "birth_date":   {"type": "DATE",    "description": "Date of birth"},
            "hire_date":    {"type": "DATE",    "description": "Date the employee was hired"},
            "address":      {"type": "STRING",  "description": "Home address"},
            "city":         {"type": "STRING",  "description": "Home city"},
            "region":       {"type": "STRING",  "description": "Home region"},
            "postal_code":  {"type": "STRING",  "description": "Home postal code"},
            "country":      {"type": "STRING",  "description": "Home country"},
            "reports_to":   {"type": "INTEGER", "fk": "northwind.employees.employee_id", "description": "Self-referencing FK — manager employee_id"},
        },
        "foreign_keys": [
            {"column": "reports_to", "references": "northwind.employees.employee_id", "self_referencing": True},
        ],
        "business_rules": [
            "reports_to is NULL for the top-level manager (no manager above them)",
            "Self-join required to get manager name: e1.first_name AS employee, e2.first_name AS manager",
            "JOIN employees e2 ON e1.reports_to = e2.employee_id to get manager details",
        ],
        "tags": ["employees", "staff", "sales", "HR", "manager", "hierarchy", "self-join"],
    },

    "northwind.suppliers": {
        "dataset": "northwind",
        "description": "Companies that supply products to Northwind Traders.",
        "columns": {
            "supplier_id":   {"type": "INTEGER", "pk": True,  "description": "Unique supplier ID"},
            "company_name":  {"type": "STRING",  "description": "Supplier company name"},
            "contact_name":  {"type": "STRING",  "description": "Contact person at supplier"},
            "contact_title": {"type": "STRING",  "description": "Job title of contact"},
            "address":       {"type": "STRING",  "description": "Supplier street address"},
            "city":          {"type": "STRING",  "description": "Supplier city"},
            "region":        {"type": "STRING",  "description": "Supplier region"},
            "postal_code":   {"type": "STRING",  "description": "Supplier postal code"},
            "country":       {"type": "STRING",  "description": "Supplier country"},
            "phone":         {"type": "STRING",  "description": "Supplier phone"},
            "homepage":      {"type": "STRING",  "description": "Supplier website URL"},
        },
        "foreign_keys": [],
        "tags": ["suppliers", "vendors", "procurement", "country", "supply_chain"],
    },

    "northwind.categories": {
        "dataset": "northwind",
        "description": "Product categories grouping Northwind products.",
        "columns": {
            "category_id":   {"type": "INTEGER", "pk": True,  "description": "Unique category ID"},
            "category_name": {"type": "STRING",  "description": "Category name e.g. Beverages, Condiments, Seafood, Dairy Products"},
            "description":   {"type": "STRING",  "description": "Description of the product category"},
        },
        "foreign_keys": [],
        "tags": ["categories", "product_type", "classification", "beverage", "seafood"],
    },

    "northwind.shippers": {
        "dataset": "northwind",
        "description": "Shipping carriers used to deliver Northwind orders.",
        "columns": {
            "shipper_id":   {"type": "INTEGER", "pk": True,  "description": "Unique shipper ID"},
            "company_name": {"type": "STRING",  "description": "Shipping company name e.g. Federal Shipping, Speedy Express"},
            "phone":        {"type": "STRING",  "description": "Carrier phone number"},
        },
        "foreign_keys": [],
        "tags": ["shippers", "logistics", "delivery", "carrier", "freight"],
    },

    "northwind.territories": {
        "dataset": "northwind",
        "description": "Sales territories assigned to employees.",
        "columns": {
            "territory_id":          {"type": "STRING",  "pk": True,  "description": "Territory ID code"},
            "territory_description": {"type": "STRING",  "description": "Territory name or description"},
            "region_id":             {"type": "INTEGER", "fk": "northwind.region.region_id", "description": "FK to region"},
        },
        "foreign_keys": [
            {"column": "region_id", "references": "northwind.region.region_id"},
        ],
        "tags": ["territories", "sales_region", "geography", "zone"],
    },

    "northwind.employee_territories": {
        "dataset": "northwind",
        "description": "Many-to-many junction table mapping employees to their sales territories.",
        "columns": {
            "employee_id":  {"type": "INTEGER", "fk": "northwind.employees.employee_id",    "description": "FK to employees"},
            "territory_id": {"type": "STRING",  "fk": "northwind.territories.territory_id", "description": "FK to territories"},
        },
        "foreign_keys": [
            {"column": "employee_id",  "references": "northwind.employees.employee_id"},
            {"column": "territory_id", "references": "northwind.territories.territory_id"},
        ],
        "business_rules": [
            "Junction / bridge table — one employee can cover multiple territories",
            "Must JOIN employees + territories + region to get full sales coverage picture",
        ],
        "tags": ["employee_territory", "sales_coverage", "many_to_many", "junction"],
    },

    "northwind.region": {
        "dataset": "northwind",
        "description": "High-level sales regions grouping multiple territories.",
        "columns": {
            "region_id":          {"type": "INTEGER", "pk": True,  "description": "Unique region ID"},
            "region_description": {"type": "STRING",  "description": "Region name e.g. Eastern, Western, Northern, Southern"},
        },
        "foreign_keys": [],
        "tags": ["region", "geography", "sales_territory", "zone", "eastern", "western"],
    },

    # ══════════════════════════════════════════
    # ADVENTUREWORKS — Bicycle Manufacturer (15 tables)
    # ══════════════════════════════════════════

    "adventureworks.sales_order_header": {
        "dataset": "adventureworks",
        "description": "Master sales order records for AdventureWorks bicycle company — B2B and B2C.",
        "columns": {
            "sales_order_id":      {"type": "INTEGER", "pk": True,  "description": "Unique sales order ID"},
            "order_date":          {"type": "DATE",    "description": "Date the order was placed"},
            "due_date":            {"type": "DATE",    "description": "Date the order is due to ship"},
            "ship_date":           {"type": "DATE",    "description": "Actual date the order was shipped — NULL if not yet shipped"},
            "status":              {"type": "INTEGER", "description": "1=In Process, 2=Approved, 3=Backordered, 4=Rejected, 5=Shipped, 6=Cancelled"},
            "customer_id":         {"type": "INTEGER", "fk": "adventureworks.customer.customer_id",                    "description": "FK to customer"},
            "sales_person_id":     {"type": "INTEGER", "fk": "adventureworks.sales_person.business_entity_id",         "description": "FK to sales person — NULL for online orders"},
            "territory_id":        {"type": "INTEGER", "fk": "adventureworks.sales_territory.territory_id",            "description": "FK to sales territory"},
            "bill_to_address_id":  {"type": "INTEGER", "fk": "adventureworks.address.address_id",                      "description": "FK to billing address"},
            "ship_to_address_id":  {"type": "INTEGER", "fk": "adventureworks.address.address_id",                      "description": "FK to shipping address"},
            "ship_method_id":      {"type": "INTEGER", "fk": "adventureworks.ship_method.ship_method_id",              "description": "FK to shipping method"},
            "sub_total":           {"type": "FLOAT",   "description": "Order subtotal before tax and freight"},
            "tax_amt":             {"type": "FLOAT",   "description": "Tax amount"},
            "freight":             {"type": "FLOAT",   "description": "Freight/shipping cost"},
            "total_due":           {"type": "FLOAT",   "description": "Total amount due = sub_total + tax_amt + freight"},
        },
        "foreign_keys": [
            {"column": "customer_id",        "references": "adventureworks.customer.customer_id"},
            {"column": "sales_person_id",    "references": "adventureworks.sales_person.business_entity_id"},
            {"column": "territory_id",       "references": "adventureworks.sales_territory.territory_id"},
            {"column": "bill_to_address_id", "references": "adventureworks.address.address_id"},
            {"column": "ship_to_address_id", "references": "adventureworks.address.address_id"},
            {"column": "ship_method_id",     "references": "adventureworks.ship_method.ship_method_id"},
        ],
        "temporal_dependencies": [
            "order_date <= due_date",
            "ship_date should be <= due_date for on-time shipment",
            "is_late = ship_date > due_date",
        ],
        "derived_columns": [
            "total_due = sub_total + tax_amt + freight",
            "is_late   = ship_date > due_date",
            "days_to_ship = ship_date - order_date",
        ],
        "business_rules": [
            "status=6 (Cancelled) orders must be EXCLUDED from revenue totals",
            "sales_person_id is NULL for online/web orders — use IS NOT NULL to filter to rep-driven sales",
            "total_due is the final billable amount including tax and freight",
        ],
        "tags": ["sales", "orders", "revenue", "B2B", "bicycle", "total", "freight", "territory"],
    },

    "adventureworks.sales_order_detail": {
        "dataset": "adventureworks",
        "description": "Line items for each AdventureWorks sales order.",
        "columns": {
            "sales_order_id":        {"type": "INTEGER", "fk": "adventureworks.sales_order_header.sales_order_id", "description": "FK to order header"},
            "sales_order_detail_id": {"type": "INTEGER", "pk": True,  "description": "Unique line item ID"},
            "product_id":            {"type": "INTEGER", "fk": "adventureworks.product.product_id",                "description": "FK to product"},
            "order_qty":             {"type": "INTEGER", "description": "Quantity of units ordered"},
            "unit_price":            {"type": "FLOAT",   "description": "Selling price per unit at time of order"},
            "unit_price_discount":   {"type": "FLOAT",   "description": "Discount fraction applied — 0.0 means no discount"},
            "line_total":            {"type": "FLOAT",   "description": "Computed field: order_qty * unit_price * (1 - unit_price_discount)"},
        },
        "foreign_keys": [
            {"column": "sales_order_id", "references": "adventureworks.sales_order_header.sales_order_id"},
            {"column": "product_id",     "references": "adventureworks.product.product_id"},
        ],
        "derived_columns": [
            "line_total     = order_qty * unit_price * (1 - unit_price_discount)",
            "order_revenue  = SUM(line_total) GROUP BY sales_order_id",
        ],
        "business_rules": [
            "line_total is pre-computed — use it directly instead of recalculating",
            "unit_price_discount=0.1 means 10% discount",
        ],
        "tags": ["order_details", "line_items", "products", "quantity", "revenue", "discount"],
    },

    "adventureworks.product": {
        "dataset": "adventureworks",
        "description": "Products manufactured and sold by AdventureWorks — bikes, components, clothing, accessories.",
        "columns": {
            "product_id":             {"type": "INTEGER", "pk": True,  "description": "Unique product ID"},
            "name":                   {"type": "STRING",  "description": "Product name"},
            "product_number":         {"type": "STRING",  "description": "Manufacturer product/SKU number"},
            "color":                  {"type": "STRING",  "description": "Product colour — NULL if N/A"},
            "standard_cost":          {"type": "FLOAT",   "description": "Manufacturing cost per unit"},
            "list_price":             {"type": "FLOAT",   "description": "Retail list price — 0.0 for component-only products"},
            "size":                   {"type": "STRING",  "description": "Product size e.g. S M L XL or numeric"},
            "weight":                 {"type": "FLOAT",   "description": "Product weight — NULL if not applicable"},
            "product_subcategory_id": {"type": "INTEGER", "fk": "adventureworks.product_subcategory.product_subcategory_id", "description": "FK to subcategory — NULL for uncategorised products"},
            "sell_start_date":        {"type": "DATE",    "description": "Date product was made available for sale"},
            "sell_end_date":          {"type": "DATE",    "description": "Date product sale ended — NULL means still active"},
            "discontinued_date":      {"type": "DATE",    "description": "Date manufacturing was stopped — NULL means still manufactured"},
        },
        "foreign_keys": [
            {"column": "product_subcategory_id", "references": "adventureworks.product_subcategory.product_subcategory_id"},
        ],
        "derived_columns": [
            "gross_margin    = list_price - standard_cost",
            "margin_pct      = (list_price - standard_cost) / list_price * 100",
            "is_active       = sell_end_date IS NULL",
        ],
        "business_rules": [
            "sell_end_date IS NULL means the product is currently active and for sale",
            "list_price=0.0 means it is a component sold only as part of assemblies",
            "Filter sell_start_date <= query_date AND (sell_end_date IS NULL OR sell_end_date >= query_date) for active products",
        ],
        "tags": ["products", "manufacturing", "cost", "price", "bicycle", "inventory", "margin", "active"],
    },

    "adventureworks.product_subcategory": {
        "dataset": "adventureworks",
        "description": "Product subcategories e.g. Road Bikes, Mountain Bikes, Helmets, Gloves.",
        "columns": {
            "product_subcategory_id": {"type": "INTEGER", "pk": True,  "description": "Unique subcategory ID"},
            "product_category_id":   {"type": "INTEGER", "fk": "adventureworks.product_category.product_category_id", "description": "FK to parent category"},
            "name":                  {"type": "STRING",  "description": "Subcategory name e.g. Road Bikes, Mountain Bikes, Helmets"},
        },
        "foreign_keys": [
            {"column": "product_category_id", "references": "adventureworks.product_category.product_category_id"},
        ],
        "tags": ["subcategory", "product_type", "bikes", "accessories", "helmets", "road", "mountain"],
    },

    "adventureworks.product_category": {
        "dataset": "adventureworks",
        "description": "Top-level product categories: Bikes, Components, Clothing, Accessories.",
        "columns": {
            "product_category_id": {"type": "INTEGER", "pk": True,  "description": "Unique category ID"},
            "name":                {"type": "STRING",  "description": "Category name: Bikes, Components, Clothing, Accessories"},
        },
        "foreign_keys": [],
        "tags": ["category", "bikes", "components", "clothing", "accessories", "top_level"],
    },

    "adventureworks.customer": {
        "dataset": "adventureworks",
        "description": "Customers — either individual consumers (person_id set) or retail stores (store_id set).",
        "columns": {
            "customer_id":    {"type": "INTEGER", "pk": True,  "description": "Unique customer ID"},
            "person_id":      {"type": "INTEGER", "fk": "adventureworks.person.business_entity_id", "description": "FK to person — set for individual customers, NULL for store customers"},
            "store_id":       {"type": "INTEGER", "fk": "adventureworks.store.business_entity_id",  "description": "FK to store — set for business customers, NULL for individuals"},
            "territory_id":   {"type": "INTEGER", "fk": "adventureworks.sales_territory.territory_id", "description": "FK to sales territory"},
            "account_number": {"type": "STRING",  "description": "Customer account number"},
        },
        "foreign_keys": [
            {"column": "person_id",    "references": "adventureworks.person.business_entity_id"},
            {"column": "store_id",     "references": "adventureworks.store.business_entity_id"},
            {"column": "territory_id", "references": "adventureworks.sales_territory.territory_id"},
        ],
        "business_rules": [
            "person_id IS NOT NULL AND store_id IS NULL → individual consumer customer",
            "store_id IS NOT NULL → business / retail store customer",
            "JOIN person ON person_id to get individual customer name",
            "JOIN store ON store_id to get store name",
        ],
        "tags": ["customers", "B2B", "B2C", "store", "individual", "consumer", "retail"],
    },

    "adventureworks.person": {
        "dataset": "adventureworks",
        "description": "Individual people — includes customers, employees, vendor contacts.",
        "columns": {
            "business_entity_id": {"type": "INTEGER", "pk": True,  "description": "Unique person ID — shared PK with employee and sales_person"},
            "person_type":        {"type": "STRING",  "description": "EM=Employee, SP=Sales Person, SC=Store Contact, IN=Individual Customer, VC=Vendor Contact, GC=General Contact"},
            "first_name":         {"type": "STRING",  "description": "First name"},
            "middle_name":        {"type": "STRING",  "description": "Middle name — can be NULL"},
            "last_name":          {"type": "STRING",  "description": "Last name"},
            "email_promotion":    {"type": "INTEGER", "description": "0=no email, 1=AdventureWorks only, 2=partners allowed"},
        },
        "foreign_keys": [],
        "business_rules": [
            "person_type='IN' for individual customers",
            "person_type='EM' for employees",
            "person_type='SP' for sales persons",
            "Full name = CONCAT(first_name, ' ', last_name) — no full_name column exists",
        ],
        "tags": ["person", "name", "contact", "employee", "customer", "individual", "first_name", "last_name"],
    },

    "adventureworks.sales_person": {
        "dataset": "adventureworks",
        "description": "Sales representatives with quotas, commissions and year-to-date performance.",
        "columns": {
            "business_entity_id": {"type": "INTEGER", "pk": True, "fk": "adventureworks.person.business_entity_id",      "description": "FK to person — get name from person table"},
            "territory_id":       {"type": "INTEGER",             "fk": "adventureworks.sales_territory.territory_id",   "description": "FK to assigned territory — can be NULL"},
            "sales_quota":        {"type": "FLOAT",   "description": "Annual sales quota in USD — NULL means no quota set"},
            "bonus":              {"type": "FLOAT",   "description": "Bonus amount paid"},
            "commission_pct":     {"type": "FLOAT",   "description": "Commission percentage rate"},
            "sales_ytd":          {"type": "FLOAT",   "description": "Year-to-date total sales in USD"},
            "sales_last_year":    {"type": "FLOAT",   "description": "Prior year total sales in USD"},
        },
        "foreign_keys": [
            {"column": "business_entity_id", "references": "adventureworks.person.business_entity_id"},
            {"column": "territory_id",       "references": "adventureworks.sales_territory.territory_id"},
        ],
        "derived_columns": [
            "quota_attainment_pct = sales_ytd / sales_quota * 100",
            "exceeded_quota       = sales_ytd > sales_quota",
            "year_over_year_growth = (sales_ytd - sales_last_year) / sales_last_year * 100",
        ],
        "business_rules": [
            "JOIN person ON business_entity_id to get sales person first_name, last_name",
            "sales_quota IS NULL means no quota assigned — exclude from quota attainment queries",
            "exceeded_quota = sales_ytd > sales_quota",
        ],
        "tags": ["sales_person", "quota", "commission", "performance", "revenue", "YTD", "bonus", "exceeded"],
    },

    "adventureworks.sales_territory": {
        "dataset": "adventureworks",
        "description": "Geographic sales territories with revenue targets and year-to-date actuals.",
        "columns": {
            "territory_id":    {"type": "INTEGER", "pk": True,  "description": "Unique territory ID"},
            "name":            {"type": "STRING",  "description": "Territory name e.g. Northwest, Southwest, Canada, France"},
            "country_region":  {"type": "STRING",  "description": "Country or region code e.g. US, CA, FR, GB, AU"},
            "group":           {"type": "STRING",  "description": "Sales group: North America, Europe, Pacific"},
            "sales_ytd":       {"type": "FLOAT",   "description": "Year-to-date sales for this territory"},
            "sales_last_year": {"type": "FLOAT",   "description": "Prior year total sales"},
            "cost_ytd":        {"type": "FLOAT",   "description": "Year-to-date costs for this territory"},
            "cost_last_year":  {"type": "FLOAT",   "description": "Prior year costs"},
        },
        "foreign_keys": [],
        "derived_columns": [
            "revenue_growth = (sales_ytd - sales_last_year) / sales_last_year * 100",
        ],
        "tags": ["territory", "region", "geography", "sales_target", "revenue", "country", "group", "northwest", "europe"],
    },

    "adventureworks.store": {
        "dataset": "adventureworks",
        "description": "Retail stores that are B2B customers of AdventureWorks.",
        "columns": {
            "business_entity_id": {"type": "INTEGER", "pk": True,  "description": "Unique store ID"},
            "name":               {"type": "STRING",  "description": "Store name"},
            "sales_person_id":    {"type": "INTEGER", "fk": "adventureworks.sales_person.business_entity_id", "description": "FK to the assigned sales person for this store"},
        },
        "foreign_keys": [
            {"column": "sales_person_id", "references": "adventureworks.sales_person.business_entity_id"},
        ],
        "tags": ["store", "retail", "B2B", "channel", "account"],
    },

    "adventureworks.address": {
        "dataset": "adventureworks",
        "description": "Physical addresses used for billing and shipping on orders.",
        "columns": {
            "address_id":    {"type": "INTEGER", "pk": True,  "description": "Unique address ID"},
            "address_line1": {"type": "STRING",  "description": "Street address line 1"},
            "address_line2": {"type": "STRING",  "description": "Street address line 2 — can be NULL"},
            "city":          {"type": "STRING",  "description": "City"},
            "state":         {"type": "STRING",  "description": "State or province code"},
            "postal_code":   {"type": "STRING",  "description": "Postal or ZIP code"},
            "country":       {"type": "STRING",  "description": "Country code"},
        },
        "foreign_keys": [],
        "tags": ["address", "location", "shipping", "billing", "geography", "city", "state", "country"],
    },

    "adventureworks.ship_method": {
        "dataset": "adventureworks",
        "description": "Available shipping methods and their cost structures.",
        "columns": {
            "ship_method_id": {"type": "INTEGER", "pk": True,  "description": "Unique shipping method ID"},
            "name":           {"type": "STRING",  "description": "Method name e.g. CARGO TRANSPORT 5, OVERNIGHT J-FAST, XRQ TRUCK GROUND"},
            "ship_base":      {"type": "FLOAT",   "description": "Base cost per shipment"},
            "ship_rate":      {"type": "FLOAT",   "description": "Additional cost per pound"},
        },
        "foreign_keys": [],
        "tags": ["shipping", "logistics", "carrier", "delivery_method", "freight", "overnight"],
    },

    "adventureworks.purchase_order_header": {
        "dataset": "adventureworks",
        "description": "Purchase orders sent to vendors for raw materials and components.",
        "columns": {
            "purchase_order_id": {"type": "INTEGER", "pk": True,  "description": "Unique purchase order ID"},
            "employee_id":       {"type": "INTEGER", "fk": "adventureworks.employee.business_entity_id",  "description": "FK to employee who created the PO"},
            "vendor_id":         {"type": "INTEGER", "fk": "adventureworks.vendor.business_entity_id",    "description": "FK to vendor being ordered from"},
            "ship_method_id":    {"type": "INTEGER", "fk": "adventureworks.ship_method.ship_method_id",   "description": "FK to shipping method for this PO"},
            "order_date":        {"type": "DATE",    "description": "Date the PO was created"},
            "ship_date":         {"type": "DATE",    "description": "Expected delivery date from vendor"},
            "sub_total":         {"type": "FLOAT",   "description": "PO subtotal"},
            "tax_amt":           {"type": "FLOAT",   "description": "Tax on this PO"},
            "freight":           {"type": "FLOAT",   "description": "Freight cost for this PO"},
            "total_due":         {"type": "FLOAT",   "description": "Total amount due to vendor = sub_total + tax_amt + freight"},
            "status":            {"type": "INTEGER", "description": "1=Pending, 2=Approved, 3=Rejected, 4=Complete"},
        },
        "foreign_keys": [
            {"column": "employee_id",    "references": "adventureworks.employee.business_entity_id"},
            {"column": "vendor_id",      "references": "adventureworks.vendor.business_entity_id"},
            {"column": "ship_method_id", "references": "adventureworks.ship_method.ship_method_id"},
        ],
        "derived_columns": [
            "total_due = sub_total + tax_amt + freight",
            "vendor_spend = SUM(total_due) GROUP BY vendor_id",
        ],
        "business_rules": [
            "status=3 (Rejected) POs should be excluded from spend totals",
            "JOIN vendor ON vendor_id to get vendor name and credit rating",
            "JOIN employee + person ON employee_id to get buyer name",
        ],
        "tags": ["purchasing", "procurement", "vendor", "PO", "supply_chain", "spend", "buyer"],
    },

    "adventureworks.vendor": {
        "dataset": "adventureworks",
        "description": "Vendors who supply raw materials and bicycle components to AdventureWorks.",
        "columns": {
            "business_entity_id":  {"type": "INTEGER", "pk": True,  "description": "Unique vendor ID"},
            "account_number":      {"type": "STRING",  "description": "Vendor account number"},
            "name":                {"type": "STRING",  "description": "Vendor company name"},
            "credit_rating":       {"type": "INTEGER", "description": "1=Superior, 2=Excellent, 3=Above Average, 4=Average, 5=Below Average"},
            "preferred_vendor":    {"type": "BOOLEAN", "description": "True if this is a preferred/approved vendor"},
            "active_flag":         {"type": "BOOLEAN", "description": "True if vendor is currently active"},
        },
        "foreign_keys": [],
        "business_rules": [
            "credit_rating 1 or 2 = high quality preferred vendor",
            "Always filter active_flag=True for current vendor queries",
            "preferred_vendor=True means pre-approved for purchasing",
        ],
        "tags": ["vendor", "supplier", "procurement", "credit", "manufacturing", "preferred", "active"],
    },

    "adventureworks.employee": {
        "dataset": "adventureworks",
        "description": "AdventureWorks employees with HR details and job information.",
        "columns": {
            "business_entity_id":  {"type": "INTEGER", "pk": True, "fk": "adventureworks.person.business_entity_id", "description": "FK to person — get name from person table"},
            "national_id_number":  {"type": "STRING",  "description": "Government-issued national ID number"},
            "login_id":            {"type": "STRING",  "description": "Network domain login ID"},
            "job_title":           {"type": "STRING",  "description": "Job title e.g. Production Technician, Shipping and Receiving Clerk"},
            "birth_date":          {"type": "DATE",    "description": "Date of birth"},
            "marital_status":      {"type": "STRING",  "description": "M=Married, S=Single"},
            "gender":              {"type": "STRING",  "description": "M=Male, F=Female"},
            "hire_date":           {"type": "DATE",    "description": "Date the employee was hired"},
            "salaried_flag":       {"type": "BOOLEAN", "description": "True if salaried employee, False if hourly"},
            "vacation_hours":      {"type": "INTEGER", "description": "Accrued vacation hours remaining"},
            "sick_leave_hours":    {"type": "INTEGER", "description": "Accrued sick leave hours remaining"},
            "current_flag":        {"type": "BOOLEAN", "description": "True if currently employed, False if departed"},
        },
        "foreign_keys": [
            {"column": "business_entity_id", "references": "adventureworks.person.business_entity_id"},
        ],
        "business_rules": [
            "Always filter current_flag=True for active employee queries",
            "JOIN person ON business_entity_id to get first_name, last_name — no name columns in employee table",
            "salaried_flag=False means hourly worker",
        ],
        "tags": ["employee", "HR", "staff", "hiring", "salary", "hourly", "current", "job_title"],
    },
}


# ─────────────────────────────────────────────────────────────
# TRANSITIVE JOIN PATHS
# Pre-computed multi-hop FK chains covering common query patterns
# ─────────────────────────────────────────────────────────────

TRANSITIVE_JOIN_PATHS = [

    # ── OLIST ─────────────────────────────────────────────────

    {
        "path": ["olist.customers", "olist.orders", "olist.order_items",
                 "olist.products", "olist.product_category_name_translation"],
        "joins": [
            "olist.customers.customer_id = olist.orders.customer_id",
            "olist.orders.order_id = olist.order_items.order_id",
            "olist.order_items.product_id = olist.products.product_id",
            "olist.products.product_category_name = olist.product_category_name_translation.product_category_name",
        ],
        "answers": ["revenue by product category", "top selling categories",
                    "category performance", "what sells most"],
    },
    {
        "path": ["olist.customers", "olist.orders", "olist.order_reviews"],
        "joins": [
            "olist.customers.customer_id = olist.orders.customer_id",
            "olist.orders.order_id = olist.order_reviews.order_id",
        ],
        "answers": ["customer satisfaction", "review score by customer",
                    "churn risk", "NPS by region", "unhappy customers"],
    },
    {
        "path": ["olist.order_items", "olist.sellers", "olist.geolocation"],
        "joins": [
            "olist.order_items.seller_id = olist.sellers.seller_id",
            "olist.sellers.seller_zip_code_prefix = olist.geolocation.geolocation_zip_code_prefix",
        ],
        "answers": ["seller location", "sales by seller region",
                    "geographic distribution of sellers"],
    },
    {
        "path": ["olist.orders", "olist.order_items", "olist.order_payments"],
        "joins": [
            "olist.orders.order_id = olist.order_items.order_id",
            "olist.orders.order_id = olist.order_payments.order_id",
        ],
        "answers": ["payment method analysis", "revenue by payment type",
                    "installment usage", "credit card vs boleto"],
    },

    # ── NORTHWIND ────────────────────────────────────────────

    {
        "path": ["northwind.customers", "northwind.orders",
                 "northwind.order_details", "northwind.products", "northwind.categories"],
        "joins": [
            "northwind.customers.customer_id = northwind.orders.customer_id",
            "northwind.orders.order_id = northwind.order_details.order_id",
            "northwind.order_details.product_id = northwind.products.product_id",
            "northwind.products.category_id = northwind.categories.category_id",
        ],
        "answers": ["revenue by category", "top products per customer",
                    "category sales analysis", "best selling category"],
    },
    {
        "path": ["northwind.employees", "northwind.employee_territories",
                 "northwind.territories", "northwind.region"],
        "joins": [
            "northwind.employees.employee_id = northwind.employee_territories.employee_id",
            "northwind.employee_territories.territory_id = northwind.territories.territory_id",
            "northwind.territories.region_id = northwind.region.region_id",
        ],
        "answers": ["sales by region", "employee territory coverage",
                    "regional performance", "who covers which region"],
    },
    {
        "path": ["northwind.products", "northwind.suppliers", "northwind.categories"],
        "joins": [
            "northwind.products.supplier_id = northwind.suppliers.supplier_id",
            "northwind.products.category_id = northwind.categories.category_id",
        ],
        "answers": ["products by supplier", "supplier category mix",
                    "procurement analysis", "which supplier provides which category"],
    },
    {
        "path": ["northwind.orders", "northwind.employees", "northwind.order_details"],
        "joins": [
            "northwind.orders.employee_id = northwind.employees.employee_id",
            "northwind.orders.order_id = northwind.order_details.order_id",
        ],
        "answers": ["sales by employee", "rep performance",
                    "who sold the most", "employee revenue"],
    },

    # ── ADVENTUREWORKS ───────────────────────────────────────

    {
        "path": ["adventureworks.sales_order_header", "adventureworks.sales_order_detail",
                 "adventureworks.product", "adventureworks.product_subcategory",
                 "adventureworks.product_category"],
        "joins": [
            "adventureworks.sales_order_header.sales_order_id = adventureworks.sales_order_detail.sales_order_id",
            "adventureworks.sales_order_detail.product_id = adventureworks.product.product_id",
            "adventureworks.product.product_subcategory_id = adventureworks.product_subcategory.product_subcategory_id",
            "adventureworks.product_subcategory.product_category_id = adventureworks.product_category.product_category_id",
        ],
        "answers": ["revenue by product category", "bike sales by type",
                    "product performance", "top selling categories",
                    "which category makes most money"],
    },
    {
        "path": ["adventureworks.sales_person", "adventureworks.person",
                 "adventureworks.sales_territory"],
        "joins": [
            "adventureworks.sales_person.business_entity_id = adventureworks.person.business_entity_id",
            "adventureworks.sales_person.territory_id = adventureworks.sales_territory.territory_id",
        ],
        "answers": ["sales person performance", "quota attainment",
                    "who exceeded quota", "top sales reps", "commission analysis"],
    },
    {
        "path": ["adventureworks.customer", "adventureworks.person",
                 "adventureworks.sales_order_header", "adventureworks.sales_territory"],
        "joins": [
            "adventureworks.customer.person_id = adventureworks.person.business_entity_id",
            "adventureworks.customer.customer_id = adventureworks.sales_order_header.customer_id",
            "adventureworks.sales_order_header.territory_id = adventureworks.sales_territory.territory_id",
        ],
        "answers": ["customer orders by region", "individual customer sales",
                    "customer lifetime value", "top customers"],
    },
    {
        "path": ["adventureworks.purchase_order_header", "adventureworks.vendor",
                 "adventureworks.employee", "adventureworks.person"],
        "joins": [
            "adventureworks.purchase_order_header.vendor_id = adventureworks.vendor.business_entity_id",
            "adventureworks.purchase_order_header.employee_id = adventureworks.employee.business_entity_id",
            "adventureworks.employee.business_entity_id = adventureworks.person.business_entity_id",
        ],
        "answers": ["procurement by vendor", "vendor spend analysis",
                    "purchase orders by buyer", "supply chain cost"],
    },
]


# ─────────────────────────────────────────────────────────────
# BUSINESS GLOSSARY
# Maps plain English terms → exact SQL formulas / rules
# Used to prevent the LLM hallucinating business logic
# ─────────────────────────────────────────────────────────────

BUSINESS_GLOSSARY = {
    "revenue":          "SUM(price) for olist, SUM(unit_price * quantity * (1-discount)) for northwind, SUM(line_total) for adventureworks",
    "churn":            "customers with review_score <= 2 (olist) OR no repeat orders in last 90 days",
    "late delivery":    "order_delivered_customer_date > order_estimated_delivery_date (olist) OR shipped_date > required_date (northwind) OR ship_date > due_date (adventureworks)",
    "top customers":    "customers ranked by SUM(revenue) DESC LIMIT N",
    "active products":  "discontinued=0 (northwind) OR sell_end_date IS NULL (adventureworks)",
    "gross margin":     "(list_price - standard_cost) for adventureworks.product",
    "margin percent":   "(list_price - standard_cost) / list_price * 100 for adventureworks.product",
    "quota attainment": "sales_ytd / sales_quota * 100 from adventureworks.sales_person",
    "exceeded quota":   "sales_ytd > sales_quota from adventureworks.sales_person",
    "preferred vendor": "preferred_vendor=True AND active_flag=True from adventureworks.vendor",
    "NPS":              "AVG(review_score) or ratio of 4-5 star reviews to total reviews from olist.order_reviews",
    "repeat buyers":    "COUNT(DISTINCT order_id) > 1 GROUP BY customer_unique_id from olist",
    "on-time rate":     "COUNT(CASE WHEN shipped_date <= required_date THEN 1 END) / COUNT(*) from northwind.orders",
    "line total":       "unit_price * quantity * (1 - discount) from northwind.order_details",
    "order total":      "SUM(price + freight_value) GROUP BY order_id from olist.order_items",
    "discount":         "discount column is a fraction: 0.1 = 10% off. Formula: price * (1 - discount)",
    "delivery time":    "TIMESTAMP_DIFF(order_delivered_customer_date, order_purchase_timestamp, DAY) from olist.orders",
    "vendor spend":     "SUM(total_due) GROUP BY vendor_id from adventureworks.purchase_order_header",
    "stock alert":      "units_in_stock < reorder_level from northwind.products",
    "canceled orders":  "order_status='canceled' (olist) OR status=6 (adventureworks) — EXCLUDE from revenue",
}
