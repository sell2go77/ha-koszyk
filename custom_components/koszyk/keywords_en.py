"""English names of the default categories and English keywords.

These words are matched as WHOLE words (both singular and plural), not as beginnings, because short English stems
would match Polish names ("pie" in "pieczarki"). That is why both forms are listed: "apple apples".
"pasta", "soda", "stock" and "spice" alone are left out: they are also Polish words or brands.
Key "base" = weight 1, "modifier" = weight 3, as in categories_default.py. A comma separates phrases.
"""

from __future__ import annotations

from typing import Final

CATEGORY_NAMES_EN: Final[dict[str, str]] = {
    "warzywa_owoce": "Fruit & vegetables",
    "pieczywo": "Bread & cakes",
    "nabial": "Dairy & eggs",
    "mieso_wedliny": "Meat & cold cuts",
    "ryby": "Fish & seafood",
    "garmazerka": "Ready meals & deli",
    "mrozonki": "Frozen food",
    "suche": "Pasta, rice, grains",
    "pieczenie": "Flour & baking",
    "konserwy": "Canned & jarred food",
    "przyprawy": "Spices, sauces, oils",
    "sniadaniowe": "Breakfast & spreads",
    "slodycze": "Sweets & snacks",
    "kawa_herbata": "Coffee & tea",
    "napoje": "Drinks",
    "alkohol": "Alcohol",
    "chemia": "Household cleaning",
    "papier": "Paper, foil, disposables",
    "higiena": "Hygiene & cosmetics",
    "dziecko": "Baby",
    "zwierzeta": "Pets",
    "apteka": "Pharmacy & health",
    "dom": "Home & other",
    "inne": "Other",
}

