# Rule inventory

Every rule ShelfReady applies, with the provision it rests on. Rule packs are data (`shelfready/rulepacks/*.json`), versioned `2026.12`, and pinned by SHA-256 in every compliance record.

> This is a reviewed subset of three regimes, not a legal database. It is a compliance aid, not legal advice.

## 1. United States — 21 CFR Part 101

| Rule | What is checked | Basis |
|---|---|---|
| Statement of identity | product name present | 21 CFR 101.3 |
| Ingredient list | all ingredients, descending by weight as used | 21 CFR 101.4(a)(1) |
| Allergen statement | `Contains: …` naming each of the 9 major allergens, species named for tree nuts, fish and crustacean shellfish | 21 CFR 101.4(a)(1); FALCPA §203; FASTER Act (sesame, 2023) |
| Nutrition Facts | rows present, per serving, values inside the rounding ladder, %DV consistent | 21 CFR 101.9 |
| Serving size | serving vs RACC by category (snack bar 40 g, yogurt 170 g, soup 245 g) | 21 CFR 101.12(b) |
| Net quantity | metric followed by US customary; matches finished weight within 2% | 21 CFR 101.7 |
| Business | name and place of business | 21 CFR 101.5 |
| Claims | thresholds below | 21 CFR 101.54–101.62, 101.91 |

**Rounding ladders implemented** (21 CFR 101.9(c)):

* calories: `< 5` → 0; `5–50` → nearest 5; `> 50` → nearest 10
* fat, saturated fat: `< 0.5` → 0; `< 5` → nearest 0.5; `≥ 5` → nearest 1
* sodium: `< 5` → 0; `5–140` → nearest 5; `> 140` → nearest 10
* carbohydrate, fibre, sugars, added sugars, protein: `< 0.5` → 0; else nearest 1
* vitamin D 0.1 µg; calcium, iron, potassium to the nearest mg

**Daily Values** (21 CFR 101.9(c)(8)(iv), 2020): fat 78 g, saturates 20 g, sodium 2300 mg, carbohydrate 275 g, fibre 28 g, added sugars 50 g, protein 50 g, vitamin D 20 µg, calcium 1300 mg, iron 18 mg, potassium 4700 mg.

**Claim thresholds**

| Claim | Condition | Basis |
|---|---|---|
| High fiber | ≥ 5.6 g per RACC (20% DV) | 101.54(b) |
| Good source of fiber | ≥ 2.8 g per RACC | 101.54(b)(1) |
| High protein | ≥ 10 g per RACC (20% DV) | 101.54(b) |
| Good source of protein | ≥ 5 g per RACC | 101.54(b)(1) |
| Low fat / fat free | ≤ 3 g / < 0.5 g per RACC | 101.62(b) |
| Low sodium / sodium free | ≤ 140 mg / < 5 mg per RACC | 101.61(b) |
| Low calorie / calorie free | ≤ 40 kcal / < 5 kcal per RACC | 101.60(b) |
| Sugar free | < 0.5 g per RACC | 101.60(c)(1) |
| No added sugar | zero added sugars, statement truthful | 101.60(c) |
| Gluten free | **needs evidence**: < 20 ppm and no gluten-containing grain | 101.91 |
| Reduced sugar | **needs evidence**: reference product + 25% reduction | 101.60(c)(4) |

## 2. European Union — Regulation (EU) No 1169/2011 (FIC)

| Rule | What is checked | Basis |
|---|---|---|
| Name of the food | present | Art. 9(1)(a) |
| Ingredient list | all ingredients, descending by weight at time of use | Art. 18(1), Annex VII |
| Allergen emphasis | every Annex II allergen present is emphasised inside the list (bold/caps/underline) | Art. 21(1), Annex II |
| QUID | percentage for each ingredient named in the product name | Art. 22, Annex VIII |
| Net quantity | present, matches finished weight within 2% | Art. 23, Annex IX |
| Minimum durability | `best before` present | Art. 24, Annex X |
| Storage conditions | present when relevant | Art. 25 |
| Operator | name and address of an **EU-established** operator or importer | Art. 8, Art. 9(1)(h) |
| Country of origin | present where it would mislead to omit it | Art. 26 |
| Nutrition declaration | per 100 g, all mandatory rows, correct precision | Art. 30, Annex V |
| Language | member-state language version (advisory) | Art. 15 |

