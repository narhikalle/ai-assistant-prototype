"""Made-up demo data. All companies, brands and people are fictional (C1:
no real customer data in the prototype)."""

import json
import time

KNOWLEDGE = {
    "Kestrel Analytics": {
        "description": "Finnish B2B SaaS. Cash-flow forecasting for mid-sized companies.",
        "Products and Services": [
            ("Kestrel Forecast", "Kestrel Forecast is a cash-flow forecasting tool that connects to the customer's accounting system and predicts cash position 13 weeks ahead. Pricing from 490 EUR per month."),
            ("Onboarding service", "Onboarding is a two-week guided setup with a Kestrel analyst. Included in annual plans."),
        ],
        "Brand": [
            ("Positioning", "Kestrel helps finance teams stop guessing. Calm, precise, practical. We show numbers, not promises."),
        ],
        "Market and Competitors": [
            ("Market", "Mid-sized companies (50-500 employees) in Finland, Sweden and Norway. Buyers are CFOs and heads of finance."),
            ("Competitors", "Spreadsheet models built in-house, large ERP add-ons, two smaller Nordic start-ups."),
        ],
        "Marketing": [
            ("Channels", "LinkedIn, monthly newsletter, webinars with partner accounting firms."),
            ("Spring campaign", "Webinar series 'Forecast in 30 minutes', March to May. Target 300 registrations."),
        ],
        "Legal": [
            ("Claims", "Do not promise accuracy percentages. Do not name competitors in ads."),
        ],
    },
    "Pohjola Outdoor": {
        "description": "Outdoor clothing brand selling through retailers in Finland and Sweden.",
        "Products and Services": [
            ("Tunturi trail jacket", "The Tunturi is a lightweight 3-layer shell, 340 g, recycled face fabric. Launches in April. Retail price 289 EUR."),
            ("Repair service", "Pohjola offers free repairs for two years through partner retailers."),
        ],
        "Brand": [
            ("Positioning", "Gear for people who go out in all weather. Honest, warm, a little dry humour. Durability over trends."),
        ],
        "Market and Competitors": [
            ("Market", "Specialist outdoor retailers and their buyers; end customers are hikers aged 25-55."),
        ],
        "Marketing": [
            ("Launch plan", "Retailer sell-in in February, consumer launch in April with retailer co-marketing."),
        ],
        "Legal": [
            ("Environmental claims", "Say 'recycled face fabric', never 'sustainable' or 'eco-friendly' without proof (EU Green Claims rules)."),
        ],
    },
    "Fjord Foods": {
        "description": "Fish products for restaurants and wholesale.",
        "Products and Services": [("Smoked salmon", "Our cold-smoked Norwegian salmon for restaurants.")],
        "Brand": [("Positioning", "Simple, fresh, from the coast.")],
        "Market and Competitors": [("Market", "Restaurants and wholesale in the Nordics.")],
        "Marketing": [("Channels", "Trade fairs, email to restaurant owners.")],
        "Legal": [("Health claims", "No health claims.")],
    },
}

BRAND_SETTINGS = {
    "Kestrel Analytics": {
        "brand_rules": ["Write 'Kestrel', never 'KESTREL' or 'Kestrel Inc.'", "Use numbers instead of adjectives where possible", "British English"],
        "phrases_to_avoid": ["revolutionary", "best-in-class"],
        "tone": "calm and precise",
        "language": "English (UK)",
    },
    "Pohjola Outdoor": {
        "brand_rules": ["Product names in Finnish, unchanged (e.g. Tunturi)", "No environmental claims beyond 'recycled face fabric'"],
        "phrases_to_avoid": ["eco-friendly", "sustainable"],
        "tone": "warm, honest, a little dry humour",
        "language": "English",
    },
    "Fjord Foods": {
        "brand_rules": ["Always mention the product origin"],
        "phrases_to_avoid": [],
        "tone": "simple and fresh",
        "language": "English",
    },
}


def seed(c):
    t = time.time()

    def ins(sql, args):
        return c.execute(sql, args).lastrowid

    org1 = ins("INSERT INTO orgs(name) VALUES (?)", ("Lumo Agency Oy (demo)",))
    org2 = ins("INSERT INTO orgs(name) VALUES (?)", ("Fjord Foods Oy (demo)",))
    sanna = ins("INSERT INTO users(org_id, name, role) VALUES (?,?,?)", (org1, "Sanna, marketing manager", "admin"))
    ins("INSERT INTO users(org_id, name, role) VALUES (?,?,?)", (org2, "Aino, other company", "admin"))

    brand_ids = {}
    for org, names in ((org1, ["Kestrel Analytics", "Pohjola Outdoor"]), (org2, ["Fjord Foods"])):
        for name in names:
            bid = ins("INSERT INTO brands(org_id, name, description) VALUES (?,?,?)",
                      (org, name, KNOWLEDGE[name]["description"]))
            brand_ids[name] = (org, bid)
            for tab, items in KNOWLEDGE[name].items():
                if tab == "description":
                    continue
                for title, body in items:
                    ins("INSERT INTO knowledge(org_id, brand_id, tab, title, body, updated_at) VALUES (?,?,?,?,?,?)",
                        (org, bid, tab, title, body, t))
            for key, value in BRAND_SETTINGS[name].items():
                ins("INSERT INTO settings(org_id, user_id, level, scope_id, key, value, origin, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                    (org, None, "brand", bid, key, json.dumps(value), "brand", t))

    def setting(level, scope, key, value, origin="manual", user=sanna, org=org1):
        ins("INSERT INTO settings(org_id, user_id, level, scope_id, key, value, origin, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (org, user, level, scope, key, json.dumps(value), origin, t))

    # Personal defaults for Sanna
    setting("personal", sanna, "length", "medium")
    setting("personal", sanna, "alternatives", True)
    setting("personal", sanna, "ask_when_missing", True)
    setting("personal", sanna, "phrases_to_avoid", ["game-changer", "we are excited to"])

    _, kestrel = brand_ids["Kestrel Analytics"]
    _, pohjola = brand_ids["Pohjola Outdoor"]
    p1 = ins("INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at) VALUES (?,?,?,?,?,?)",
             (org1, sanna, kestrel, "Spring webinar campaign", "Get 300 registrations for the 'Forecast in 30 minutes' webinars", t))
    setting("project", p1, "audience", "Heads of finance at mid-sized Nordic companies")
    setting("project", p1, "tone", "confident and practical")

    p2 = ins("INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at) VALUES (?,?,?,?,?,?)",
             (org1, sanna, kestrel, "Q3 results reporting", "Explain campaign results to the leadership team", t))
    setting("project", p2, "audience", "Kestrel leadership team")
    setting("project", p2, "length", "long")

    p3 = ins("INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at) VALUES (?,?,?,?,?,?)",
             (org1, sanna, pohjola, "Tunturi jacket launch", "Get retail buyers to stock the Tunturi trail jacket", t))
    setting("project", p3, "audience", "Buyers at outdoor retailers in Finland and Sweden")
