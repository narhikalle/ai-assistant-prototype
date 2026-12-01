"""Made-up demo data. All companies, brands and people are fictional (C1:
no real customer data in the prototype)."""

import json
import time

KNOWLEDGE = {
    "Harbour Bean Coffee": {
        "description": "A small café and coffee roastery by the harbour. Sells coffee, pastries and its own coffee beans.",
        "Products and Services": [
            ("Harbour Blend coffee beans", "Harbour Blend is our own house coffee: a medium roast that tastes of chocolate and nuts. A 250 g bag costs 12 EUR."),
            ("Café", "Our café serves coffee, tea, cinnamon buns and a soup lunch. Open every day from 8 to 18."),
        ],
        "Brand": [
            ("Who we are", "A friendly neighbourhood café that roasts its own coffee. Warm, simple and down to earth."),
        ],
        "Market and Competitors": [
            ("Customers", "Locals, students and families, many of them on weekends."),
            ("Competitors", "Two chain cafés in the town centre."),
        ],
        "Marketing": [
            ("Channels", "Instagram, LinkedIn, a monthly email newsletter and posters in the café."),
            ("Spring Coffee Festival", "Saturday 18 April, 10 to 16, at the café. Free coffee tastings, a latte art show, games for kids and 20% off all coffee beans."),
        ],
        "Legal": [
            ("Offers", "Always say when an offer ends. Never call coffee 'healthy'."),
        ],
    },
    "Green Leaf Bikes": {
        "description": "A bike shop with a repair workshop in the city centre. Sells city bikes and e-bikes and services all kinds of bikes.",
        "Products and Services": [
            ("Bike service", "A basic bike service costs 59 EUR and is ready the next day."),
            ("E-bikes", "City e-bikes from 1,490 EUR. Test rides are free."),
        ],
        "Brand": [("Who we are", "Practical, helpful bike people who like to fix things.")],
        "Market and Competitors": [("Customers", "People who cycle to work or school, and families.")],
        "Marketing": [
            ("Channels", "Instagram, Facebook and the shop window."),
            ("Spring Bike Check", "All of April. A full bike service for 49 EUR instead of 59 EUR, free pick-up in the city centre and booking online."),
        ],
        "Legal": [("Safety", "Always mention wearing a helmet in riding pictures.")],
    },
    "Sunny Crust Bakery": {
        "description": "A family bakery. Bread, buns and cakes to order.",
        "Products and Services": [("Cakes", "Birthday cakes to order, from 35 EUR. Order three days ahead.")],
        "Brand": [("Who we are", "Old family recipes, baked fresh every morning.")],
        "Market and Competitors": [("Customers", "Neighbours, families and small offices.")],
        "Marketing": [("Channels", "Facebook and a sign on the street.")],
        "Legal": [("Allergens", "Always list the main allergens.")],
    },
}

BRAND_SETTINGS = {
    "Harbour Bean Coffee": {
        "brand_rules": ["Write the name as 'Harbour Bean', never 'HB'", "Give prices in euros"],
        "phrases_to_avoid": ["cheap", "best coffee in the world"],
        "tone": "warm and friendly",
        "language": "English",
    },
    "Green Leaf Bikes": {
        "brand_rules": ["Always mention helmets when talking about riding", "Write 'e-bike', never 'electric bicycle'"],
        "phrases_to_avoid": ["cheap", "unbeatable"],
        "tone": "practical and helpful",
        "language": "English",
    },
    "Sunny Crust Bakery": {
        "brand_rules": ["List the main allergens"],
        "phrases_to_avoid": [],
        "tone": "homely and warm",
        "language": "English",
    },
}


def seed(c):
    t = time.time()

    def ins(sql, args):
        return c.execute(sql, args).lastrowid

    # A small marketing agency with two client brands, and a bakery as a
    # separate company for the tenant-isolation demo.
    org1 = ins("INSERT INTO orgs(name) VALUES (?)", ("Bright Spark Marketing (demo)",))
    org2 = ins("INSERT INTO orgs(name) VALUES (?)", ("Sunny Crust Bakery (demo)",))
    sanna = ins("INSERT INTO users(org_id, name, role) VALUES (?,?,?)", (org1, "Sanna, marketing agency", "admin"))
    ins("INSERT INTO users(org_id, name, role) VALUES (?,?,?)", (org2, "Pekka, bakery (other company)", "admin"))

    brand_ids = {}
    for org, names in ((org1, ["Harbour Bean Coffee", "Green Leaf Bikes"]), (org2, ["Sunny Crust Bakery"])):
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

    # Personal defaults for Sanna (copied for "Try a ready example" visitors)
    setting("personal", sanna, "role", "Marketing planner at a small agency")
    setting("personal", sanna, "length", "medium")
    setting("personal", sanna, "alternatives", True)
    setting("personal", sanna, "ask_when_missing", True)
    setting("personal", sanna, "phrases_to_avoid", ["we are excited to"])

    _, cafe = brand_ids["Harbour Bean Coffee"]
    p1 = ins("INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at) VALUES (?,?,?,?,?,?)",
             (org1, sanna, cafe, "Spring Coffee Festival", "Get 200 people to the festival on Saturday 18 April", t))
    setting("project", p1, "audience", "Local families and coffee lovers")
    setting("project", p1, "tone", "cheerful and inviting")

    p2 = ins("INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at) VALUES (?,?,?,?,?,?)",
             (org1, sanna, cafe, "Monthly newsletter", "Keep regular customers coming back", t))
    setting("project", p2, "audience", "Regular café customers")
    setting("project", p2, "length", "short")

    _, bikes = brand_ids["Green Leaf Bikes"]
    p3 = ins("INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at) VALUES (?,?,?,?,?,?)",
             (org1, sanna, bikes, "Spring Bike Check", "Book 40 bike services in April", t))
    setting("project", p3, "audience", "People who cycle to work or school")
    setting("project", p3, "tone", "practical, a little playful")
