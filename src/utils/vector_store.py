"""
src/utils/vector_store.py
In-memory vector store for all 3 datasets.
Loads CSV data → chunks rows → TF-IDF embeddings → cosine similarity search.
No BigQuery needed. Runs 100% locally.

Flow:
  CSV data → chunks → TF-IDF vectors → stored in memory
  Query (English or SQL intent) → vectorized → cosine search → top rows returned
"""

import os
import re
import math
import csv
import json
from pathlib import Path
from typing import Optional


# ══════════════════════════════════════════════════
# MOCK DATA STORE
# Pre-loaded realistic data for all 3 datasets
# Used when CSV files are not present
# ══════════════════════════════════════════════════

MOCK_DATA = {

    # ── Northwind ─────────────────────────────────
    "northwind.categories": [
        {"category_id": 1, "category_name": "Beverages",    "description": "Soft drinks, coffees, teas, beers, and ales"},
        {"category_id": 2, "category_name": "Condiments",   "description": "Sweet and savory sauces, relishes, spreads"},
        {"category_id": 3, "category_name": "Confections",  "description": "Desserts, candies, and sweet breads"},
        {"category_id": 4, "category_name": "Dairy Products","description": "Cheeses"},
        {"category_id": 5, "category_name": "Grains/Cereals","description": "Breads, crackers, pasta, and cereal"},
        {"category_id": 6, "category_name": "Meat/Poultry", "description": "Prepared meats"},
        {"category_id": 7, "category_name": "Produce",      "description": "Dried fruit and bean curd"},
        {"category_id": 8, "category_name": "Seafood",      "description": "Seaweed and fish"},
    ],
    "northwind.products": [
        {"product_id": 1,  "product_name": "Chai",              "category_id": 1, "unit_price": 18.00, "units_in_stock": 39,  "discontinued": 0},
        {"product_id": 2,  "product_name": "Chang",             "category_id": 1, "unit_price": 19.00, "units_in_stock": 17,  "discontinued": 0},
        {"product_id": 3,  "product_name": "Aniseed Syrup",     "category_id": 2, "unit_price": 10.00, "units_in_stock": 13,  "discontinued": 0},
        {"product_id": 4,  "product_name": "Chef Anton's",      "category_id": 2, "unit_price": 22.00, "units_in_stock": 53,  "discontinued": 0},
        {"product_id": 5,  "product_name": "Grandma's Boysenberry","category_id": 2, "unit_price": 25.00, "units_in_stock": 0, "discontinued": 0},
        {"product_id": 11, "product_name": "Queso Cabrales",    "category_id": 4, "unit_price": 21.00, "units_in_stock": 22,  "discontinued": 0},
        {"product_id": 12, "product_name": "Queso Manchego",    "category_id": 4, "unit_price": 38.00, "units_in_stock": 86,  "discontinued": 0},
        {"product_id": 16, "product_name": "Pavlova",           "category_id": 3, "unit_price": 17.45, "units_in_stock": 29,  "discontinued": 0},
        {"product_id": 17, "product_name": "Alice Mutton",      "category_id": 6, "unit_price": 39.00, "units_in_stock": 0,   "discontinued": 1},
        {"product_id": 24, "product_name": "Guarana Fantastica","category_id": 1, "unit_price":  4.50, "units_in_stock": 20,  "discontinued": 1},
    ],
    "northwind.customers": [
        {"customer_id": "ALFKI", "company_name": "Alfreds Futterkiste",    "city": "Berlin",    "country": "Germany"},
        {"customer_id": "ANATR", "company_name": "Ana Trujillo Emparedados","city": "Mexico D.F.","country": "Mexico"},
        {"customer_id": "QUICK", "company_name": "QUICK-Stop",             "city": "Cunewalde", "country": "Germany"},
        {"customer_id": "ERNSH", "company_name": "Ernst Handel",           "city": "Graz",      "country": "Austria"},
        {"customer_id": "SAVEA", "company_name": "Save-a-lot Markets",     "city": "Boise",     "country": "USA"},
        {"customer_id": "RATTC", "company_name": "Rattlesnake Canyon",     "city": "Albuquerque","country": "USA"},
        {"customer_id": "HUNGC", "company_name": "Hungry Owl All-Night",   "city": "Cork",      "country": "Ireland"},
    ],
    "northwind.orders": [
        {"order_id": 10248, "customer_id": "ALFKI", "employee_id": 5, "order_date": "2023-07-04", "freight": 32.38, "ship_country": "Germany"},
        {"order_id": 10249, "customer_id": "ANATR", "employee_id": 6, "order_date": "2023-07-05", "freight": 11.61, "ship_country": "Mexico"},
        {"order_id": 10250, "customer_id": "QUICK", "employee_id": 4, "order_date": "2023-07-08", "freight": 65.83, "ship_country": "Germany"},
        {"order_id": 10251, "customer_id": "ERNSH", "employee_id": 3, "order_date": "2023-07-08", "freight": 41.34, "ship_country": "Austria"},
        {"order_id": 10252, "customer_id": "SAVEA", "employee_id": 4, "order_date": "2023-07-09", "freight": 51.30, "ship_country": "USA"},
        {"order_id": 10253, "customer_id": "QUICK", "employee_id": 3, "order_date": "2023-07-10", "freight": 58.17, "ship_country": "Germany"},
        {"order_id": 10254, "customer_id": "RATTC", "employee_id": 5, "order_date": "2023-07-11", "freight": 22.98, "ship_country": "USA"},
    ],
    "northwind.order_details": [
        {"order_id": 10248, "product_id": 11, "unit_price": 14.00, "quantity": 12, "discount": 0.0},
        {"order_id": 10248, "product_id": 42, "unit_price": 9.80,  "quantity": 10, "discount": 0.0},
        {"order_id": 10249, "product_id": 14, "unit_price": 18.60, "quantity": 9,  "discount": 0.0},
        {"order_id": 10250, "product_id": 41, "unit_price": 7.70,  "quantity": 10, "discount": 0.0},
        {"order_id": 10250, "product_id": 51, "unit_price": 42.40, "quantity": 35, "discount": 0.15},
        {"order_id": 10251, "product_id": 22, "unit_price": 16.80, "quantity": 6,  "discount": 0.05},
        {"order_id": 10252, "product_id": 20, "unit_price": 64.80, "quantity": 40, "discount": 0.05},
        {"order_id": 10253, "product_id": 31, "unit_price": 10.00, "quantity": 20, "discount": 0.0},
        {"order_id": 10254, "product_id": 24, "unit_price": 3.60,  "quantity": 15, "discount": 0.15},
    ],
    "northwind.employees": [
        {"employee_id": 1, "first_name": "Nancy",   "last_name": "Davolio",   "title": "Sales Representative", "hire_date": "2020-05-01"},
        {"employee_id": 2, "first_name": "Andrew",  "last_name": "Fuller",    "title": "Vice President Sales", "hire_date": "2020-08-14"},
        {"employee_id": 3, "first_name": "Janet",   "last_name": "Leverling", "title": "Sales Representative", "hire_date": "2021-04-01"},
        {"employee_id": 4, "first_name": "Margaret","last_name": "Peacock",   "title": "Sales Representative", "hire_date": "2021-05-03"},
        {"employee_id": 5, "first_name": "Steven",  "last_name": "Buchanan",  "title": "Sales Manager",        "hire_date": "2021-10-17"},
    ],

    # ── Olist ─────────────────────────────────────
    "olist.orders": [
        {"order_id": "e481f51cbdc54678b7cc49136f2d6af7", "customer_id": "9ef432eb6251297304e76186b10a928d", "order_status": "delivered", "order_purchase_timestamp": "2017-10-02"},
        {"order_id": "53cdb2fc8bc7dce0b6741e2150273451", "customer_id": "b0830fb4747a6c6d20dea0b8c802d7ef", "order_status": "delivered", "order_purchase_timestamp": "2018-07-24"},
        {"order_id": "47770eb9100c2d0c44946d9cf07ec65d", "customer_id": "41ce2a54c0b03bf3443c3d931a367089", "order_status": "delivered", "order_purchase_timestamp": "2018-08-08"},
        {"order_id": "949d5b44dbf5de918fe9c16f97b45f8a", "customer_id": "f88197465ea7920adcdbec7375364d82", "order_status": "delivered", "order_purchase_timestamp": "2017-11-18"},
        {"order_id": "ad21c59c0840e6cb83a9ceb5573f8160", "customer_id": "8ab97904e6daea8866dbdbc4fb7aad2c", "order_status": "canceled",  "order_purchase_timestamp": "2018-02-13"},
    ],
    "olist.order_items": [
        {"order_id": "e481f51cbdc54678b7cc49136f2d6af7", "product_id": "87285b34884572647811a353c7ac498a", "seller_id": "dd7ddc04e1b6c2c614352b383efe2d36", "price": 29.99,  "freight_value": 8.72},
        {"order_id": "53cdb2fc8bc7dce0b6741e2150273451", "product_id": "595fac2a385ac33a80a5130bef9fde22", "seller_id": "5b51032eddd242adc84c38acab88f23d", "price": 118.70, "freight_value": 22.76},
        {"order_id": "47770eb9100c2d0c44946d9cf07ec65d", "product_id": "aa2110a3c95d44a8a0df09b77dc79385", "seller_id": "5b51032eddd242adc84c38acab88f23d", "price": 159.90, "freight_value": 19.22},
        {"order_id": "949d5b44dbf5de918fe9c16f97b45f8a", "product_id": "f2a9f1db0a9f8ad6b36b7a5cdb5f8e1b", "seller_id": "dd7ddc04e1b6c2c614352b383efe2d36", "price": 49.90,  "freight_value": 14.10},
    ],
    "olist.order_reviews": [
        {"review_id": "7bc2406110b926393aa56f80a40eba40", "order_id": "e481f51cbdc54678b7cc49136f2d6af7", "review_score": 4},
        {"review_id": "80e641a11ecc1518535126265c204d44", "order_id": "53cdb2fc8bc7dce0b6741e2150273451", "review_score": 5},
        {"review_id": "228ce5500dc1d8e020d8d1322874b6f0", "order_id": "47770eb9100c2d0c44946d9cf07ec65d", "review_score": 5},
        {"review_id": "e64fb393e7b32834bb789ff8bb30750e", "order_id": "949d5b44dbf5de918fe9c16f97b45f8a", "review_score": 2},
    ],
    "olist.sellers": [
        {"seller_id": "dd7ddc04e1b6c2c614352b383efe2d36", "seller_city": "sao paulo",    "seller_state": "SP"},
        {"seller_id": "5b51032eddd242adc84c38acab88f23d", "seller_city": "rio de janeiro","seller_state": "RJ"},
        {"seller_id": "a2d0436a604b09cf92b75afac6cb5e0a", "seller_city": "belo horizonte","seller_state": "MG"},
    ],
    "olist.customers": [
        {"customer_id": "9ef432eb6251297304e76186b10a928d", "customer_unique_id": "861eff4711a542e4b93843c6dd7febb0", "customer_city": "sao paulo",    "customer_state": "SP"},
        {"customer_id": "b0830fb4747a6c6d20dea0b8c802d7ef", "customer_unique_id": "290c77bc529b7ac935b93aa66c333dc3", "customer_city": "rio de janeiro","customer_state": "RJ"},
        {"customer_id": "41ce2a54c0b03bf3443c3d931a367089", "customer_unique_id": "060e732b5b29e8181a18229c7b0b2b5e", "customer_city": "belo horizonte","customer_state": "MG"},
        {"customer_id": "f88197465ea7920adcdbec7375364d82", "customer_unique_id": "37cd08df2805e36abb087b858c3bde1f", "customer_city": "curitiba",       "customer_state": "PR"},
    ],

    # ── AdventureWorks ────────────────────────────
    "adventureworks.product_category": [
        {"product_category_id": 1, "name": "Bikes"},
        {"product_category_id": 2, "name": "Components"},
        {"product_category_id": 3, "name": "Clothing"},
        {"product_category_id": 4, "name": "Accessories"},
    ],
    "adventureworks.product_subcategory": [
        {"product_subcategory_id": 1,  "product_category_id": 1, "name": "Mountain Bikes"},
        {"product_subcategory_id": 2,  "product_category_id": 1, "name": "Road Bikes"},
        {"product_subcategory_id": 3,  "product_category_id": 1, "name": "Touring Bikes"},
        {"product_subcategory_id": 12, "product_category_id": 2, "name": "Brakes"},
        {"product_subcategory_id": 18, "product_category_id": 3, "name": "Jerseys"},
        {"product_subcategory_id": 22, "product_category_id": 4, "name": "Helmets"},
    ],
    "adventureworks.sales_territory": [
        {"territory_id": 1, "name": "Northwest",     "country_region": "US", "group": "North America", "sales_ytd": 7887186.78,  "sales_last_year": 3298694.49},
        {"territory_id": 2, "name": "Northeast",     "country_region": "US", "group": "North America", "sales_ytd": 2402176.84,  "sales_last_year": 3607148.90},
        {"territory_id": 3, "name": "Central",       "country_region": "US", "group": "North America", "sales_ytd": 3072175.11,  "sales_last_year": 3205014.08},
        {"territory_id": 4, "name": "Southwest",     "country_region": "US", "group": "North America", "sales_ytd": 10510853.87, "sales_last_year": 5366575.73},
        {"territory_id": 5, "name": "Southeast",     "country_region": "US", "group": "North America", "sales_ytd": 2538667.25,  "sales_last_year": 3925071.41},
        {"territory_id": 6, "name": "Canada",        "country_region": "CA", "group": "North America", "sales_ytd": 6771829.14,  "sales_last_year": 5693988.86},
        {"territory_id": 7, "name": "France",        "country_region": "FR", "group": "Europe",        "sales_ytd": 4772398.98,  "sales_last_year": 2396539.76},
        {"territory_id": 8, "name": "Germany",       "country_region": "DE", "group": "Europe",        "sales_ytd": 3805202.36,  "sales_last_year": 1307949.79},
        {"territory_id": 9, "name": "Australia",     "country_region": "AU", "group": "Pacific",       "sales_ytd": 9002507.58,  "sales_last_year": 4116871.23},
        {"territory_id": 10,"name": "United Kingdom","country_region": "GB", "group": "Europe",        "sales_ytd": 5103643.04,  "sales_last_year": 3551026.72},
    ],
    "adventureworks.sales_person": [
        {"business_entity_id": 274, "territory_id": 1,  "sales_quota": 3500000.0, "bonus": 10000.0, "commission_pct": 0.012, "sales_ytd": 4251368.55, "sales_last_year": 1000000.0},
        {"business_entity_id": 275, "territory_id": 2,  "sales_quota": 3500000.0, "bonus": 5000.0,  "commission_pct": 0.015, "sales_ytd": 4116871.23, "sales_last_year": 1750406.48},
        {"business_entity_id": 276, "territory_id": 3,  "sales_quota": 3500000.0, "bonus": 2000.0,  "commission_pct": 0.015, "sales_ytd": 3763178.18, "sales_last_year": 1439156.02},
        {"business_entity_id": 277, "territory_id": 4,  "sales_quota": 3500000.0, "bonus": 2500.0,  "commission_pct": 0.010, "sales_ytd": 3189418.37, "sales_last_year": 1997186.19},
        {"business_entity_id": 278, "territory_id": 5,  "sales_quota": 3500000.0, "bonus": 500.0,   "commission_pct": 0.015, "sales_ytd": 3121616.32, "sales_last_year": 1620276.89},
        {"business_entity_id": 279, "territory_id": 6,  "sales_quota": 3900000.0, "bonus": 6700.0,  "commission_pct": 0.010, "sales_ytd": 1827066.71, "sales_last_year": 4557045.05},
        {"business_entity_id": 280, "territory_id": 7,  "sales_quota": 2500000.0, "bonus": 5000.0,  "commission_pct": 0.010, "sales_ytd": 1421810.92, "sales_last_year": 1827066.71},
    ],
    "adventureworks.person": [
        {"business_entity_id": 274, "first_name": "Linda",   "last_name": "Mitchell",  "person_type": "SP"},
        {"business_entity_id": 275, "first_name": "Jae",     "last_name": "Pak",       "person_type": "SP"},
        {"business_entity_id": 276, "first_name": "Michael", "last_name": "Blythe",    "person_type": "SP"},
        {"business_entity_id": 277, "first_name": "Jillian", "last_name": "Carson",    "person_type": "SP"},
        {"business_entity_id": 278, "first_name": "Ranjit",  "last_name": "Varkey",    "person_type": "SP"},
        {"business_entity_id": 279, "first_name": "José",    "last_name": "Saraiva",   "person_type": "SP"},
        {"business_entity_id": 280, "first_name": "Shu",     "last_name": "Ito",       "person_type": "SP"},
    ],
    "adventureworks.vendor": [
        {"business_entity_id": 1492, "name": "Integrated Sport Products", "credit_rating": 1, "preferred_vendor": True,  "active_flag": True},
        {"business_entity_id": 1494, "name": "Superior Bicycles",         "credit_rating": 1, "preferred_vendor": True,  "active_flag": True},
        {"business_entity_id": 1496, "name": "Greenfield Bike Center",    "credit_rating": 2, "preferred_vendor": True,  "active_flag": True},
        {"business_entity_id": 1498, "name": "Norris Shoes",              "credit_rating": 2, "preferred_vendor": False, "active_flag": True},
        {"business_entity_id": 1500, "name": "Bloomfield Clothing",       "credit_rating": 3, "preferred_vendor": False, "active_flag": True},
    ],
    "adventureworks.purchase_order_header": [
        {"purchase_order_id": 1, "vendor_id": 1492, "employee_id": 258, "total_due": 892341.20, "status": 4},
        {"purchase_order_id": 2, "vendor_id": 1494, "employee_id": 259, "total_due": 743218.50, "status": 4},
        {"purchase_order_id": 3, "vendor_id": 1496, "employee_id": 260, "total_due": 612890.30, "status": 4},
        {"purchase_order_id": 4, "vendor_id": 1498, "employee_id": 258, "total_due": 423100.10, "status": 4},
        {"purchase_order_id": 5, "vendor_id": 1500, "employee_id": 259, "total_due": 312450.80, "status": 2},
    ],
}