**Precision implemented** (FIC Annex V + EU guidance): energy to 1 kJ/kcal; fat, saturates, carbohydrate, sugars, polyols, fibre, protein to 0.1 g; **salt to 0.01 g**; salt = sodium × 2.5 (Annex I). Energy from Annex XIV factors.

**Claim thresholds** (Regulation (EC) No 1924/2006, Annex)

| Claim | Condition |
|---|---|
| High fibre / Source of fibre | ≥ 6 g / ≥ 3 g per 100 g |
| High protein / Source of protein | ≥ 20% / ≥ 12% of energy from protein |
| Low sugars / Sugars-free | ≤ 5 g / ≤ 0.5 g per 100 g |
| No added sugars | no added mono-/disaccharides; natural sugars must be declared as present |
| Low fat / Fat-free | ≤ 3 g / ≤ 0.5 g per 100 g |
| Low sodium/salt / Salt-free | ≤ 0.3 g salt / ≤ 0.0125 g salt per 100 g |
| Gluten free | **needs evidence**: ≤ 20 mg/kg (Implementing Reg. (EU) No 828/2014) |
| Omega-3 | **needs evidence**: fatty-acid profile not in the recipe |

Terms that are not authorised nutrition claims (natural, superfood, detox, clean, wholesome, artisan) are reported as unsupported, with the general fairness requirement (FIC Art. 7; Reg. 1924/2006 Art. 5–6) as the basis.

## 3. United Kingdom — Food Information Regulations 2014

The UK applies retained FIC, so the EU rules above hold with three differences implemented:

* a **UK address** is required (an EU-only address fails);
* the **Natasha's Law** PPDS obligation is reported as an advisory for prepacked-for-direct-sale routes;
* rule pack text and citations refer to the retained instruments.

## 4. Allergen scope

| | US | EU / UK |
|---|---|---|
| Count | 9 major allergens | 14 Annex II allergens |
| Gluten cereals | **wheat only** | wheat, rye, barley, **oats**, spelt, kamut |
| Celery, mustard, lupin, molluscs | not declarable | required |
| Sulphites | not declarable | required above **10 mg/kg SO₂** in the finished product |
| Tree nuts, fish, crustaceans | species must be named | species named in the emphasis / declaration |
| Mechanism | `Contains:` statement | emphasis inside the ingredient list |
| Sesame | required (since 1 Jan 2023) | required |

## 5. What is out of scope in v1

* Health claims and disease-risk claims; authorised-claim registers.
* Vitamin and mineral declarations in the EU/UK unless a claim is made (the US panel does declare the four mandatory micronutrients).
* Organic, protected designations, nutrition labelling exemptions, small-pack simplifications.
* Dual-column US panels for packages more than two RACCs; only the single-column form is modelled.
* Member-state language versions (reported as an advisory, never translated).
* "May contain" risk assessment: the tool checks consistency with the recipe, not the allergen risk assessment behind the statement.
* Lab analysis and supplier verification: composition is reference data; a gluten-free claim needs a certificate and a per-lot result.

## 6. How to review a rule pack

1. Open the JSON. Each claim has `text`, `synonyms`, `basis`, `nutrient`, `op`, `threshold`, `citation`.
2. Change a threshold or citation. Bump `version`.
3. Run `python -m unittest discover -s tests` — the label round-trip tests will show any draft the change invalidates.
4. Issue a new record. Old records will now fail `verify-record`, which is the intended behaviour: the rule that produced them no longer exists.