_BASE: Final[dict[str, str]] = {
    "warzywa_owoce": """tomato, tomatoes, cucumber, cucumbers, potato, potatoes, onion, onions, scallions, shallot, shallots, garlic,
        carrot, carrots, pepper, bell pepper, bell peppers, red pepper, green pepper, yellow pepper, chilli peppers, peppers, lettuce, arugula, spinach, kale, broccoli, cauliflower, cabbage,
        leek, leeks, celery, celeriac, beet, beets, beetroot, courgette, courgettes, zucchini, aubergine, eggplant, pumpkin, squash,
        butternut squash, green beans, asparagus, radish, radishes, parsley, dill, basil, cilantro, fresh coriander, fresh mint, ginger, mushroom,
        mushrooms, avocado, avocados, apple, apples, pear, pears, banana, bananas, orange, oranges, tangerine, tangerines, mandarin,
        mandarins, clementines, lemon, lemons, lime, limes, grapefruit, grape, grapes, strawberry, strawberries, raspberry,
        raspberries, blueberry, blueberries, blackberries, cranberries, cherry, cherries, plum, plums, peach, peaches, nectarine,
        nectarines, apricot, apricots, watermelon, pineapple, pomegranate, fig, figs, rhubarb, fruit, fruits, vegetable, vegetables,
        veggies, turnip, parsnip, parsnips, sprouts, brussels sprouts, artichoke, okra, cherry tomatoes, sweet potato, sweet potatoes,
        spring onion, spring onions, herbs, papaya, coconut, salad leaves""",
    "pieczywo": """bread, bread roll, bread rolls, rolls, bun, buns, baguette, bagel, bagels, croissants, cake, cakes, cheesecake, pie, apple pie, doughnut,
        doughnuts, donuts, muffins, toast, pastry, pastries, sourdough, tortillas, naan, flatbread, crumpets, scones, brownie,
        brownies, waffles, gingerbread, pretzel, wraps, garlic bread, burger buns, hot dog buns, hot dog rolls,
        cupcakes, pizza dough""",
    "nabial": """milk, butter, margarine, cheese, cottage cheese, cream cheese, cream, sour cream, whipped cream, heavy cream, yoghurt,
        yoghurts, yogurt, yogurts, egg, eggs, buttermilk, quark, parmesan, mozzarella, oat milk, soy milk, almond milk, custard,
        half and half, blue cheese, goat cheese, whipping cream, double cream,
        strawberry yoghurt, strawberry yogurt""",
    "mieso_wedliny": """meat, chicken, chicken breast, chicken wings, chicken thighs, turkey, beef, pork, pork chops, lamb, veal, duck,
        ham, bacon, sausage, sausages, steak, steaks, mince, minced, ground beef, ribs, meatballs, liver, hot dogs, hot dog, frankfurters,
        pepperoni, wings, thighs, drumstick, drumsticks, cold cuts, deli meat, burgers, pate, black pudding""",
    "ryby": """fish, salmon, cod, herring, mackerel, trout, haddock, sea bass, prawns, prawn, shrimp, shrimps, squid, octopus, mussels,
        oysters, crab, lobster, seafood, anchovies, caviar, scallops""",
    "garmazerka": """soup, soups, salad, potato salad, coleslaw, ready meal, ready meals, dumplings, pancakes, pizzas, sandwich, sandwiches,
        spring rolls, burrito, houmous, stir fry, cabbage rolls, vegetable salad, tomato soup""",
    "mrozonki": "ice cream, ice, ice cubes, ice lollies, popsicles, french fries, fries, fish fingers, fish sticks, oven chips, frozen pizza, strawberry ice cream, chocolate ice cream",
    "suche": """fresh pasta, egg pasta, penne pasta, wholewheat pasta, pasta shells, rice, noodles, lentils, chickpeas, beans, macaroni, oats, buckwheat, barley, couscous, polenta, split peas,
        grains, millet, lasagne sheets, sushi rice""",
    "pieczenie": """flour, sugar, yeast, baking powder, baking soda, bicarbonate of soda, breadcrumbs, cornstarch, cornflour, cocoa,
        cocoa powder, gelatin, gelatine, vanilla extract, vanilla sugar, icing sugar, powdered sugar, brown sugar, poppy seeds,
        sesame seeds, sweetener, sprinkles, frosting, icing, food colouring, food coloring, pudding, jelly, puff pastry,
        chocolate chips, desiccated coconut, almond flour, coconut flour, spelt flour, strawberry jelly, chocolate pudding""",
    "konserwy": """tuna, corn, sweetcorn, peas, olives, capers, pickles, pickled cucumbers, gherkins, sauerkraut, sardines, coconut milk,
        tomato paste, tomato puree, tomato passata, sun dried tomatoes, baked beans, kidney beans, red beans, horseradish, spam""",
    "przyprawy": """salt, sea salt, black pepper, ground pepper, white pepper, cayenne pepper, paprika, cinnamon, turmeric, cumin, ground coriander, thyme, rosemary, sage, nutmeg,
        cloves, bay leaves, allspice, garlic powder, onion powder, ground ginger, spice mix, spices, seasoning, mustard, mayonnaise, mayo, sauce, soy sauce,
        tomato sauce, bbq sauce, hot sauce, vinegar, balsamic, balsamic vinegar, apple cider vinegar, oil, olive oil,
        sunflower oil, vegetable oil, coconut oil, stock cubes, chicken stock, beef stock, vegetable stock, broth, bouillon, gravy, relish, salsa, pasta sauce,
        fish sauce, salad dressing, vegetable broth, chicken broth, garlic sauce,
        grapeseed oil, sesame oil, spirit vinegar, white vinegar""",
    "sniadaniowe": """jam, strawberry jam, raspberry jam, cherry jam, apricot jam, honey, marmalade, peanut butter, almond butter, maple syrup, cereal, breakfast cereal, corn flakes, cornflakes,
        porridge, porridge oats, rolled oats, oatmeal, granola, nutella, chocolate spread, plum butter""",
    "slodycze": """chocolate, chocolate bar, milk chocolate, dark chocolate, sweets, candy, candies, cookie, cookies, biscuit, biscuits,
        crisps, chips, potato chips, crackers, nuts, walnuts, almonds, cashews, hazelnuts, pistachios, peanuts, raisins, dates, dried
        fruit, gum, chewing gum, gummies, gummy bears, rice cakes, protein bar, protein bars, granola bars, snacks, marshmallows,
        pretzels, pop corn, trail mix, wafers, sunflower seeds, pumpkin seeds, dried cranberries, seeds, liquorice, dried figs, prunes, dried plums, dried apricots, cereal bar, cereal bars""",
    "kawa_herbata": """coffee, ground coffee, instant coffee, coffee beans, coffee pods, coffee capsules, tea, green tea, black tea,
        herbal tea, tea bags, decaf""",
    "napoje": """water, sparkling water, mineral water, juice, apple juice, orange juice, tomato juice, grapefruit juice, pineapple juice, grape juice, carrot juice, lemonade, diet soda, club soda, cream soda, soda cans, soft drink,
        soft drinks, energy drink, energy drinks, drink, drinks, tonic water, ginger ale, iced tea, coconut water,
        lemon juice, coke, sports drink""",
    "alkohol": """beer, beers, wine, red wine, white wine, sparkling wine, vodka, whiskey, whisky, champagne, cider, bourbon, liqueur, ale,
        stout, tequila""",
    "chemia": """dish soap, washing up liquid, dishwasher tablets, dishwasher salt, dishwasher, rinse aid, washing powder, laundry detergent,
        laundry, detergent, fabric softener, softener, bleach, cleaner, floor cleaner, glass cleaner, window cleaner, toilet cleaner,
        oven cleaner, sponge, sponges, magic eraser, cleaning cloths, bin bags, bin liners, trash bags, garbage bags, disposable gloves,
        rubber gloves, stain remover, air freshener, disinfectant, limescale remover, cleaning spray""",
    "papier": """toilet paper, toilet roll, toilet rolls, paper towel, paper towels, kitchen roll, tissues, tissue, napkins, serviettes,
        baking paper, parchment paper, foil, aluminium foil, aluminum foil, tin foil, cling film, plastic wrap, coffee filters,
        freezer bags, ziploc bags, sandwich bags, paper plates, paper cups, straws, toothpicks""",
    "higiena": """soap, hand soap, shampoo, conditioner, hair conditioner, shower gel, body wash, toothpaste, toothbrush, toothbrushes,
        mouthwash, dental floss, floss, deodorant, antiperspirant, razor, razors, razor blades, shaving foam, shaving cream, hand cream,
        face cream, body lotion, lotion, moisturiser, moisturizer, sunscreen, sun cream, cotton pads, cotton buds, cotton swabs,
        q tips, sanitary pads, tampons, wet wipes, makeup remover, make-up remover, nail polish, perfume, hair gel, hair spray, lip balm, condoms,
        face mask, mascara, lipstick""",
    "dziecko": "nappies, nappy, diapers, diaper, baby food, baby formula, infant formula, baby wipes, pacifier, dummy, baby",
    "zwierzeta": "cat food, dog food, cat litter, pet food, dog treats, cat treats, bird seed, dog, cat, fish food, hamster",
    "apteka": """vitamins, vitamin, plasters, band aids, bandage, bandages, painkillers, ibuprofen, cough syrup, cough drops,
        thermometer, medicine, supplements, antihistamine, nasal spray, eye drops, pills, magnesium, first aid""",
    "dom": """batteries, battery, light bulb, light bulbs, bulbs, candle, candles, matches, lighter, tape, duct tape, sticky tape, glue, charcoal,
        flowers, potting soil, fertiliser, fertilizer, water filter, water filters, extension cord, notebook, pen, pens, pencil,
        pencils, envelopes, printer paper, scissors, screws, nails, bed sheet, socks, towel, towels, birthday card, gift wrap,
        wrapping paper, firelighters""",
}

_MODIFIER: Final[dict[str, str]] = {
    "mrozonki": "frozen",
    "konserwy": "canned, tinned, in a can, in a tin, in a jar, pickled",
}


def _phrases(text: str) -> list[str]:
    return [" ".join(f"={word}" for word in phrase.split()) for phrase in text.split(",") if phrase.strip()]


KEYWORDS_EN: Final[dict[str, dict[str, list[str]]]] = {
    cid: {"base": _phrases(_BASE.get(cid, "")), "modifier": _phrases(_MODIFIER.get(cid, ""))} for cid in CATEGORY_NAMES_EN
}