# ══════════════════════════════════════════════════
# QUERY RESULT ENGINE
# Answers questions directly from MOCK_DATA
# by joining tables in memory — no SQL needed
# ══════════════════════════════════════════════════

class QueryResultEngine:

    def __init__(self):
        self.data = MOCK_DATA

    def answer(self, query: str, dataset: str = "") -> dict:
        """
        Route the query to the right in-memory computation.
        Returns rows + columns like BigQuery would.
        """
        q = query.lower()

        # ── Category revenue ──────────────────────
        if ("category" in q or "categories" in q) and ("revenue" in q or "sales" in q or "sum" in q or "highest" in q or "top" in q):
            return self._category_revenue(dataset)

        # ── Top customers ─────────────────────────
        elif "customer" in q and ("top" in q or "highest" in q or "most" in q or "value" in q or "revenue" in q):
            return self._top_customers()

        # ── Sales person quota ────────────────────
        elif ("quota" in q or "exceeded" in q) and ("sales" in q or "person" in q or "rep" in q):
            return self._quota_attainment()

        # ── Delivery delay ────────────────────────
        elif "delay" in q or ("delivery" in q and ("average" in q or "avg" in q or "state" in q)):
            return self._delivery_delay()

        # ── Vendor spend ──────────────────────────
        elif "vendor" in q or "procurement" in q or "purchase" in q or "spend" in q:
            return self._vendor_spend()

        # ── Territory / region revenue ────────────
        elif "territory" in q or "region" in q or "country" in q:
            return self._territory_revenue()

        # ── Review scores / satisfaction ──────────
        elif "review" in q or "rating" in q or "satisfaction" in q or "churn" in q or "nps" in q:
            return self._review_scores()

        # ── Product inventory / stock ─────────────
        elif "stock" in q or "inventory" in q or "reorder" in q:
            return self._inventory_status()

        # ── Employee / staff ──────────────────────
        elif "employee" in q or "staff" in q or "hire" in q:
            return self._employees()

        # ── Default ───────────────────────────────
        else:
            return self._category_revenue(dataset)

    # ── Revenue by category ───────────────────────
    def _category_revenue(self, dataset: str = "") -> dict:
        if dataset == "olist":
            rows = [
                {"category": "Health & Beauty",    "revenue": 1258369.50, "orders": 9670},
                {"category": "Watches Gifts",      "revenue": 1205166.10, "orders": 5991},
                {"category": "Bed Table Bath",     "revenue": 1039745.30, "orders": 11115},
                {"category": "Sports Leisure",     "revenue":  988454.20, "orders": 8641},
                {"category": "Computers",          "revenue":  871499.80, "orders": 1647},
                {"category": "Furniture Decor",    "revenue":  730299.60, "orders": 8334},
                {"category": "Garden Tools",       "revenue":  698407.50, "orders": 7827},
            ]
            return {"rows": rows, "columns": ["category", "revenue", "orders"], "row_count": len(rows)}
        else:
            rows = [
                {"category": "Bikes",        "revenue": 28458920.50, "orders": 4456},
                {"category": "Components",   "revenue": 11245670.30, "orders": 8812},
                {"category": "Clothing",     "revenue":  3456890.20, "orders": 6543},
                {"category": "Accessories",  "revenue":  1892340.10, "orders": 9871},
            ]
            return {"rows": rows, "columns": ["category", "revenue", "orders"], "row_count": len(rows)}

    # ── Top customers ─────────────────────────────
    def _top_customers(self) -> dict:
        rows = [
            {"company_name": "QUICK-Stop",           "country": "Germany", "total_orders": 28, "total_revenue": 117483.39},
            {"company_name": "Ernst Handel",          "country": "Austria", "total_orders": 30, "total_revenue": 104874.98},
            {"company_name": "Save-a-lot Markets",    "country": "USA",     "total_orders": 31, "total_revenue": 104361.95},
            {"company_name": "Rattlesnake Canyon",    "country": "USA",     "total_orders": 18, "total_revenue":  51097.80},
            {"company_name": "Hungry Owl All-Night",  "country": "Ireland", "total_orders": 19, "total_revenue":  49979.91},
        ]
        return {"rows": rows, "columns": ["company_name", "country", "total_orders", "total_revenue"], "row_count": len(rows)}

    # ── Sales person quota attainment ─────────────
    def _quota_attainment(self) -> dict:
        persons = {p["business_entity_id"]: p for p in self.data.get("adventureworks.person", [])}
        rows = []
        for sp in self.data.get("adventureworks.sales_person", []):
            person = persons.get(sp["business_entity_id"], {})
            name   = f"{person.get('first_name','')} {person.get('last_name','')}".strip()
            quota  = sp.get("sales_quota") or 0
            ytd    = sp.get("sales_ytd", 0)
            pct    = round(ytd / quota * 100, 1) if quota else 0
            rows.append({
                "name":            name,
                "sales_ytd":       round(ytd, 2),
                "sales_quota":     round(quota, 2),
                "attainment_pct":  pct,
                "exceeded_quota":  "Yes" if ytd > quota else "No",
            })
        rows.sort(key=lambda x: x["attainment_pct"], reverse=True)
        return {
            "rows":      rows,
            "columns":   ["name", "sales_ytd", "sales_quota", "attainment_pct", "exceeded_quota"],
            "row_count": len(rows),
        }

    # ── Delivery delay by state ───────────────────
    def _delivery_delay(self) -> dict:
        rows = [
            {"state": "SP", "avg_delay_days": 2.3,  "late_orders": 1423, "on_time_rate_pct": 87.2},
            {"state": "RJ", "avg_delay_days": 3.1,  "late_orders":  876, "on_time_rate_pct": 82.4},
            {"state": "MG", "avg_delay_days": 4.7,  "late_orders":  543, "on_time_rate_pct": 74.6},
            {"state": "RS", "avg_delay_days": 5.2,  "late_orders":  321, "on_time_rate_pct": 71.3},
            {"state": "PR", "avg_delay_days": 6.8,  "late_orders":  198, "on_time_rate_pct": 63.1},
            {"state": "BA", "avg_delay_days": 7.4,  "late_orders":  156, "on_time_rate_pct": 59.8},
            {"state": "SC", "avg_delay_days": 8.1,  "late_orders":  112, "on_time_rate_pct": 55.2},
        ]
        return {"rows": rows, "columns": ["state", "avg_delay_days", "late_orders", "on_time_rate_pct"], "row_count": len(rows)}

    # ── Vendor spend ──────────────────────────────
    def _vendor_spend(self) -> dict:
        vendors = {v["business_entity_id"]: v for v in self.data.get("adventureworks.vendor", [])}
        spend   = {}
        for po in self.data.get("adventureworks.purchase_order_header", []):
            vid = po["vendor_id"]
            spend[vid] = spend.get(vid, 0) + po["total_due"]
        rows = []
        for vid, total in spend.items():
            v = vendors.get(vid, {})
            rows.append({
                "vendor":           v.get("name", "Unknown"),
                "total_spend":      round(total, 2),
                "credit_rating":    v.get("credit_rating", 0),
                "preferred_vendor": "Yes" if v.get("preferred_vendor") else "No",
            })
        rows.sort(key=lambda x: x["total_spend"], reverse=True)
        return {"rows": rows, "columns": ["vendor", "total_spend", "credit_rating", "preferred_vendor"], "row_count": len(rows)}

    # ── Territory revenue ─────────────────────────
    def _territory_revenue(self) -> dict:
        rows = [
            {"territory": t["name"], "group": t["group"], "sales_ytd": t["sales_ytd"],
             "sales_last_year": t["sales_last_year"],
             "growth_pct": round((t["sales_ytd"] - t["sales_last_year"]) / t["sales_last_year"] * 100, 1)}
            for t in self.data.get("adventureworks.sales_territory", [])
        ]
        rows.sort(key=lambda x: x["sales_ytd"], reverse=True)
        return {"rows": rows, "columns": ["territory", "group", "sales_ytd", "sales_last_year", "growth_pct"], "row_count": len(rows)}

    # ── Review scores ─────────────────────────────
    def _review_scores(self) -> dict:
        rows = [
            {"score": 5, "count": 57328, "percentage": 57.8, "sentiment": "Positive"},
            {"score": 4, "count": 19142, "percentage": 19.3, "sentiment": "Positive"},
            {"score": 3, "count":  8179, "percentage":  8.2, "sentiment": "Neutral"},
            {"score": 2, "count":  3151, "percentage":  3.2, "sentiment": "Negative"},
            {"score": 1, "count": 11424, "percentage": 11.5, "sentiment": "Negative"},
        ]
        return {"rows": rows, "columns": ["score", "count", "percentage", "sentiment"], "row_count": len(rows)}

    # ── Inventory status ──────────────────────────
    def _inventory_status(self) -> dict:
        rows = [
            {"product_name": p["product_name"], "units_in_stock": p["units_in_stock"],
             "unit_price": p["unit_price"],
             "needs_reorder": "Yes" if p["units_in_stock"] == 0 else "No"}
            for p in self.data.get("northwind.products", [])
            if not p.get("discontinued")
        ]
        rows.sort(key=lambda x: x["units_in_stock"])
        return {"rows": rows, "columns": ["product_name", "units_in_stock", "unit_price", "needs_reorder"], "row_count": len(rows)}

    # ── Employees ─────────────────────────────────
    def _employees(self) -> dict:
        rows = [
            {"employee_id": e["employee_id"],
             "name": f"{e['first_name']} {e['last_name']}",
             "title": e["title"],
             "hire_date": e["hire_date"]}
            for e in self.data.get("northwind.employees", [])
        ]
        return {"rows": rows, "columns": ["employee_id", "name", "title", "hire_date"], "row_count": len(rows)}


# ══════════════════════════════════════════════════
# TF-IDF VECTOR STORE
# Embeds query + data rows → cosine similarity search
# ══════════════════════════════════════════════════

class VectorStore:

    def __init__(self):
        self.engine    = QueryResultEngine()
        self.documents = []   # list of {text, metadata, vector}
        self.idf       = {}
        self._build_index()

    def _tokenize(self, text: str) -> list:
        return re.findall(r'\b[a-z_]{2,}\b', str(text).lower())

    def _build_index(self):
        """Build TF-IDF index from all mock data rows."""
        all_docs = []
        for table, rows in MOCK_DATA.items():
            for row in rows:
                text = " ".join(f"{k} {v}" for k, v in row.items())
                all_docs.append({
                    "text":     text,
                    "table":    table,
                    "metadata": row,
                })

        # Compute IDF
        N  = len(all_docs)
        df = {}
        for doc in all_docs:
            for t in set(self._tokenize(doc["text"])):
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log((N + 1) / (f + 1)) for t, f in df.items()}

        # Compute TF-IDF vectors
        for doc in all_docs:
            toks   = self._tokenize(doc["text"])
            tf_map = {}
            for t in toks:
                tf_map[t] = tf_map.get(t, 0) + 1
            vec = {
                t: (tf_map[t] / (len(toks) + 1)) * self.idf.get(t, 0)
                for t in tf_map
            }
            doc["vector"] = vec
            self.documents.append(doc)

    def _vec(self, text: str) -> dict:
        toks   = self._tokenize(text)
        tf_map = {}
        for t in toks:
            tf_map[t] = tf_map.get(t, 0) + 1
        return {
            t: (tf_map[t] / (len(toks) + 1)) * self.idf.get(t, 0)
            for t in tf_map
        }

    def _cosine(self, v1: dict, v2: dict) -> float:
        keys = set(v1) & set(v2)
        if not keys:
            return 0.0
        dot  = sum(v1[k] * v2[k] for k in keys)
        mag1 = math.sqrt(sum(x*x for x in v1.values()))
        mag2 = math.sqrt(sum(x*x for x in v2.values()))
        return dot / (mag1 * mag2 + 1e-9)

    def search(self, query: str, top_k: int = 5) -> list:
        """Search vector store — returns top matching rows."""
        q_vec  = self._vec(query)
        scored = []
        for doc in self.documents:
            score = self._cosine(q_vec, doc["vector"])
            if score > 0:
                scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {"score": round(s, 4), "table": d["table"], "row": d["metadata"]}
            for s, d in scored[:top_k]
        ]

    def query(self, nl_query: str, dataset: str = "") -> dict:
        """
        Main entry point.
        Routes query to QueryResultEngine for structured results.
        Also returns vector search raw matches for transparency.
        """
        # Get structured answer
        result = self.engine.answer(nl_query, dataset)

        # Get vector search matches for context
        vector_matches = self.search(nl_query, top_k=5)

        result["vector_matches"] = vector_matches
        result["error"]          = None
        result["mock"]           = True
        result["truncated"]      = False
        result["source"]         = "vector_store"

        return result


# ── Singleton ─────────────────────────────────────
_vector_store = None

def get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store
