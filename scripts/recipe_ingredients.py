"""Foods that recipes ask for, the words recipes use for them, and what a kitchen measure of each weighs.

``scripts/build_food_db.py`` reads this file. Foods with a ``new`` part join the built-in list (``data/foods.json``); every row goes
into ``data/recipe_foods.json`` and its JavaScript copy, where the recipe import looks up an ingredient line.

    r(fdc_id, "words; other words", {"each": 61, "large": 72}, new=("Carrot, raw", VEG, "1 medium", 61))

* ``~`` before a phrase: the food is the closest one in the list, not the same one ("~mirin" is white wine). The person is asked to look.
* ``=`` before a phrase: the closest food USDA has, near enough to count without asking ("=panko" is dry bread crumbs). The row says so.
* The words are matched as whole words, without their plural ("carrots" is "carrot"). The longest match wins.
* Cup, tablespoon and teaspoon weights are read from USDA SR Legacy (``food_portion.csv``). The weights given here are counts: ``each``
  (no size said), ``small``, ``medium``, ``large``, ``slice``, ``clove``, ``stalk``, ``can`` (drained) and so on. The build stops when one
  of them is not a USDA portion of that food, unless it is in ``also`` with the reason beside it.
* ``cup=`` is for a food whose cup USDA does not list, with the food it is taken from beside it.

Raw meat and fish are named "Raw chicken breast", so that a search for "chicken breast" shows the cooked one first.
"""
from __future__ import annotations

FRUIT = "Fruits"
VEG = "Vegetables"
GRAIN = "Grains & Breads"
DAIRY = "Dairy & Alternatives"
MEAT = "Meat, Poultry & Eggs"
FISH = "Fish & Seafood"
NUT = "Legumes, Nuts & Seeds"
BEV = "Beverages"
SWEET = "Sweets & Snacks"
COND = "Condiments & Sauces"
PREP = "Prepared & Fast Food"

RECIPE_FOODS: list[dict] = []


def r(fdc_id, words, counts=None, new=None, also=None, cup=None, trace=False, cooked=None, drained=None, bone=None, bones=False,
      skin=None, spoon=None, tsp=None, unknown=(), own=None):
    """``trace``: a herb or seasoning; without an amount it is left out instead of asked about. ``cooked``: grams of this (cooked)
    food from one gram of the raw one, for a line that gives a raw weight. ``drained``: the part of a can's weight that is left without its liquid; -1: USDA
    does not say, so a drained can is asked about.
    ``bone``: the part of a raw weight that is eaten when the cut is bought with its bones (100% less USDA's "refuse" for that cut). It is used when
    the line says "bone-in", or always with ``bones``, for a cut that is sold that way, unless the line says "boneless". ``skin``: the food
    to use when the line says "skin-on". ``spoon``: the food a tablespoon or teaspoon of it is ("2 tbsp tomato purée" is paste). ``tsp``: the same for a teaspoon ("1 tsp coriander" is the
    spice). ``own``: counts for a kind that weighs something else than the food it is listed with ({"mini marshmallow": {"each": 0.7}}); an empty
    one says USDA has no weight for it. ``unknown``: nutrients USDA has no figure for; the app shows them as not known, never as 0."""
    RECIPE_FOODS.append({"fdc_id": fdc_id, "words": [w.strip() for w in words.split(";") if w.strip()], "counts": counts or {},
                         "new": new, "also": also or {}, "cup": cup, "trace": trace, "cooked": cooked, "drained": drained,
                         "bone": bone, "bones": bones, "skin": skin, "spoon": spoon, "tsp": tsp, "own": own or {}, "unknown": unknown})


def more(fdc_id, words="", counts=None, also=None, cup=None, own=None, **changes):
    """More words and weights for a food listed above."""
    row = next(row for row in RECIPE_FOODS if row["fdc_id"] == fdc_id)
    row["words"] += [w.strip() for w in words.split(";") if w.strip()]
    row["counts"].update(counts or {})
    row["also"].update(also or {})
    row["own"].update(own or {})
    row["cup"] = row["cup"] or cup
    row.update(changes)


# ------------------------------------------------------------------ Salt, spices and herbs
r(173468, "~old bay seasoning; ~old bay; =garlic salt; =celery salt; =seasoned salt; =onion salt; =seasoning salt; =truffle salt; fine grain sea salt; sea salt flake; pickling canning salt; salt; table salt; kosher salt; sea salt; flaky salt; pickling salt; pink salt; himalayan salt; coarse salt; rock salt; maldon salt; "
          "salt pepper; salt black pepper", {"dash": 0.4}, trace=True)
r(170931, "sichuan peppercorn; szechuan peppercorn; sichuan pepper; black pepper; pepper; peppercorn; ground pepper; black peppercorn; cracked pepper", {"dash": 0.1}, trace=True)
r(170933, "white pepper; white peppercorn", new=("White pepper, ground", COND, "1 tsp", 2.4), trace=True)
r(170932, "aleppo pepper; aleppo pepper flake; aleppo chili flake; urfa biber; dried red chilli flake; dried red chili flake; red chilli flake; korean chili flake; chipotle pepper powder; red pepper chili flake; red crushed chili pepper flake; cayenne; cayenne pepper; red pepper powder; red pepper flake; chili flake; chilli flake; crushed red pepper; red chili flake; "
          "red chili pepper flake; chili pepper flake; chipotle powder; chipotle chili powder; gochugaru; chile flake; hot pepper flake; "
          "chipotle chile powder; ground chipotle", new=("Cayenne or red pepper flakes", COND, "1 tsp", 1.8), trace=True)
r(171319, "kashmiri chili; kashmiri red chili powder; kashmiri chilli powder; red chili powder; red chilli powder; indian kashmiri powder; =ancho chili rub; chili powder; chilli powder; chile powder; ancho chili powder; kashmiri chili powder", new=("Chili powder", COND, "1 tsp", 2.7), trace=True)
r(171329, "=sumac; =ground sumac; paprika; smoked paprika; sweet paprika; hungarian paprika; hot paprika", new=("Paprika", COND, "1 tsp", 2.3), trace=True)
r(170923, "cumin; ground cumin; cumin seed; cumin powder", new=("Cumin", COND, "1 tsp", 2.1), trace=True)
r(170922, "coriander seed; ground coriander; coriander powder; dry coriander", new=("Coriander, ground or seed", COND, "1 tsp", 1.8), trace=True)
r(172231, "turmeric; tumeric; tumeric powder; ground turmeric; turmeric powder", new=("Turmeric, ground", COND, "1 tsp", 3), trace=True)
r(170924, "=garam masala; =tandoori masala; =ras el hanout; =chai spice; =chai spice blend; =tikka masala; curry powder; ~tikka masala paste; ~curry paste; ~red curry paste; ~green curry paste", new=("Curry powder", COND, "1 tsp", 2), trace=True)
r(171320, "cinnamon; ground cinnamon; cinnamon powder; cinnamon stick; cinnamon sugar", new=("Cinnamon, ground", COND, "1 tsp", 2.6), trace=True)
r(171326, "nutmeg; ground nutmeg", new=("Nutmeg, ground", COND, "1 tsp", 2.2), trace=True)
r(170926, "ground ginger; ginger powder; dried ginger", new=("Ginger, ground", COND, "1 tsp", 1.8), trace=True)
r(171321, "clove; ground clove; clove powder; whole clove spice; whole clove spice", new=("Cloves, ground", COND, "1 tsp", 2.1), trace=True)
r(171315, "allspice; all spice; ground allspice", new=("Allspice, ground", COND, "1 tsp", 1.9), trace=True)
r(170919, "cardamon; ground cardamon; green cardamom pod; cardamom; ground cardamom; cardamom pod", new=("Cardamom, ground", COND, "1 tsp", 2), trace=True)
r(171332, "=five spice powder; =five spice; =chinese five spice powder; =chinese five spice; =mixed spice; =gingerbread spice; pumpkin pie spice; pumpkin spice; apple pie spice", new=("Pumpkin pie spice", COND, "1 tsp", 1.7), trace=True)
r(171325, "garlic granule; garlic granules; garlic powder; granulated garlic", new=("Garlic powder", COND, "1 tsp", 3.1), trace=True)
r(171327, "onion powder; granulated onion", new=("Onion powder", COND, "1 tsp", 2.4), trace=True)
r(170929, "ground mustard; dry mustard; mustard powder; mustard seed; yellow mustard seed; black mustard seed; brown mustard seed",
  new=("Mustard, dry or seed", COND, "1 tsp", 2), trace=True)
r(171323, "fennel seed", new=("Fennel seed", COND, "1 tsp", 2), trace=True)
r(170920, "celery seed", new=("Celery seed", COND, "1 tsp", 2), trace=True)
r(170918, "caraway; caraway seed", new=("Caraway seed", COND, "1 tsp", 2.1), trace=True)
r(171324, "fenugreek; fenugreek seed", new=("Fenugreek seed", COND, "1 tsp", 3.7), trace=True)
r(171316, "star anise pod; anise seed; aniseed; star anise", new=("Anise seed", COND, "1 tsp", 2.1), trace=True)
r(170934, "saffron; saffron thread", new=("Saffron", COND, "1 tsp", 0.7), trace=True)
r(170917, "=kaffir lime leaf; =makrut lime leaf; =lime leaf; =shiso leaf; =curry leaf; =fresh curry leaf; =perilla leaf; =thai lime leaf; bay leaf; bay leaves; bay", new=("Bay leaf", COND, "1 tsp, crumbled", 0.6), trace=True)
r(171328, "spice oregano; italian seasoning blend; dried mixed herb; mixed dried herb; dried herb; za atar; zaatar; oregano; dried oregano; oregano leaves; oregano powder; mexican oregano; italian seasoning; italian herb; italian herb seasoning; mixed herb; "
          "za'atar; herbes de provence", new=("Oregano, dried", COND, "1 tsp", 1), trace=True)
r(171317, "dried basil", new=("Basil, dried", COND, "1 tsp", 0.7), trace=True)
r(170938, "thyme; dried thyme; ground thyme", new=("Thyme, dried", COND, "1 tsp", 1), trace=True)
r(171333, "dried rosemary", new=("Rosemary, dried", COND, "1 tsp", 1.2), trace=True)
r(170930, "dried parsley; parsley flake", new=("Parsley, dried", COND, "1 tsp", 0.5), trace=True)
r(171322, "dried dill; dill weed; dried dill weed", new=("Dill weed, dried", COND, "1 tsp", 1), trace=True)
r(170935, "=fresh sage; =sage leaf; =fresh sage leaf; sage; dried sage; ground sage; rubbed sage", new=("Sage, ground", COND, "1 tsp", 0.7), trace=True)
r(170937, "tarragon; dried tarragon", new=("Tarragon, dried", COND, "1 tsp", 0.6), trace=True)
r(170928, "marjoram; dried marjoram", new=("Marjoram, dried", COND, "1 tsp", 0.6), trace=True)
r(171331, "poultry seasoning", new=("Poultry seasoning", COND, "1 tsp", 1.5), trace=True)
r(171330, "poppy seed", new=("Poppy seeds", COND, "1 tsp", 2.8), trace=True)
r(170416, "parsley; fresh parsley; flat leaf parsley; italian parsley; curly parsley; parsley leaves; parsley sprig", {"sprig": 1},
  new=("Parsley, fresh", VEG, "1/4 cup, chopped", 15), trace=True)
r(169997, "cilantro; fresh cilantro; coriander; fresh coriander; coriander leaves; cilantro leaves; cilantro stem; cilantro leaves stem; "
          "coriander leaf", {"sprig": 2.2}, new=("Cilantro, fresh", VEG, "1/4 cup", 4), trace=True)
r(172232, "basil; fresh basil; basil leaves; thai basil", {"leaf": 0.5, "each": 0.5}, new=("Basil, fresh", VEG, "1/4 cup, leaves", 6), trace=True)
r(172233, "dill; fresh dill; dill sprig; dill frond", {"sprig": 0.2}, new=("Dill, fresh", VEG, "1/4 cup, sprigs", 2.2), trace=True)
r(173473, "rosemary; fresh rosemary; rosemary leaves; rosemary sprig; rosemary needle", new=("Rosemary, fresh", VEG, "1 tbsp", 1.7), trace=True)
r(173475, "mint; mint leaves; fresh mint; spearmint; ~peppermint; peppermint leaves", {"leaf": 0.15, "each": 0.15},
  new=("Mint, fresh", VEG, "2 tbsp", 11.4), trace=True)
r(169994, "chive; fresh chive", new=("Chives, fresh", VEG, "1 tbsp, chopped", 3), trace=True)
r(168573, "lemongrass paste; lemon grass paste; lemongrass; lemon grass", new=("Lemongrass, raw", VEG, "1 tbsp", 4.8), trace=True)

# ------------------------------------------------------------------ Baking
r(168894, "all purpose unbleached flour; unbleached white flour; flour; all purpose flour; plain flour; white flour; unbleached flour; ap flour; wheat flour; unbleached all purpose flour; all purpose white flour")
r(168896, "high protein bread flour; bread flour; strong flour; high protein flour; strong white flour; strong bread flour; white bread flour; 00 flour",
  new=("Flour, bread", GRAIN, "1/4 cup", 34.25))
r(169723, "cake flour; pastry flour", new=("Flour, cake", GRAIN, "1/4 cup", 34.25))
r(168895, "self rising flour; self raising flour", new=("Flour, self-rising", GRAIN, "1/4 cup", 31.25))
r(168893, "whole wheat bread flour; =einkorn flour; =whole wheat einkorn flour; hard white wheat; =spelt flour; =whole spelt flour; whole wheat flour; wholemeal flour; white whole wheat flour; whole wheat pastry flour; wholewheat flour", new=("Flour, whole-wheat", GRAIN, "1/4 cup", 30))
r(169714, "=gluten free flour; =gluten free flour blend; =gluten free all purpose flour; =all purpose gluten free flour; =all purpose gluten free flour blend; =gluten free multi purpose flour; =gluten free plain flour; =gluten free baking flour; ~gluten free self raising flour; brown rice flour; =gluten free 1 to 1 flour; rice flour; white rice flour; glutinous rice flour; sweet rice flour", new=("Flour, rice", GRAIN, "1/4 cup", 39.5))
r(169741, "oat flour", new=("Flour, oat", GRAIN, "1/4 cup", 26))
r(169749, "masa harina; masa; corn flour", new=("Flour, corn (masa)", GRAIN, "1/4 cup", 28.5))
r(168867, "instant polenta; polenta corn meal; cornmeal; yellow cornmeal; polenta; white cornmeal; corn meal", new=("Cornmeal, dry", GRAIN, "1/4 cup", 39.25))
r(169715, "semolina; semolina flour", new=("Semolina, dry", GRAIN, "1/4 cup", 41.75))
r(169698, "arrowroot flour; cornstarch; corn starch; cornflour; potato starch; tapioca starch; arrowroot; arrowroot starch; arrowroot powder; tapioca flour",
  new=("Cornstarch", GRAIN, "1 tbsp", 8))
r(172804, "baking powder")
r(175040, "baking soda; baking soda; bicarbonate of soda; bicarb; bicarbonate soda; bicarb soda", new=("Baking soda", COND, "1 tsp", 4.6), trace=True)
r(175041, "cream of tartar; cream tartar", new=("Cream of tartar", COND, "1 tsp", 3), trace=True)
r(175043, "yeast; active dry yeast; instant yeast; dry yeast; dried yeast; rapid rise yeast; quick yeast", {"package": 7.2, "envelope": 7.2}, new=("Yeast, dry", COND, "1 tsp", 4), trace=True, also={"envelope": "the packet"})
r(173471, "mint extract; anise extract; raspberry extract; orange extract; pistachio extract; almond essence; rum extract; =vanilla bean; =vanilla bean powder; =vanilla powder; =vanilla bean seed; vanilla; vanilla extract; vanilla essence; vanilla bean paste; pure vanilla extract; vanilla paste; almond extract; maple extract; "
          "peppermint extract; lemon extract; coconut extract", new=("Vanilla extract", COND, "1 tsp", 4.2), trace=True)
r(169593, "unsweetened dark cocoa powder; dark unsweetened cocoa powder; hershey cocoa; cocoa; cocoa powder; unsweetened cocoa powder; cacao powder; natural cocoa powder; unsweetened cocoa", new=("Cocoa powder, unsweetened", COND, "1 tbsp", 5.4))
r(169594, "dutch process cocoa; dutch processed cocoa; dutch cocoa; unsweetened dutch cocoa powder; unsweetened dutch process cocoa powder; dutch process cocoa powder; dutch processed cocoa powder; dark cocoa powder; dutch cocoa powder; black cocoa powder; special dark cocoa powder",
  new=("Cocoa powder, Dutch process", COND, "1 tbsp", 5.4))
r(167568, "unsweetened chocolate; baking chocolate; unsweetened baking chocolate", {"square": 29}, new=("Chocolate, unsweetened, for baking", COND, "1 square", 29))
r(167976, "vegan chocolate chip; gluten free chocolate chip; dark or milk chocolate; =chocolate; semi sweet chocolate bar; semi sweet baking chocolate; semisweet baking chocolate; chocolate shaving; dairy free chocolate chip; chocolate bar; german chocolate; bittersweet baking chocolate; chocolate chip; semisweet chocolate; semi sweet chocolate; semisweet chocolate chip; semi sweet chocolate chip; mini chocolate chip; "
          "dark chocolate chip; bittersweet chocolate; bittersweet chocolate chip; mini semisweet chocolate chip; chocolate chunk; "
          "semisweet chocolate chunk; dark chocolate chunk", new=("Chocolate, semisweet (chips)", SWEET, "1 oz", 28.35))
r(170273, "dark chocolate bar; cocoa dark chocolate; 70 cocoa dark chocolate; 70 cocoa dark chocolate chip; dark chocolate", cup=168, also={"cup": "the cup of semisweet chips, fdc 167976"})
r(167587, "milk chocolate; milk chocolate chip", cup=168, also={"cup": "the cup of semisweet chips, fdc 167976"})
r(167571, "=candy melt; =white candy melt; =pink candy melt; =chocolate candy coating; =almond bark; dairy free white chocolate; gluten free white chocolate chip; white chocolate bar; white chocolate; white chocolate chip", new=("Chocolate, white", SWEET, "1 tbsp", 14))
r(169655, "sanding sugar; sparkling sugar; coarse sparkling sugar; granulated cane sugar; jam sugar; =maple sugar; sugar cube; rock sugar; sugar; granulated sugar; white sugar; caster sugar; cane sugar; superfine sugar; granulated white sugar; fine sugar; castor sugar; "
          "turbinado sugar; demerara sugar; raw sugar; golden caster sugar", {"cube": 2.3})
r(168833, "light brown soft sugar; dark brown soft sugar; piloncillo; jaggery; panela; brown sugar; light brown sugar; dark brown sugar; palm sugar; muscovado sugar; soft brown sugar; light muscovado sugar; soft light brown sugar")
r(169656, "powdered sugar; confectioner sugar; icing sugar; confectioner; confectioners sugar; confectioner's sugar; confectioners' sugar", new=("Sugar, powdered", SWEET, "1/4 cup", 30))
r(169640, "honey; liquid honey; runny honey; clear honey")
r(169661, "maple syrup; pure maple syrup")
r(168820, "dark molasses; light molasses; original molasses; molasses; treacle; blackstrap molasses; unsulphured molasses", new=("Molasses", SWEET, "1 tbsp", 20))
r(168837, "corn syrup; light corn syrup; glucose syrup", new=("Corn syrup, light", SWEET, "1 tbsp", 22))
r(171275, "sweetened condensed milk; condensed milk", {"can": 397}, new=("Milk, sweetened condensed", DAIRY, "1/4 cup", 76.5), also={"can": "the usual 14 oz"})
r(169599, "gelatin; unflavored gelatin; gelatine; unflavoured gelatin; powdered gelatin", {"envelope": 7}, new=("Gelatin, unsweetened, dry", COND, "1 envelope", 7), trace=True)
r(167995, "marshmallow; mini marshmallow; miniature marshmallow")
r(174928, "=panko; =panko breadcrumb; =panko bread crumb; =whole wheat panko breadcrumb; =whole wheat panko; =wholemeal breadcrumb; =whole wheat breadcrumb; dried white breadcrumb; =gluten free breadcrumb; =coconut panko breadcrumb; =gluten free panko; breadcrumb; bread crumb; dry breadcrumb; plain breadcrumb; dried breadcrumb", new=("Bread crumbs, dry, plain", GRAIN, "1/4 cup", 27))
r(172806, "italian seasoned bread crumb; italian seasoned breadcrumb; italian style bread crumb; italian style breadcrumb; italian breadcrumb; =italian seasoned panko; =italian panko; =seasoned panko breadcrumb; seasoned dry bread crumb; seasoned fine breadcrumb; seasoned dry breadcrumb; =italian panko; =seasoned panko; seasoned breadcrumb; italian breadcrumb; italian bread crumb; seasoned bread crumb; italian seasoned breadcrumb", new=("Bread crumbs, dry, seasoned", GRAIN, "1/4 cup", 30))
r(174957, "=digestive biscuit; =digestive; honey graham cracker; graham cracker sheet; honey graham cracker sheet; =biscoff cookie; =lotus biscoff cookie; =speculoos cookie; graham cracker; graham cracker crumb", {"each": 14, "sheet": 14}, also={"each": "2 squares", "sheet": "2 squares"})
r(172718, "crushed oreo; chopped oreo cookie; double stuff oreo cookie; double stuffed oreo; oreo crumb; oreo cookie crumb; oreo; oreo cookie; chocolate sandwich cookie", {"each": 12}, cup=112, also={"cup": "chocolate wafer crumbs, fdc 172714"})
r(172790, "all butter puff pastry; puff pastry; puff pastry sheet", {"sheet": 245, "each": 245}, new=("Puff pastry, frozen, unbaked", GRAIN, "1 shell", 47),
  also={"sheet": "the sheet of the baked one, fdc 172738", "each": "the sheet of the baked one, fdc 172738"})
r(172791, "phyllo; phyllo dough; filo pastry; phyllo sheet; filo; phyllo pastry", {"sheet": 19, "each": 19}, new=("Phyllo dough", GRAIN, "1 sheet", 19))
r(167932, "all butter pie crust; frozen pie crust; butter pie crust; unbaked pie shell; unbaked frozen pie crust; =shortcrust; pastry shell; pie crust; pie shell; pie dough; shortcrust pastry; pastry crust; unbaked pie crust; pie pastry; refrigerated pie crust", {"each": 229, "box": 458, "package": 458, "recipe": 229}, new=("Pie crust, refrigerated, unbaked", GRAIN, "1/8 crust", 28.6), also={"box": "two crusts, as sold", "package": "two crusts, as sold", "recipe": "one crust"})
r(172802, "wonton wrapper; egg roll wrapper; dumpling wrapper; gyoza wrapper; wonton skin", {"each": 8}, new=("Wonton wrappers", GRAIN, "1 wrapper", 8))

# ------------------------------------------------------------------ Oils, vinegars and sauces
r(171413, "olive oil; extra virgin olive oil; virgin olive oil; light olive oil; evoo; extra light olive oil")
r(172336, "canola; vegetable cooking oil; light oil; flavourless oil; unflavoured oil; neutral tasting oil; veg oil; spray cooking oil; =hazelnut oil; =mustard oil; =walnut oil; =truffle oil; =white truffle oil; =garlic infused oil; =garlic oil; =flaxseed oil; oil for frying; flavorless oil; =chili crunch oil; canola oil; oil; vegetable oil; neutral oil; cooking oil; rapeseed oil; sunflower oil; grapeseed oil; safflower oil; corn oil; soybean oil; "
          "frying oil; grape seed oil; peanut oil; groundnut oil; neutral cooking oil; cooking spray; nonstick cooking spray; non stick cooking spray; "
          "nonstick spray; oil spray; baking spray; olive oil spray", trace=True)
r(173573, "avocado oil; avocado oil spray", new=("Avocado oil", COND, "1 tbsp", 14), trace=True)
r(171016, "=garlic chili oil; =chili garlic oil; =crispy chilli oil; =crispy chili oil; =chili crisp; =chili crisp sauce; =chilli crisp; sesame oil; toasted sesame oil; sesame seed oil; roasted sesame oil; dark sesame oil; chili oil; chilli oil", new=("Sesame oil", COND, "1 tbsp", 13.6), trace=True)
r(171412, "refined coconut oil; virgin coconut oil; coconut oil", new=("Coconut oil", COND, "1 tbsp", 13.6))
r(173584, "crisco shortening; =palm shortening; butter flavored crisco; non hydrogenated shortening; shortening; vegetable shortening; crisco", new=("Shortening, vegetable", COND, "1 tbsp", 12.8))
r(171401, "pork lard; rendered bacon fat; =beef fat; =beef tallow; =tallow; =schmaltz; =pan dripping; =goose fat; lard; bacon grease; bacon fat; bacon dripping; duck fat", new=("Lard", COND, "1 tbsp", 12.8))
r(173412, "ghee butter; ghee; clarified butter", new=("Ghee (clarified butter)", DAIRY, "1 tbsp", 12.8))
r(172237, "=black vinegar; =chinese black vinegar; =chinkiang vinegar; =black rice vinegar; vinegar; white vinegar; distilled white vinegar; distilled vinegar; rice vinegar; rice wine vinegar; ~seasoned rice vinegar; "
          "unseasoned rice vinegar; white wine vinegar; champagne vinegar; cane vinegar; malt vinegar", new=("Vinegar, white", COND, "1 tbsp", 14.9), trace=True)
r(172240, "red wine vinegar; sherry vinegar", new=("Vinegar, red wine", COND, "1 tbsp", 14.9), trace=True)
r(173469, "cider vinegar; apple cider vinegar")
r(172241, "balsamic vinegar; white balsamic vinegar; balsamic; ~balsamic glaze")
r(174277, "soya sauce; dark soya sauce; light soya sauce; soy sauce; dark soy sauce; light soy sauce; shoyu; regular soy sauce")
r(172473, "reduced salt soy sauce; sodium reduced soy sauce; low salt soy sauce; =low salt tamari; =reduced sodium tamari; =low sodium tamari; reduced salt light soy sauce; low sodium light soy sauce; low sodium soy sauce; reduced sodium soy sauce; less sodium soy sauce; lower sodium soy sauce; lite soy sauce")
r(174278, "tamari; tamari soy sauce; gluten free soy sauce", new=("Soy sauce, tamari", COND, "1 tbsp", 18))
r(174531, "=vegan fish sauce; fish sauce", new=("Fish sauce", COND, "1 tbsp", 18))
r(174529, "=vegetarian oyster sauce; =vegan oyster sauce; =mushroom oyster sauce; oyster sauce", new=("Oyster sauce", COND, "1 tbsp", 18))
r(172886, "hoisin; hoisin sauce", new=("Hoisin sauce", COND, "1 tbsp", 16))
r(171186, "chili garlic paste; garlic chili sauce; garlic chili paste; red chili paste; red chilli paste; chili paste; chilli paste; green chilli paste; hot chili sauce; red chilli sauce; red chili sauce; sriracha chili sauce; sriracha hot chili sauce; roasted garlic chili sauce; =harissa; =harissa paste; sriracha; sriracha sauce; chili garlic sauce; sambal oelek; chilli sauce; chili sauce; chile garlic sauce")
r(174527, "=buffalo sauce; =buffalo wing sauce; =red hot buffalo wing sauce; louisiana hot sauce; =buffalo hot sauce; hot sauce; tabasco; tabasco sauce; hot pepper sauce; frank's red hot", {"dash": 0.6},
  new=("Hot pepper sauce", COND, "1 tsp", 4.7), also={"dash": "half of USDA's 1/4 tsp"}, trace=True)
r(171610, "worcestershire sauce; worcestershire", {"dash": 0.9}, also={"dash": "1/16 tsp of USDA's tablespoon"}, trace=True)
r(172234, "whole grain dijon mustard; spicy mustard; american mustard; coarse grain mustard; hot mustard; creole mustard; dijon wholegrain mustard; grain mustard; mustard; yellow mustard; dijon mustard; dijon; whole grain mustard; spicy brown mustard; wholegrain mustard; stone ground mustard; "
          "dijon style mustard; grainy mustard; brown mustard; english mustard")
r(173472, "horseradish; prepared horseradish", new=("Horseradish, prepared", COND, "1 tbsp", 15), trace=True)
r(168556, "=low sugar ketchup; ketchup; tomato ketchup; catsup")
r(171009, "=avocado mayonnaise; =avocado oil mayonnaise; =olive oil mayo; =avocado mayo; mayonnaise; mayo; light mayonnaise; kewpie mayonnaise; reduced fat mayonnaise; japanese mayonnaise")
r(174523, "kansas city style barbecue sauce; =honey bbq sauce; barbecue sauce; bbq sauce; barbeque sauce")
r(171167, "=teriyaki; teriyaki sauce")
r(174524, "salsa ranchera; tomato salsa; red salsa; picante sauce; salsa; pico de gallo; chunky salsa")
r(171824, "=green enchilada sauce; verde sauce; salsa verde; green salsa; tomatillo salsa", new=("Salsa verde", COND, "2 tbsp", 30))
r(171192, "tomato based pasta sauce; tomato based spaghetti sauce; =tomato basil sauce; =arrabbiata sauce; pasta tomato sauce; marinara; marinara sauce; spaghetti sauce; pasta sauce; pizza sauce; tomato pasta sauce", cup=264, also={"cup": "USDA: half a cup is 132 g"})
r(171579, "pesto; basil pesto; pesto sauce", new=("Pesto", COND, "1/4 cup", 63))
r(172442, "=chickpea miso; =chickpea miso paste; dark miso; miso paste white; white shiro miso; light miso; shiro miso; barley miso; brown miso paste; miso; miso paste; white miso; white miso paste; red miso; yellow miso paste; red miso paste; ~gochujang; ~doenjang", new=("Miso", COND, "1 tbsp", 17))
r(170189, "sesame tahini; runny tahini; hulled tahini; creamy tahini; tahini; sesame paste; tahini paste; chinese sesame paste", new=("Tahini", COND, "1 tbsp", 15))
r(172238, "caper; nonpareil caper", new=("Capers", COND, "1 tbsp", 8.6), trace=True)
r(173592, "ranch dressing; ranch")
r(171019, "italian dressing; italian vinaigrette; italian salad dressing; zesty italian dressing; =balsamic vinaigrette; =vinaigrette; =balsamic dressing; =salad dressing; =balsamic vinaigrette dressing; =lemon vinaigrette; =red wine vinaigrette; =greek dressing; =greek salad dressing; =champagne vinaigrette; =white balsamic vinaigrette; =honey balsamic vinaigrette")
r(168561, "pickle relish; sweet pickle relish; relish; sweet relish")
r(168558, "pickle; dill pickle; dill pickle chip; dill pickle spear", {"each": 65, "slice": 7, "spear": 35, "large": 135}, also={"each": "a medium pickle, fdc 169379"})
r(169641, "fig preserve; lychee jam; seville orange marmalade; seedless raspberry jam; berry jam; =sugar free jam; peach preserve; strawberry preserves; peach jam; blackberry jam; plum jam; =no added sugar jam; jam; strawberry jam; raspberry jam; apricot jam; preserve; apricot preserve; orange marmalade; marmalade; raspberry preserve; strawberry preserve; fig jam; cherry jam; blueberry jam")

# ------------------------------------------------------------------ Dairy and eggs
r(173410, "=garlic butter; =garlic herb butter; salted butter", {"stick": 113, "pat": 5})
r(173430, "browned butter; brown butter; european style unsalted butter; american style butter; cultured butter; european butter; squeeze butter; european style butter; butter; unsalted butter; sweet butter; sweet cream butter", {"stick": 113, "pat": 5})
r(172346, "vegan butter; plant butter; dairy free butter; vegan butter stick; cultured vegan butter; non dairy butter; salted vegan butter; vegan margarine; vegan unsalted butter; unsalted vegan butter; margarine; stick margarine; plant based butter", {"stick": 113})
r(171265, "any milk; lactose free milk; =low fodmap milk; dairy milk; milk; whole milk; milk of choice; full fat milk")
r(171267, "2% milk; 2 milk; reduced fat milk; low fat milk; lowfat milk; semi skimmed milk; 1% milk")
r(171269, "skim milk; nonfat milk; fat free milk; skimmed milk; non fat milk")
r(170874, "buttermilk; low fat buttermilk; lowfat buttermilk")
r(170877, "skimmed milk powder; dried milk powder; dried milk; milk powder; dry milk; nonfat dry milk; powdered milk; nonfat milk powder; dry milk powder; nonfat dry milk powder; skim milk powder; whole milk powder",
  new=("Milk powder, nonfat", DAIRY, "1/4 cup", 30))
r(170859, "fresh cream; dairy cream; cold heavy cream; pure cream; liquid cream; heavy cream; heavy whipping cream; whipping cream; double cream; cream; thickened cream", cup=238, also={"cup": "USDA: half a cup of it is 119 g"})
r(171255, "half half cream; half n half cream; half and half; half half; half n half")
r(171257, "=vegan sour cream; =dairy free sour cream; full fat sour cream; =crema fresca; low fat creme fraiche; light creme fraiche; sour cream; soured cream; creme fraiche; light sour cream; mexican crema; crema; reduced fat sour cream")
r(173418, "=soft cheese; brick style cream cheese; whipped cream cheese; =vegan cream cheese; =dairy free cream cheese; =cream cheese with chive; =chive onion cream cheese; =garlic herb cream cheese; =boursin; =boursin cheese; cream cheese; full fat cream cheese; ~mascarpone; ~mascarpone cheese; philadelphia cream cheese", {"package": 227, "block": 227, "brick": 227}, also={"package": "8 oz", "block": "8 oz", "brick": "8 oz"})
r(170886, "creamy yoghurt; natural unsweetened yoghurt; =vegan yogurt; =plain vegan yogurt; =dairy free yogurt; =coconut yogurt; =unsweetened vegan yogurt; unsweetened plain yogurt; =soy yogurt; =plain dairy free yogurt; set yogurt; yogurt; plain yogurt; yoghurt; natural yogurt; low fat plain yogurt; plain yoghurt; natural yoghurt")
r(170894, "greek style yoghurt; greek style yogurt; natural greek style yoghurt; natural greek yogurt; low fat greek yogurt; fat free greek yogurt; 0 greek yogurt; 2 greek yogurt; 2% greek yogurt; =labneh; =skyr; =quark; full fat greek style yoghurt; protein greek yogurt; greek yogurt; plain greek yogurt; greek yoghurt; nonfat greek yogurt; nonfat plain greek yogurt; plain nonfat greek yogurt; "
          "non fat greek yogurt", cup=245, also={"cup": "a cup of plain yogurt, fdc 170887"})
r(171247, "=asiago cheese; =asiago; =vegan parmesan; =vegan parmesan cheese; parmesan romano cheese; =manchego; =manchego cheese; =parmesan blend; parmesan; parmesan cheese; grated parmesan; pecorino; pecorino romano; parmigiano reggiano; parmigiano; romano cheese; pecorino romano cheese; "
          "pecorino cheese; parm; parmigiano reggiano cheese; vegetarian parmesan; parmesean cheese; grana padano; grana padano cheese")
r(173414, "=cheese; tasty cheese; mild cheddar; mature cheddar cheese; irish cheddar cheese; irish cheddar; =melting cheese; =quesadilla cheese; sharp yellow cheddar; =fiesta blend cheese; spicy cheddar cheese; yellow cheddar; marble cheese; =shredded melting cheese; =grated cheese; vintage cheddar; =havarti; =havarti cheese; =dill havarti; =muenster cheese; =hard cheese; =cheese slice; cheddar cheese slice; =red leicester; cheddar; cheddar cheese; sharp cheddar cheese; sharp cheddar; white cheddar cheese; extra sharp cheddar cheese; mild cheddar cheese; "
          "shredded cheese; colby jack cheese; colby cheese; white cheddar; mature cheddar; red leicester cheese; yellow cheddar cheese", {"slice": 28})
r(170847, "mozzarella pearl; mozzarella cigliene; ciliegine; low fat mozzarella; mozzarella stick; string cheese; buffalo mozzarella; mozzarella; mozzarella cheese; part skim mozzarella; part skim mozzarella cheese; fresh mozzarella; fresh mozzarella cheese; "
          "low moisture mozzarella; low moisture mozzarella cheese; burrata; burrata cheese; mozzarella ball", {"slice": 28},
  cup=113, also={"cup": "low-moisture part-skim, shredded, fdc 171244", "slice": "1 oz, fdc 171244"})
r(171288, "asadero cheese; queso quesadilla; shredded mexican blend cheese; mexican style cheese; mexican style blend; mexican 4 cheese blend; mexican blend cheese; mexican cheese; mexican cheese blend; mexican blend; shredded mexican cheese; oaxaca cheese",
  new=("Cheese, Mexican blend", DAIRY, "1/4 cup, shredded", 28))
r(170844, "monterey jack; monterey jack cheese; pepper jack; pepper jack cheese; jack cheese", {"slice": 28}, new=("Cheese, Monterey Jack", DAIRY, "1 oz", 28.35))
r(170850, "provolone; provolone cheese", {"slice": 28, "each": 28}, new=("Cheese, provolone", DAIRY, "1 oz", 28.35))
r(171242, "smoked gruyere cheese; smoked gruyere; raclette cheese; raclette; gruyere; gruyere cheese; comte cheese; fontina; fontina cheese", {"slice": 28}, new=("Cheese, Gruyere", DAIRY, "1 oz", 28.35))
r(171241, "gouda; gouda cheese; smoked gouda; smoked gouda cheese", new=("Cheese, gouda", DAIRY, "1 oz", 28.35))
r(171251, "=jarlsberg; =jarlsberg cheese; =jarlsburg cheese; swiss cheese; emmental cheese; swiss", {"slice": 28})
r(170853, "white american cheese; deli american cheese; american cheese; velveeta; processed cheese; velveeta cheese", {"slice": 21, "each": 21})
r(172175, "blue cheese; gorgonzola; gorgonzola cheese; roquefort", new=("Cheese, blue", DAIRY, "1 oz", 28.35))
r(173435, "garlic herb goat cheese; goat cheese crumble; goat cheese log; creamy goat cheese; herb goat cheese; goats cheese; goat cheese; soft goat cheese; chevre; goat's cheese", cup=150, also={"cup": "crumbled feta, fdc 173420"}, new=("Cheese, goat, soft", DAIRY, "1 oz", 28.35))
r(172177, "brie; brie cheese; camembert", new=("Cheese, Brie", DAIRY, "1 oz", 28.35))
r(172223, "crumbled queso fresco; =queso blanco; queso fresco; =paneer; farmer cheese; queso fresco cheese; ~halloumi", new=("Cheese, queso fresco", DAIRY, "1/4 cup, crumbled", 30.5))
r(173420, "greek feta; feta crumble; feta cheese crumble; reduced fat feta cheese; cheese feta; fat free feta cheese; australian feta; fetta; cheese fetta; feta; feta cheese; crumbled feta; crumbled feta cheese")
r(171248, "ricotta; ricotta cheese; part skim ricotta; part skim ricotta cheese")
r(170851, "full fat ricotta; full fat ricotta cheese; whole milk ricotta; whole milk ricotta cheese", new=("Ricotta cheese, whole milk", DAIRY, "1/2 cup", 124))
r(172182, "high protein cottage cheese; protein cottage cheese; cottage cheese 2; small curd cottage cheese; cottage cheese; low fat cottage cheese")
r(170171, "cream coconut; sweetened coconut cream; coco lopez; cream of coconut", new=("Coconut cream, canned, sweetened", COND, "1 tbsp", 19))
r(170173, "lowfat coconut milk; thick coconut milk; coconut milk full fat; coconut milk; full fat coconut milk; canned coconut milk; unsweetened coconut milk; light coconut milk; lite coconut milk", {"can": 383}, new=("Coconut milk, canned", COND, "1/4 cup", 56.5), also={"can": "the usual 13.5 fl oz"})
r(172194, "evaporated milk", {"can": 377}, new=("Milk, evaporated", DAIRY, "1/4 cup", 63), also={"can": "the usual 12 fl oz"})
r(174832, "=cashew milk; unsweetened cashew milk; =unsweetened nut milk; unsweetened original almond milk; vanilla almond milk; =macadamia milk; almond milk; unsweetened almond milk; unsweetened vanilla almond milk")
r(175215, "soy milk; soya milk; unsweetened soy milk")
r(171942, "rice milk")
r(171287, "large free range egg; ramen egg; free range medium egg; pasture egg; egg; whole egg; free range egg; beaten egg; egg wash; brown egg", {"each": 50, "small": 38, "medium": 44, "large": 50, "extra large": 56, "jumbo": 63})
r(172184, "egg yolk; yolk", {"each": 17}, new=("Egg yolk, raw", MEAT, "1 large", 17))
r(172183, "egg white; liquid egg white", {"each": 33})
r(173424, "hard boiled egg; boiled egg; hard cooked egg", {"each": 50})
r(167575, "=mint chocolate chip ice cream; =caramel ice cream; =butter pecan ice cream; =cookie cream ice cream; =pistachio ice cream; =strawberry ice cream; =coffee ice cream; =chocolate ice cream; vanilla ice cream; ice cream", cup=132, also={"cup": "two of USDA's 66 g half cups"})

# ------------------------------------------------------------------ Vegetables
r(170000, "pearl onion; frozen pearl onion; white pearl onion; boiler onion; cipollini onion; sweet yellow onion; maui onion; large white onion; yellow sweet onion; walla walla onion; onion; yellow onion; white onion; red onion; brown onion; sweet onion; vidalia onion; spanish onion; cooking onion",
  {"each": 110, "small": 70, "medium": 110, "large": 150, "slice": 14})
r(170499, "eshalot; eschalot; echalion shallot; banana shallot; shallot; banana shallot", {"each": 25}, new=("Shallot, raw", VEG, "1 tbsp, chopped", 10), also={"each": "2 1/2 tbsp chopped"})
r(170005, "green scallion; white part green onion; green onion; scallion; spring onion; salad onion", {"bunch": 105, "each": 15, "small": 5, "medium": 15, "large": 25, "stalk": 15}, new=("Green onion (scallion), raw", VEG, "1/4 cup, chopped", 25), also={"bunch": "7 medium ones"})
r(169246, "japanese leek; naganegi; leek green leaf; leek green; leek", {"each": 89}, new=("Leek, raw", VEG, "1 leek", 89))
r(169230, "black garlic; black garlic paste; garlic puree; roasted garlic; frozen garlic; jarred garlic; confit garlic; garlic bulb; garlic; garlic clove; clove garlic; minced garlic; garlic paste", {"head": 30, "bulb": 30, "each": 3, "clove": 3, "small": 3, "large": 3, "medium": 3}, also={"head": "10 cloves", "bulb": "10 cloves"})
r(169231, "=galangal; =fresh galangal; ginger; ginger root; fresh ginger; root ginger; gingerroot; ginger paste; fresh ginger root", {"slice": 2.2}, new=("Ginger root, raw", VEG, "1 tsp", 2), trace=True)
r(170393, "carrot; baby carrot; shredded carrot; matchstick carrot", {"each": 61, "small": 50, "medium": 61, "large": 72, "stick": 7, "slice": 3})
r(169988, "celery; celery stalk; celery stalks; celery rib; celery stick; rib celery; celery heart", {"each": 40, "stalk": 40, "small": 17, "medium": 40, "large": 64, "stick": 40, "rib": 40})
r(170108, "red yellow bell pepper; dark red pepper; red yellow green bell pepper; roasted pepper; roasted red pepper strip; long red pepper; romano pepper; pointed red pepper; red orange bell pepper; roasted bell pepper; jarred roasted pepper; piquillo pepper; red bell pepper; red pepper; red capsicum; sweet red pepper; roasted red pepper; roasted red bell pepper; jarred roasted red pepper; orange bell pepper; "
          "yellow bell pepper; yellow pepper; orange pepper; sweet pepper; mini sweet pepper", {"each": 119, "small": 74, "medium": 119, "large": 164})
r(170427, "=poblano; =poblano pepper; =poblano chile; =poblano chili pepper; =anaheim chile; =anaheim pepper; =cubanelle pepper; =fresh poblano pepper; =hatch chile; frozen pepper; green bell pepper; bell pepper; green pepper; capsicum; green capsicum", {"each": 119, "small": 74, "medium": 119, "large": 164})
r(168576, "red jalapeno; red jalapeno pepper; green jalapeno; green jalapeno pepper; jalapeno; jalapeno pepper; jalapeno chile", {"each": 14, "small": 14, "medium": 14, "large": 14})
r(169395, "thai chilis; thai chillies; small thai chillies; red habanero pepper; red habanero; thai chil; thai chili pepper; bird eye chili pepper; birds eye chili pepper; birds eye chili; bird eye chili; thai red chili; red thai chili; green thai chili; ghost pepper; thai bird chili; bird chili; serrano; serrano pepper; serrano chile; thai chile; bird's eye chili; habanero; habanero pepper; scotch bonnet; scotch bonnet chile; scotch bonnet pepper; "
          "thai chili; thai chilli", {"each": 6.1}, new=("Serrano pepper, raw", VEG, "1 pepper", 6.1), trace=True)
r(170106, "=green red chili pepper; red chilis; chilis; green chilis; chillies; red chillies; green chillies; red chili; red chilli; red chile; chili pepper; chilli; chile; green chili; green chilli; red chili pepper; red chile pepper; chili; hot pepper; chilli pepper; "
          "fresno chile; fresno pepper; chilli pepper; red chilli pepper", {"each": 45, "small": 45, "medium": 45, "large": 45}, new=("Chili pepper, hot, raw", VEG, "1 pepper", 45))
r(168577, "mild green chile; mild diced green chile; diced mild green chile; hatch green chile; canned diced green chile; diced green chilies; canned green chile; diced green chile; diced green chili; chopped green chile; chopped green chili", {}, new=("Green chiles, canned", VEG, "1/4 cup", 34.75))
r(170457, "vine ripe tomato; vine ripened tomato; vine riped tomato; oxheart tomato; baby plum tomato; cocktail tomato; medley tomato; kumato; golden heirloom tomato; sun gold tomato; tomato; plum tomato; roma tomato; cherry tomato; grape tomato; vine tomato; beefsteak tomato; heirloom tomato; campari tomato; ripe tomato",
  {"each": 123, "small": 91, "medium": 123, "large": 182, "cherry": 17, "roma": 62, "slice": 20})
r(170051, "tomato with juice; diced tomato with juice; whole tomato with juice; canned tomato with juice; whole canned tomato with juice; canned diced tomato with juice; tomato with their juice; diced tomato with their juice; whole tomato with their juice; italian tomato; canned whole tomato; canned italian tomato; canned petite diced tomato; plum canned tomato; italian style diced tomato; canned fire roasted tomato; cherry tomato canned; canned plum tomato; can plum tomato; canned cherry tomato; canned roma tomato; canned san marzano tomato; canned tomato; diced tomato; canned diced tomato; petite diced tomato; fire roasted tomato; fire roasted diced tomato; whole peeled tomato; whole tomato; "
          "peeled tomato; tinned tomato; stewed tomato; san marzano tomato; petite tomato; can tomato; chopped tinned tomato; can diced tomato", {"can": 411},
  new=("Tomatoes, canned, in juice", VEG, "1/2 cup", 120), also={"can": "the usual 14.5 oz"})
r(170501, "chopped tomato passata; polpa; strained tomato; crushed tomato; canned crushed tomato; tomato passata; passata; crushed san marzano tomato", new=("Tomatoes, crushed, canned", VEG, "1/2 cup", 121))
r(170054, "canned plain tomato sauce; tomato sauce; canned tomato sauce")
r(170459, "tomato paste; double concentrated tomato paste", {"can": 170}, also={"can": "the usual 6 oz"})
r(169384, "jarred sun dried tomato; sun dried tomato in oil; sun dried tomato half; =sun dried tomato paste; sun dried tomato; sundried tomato; sun tomato; oil packed sun dried tomato", {"each": 3}, new=("Tomatoes, sun-dried, in oil", VEG, "1/4 cup", 27.5))
r(168462, "english spinach; spinach; baby spinach; spinach leaves; baby spinach leaves", {"bunch": 340, "package": 284, "handful": 30}, also={"handful": "about a cup of leaves"})
r(169287, "frozen spinach; frozen chopped spinach", {"package": 284}, new=("Spinach, frozen", VEG, "1/2 cup", 78))
r(168421, "kale; lacinato kale; tuscan kale; curly kale; kale leaves; baby kale; cavolo nero", {"handful": 21}, new=("Kale, raw", VEG, "1 cup", 21), also={"handful": "about a cup of leaves"})
r(169387, "arugula; baby arugula; rocket; watercress; rocket leaves", new=("Arugula, raw", VEG, "1 cup", 20))
r(169247, "mixed salad; mixed baby salad green; =salad; cos lettuce; baby cos lettuce; cos; mesclun; baby green; arcadian green; field green; salad mix; baby salad green; leafy green; romaine lettuce heart; gem lettuce; lettuce mix; green leaf lettuce; red leaf lettuce; mixed baby green; mixed leaf; lamb lettuce; romaine lettuce leaf; mache; frisee; romaine; romaine lettuce; lettuce; mixed green; salad green; mixed salad green; lettuce leaves; spring mix; butter lettuce; bibb lettuce; mixed lettuce; "
          "romaine heart; salad leaves; little gem lettuce", {"head": 626, "leaf": 6})
r(169248, "iceberg lettuce; iceberg; shredded iceberg lettuce", {"head": 539, "leaf": 15})
r(169975, "cabbage; green cabbage; napa cabbage; white cabbage; savoy cabbage; coleslaw mix; shredded cabbage; chinese cabbage; cole slaw mix; pointed cabbage",
  {"head": 908, "small": 714, "medium": 908, "large": 1248, "leaf": 23, "each": 908})
r(169977, "red cabbage; purple cabbage", {"head": 839, "each": 839, "small": 567, "medium": 839, "large": 1134, "leaf": 23}, new=("Cabbage, red, raw", VEG, "1 cup, chopped", 89))
r(170390, "bok choy; pak choi; baby bok choy", {"head": 840, "leaf": 14}, new=("Bok choy, raw", VEG, "1 cup, shredded", 70))
r(170379, "broccoli rabe; rapini; broccoli slaw; chinese broccoli; gai lan; ~tenderstem; broccoli; broccoli floret; broccoli crown; broccolini; tenderstem broccoli; broccoli stem", {"head": 608, "stalk": 151, "each": 608, "bunch": 608, "floret": 11},
  also={"head": "USDA's bunch", "each": "USDA's bunch", "floret": "fdc 169330"})
r(169986, "cauliflower; cauliflower floret; cauliflower rice; riced cauliflower", {"head": 588, "each": 588, "small": 265, "medium": 588, "large": 840, "floret": 13})
r(170383, "brussels sprout; brussel sprout", {"each": 19}, new=("Brussels sprouts, raw", VEG, "1 cup", 88))
r(168389, "white asparagus; asparagus tip; green asparagus; asparagus; asparagus spear; asparagus stalk", {"each": 16, "spear": 16, "stalk": 16}, new=("Asparagus, raw", VEG, "1 cup", 134))
r(169961, "fresh string bean; haricots vert; haricots verts; frozen green bean; yellow bean; wax bean; green bean; french bean; string bean; haricot vert; fresh green bean", {"each": 5.5}, new=("Green beans, raw", VEG, "1 cup", 100))
r(169228, "eggplant; aubergine; italian eggplant; japanese eggplant; chinese eggplant; asian eggplant; baby eggplant; graffiti eggplant", {"each": 548, "medium": 548, "large": 548}, new=("Eggplant, raw", VEG, "1 cup, cubes", 82))
r(169291, "zucchini; courgette; yellow squash; summer squash; yellow summer squash; baby zucchini", {"each": 196, "small": 118, "medium": 196, "large": 323, "slice": 9.9},
  new=("Zucchini, raw", VEG, "1 cup, sliced", 113))
r(169295, "butternut squash; butternut pumpkin", new=("Butternut squash, raw", VEG, "1 cup, cubes", 140))
r(168472, "acorn squash; delicata squash", {"each": 431, "medium": 431}, new=("Acorn squash, raw", VEG, "1 cup, cubes", 140))
r(168450, "cooked pumpkin; pureed pumpkin; pureed cooked pumpkin; pumpkin puree; canned pumpkin; pumpkin purée; pumpkin; canned pumpkin puree; pure pumpkin puree", {"can": 425}, also={"can": "the usual 15 oz"})
r(168409, "cucumber; english cucumber; persian cucumber; mini cucumber; seedless cucumber; kirby cucumber; lebanese cucumber", {"each": 301, "large": 301, "small": 158, "medium": 201},
  also={"small": "fdc 169225", "medium": "fdc 169225"})
r(169276, "radish; red radish", {"each": 4.5, "small": 2, "medium": 4.5, "large": 9})
r(168451, "daikon; daikon radish; mooli", {"each": 338}, new=("Daikon radish, raw", VEG, "1 cup, slices", 116))
r(169385, "fennel; fennel bulb; bulb fennel", {"each": 234, "bulb": 234, "small": 234, "medium": 234, "large": 234}, new=("Fennel bulb, raw", VEG, "1 cup, sliced", 87))
r(169251, "shimeji mushroom; enoki mushroom; king oyster mushroom; wild mushroom; maitake mushroom; beech mushroom; king trumpet mushroom; oyster shimeji mushroom; cup mushroom; trumpet mushroom; chanterelle mushroom; morel mushroom; mushroom; white mushroom; button mushroom; white button mushroom; mixed mushroom; mini portobello mushroom; oyster mushroom; chestnut mushroom", {"each": 18, "small": 10, "medium": 18, "large": 23})
r(168434, "cremini mushroom; crimini mushroom; baby bella mushroom; brown mushroom; baby portobello mushroom", {"each": 20}, new=("Mushrooms, cremini, raw", VEG, "1 cup, sliced", 72))
r(169242, "shiitake mushroom; shiitake; shitake mushroom", {"each": 19}, new=("Mushrooms, shiitake, raw", VEG, "1 mushroom", 19), cup=72, also={"cup": "sliced cremini, fdc 168434"})
r(169255, "portobello mushroom cap; portobello cap; portabella mushroom cap; portobello mushroom; portabella mushroom; portobello", {"each": 84, "large": 84}, new=("Mushrooms, portobello, raw", VEG, "1 cup, diced", 86))
r(170026, "yukon potato; yukon gold; yukon; starchy potato; sebago potato; charlotte potato; yellow potato; all purpose potato; king edward potato; petite potato; creamer potato; dutch baby potato; small potato; agata potato; potato; russet potato; yukon gold potato; red potato; baby potato; baking potato; gold potato; new potato; white potato; fingerling potato; baby yukon gold potato; "
          "idaho potato; maris piper potato; floury potato; waxy potato", {"each": 213, "small": 170, "medium": 213, "large": 369}, new=("Potato, raw, with skin", VEG, "1/2 cup, diced", 75))
r(168482, "japanese sweet potato; yam sweet potato; purple sweet potato; kumara; sweet potato; yam; orange sweet potato", {"each": 130, "small": 130, "medium": 130, "large": 130}, new=("Sweet potato, raw", VEG, "1 cup, cubes", 133))
r(169998, "charred corn; grilled corn; white corn; yellow corn; corn cut off cob; frozen sweet corn; fire roasted corn; frozen yellow corn; roasted corn; corn; sweet corn; corn kernel; frozen corn; ear corn; sweet corn kernel; corn on the cob; sweetcorn; corn cob; fresh corn; frozen corn kernel; fresh corn kernel",
  {"each": 102, "ear": 102, "cob": 102, "small": 73, "medium": 102, "large": 143}, new=("Corn, sweet, raw or frozen", VEG, "1/2 cup, kernels", 72.5),
  also={"cob": "USDA's ear"})
r(169214, "canned corn; canned sweet corn; whole kernel corn; can corn; canned whole kernel corn", {"can": 298}, new=("Corn, canned, drained", VEG, "1/2 cup", 82), drained=0.618)
r(170016, "steamed pea; green garden pea; english pea; fresh pea; baby pea; shelled pea; pea; frozen pea; green pea; sweet pea; petite pea; garden pea; petit pois; frozen green pea", {"package": 284}, new=("Peas, green, frozen", VEG, "1/2 cup", 67))
r(170010, "snow pea; sugar snap pea; snap pea; mangetout", {"each": 3.4}, new=("Snow or snap peas, raw", VEG, "1 cup", 63))
r(169145, "beet; beetroot; red beet; golden beet", {"each": 82, "small": 82, "medium": 82, "large": 82}, new=("Beets, raw", VEG, "1 cup", 136))
r(170417, "parsnip", new=("Parsnip, raw", VEG, "1 cup, slices", 133))
r(170465, "turnip", {"each": 122, "medium": 122, "small": 61, "large": 183}, new=("Turnip, raw", VEG, "1 cup, cubes", 130))
r(168454, "rutabaga; swede", {"each": 386, "small": 192, "medium": 386, "large": 772}, new=("Rutabaga, raw", VEG, "1 cup, cubes", 140))
r(169991, "swiss chard; chard; rainbow chard", {"leaf": 48}, new=("Swiss chard, raw", VEG, "1 cup", 36))
r(170406, "collard; collard green", new=("Collard greens, raw", VEG, "1 cup, chopped", 36))
r(169260, "okra; frozen okra", new=("Okra, raw", VEG, "1 cup", 100))
r(169096, "reduced salt green olive; spanish olive; cerignola olive; green olive; castelvetrano olive; pimento stuffed olive; pimiento stuffed olive", {"each": 2.7}, new=("Olives, green", VEG, "10 olives", 27),
  cup=134, also={"cup": "16 tbsp of ripe olives, fdc 169094"})
r(169094, "mixed greek olive; greek olive; kalamata; calamata olive; mixed olive; olive; black olive; kalamata olive; pitted kalamata olive; kalmatta olive; ripe olive; nicoise olive", {"each": 4.4, "small": 3.2, "large": 4.4})
r(168386, "marinated artichoke; jarred artichoke heart; quartered artichoke heart; artichoke bottom; artichoke heart; marinated artichoke heart; canned artichoke heart; artichoke", {"each": 120})
r(170472, "frozen veggies; mixed veggies; frozen mixed veggies; frozen diced vegetable; =frozen veg; =mixed veg; diced frozen veggies; =frozen diced veg; mixed veggie; frozen mixed veggie; mixed frozen vegetable; frozen vegetable; mixed vegetable; frozen mixed vegetable; stir fry vegetable")
r(169279, "sauerkraut")
r(172448, "smoked tofu; pressed tofu; bean curd; tofu; firm tofu; extra firm tofu; super firm tofu", {"block": 324, "each": 324, "package": 324}, also={"block": "4 times USDA's 1/4 block", "each": "4 times USDA's 1/4 block", "package": "4 times USDA's 1/4 block"})
r(172449, "silken tofu; soft tofu", new=("Tofu, soft", NUT, "1 cup, cubes", 248))
r(169210, "bamboo shoot", new=("Bamboo shoots", VEG, "1/2 cup", 76))
r(170067, "water chestnut", new=("Water chestnuts, canned", VEG, "1/2 cup, slices", 62))
r(169250, "lotus root", new=("Lotus root, raw", VEG, "10 slices", 81))
r(169308, "taro; taro root; large taro; small taro", new=("Taro, raw", VEG, "1 cup, sliced", 104))
r(169284, "soybean sprout; soy bean sprout; soy sprout", new=("Soybean sprouts, raw", VEG, "1/2 cup", 35))
r(169957, "bean sprout; mung bean sprout", new=("Bean sprouts, raw", VEG, "1 cup", 104))
r(170073, "jicama", {"each": 659, "small": 365, "medium": 659, "large": 1180}, new=("Jicama, raw", VEG, "1 cup, slices", 120))
r(168566, "tomatillo", {"each": 34, "medium": 34}, new=("Tomatillo, raw", VEG, "1 medium", 34))

# ------------------------------------------------------------------ Fruit
r(167746, "meyer lemon; lemon wedge; lemon slice; lemon; whole lemon", {"each": 58, "small": 58, "medium": 58, "large": 84, "wedge": 7, "slice": 7}, new=("Lemon, raw, peeled", FRUIT, "1 fruit", 58), trace=True)
r(167747, "meyer lemon juice; lemon squeezed; lemon juice; fresh lemon juice; squeezed lemon juice; juice lemon; lemon juiced; lemon zested juiced; juice of lemon", {"each": 48, "small": 48, "medium": 48, "large": 48, "wedge": 5.9}, trace=True)
r(167749, "lime zest; key lime zest; lime peel; lime rind; lemon zest strip; grapefruit zest; zest lime; citrus zest; lemon zested; lemon zest; lemon peel; zest lemon; lemon rind; grated lemon peel; grated lemon rind", new=("Lemon or lime zest", COND, "1 tsp", 2), trace=True)
r(168155, "lime; lime wedge; persian lime; key lime", {"each": 67, "small": 67, "medium": 67, "large": 67}, new=("Lime, raw", FRUIT, "1 fruit", 67), trace=True)
r(168156, "lime juice; fresh lime juice; juice lime; squeezed lime juice; lime juiced; juice of lime; key lime juice", {"each": 44, "small": 44, "medium": 44, "large": 44}, new=("Lime juice, fresh", COND, "1 tbsp", 15.1), trace=True)
r(169103, "clementine zest; tangerine zest; mandarin zest; orange zest; orange peel; zest orange; orange rind; grated orange zest", new=("Orange zest", COND, "1 tsp", 2), trace=True)
r(169097, "naval orange; cara cara orange; orange segment; orange; navel orange; blood orange", {"each": 131, "small": 96, "medium": 131, "large": 184})
r(169098, "navel orange juice; naval orange juice; clementine juice; tangerine juice; mandarin orange juice; blood orange juice; fresh squeezed orange juice; orange juice; fresh orange juice; juice orange; squeezed orange juice; orange juiced; juice of orange", {"each": 86, "small": 86, "medium": 86, "large": 86})
r(171688, "red delicious apple; pink lady apple; tart apple; sweet apple; braeburn apple; mcintosh apple; cortland apple; golden apple; envy apple; ambrosia apple; jonagold apple; baking apple; apple; granny smith apple; gala apple; honeycrisp apple; red apple; green apple; fuji apple; cooking apple; golden delicious apple; bramley apple", {"each": 182, "small": 149, "medium": 182, "large": 223})
r(171695, "applesauce; unsweetened applesauce; apple sauce; unsweetened apple sauce")
r(173944, "banana; brown banana; ripe banana; overripe banana; mashed banana; frozen banana", {"each": 118, "small": 101, "medium": 118, "large": 136})
r(171711, "marionberries; marionberry; =mixed fresh berry; =triple berry blend; =berry; =berries; =fresh berry; =frozen mixed berries; =frozen berry; =frozen mixed berry; =frozen berry mix; =berry mix; huckleberry; blueberry; blueberries; frozen blueberries; fresh blueberries; wild blueberries; mixed berries; mixed berry")
r(167762, "strawberry; strawberries; fresh strawberries; frozen strawberries", {"each": 12, "small": 7, "medium": 12, "large": 18})
r(167755, "raspberry; raspberries; fresh raspberries; frozen raspberries", {"each": 1.9})
r(173946, "blackberry; blackberries")
r(171722, "cranberry; cranberries; fresh cranberries; frozen cranberries")
r(171723, "dried cranberry; dried cranberries; craisin", new=("Cranberries, dried, sweetened", FRUIT, "1/4 cup", 40))
r(168165, "raisin; golden raisin; sultana; currant; dried currant; dark raisin")
r(168191, "=dried jujube; =red date; =chinese red date; =dried red date; =chinese date; =jujube; date; medjool date; pitted date; pitted medjool date; dried date", {"each": 24}, cup=147, also={"cup": "chopped deglet noor dates, fdc 171726"})
r(173941, "dried apricot", {"each": 3.5})
r(168162, "prune; pitted prune", {"each": 9.5})
r(169928, "peach; fresh peach; ripe peach; yellow peach", {"each": 150, "small": 130, "medium": 150, "large": 175})
r(169118, "anjou pear; asian pear; green bartlett pear; =nashi pear; ripe pear; red pear; comice pear; green anjou pear; pear; bosc pear; bartlett pear", {"each": 178, "small": 148, "medium": 178, "large": 230})
r(169124, "pineapple; fresh pineapple; pineapple chunk; whole pineapple; pineapple tidbit; frozen pineapple; frozen pineapple chunk",
  {"each": 905, "medium": 905, "small": 905, "large": 905, "slice": 84, "ring": 84})
r(169126, "canned pineapple; crushed pineapple; pineapple in juice; can pineapple; canned crushed pineapple; canned pineapple chunk; tinned pineapple", {"slice": 47, "ring": 47})
r(168187, "pineapple juice; unsweetened pineapple juice")
r(169910, "mango; ripe mango; mango chunk; frozen mango; frozen mango chunk", {"each": 336, "medium": 336, "large": 336, "small": 336})
r(171705, "avocado; ripe avocado; hass avocado", {"each": 201, "small": 201, "medium": 201, "large": 201})
r(174683, "grape; seedless grape; red grape; green grape; red seedless grape", {"each": 4.9})
r(171719, "cherry; cherries; fresh cherries; sweet cherries; pitted cherries; frozen cherries; dark sweet cherries", {"each": 8.2})
r(169134, "pomegranate aril; pomegranate seed")
r(173021, "fig; fresh fig", {"each": 50, "small": 40, "medium": 50, "large": 64})
r(167765, "watermelon")
r(168153, "kiwi; kiwifruit", {"each": 69})
r(167758, "rhubarb", {"stalk": 51, "each": 51}, new=("Rhubarb, raw", FRUIT, "1 cup, diced", 122))
r(170577, "sweetened coconut; sweetened shredded coconut; shredded sweetened coconut; coconut; coconut flake; shredded coconut; flaked coconut; sweetened flaked coconut; toasted coconut; "
          "sweetened coconut flake", new=("Coconut, dried, sweetened", SWEET, "1/4 cup", 21.25))
r(170170, "unsweetened coconut; unsweetened shredded coconut; desiccated coconut; unsweetened coconut flake; unsweetened flaked coconut; dried coconut", cup=93,
  also={"cup": "shredded sweetened coconut, fdc 168586"}, new=("Coconut, dried, unsweetened", NUT, "1 oz", 28.35))
r(167771, "apple juice; apple cider; unsweetened apple juice")
r(170458, "tomato juice")
r(171903, "cranberry juice; cranberry juice cocktail")

# ------------------------------------------------------------------ Grains, pasta and bread
r(168877, "extra long grain rice; medium grain rice; medium grain white rice; calrose rice; easy cook rice; extra long grain white basmati rice; white long grain rice; long grain basmati rice; white basmati rice; white jasmine rice; parboiled rice; =converted rice; basmati white rice; thai jasmine rice; rice; white rice; long grain rice; long grain white rice; jasmine rice; basmati rice; dry rice; uncooked rice; uncooked white rice; uncooked long grain white rice; basmati",
  new=("Dry rice, white, long-grain", GRAIN, "1/4 cup", 46.25))
r(168881, "japanese short grain rice; japanese short grain white rice; japanese rice; bomba rice; paella rice; uncooked japanese short grain rice; vialone nano rice; pudding rice; korean rice; arborio rice; short grain rice; sushi rice; risotto rice; carnaroli rice; short grain white rice", new=("Dry rice, white, short-grain", GRAIN, "1/4 cup", 50))
r(169703, "=red rice; =black rice; =forbidden rice; whole grain rice; =wild rice blend; brown rice blend; sprouted brown rice; brown rice; long grain brown rice; brown basmati rice; short grain brown rice; uncooked brown rice; brown jasmine rice", new=("Dry rice, brown", GRAIN, "1/4 cup", 46.25))
r(169709, "instant rice; minute rice; instant white rice", new=("Dry rice, instant", GRAIN, "1/4 cup", 23.75))
r(169726, "wild rice; uncooked wild rice", new=("Dry wild rice", GRAIN, "1/4 cup", 40))
r(168878, "steamed white rice; microwave rice; ready rice; =cooked medium grain rice; pre cooked rice; cooked medium grain white rice; cooked white jasmine rice; day old rice; cooked long grain white rice; hot cooked rice; cooked short grain rice; cooked cold jasmine rice; cold cooked rice; microwavable rice; cooked sushi rice; cooked rice; cooked white rice; leftover rice; steamed rice; cooked jasmine rice; cooked long grain rice; cooked basmati rice")
r(169704, "steamed brown rice; cooked instant brown rice; cooked brown basmati rice; hot cooked brown rice; cooked brown rice")
r(169736, "=noodle; =pasta noodle; elbow macaroni pasta; macaroni pasta; angel hair pasta; pasta choice; spaghetti noodle; star pasta; pastina; pastina pasta; manicotti; manicotti shell; bucatini pasta; mafaldine; tube pasta; thin spaghetti; spaghettini; strozzapreti; lumache; conchiglie; durum wheat pasta; durum wheat macaroni pasta; ditali; anelli; radiatore; tortiglioni; paccheri; cascatelli; penne rigate; mezze rigatoni; pasta tube; oven ready lasagna; lasagna; lasagna pasta; =dried noodle; linguini; fregola; alphabet pasta; dried manicotti pasta tube; fettuccini; egg pasta; medium pasta shell; large pasta shell; mini farfalle; bowtie pasta; trenette; casarecce; short cut pasta; acini de pepe; acini de pepe pasta; stelline; cavatelli; mafalda; pasta; spaghetti; penne; penne pasta; linguine; fettuccine; macaroni; elbow macaroni; rotini; rigatoni; orzo; orzo pasta; fusilli; farfalle; bow tie pasta; lasagna noodle; "
          "shell pasta; pasta shell; jumbo shell; bucatini; ditalini; elbow pasta; lasagne sheet; cavatappi; ziti; tagliatelle; short pasta; dried pasta; "
          "lasagna sheet; uncooked pasta; angel hair; vermicelli; jumbo pasta shell; fettuccine pasta; fettucine; dry pasta; medium shell; small shell; gemelli; campanelle; orecchiette; "
          "pappardelle; no boil lasagna noodle; oven ready lasagna noodle; macaroni noodle; elbow noodle",
  {"sheet": 19}, new=("Dry pasta", GRAIN, "2 oz", 57), cup=122, also={"cup": "elbows", "sheet": "no USDA portion: 1 lb holds about 24 sheets"})
r(169738, "whole wheat elbow pasta; whole wheat elbow macaroni; =whole wheat couscous; =whole wheat pearl couscous; wholewheat spaghetti; wholewheat pasta; wholemeal pasta; whole wheat noodle; whole grain penne; whole wheat lasagna noodle; whole wheat shell pasta; whole grain rotini; whole grain elbow macaroni; dried whole grain penne pasta; whole grain penne pasta; whole wheat angel hair pasta; whole wheat rigatoni; whole wheat farfalle; whole wheat bow tie pasta; whole wheat pasta shell; whole wheat orzo pasta; wholewheat penne; =wholewheat couscous; whole grain linguine; whole wheat pasta; whole wheat spaghetti; whole wheat orzo; whole wheat penne; whole grain pasta; whole wheat rotini; whole wheat linguine; whole wheat elbow macaroni; "
          "whole wheat fettuccine; whole wheat macaroni; whole grain spaghetti; whole wheat penne pasta; whole wheat fusilli; "
          "whole wheat rotini pasta; whole grain orzo; whole wheat egg noodle", new=("Dry pasta, whole-wheat", GRAIN, "2 oz", 57), cup=122, also={"cup": "elbows"})
r(169737, "cooked pasta; cooked spaghetti; cooked macaroni; cooked penne")
r(169731, "=chow mein noodle; =lo mein noodle; dried egg noodle; chinese egg noodle; medium egg noodle; =chinese noodle; thin egg noodle; egg noodle; wide egg noodle; dry egg noodle; extra wide egg noodle", new=("Dry egg noodles", GRAIN, "2 oz", 57))
r(169742, "pho noodle; dried pho noodle; rice vermicelli noodle; vermicelli rice noodle; thin rice noodle; wide rice noodle; brown rice noodle; dry rice noodle; maifun; =glass noodle; =bean thread noodle; =cellophane noodle; =sweet potato noodle; dried flat rice noodle; =mung bean noodle; rice noodle vermicelli; rice noodle; rice vermicelli; flat rice noodle; rice stick noodle; pad thai noodle; rice stick; dried rice noodle", new=("Dry rice noodles", GRAIN, "2 oz", 57))
r(168906, "=somen noodle; =somen; dried udon noodle; dried soba noodle; soba noodle; soba; udon noodle; udon", new=("Dry soba noodles", GRAIN, "2 oz", 57))
r(171177, "dried ramen noodle; ramen noodle nest; ramen; ramen noodle; instant ramen noodle; instant ramen; instant noodle", {"package": 81, "each": 81})
r(169699, "couscous; pearl couscous; israeli couscous; dry couscous", new=("Dry couscous", GRAIN, "1/4 cup", 43.25))
r(168874, "mixed quinoa; rainbow quinoa; black quinoa; golden quinoa; quinoa; white quinoa; red quinoa; tri color quinoa; uncooked quinoa; dry quinoa; tricolor quinoa", new=("Dry quinoa", GRAIN, "1/4 cup", 42.5))
r(168917, "cooked quinoa")
r(170284, "pot barley; quick barley; quick cooking barley; barley; pearl barley; pearled barley", new=("Dry barley, pearled", GRAIN, "1/4 cup", 50))
r(170688, "fine bulgur; coarse bulgur; =freekeh; bulgur wheat dry; bulgur; bulgur wheat; cracked wheat", new=("Dry bulgur", GRAIN, "1/4 cup", 35))
r(173904, "quaker oat; whole grain oat; scottish oat; flaked oat; whole rolled oat; certified gluten free oat; certified gluten free rolled oat; dry oat; pinhead oat; =old fashioned oatmeal; instant oatmeal; fine oatmeal; gluten free quick oat; gluten free old fashioned oat; gluten free oatmeal; oat; rolled oat; old fashioned oat; quick oat; old fashioned rolled oat; oatmeal; quick cooking oat; porridge oat; steel cut oat; regular rolled oat; "
          "jumbo oat; instant oat; gluten free rolled oat; gluten free oat", new=("Dry oats", GRAIN, "1/2 cup", 40.5))
r(168872, "oat bran", new=("Oat bran, dry", GRAIN, "1/4 cup", 23.5))
r(168892, "wheat germ", new=("Wheat germ", GRAIN, "2 tbsp", 14.4))
r(174924, "soft bread; stale bread; day old bread; fresh breadcrumb; fresh bread crumb; soft breadcrumb; soft bread crumb; white breadcrumb; fresh white breadcrumb; thick sliced bread; hearty white bread; white loaf; =potato bread; =milk bread; day old white bread; toast; bread cube; =sandwich thin; white bread cube; bread; white bread; sandwich bread; bread slice; white sandwich bread; texas toast; soft white bread", {"slice": 29, "each": 29})
r(172688, "multigrain bread; =multi grain bread; =seeded bread; =wheat bread; =sprouted bread; whole grain toast; =light multigrain bread; whole meal bread; =ezekiel bread; wholegrain bread; granary bread; whole wheat bread; whole grain bread; wholemeal bread; whole wheat sandwich bread; whole wheat toast", {"slice": 32, "each": 32})
r(172684, "rye bread", {"slice": 32, "each": 32})
r(172675, "sourdough loaf; crusty loaf; crusty french bread; country loaf; rustic bread; italian loaf; baguette slice; =focaccia; day old country bread; sourdough bread slice; crostini; batard; day old french bread; crusty bread loaf; loaf french bread; french loaf; french bread; baguette; sourdough bread; italian bread; crusty bread; sourdough; ciabatta; ciabatta bread; country bread; french baguette; ciabatta loaf", {"slice": 59, "loaf": 470, "baguette": 324}, cup=35, also={"loaf": "FNDDS 2707610", "baguette": "one of 22 inches, FNDDS 2707728", "slice": "a medium slice, toasted, fdc 174911", "cup": "cubes of white bread, fdc 174924"}, new=("Bread, French or sourdough", GRAIN, "1 oz", 28.35))
r(172796, "brioche hamburger bun; sesame seed bun; split top hot dog bun; whole hamburger bun; sesame bun; potato bun; =whole wheat hamburger bun; =whole wheat bun; soft bun; frankfurter roll; brioche hot dog bun; hamburger bun; burger bun; hot dog bun; bun; brioche bun; slider bun; brioche burger bun; hot dog roll; hamburger roll", {"each": 44})
r(172793, "=ciabatta roll; =ciabatta bun; =roll; frozen dinner roll; raw dinner roll; frozen raw dinner roll; hawaiian dinner roll; hawaiian sweet roll; =bread roll; potato dinner roll; =rhodes roll; king hawaiian roll; soft roll; dinner roll; potato roll; slider roll; sweet dinner potato roll; hawaiian roll", {"each": 28}, new=("Dinner roll", GRAIN, "1 roll", 28))
r(173242, "=wrap; taco size flour tortilla; soft taco tortilla; fajita size flour tortilla; soft flour tortilla; street taco flour tortilla; =flour corn tortilla; gordita flour tortilla; fajita size tortilla; soft taco shell; small tortilla; soft tortilla; =taco size tortilla; =plain wrap; large tortilla wrap; flour tortilla; tortilla; tortilla wrap; burrito size flour tortilla; burrito sized flour tortilla", {"each": 49, "large": 72, "medium": 32, "small": 32})
r(174081, "whole wheat flour tortilla; wholemeal tortilla; wholewheat tortilla; =low carb tortilla; =low carb whole wheat tortilla; wholemeal wrap; =whole wheat pita wrap; whole wheat tortilla; whole wheat wrap; whole grain tortilla", {"each": 41}, new=("Tortilla, whole-wheat", GRAIN, "1 tortilla", 41))
r(173241, "soft corn tortilla; mini corn tortilla; street corn tortilla; corn tortilla; white corn tortilla; yellow corn tortilla; street taco tortilla", {"each": 26, "small": 26, "medium": 26})
r(174915, "greek pita; pita wedge; pita; pita bread; pita pocket; pita round", {"each": 60, "large": 60, "small": 28})
r(171845, "=flatbread; garlic naan; mini naan; =garlic naan bread; naan flatbread; naan; naan bread", {"each": 90})
r(175063, "english muffin", {"each": 57})
r(172752, "garlic crouton; plain crouton; crouton; seasoned crouton", new=("Croutons, seasoned", GRAIN, "1/4 cup", 10))
r(167558, "corn tortilla chip; tortilla strip; restaurant style tortilla chip; =nacho chip; dorito; frito; blue corn tortilla chip; tortilla chip crumb; tortilla chip; corn chip")
r(172746, "soda cracker; saltine cracker crumb; =cracker; saltine; saltine cracker; oyster cracker", {"each": 3})
r(174982, "ritz cracker crumb; butter cracker crumb; =club cracker; round butter cracker; ritz cracker; butter cracker; ritz", {"each": 3.2})
r(174648, "corn flake; corn flakes cereal; cornflake")
r(173887, "rice krispies; crisp rice cereal; rice krispies cereal; crispy rice cereal")
r(169701, "hominy; canned hominy; white hominy", new=("Hominy, canned", GRAIN, "1/2 cup", 82.5))

# ------------------------------------------------------------------ Beans, nuts and seeds
r(175188, "canned whole black bean; black bean; canned black bean; can black bean", {"can": 266}, new=("Black beans, canned", NUT, "1/2 cup", 120), also={"can": "drained kidney beans, fdc 174285"}, drained=0.61)
r(174285, "kidney bean; red kidney bean; canned kidney bean; dark red kidney bean; can kidney bean; red bean; light red kidney bean", {"can": 266},
  new=("Kidney beans, canned, drained", NUT, "1/2 cup", 79), cup=158, also={"cup": "drained and rinsed, fdc 175243"}, drained=0.61)
r(174286, "canned chili bean; seasoned pinto bean; canned red chili bean; pinto bean; canned pinto bean; can pinto bean; chili bean", {"can": 277}, new=("Pinto beans, canned, drained", NUT, "1/2 cup", 84.5), cup=169, also={"cup": "drained and rinsed, fdc 173797"}, drained=0.627)
r(175204, "cannelini bean; canned cannelini bean; white cannellini bean; white cannelini bean; canned butter bean; =lima bean; =baby lima bean; canned great northern bean; canned navy bean; =gigante bean; =borlotti bean; =flageolet bean; haricot bean; =cannellini; large white bean; white bean; cannellini bean; great northern bean; navy bean; butter bean; canned white bean; canned cannellini bean; white kidney bean", {"can": 266},
  new=("White beans, canned", NUT, "1/2 cup", 131), also={"can": "drained kidney beans, fdc 174285"}, drained=0.61)
r(173800, "chickpea; garbanzo bean; canned chickpea; garbanzo; can chickpea; canned garbanzo bean", {"can": 253}, new=("Chickpeas, canned, drained", NUT, "1/2 cup", 76), cup=152,
  also={"cup": "drained and rinsed, fdc 173801"}, drained=0.565)
r(173734, "dried black bean; dry black bean", new=("Dry black beans", NUT, "1/4 cup", 48.5))
r(173744, "dried kidney bean; dry kidney bean; dried red bean", new=("Dry kidney beans", NUT, "1/4 cup", 46))
r(173745, "dried navy bean; dry navy bean; dried white bean; dried cannellini bean; dried great northern bean", new=("Dry navy beans", NUT, "1/4 cup", 52))
r(173756, "dried chickpea; dry chickpea; dried garbanzo bean", new=("Dry chickpeas", NUT, "1/4 cup", 50))
r(172420, "split lentil; french lentil dry; green brown lentil; =chana lentil; =chana dal; =toor dal; whole masoor; uncooked lentil; split green lentil; lentil; brown lentil; green lentil; french lentil; dry lentil; dried lentil; black lentil; puy lentil; french green lentil; dried green lentil", new=("Dry lentils", NUT, "1/4 cup", 48))
r(174284, "red lentil; split red lentil; masoor dal; dried red lentil; pink lentil", new=("Dry red lentils", NUT, "1/4 cup", 48))
r(172421, "steamed lentil; cooked green lentil; cooked brown lentil; precooked lentil; tinned lentil; canned brown lentil; cooked french lentil; ready cooked lentil; cooked lentil; canned lentil")
r(172428, "split pea; green split pea; dried split pea; yellow split pea", new=("Dry split peas", NUT, "1/4 cup", 49))
r(172438, "refried bean; canned refried bean; refried black bean", {"can": 454}, also={"can": "the usual 16 oz"})
r(175182, "baked bean")
r(174289, "hummus")
r(168410, "edamame bean; frozen shelled edamame bean; frozen edamame bean; shelled edamame bean; edamame; shelled edamame; frozen shelled edamame; frozen edamame", {"package": 432}, new=("Edamame, frozen", NUT, "1/2 cup", 59))
r(174266, "natural creamy peanut butter; salted peanut butter; smooth natural peanut butter; natural smooth peanut butter; unsweetened peanut butter; peanut butter; creamy peanut butter; smooth peanut butter; crunchy peanut butter; natural peanut butter; chunky peanut butter", cup=258, also={"cup": "fdc 172470"})
r(168588, "=nut butter; =cashew butter; creamy almond butter; =pecan butter; almond butter; natural almond butter", new=("Almond butter", NUT, "1 tbsp", 16))
r(172430, "peanut; roasted peanut; dry roasted peanut; unsalted peanut; raw peanut; salted peanut; unsalted roasted peanut; unsalted dry roasted peanut", new=("Peanuts, unsalted", NUT, "1 oz", 28.35))
r(170567, "almond powder; almond piece; =marcona almond; superfine almond flour; super fine almond flour; fine almond flour; fine blanched almond flour; blanched finely ground almond flour; unblanched almond; blanched slivered almond; roughly chopped almond; almond; sliced almond; slivered almond; whole almond; almond flour; almond meal; ground almond; blanched almond; blanched almond flour; flaked almond; toasted almond; raw almond; "
          "toasted sliced almond; toasted slivered almond", {"each": 1.2})
r(170187, "california walnut; =nut; =chopped nut; =mixed nut; =nut choice; walnut; walnut half; walnut piece; chopped walnut; toasted walnut; black walnut", {"each": 4}, also={"each": "7 nuts shelled = 28 g"})
r(170182, "pecan; pecan half; pecan halves; chopped pecan; toasted pecan; pecan piece", {"each": 1.5, "half": 1.5}, also={"each": "19 halves an ounce", "half": "19 halves an ounce"})
r(170162, "cashew; raw cashew; roasted cashew; cashew nut; unsalted cashew; whole cashew", cup=137, also={"cup": "dry roasted, fdc 169421"}, new=("Cashews, unsalted", NUT, "1 oz", 28.35))
r(170184, "pistachio; shelled pistachio; unsalted pistachio; roasted pistachio", {"each": 0.7}, new=("Pistachios, unsalted", NUT, "1 oz", 28.35))
r(170591, "pine nut; toasted pine nut; pignoli", new=("Pine nuts", NUT, "1 tbsp", 8.4))
r(170581, "blanched hazelnut; roasted hazelnut; hazelnut; toasted hazelnut", {"each": 1.4}, new=("Hazelnuts", NUT, "1 oz", 28.35))
r(170178, "macadamia; macadamia nut")
r(170150, "black white sesame seed; toasted white sesame seed; mixed sesame seed; =nigella seed; roasted sesame seed; sesame seed; toasted sesame seed; white sesame seed; black sesame seed; ~everything bagel seasoning; ~furikake", new=("Sesame seeds", NUT, "1 tbsp", 9), trace=True)
r(170562, "sunflower seed; sunflower kernel; raw sunflower seed; shelled sunflower seed", new=("Sunflower seeds, unsalted", NUT, "1/4 cup", 35))
r(170556, "roasted pepita; roasted pumpkin seed; raw pepita; shelled pumpkin seed; green pumpkin seed; pumpkin seed; pepita; raw pumpkin seed; toasted pepita", new=("Pumpkin seeds, unsalted", NUT, "1/4 cup", 32.25))
r(170554, "chia seed; chia", cup=192, also={"cup": "16 tbsp of 12 g, the list's own serving"})
r(169414, "ground flax seed meal; golden flaxseed meal; milled flaxseed; linseed; ground flaxseed meal; flaxseed; ground flaxseed; flax meal; ground flax; flaxseed meal; flax seed; ground flax seed; flax")
r(170148, "hemp seed; hemp heart; hulled hemp seed", new=("Hemp seeds", NUT, "3 tbsp", 30))

# ------------------------------------------------------------------ Meat and poultry, raw
r(171077, "free range chicken breast; chicken breast meat; chicken breast piece; skinless chicken; =chicken meat; raw chicken; chicken breast strip; chicken breast; boneless chicken breast; skinless chicken breast; chicken breast fillet; chicken tender; chicken tenderloin; chicken breast tender; chicken breast half; "
          "chicken; chicken fillet; chicken strip; chicken cutlet; chicken breast cutlet; chicken breast tenderloin; diced chicken", {"each": 272, "breast": 272, "half": 136, "small": 272, "medium": 272, "large": 272},
  new=("Raw chicken breast, skinless", MEAT, "4 oz", 113), also={"half": "half a breast, fdc 171509: 118 g"}, bone=0.65, skin=171474)
r(173627, "boneless skinless thigh; thigh meat; chicken thigh meat; chicken thigh; boneless chicken thigh; skinless chicken thigh; chicken thigh fillet; boneless skinless chicken thigh", {"each": 149, "thigh": 149},
  new=("Raw chicken thigh, skinless", MEAT, "4 oz", 113), bone=0.57, skin=172385)
r(172373, "chicken drumstick; chicken leg; drumstick; chicken drum", {"each": 111, "large": 111, "small": 111, "medium": 111}, new=("Raw chicken drumstick, with skin", MEAT, "4 oz", 113), also={"each": "fdc 172378, bone removed", "large": "fdc 172378, bone removed", "small": "fdc 172378, bone removed", "medium": "fdc 172378, bone removed"}, bone=0.67, bones=True)
r(172390, "chicken wing; chicken wingette; party wing; chicken wing flat", {"each": 66}, new=("Raw chicken wing, with skin", MEAT, "4 oz", 113), also={"each": "USDA's 107 g wing without its 38% of bone"}, bone=0.62, bones=True)
r(171447, "whole roaster chicken; roaster chicken; cut up chicken; whole fryer chicken; fryer chicken; whole cut up chicken; whole broiler chicken; spatchcocked chicken; mixed chicken piece; whole chicken; chicken piece; roasting chicken; chicken part", {"each": 920}, new=("Raw whole chicken, meat and skin", MEAT, "4 oz", 113), also={"each": "2 times USDA's half chicken, bone removed"}, bone=0.68, bones=True)
r(171116, "ground chicken breast; ground chicken meat; ground chicken thigh; lean ground chicken; ground chicken; chicken mince; minced chicken", new=("Raw ground chicken", MEAT, "4 oz", 113))
r(171477, "rotisserie chicken meat; chicken cooked; cooked diced chicken; cooked chicken meat; cooked cubed chicken; =cooked chicken thigh; precooked chicken; =canned chicken; roasted chicken; cooked shredded chicken breast; =grilled chicken strip; shredded chicken breast; cooked shredded chicken; pulled chicken; shredded rotisserie; cooked chicken; rotisserie chicken; cooked chicken breast; shredded cooked chicken; leftover chicken; grilled chicken; shredded rotisserie chicken; shredded chicken; "
          "grilled chicken breast; roast chicken", {"each": 172, "breast": 172})
r(172850, "ground turkey meat; extra lean ground turkey; ground turkey thigh; 93 lean ground turkey; 99 lean ground turkey; ground turkey; lean ground turkey; turkey mince; minced turkey; ground turkey breast", new=("Raw ground turkey, 93% lean", MEAT, "4 oz", 113))
r(174515, "boneless skinless turkey breast; turkey breast; boneless turkey breast; turkey tenderloin; turkey cutlet; turkey breast tenderloin; turkey breast cutlet", {}, new=("Raw turkey breast", MEAT, "4 oz", 113), bone=0.78)
r(171496, "cooked turkey breast; roasted turkey breast; shredded cooked turkey breast; leftover turkey breast; shredded cooked turkey; chopped cooked turkey; cubed cooked turkey; diced cooked turkey; cooked turkey; leftover turkey; roast turkey")
r(171796, "=ground pork beef; =ground pork beef blend; =ground beef pork; =ground beef pork blend; =ground beef pork mix; =meatloaf mix; ground round; ground meat choice; 85 lean ground beef; 85 15 ground beef; lean minced meat; minced meat; =beef patty; =hamburger patty; ground meat beef; ground beef; beef mince; minced beef; hamburger; mince; hamburger meat; ground chuck; ground meat", new=("Raw ground beef, 85% lean", MEAT, "4 oz", 113))
r(174036, "80/20 ground beef; 80 ground beef; 80 lean ground beef; 80 20 ground beef; 80 20 ground chuck", new=("Raw ground beef, 80% lean", MEAT, "4 oz", 113))
r(174030, "95% lean ground beef; ground beef lean; 96 lean ground beef; ground beef lean 90; extra lean minced beef; extra lean beef mince; 93 7 ground beef; 90 10 ground beef; =ground venison; lean minced beef; lean ground beef; 90 lean ground beef; ground sirloin; extra lean ground beef; 93 lean ground beef; 95 lean ground beef; 90 ground beef; lean beef mince",
  new=("Raw ground beef, 90% lean", MEAT, "4 oz", 113))
r(171206, "=beef; chuck beef; beef cube; beef cut into cube; chuck stew meat; boneless beef chuck; cubed beef; stewing meat; beef stew meat; stewing beef; beef chuck; stew meat; stew beef; beef stewing meat; beef chunk; braising steak; stewing steak; diced beef; beef chuck stew meat",
  new=("Raw beef, chuck for stew", MEAT, "4 oz", 113))
r(169493, "lean chuck roast; chuck steak; beef chuck steak; blade steak; boneless chuck; chuck; blade roast; chuck pot roast; chuck roast; beef chuck roast; pot roast; beef roast; boneless beef chuck roast; beef pot roast; boneless chuck roast", new=("Raw beef, chuck roast", MEAT, "4 oz", 113))
r(169563, "thinly sliced flank steak; flank; beef skirt steak; flank steak; skirt steak; beef flank steak; hanger steak; flat iron steak; bavette steak; beef flank", {}, new=("Raw beef, flank steak", MEAT, "4 oz", 113))
r(168726, "=rump steak; =beef rump steak; =economical steak; =steak; sirloin beef; beef sirloin tip; =beef cube steak; =cube steak; =cubed steak; stir fry beef; beef strip; sirloin tip; sirloin steak tip; beef stir fry strip; =shaved steak; =beef tip; =minute steak; =fajita meat; =beef tri tip roast; =tri tip roast; =tri tip; =carne asada; sirloin steak; top sirloin; sirloin; top sirloin steak; beef sirloin; beef steak; sirloin tip steak; beef sirloin steak; beef top sirloin steak", {},
  new=("Raw beef, sirloin steak", MEAT, "4 oz", 113))
r(173402, "ribeye steak; rib eye steak; ribeye; rib eye; ribeye steak; beef ribeye; steak ribeye", {"each": 326}, new=("Raw beef, ribeye steak", MEAT, "4 oz", 113))
r(171750, "strip steak; new york strip steak; ny strip steak; new york strip; new york steak", {"each": 267}, new=("Raw beef, strip steak", MEAT, "4 oz", 113))
r(173988, "beef tenderloin; filet mignon; tenderloin steak; beef filet; beef tenderloin steak; beef fillet", {"each": 170}, new=("Raw beef, tenderloin", MEAT, "4 oz", 113))
r(168664, "navel end brisket; brisket flat; brisket point; whole packer brisket; beef brisket flat; beef brisket; brisket", new=("Raw beef, brisket", MEAT, "4 oz", 113))
r(170826, "boneless beef chuck short rib; boneless beef short rib; boneless short rib", new=("Raw beef, short ribs, boneless", MEAT, "4 oz", 113))
r(173982, "beef top round steak; beef round steak; beef top round; top round; beef bottom round; beef round; eye round; beef eye round; eye round steak; silverside; round roast; top round roast; london broil; bottom round roast; top round steak; round steak; rump roast; eye of round roast; topside beef", new=("Raw beef, round roast", MEAT, "4 oz", 113))
r(168372, "ground pork; pork mince; minced pork; lean ground pork", new=("Raw ground pork, 84% lean", MEAT, "4 oz", 113))
r(168286, "=pork; pork loin steak; center cut loin pork chop; center cut pork loin; pork loin chop boneless; pork steak; pork loin fillet; center loin pork chop; =pork meat; =pork cube; pork chop; boneless pork chop; pork loin chop; boneless pork loin chop; bone in pork chop; center cut pork chop; pork loin; pork loin roast; boneless pork loin; boneless pork loin roast; pork cutlet",
  {"each": 170, "chop": 170}, new=("Raw pork loin chop", MEAT, "4 oz", 113), bone=0.75)
r(168312, "pork tenderloin; pork fillet", {"each": 505}, new=("Raw pork tenderloin", MEAT, "4 oz", 113))
r(167843, "boneless pork roast shoulder; pork roast; pork shoulder butt; boneless pork butt; pork shoulder meat; bone in pork butt; pork butt roast; pork collar; pork stew meat; =country style rib; =country style pork rib; =boneless country style pork rib; pork shoulder; pork butt; boston butt; pork shoulder roast; boneless pork shoulder; pork shoulder steak; bone in pork shoulder", new=("Raw pork shoulder", MEAT, "4 oz", 113), bone=0.75)
r(167853, "rack rib; st louis style rib; st louis sparerib; spare rib; pork spare rib; pork baby back rib; loin back rib; sparerib; pork sparerib; baby back rib; pork rib; back rib; rack baby back rib; st louis rib", new=("Raw pork ribs", MEAT, "4 oz", 113), bone=0.7, bones=True)
r(167812, "skinless pork belly; pork belly slice; pork belly strip; pork belly", new=("Raw pork belly", MEAT, "4 oz", 113))
r(167914, "=pancetta; crispy bacon; cooked crispy bacon; uncured bacon; hickory smoked bacon; =smoked lardon; bacon slab; slab bacon; crispy cooked bacon; =guanciale; =smoked pancetta; peppered bacon; bacon crumble; crumbled bacon; bacon; thick cut bacon; streaky bacon; center cut bacon; bacon slice; smoked bacon; bacon strip; applewood smoked bacon; thick bacon; cooked bacon; bacon rasher; bacon bit; "
          "rindless bacon; smoked streaky bacon; bacon lardon; lardon", {"each": 8, "slice": 8, "strip": 8, "rasher": 8, "package": 128}, cup=112, cooked=0.29,
  also={"each": "8.1 g a slice", "slice": "8.1 g a slice", "strip": "8.1 g a slice", "rasher": "8.1 g a slice", "package": "16 slices", "cup": "chopped cooked bacon: 14 slices"})
r(174592, "turkey bacon", {"each": 16, "slice": 16, "strip": 16}, new=("Raw turkey bacon", MEAT, "1 slice", 16))
r(167869, "cooked canadian bacon; canadian bacon; back bacon", {"each": 28.5, "slice": 28.5}, new=("Canadian bacon", MEAT, "2 slices", 57))
r(167871, "cooked diced ham; diced cooked ham; chopped cooked ham; cooked cubed ham; leftover cooked ham; whole ham; spiral ham; cooked spiral ham; half ham; bone in ham; boneless ham; honey ham; smoked ham steak; cooked ham steak; spiral cut ham; fully cooked ham; spiral sliced ham; fully cooked spiral sliced ham; =gammon; baked ham; honey baked ham; cooked boneless ham; leftover baked ham; =ham roast; ham; cooked ham; diced ham; ham steak; smoked ham; cubed ham; leftover ham", cup=140, also={"cup": "USDA's cup of this food"}, bone=0.77)
r(173863, "cooked ham slice; =honey ham slice; virginia ham; deli honey ham; deli sliced ham; deli ham; sliced ham; black forest ham; ham slice", {"each": 13, "slice": 13})
r(172941, "deli sliced turkey; oven roasted turkey breast; smoked turkey breast; turkey lunch meat; roasted deli turkey; deli turkey; sliced turkey; smoked turkey; deli turkey breast; sliced deli turkey; turkey slice", {"slice": 28, "each": 28}, also={"slice": "1 oz, fdc 174572", "each": "1 oz, fdc 174572"})
r(171631, "=sausage; =breakfast sausage choice; spicy italian sausage; spicy sausage; hot sausage; hot pork sausage; =sausage choosing; bulk pork breakfast sausage; hot breakfast sausage; sausage choice; italian pork sausage; bulk sausage; hot bulk italian sausage; =bratwurst sausage; italian sausage link; spicy pork sausage; bulk breakfast sausage; pork italian sausage; =cumberland sausage; ground hot italian sausage; italian sausage; pork sausage; hot italian sausage; sweet italian sausage; mild italian sausage; bulk italian sausage; sausage link; sausage meat; ground sausage; "
          "ground italian sausage; bulk pork sausage; bratwurst; pork sausage meat; ground pork sausage", {"each": 101, "link": 101}, new=("Raw Italian sausage, pork", MEAT, "1 link", 101))
r(173859, "bulk mexican chorizo sausage; chourico; chouriço; mexican style chorizo; fresh chorizo; dry cured chorizo; =linguica; =portuguese linguica; =ground linguica; bulk chorizo; ground chorizo; =ground portuguese linguica; chorizo; mexican chorizo; spanish chorizo; chorizo sausage; pork chorizo", {"each": 60, "link": 60}, new=("Chorizo", MEAT, "1 link", 60))
r(174575, "pepperoni; pepperoni slice", {"slice": 2, "each": 2}, also={"slice": "14 slices an ounce", "each": "14 slices an ounce"})
r(174582, "salami; genoa salami; hard salami", {"slice": 9, "each": 9})
r(174614, "hot dog; frankfurter; beef hot dog", {"each": 48})
r(174370, "ground lamb meat; ground lamb; lamb mince; minced lamb", new=("Raw ground lamb", MEAT, "4 oz", 113))

# ------------------------------------------------------------------ Fish and seafood, raw
r(175167, "coho salmon; wild coho salmon; sockeye salmon; king salmon; boneless salmon; side salmon; whole salmon fillet; wild caught salmon; center cut salmon fillet; salmon side; wild salmon fillet; salmon portion; =sushi grade salmon; =arctic char; salmon; salmon fillet; salmon filet; skin on salmon fillet; atlantic salmon; wild salmon; salmon steak", {"each": 170, "fillet": 170}, new=("Raw salmon", FISH, "4 oz", 113),
  also={"each": "a 6 oz piece", "fillet": "a 6 oz piece"})
r(171955, "=firm fleshed fish; =firm fish; =white flesh fish; cod loin; firm white flesh fish; =fish fillet; =fish; pollock; =white fish cod; cod or halibut; =pangasius; =barramundi; =monkfish; =firm flesh fish; =hake; =basa; flaky white fish; flaky white fish fillet; cod; cod fillet; white fish; white fish fillet; pacific cod; firm white fish fillet; firm white fish; whitefish", {"each": 231, "fillet": 231}, new=("Raw cod", FISH, "4 oz", 113))
r(175176, "tilapia; tilapia fillet", {"each": 116, "fillet": 116}, new=("Raw tilapia", FISH, "1 fillet", 116))
r(174200, "halibut; halibut fillet", new=("Raw halibut", FISH, "4 oz", 113))
r(171964, "haddock; haddock fillet", {"each": 193, "fillet": 193}, new=("Raw haddock", FISH, "4 oz", 113))
r(174196, "sole; flounder; sole fillet; flounder fillet", {"each": 163, "fillet": 163}, new=("Raw flounder or sole", FISH, "4 oz", 113))
r(171959, "mahi mahi; mahi mahi fillet; mahi; mahimahi", {"each": 204, "fillet": 204}, new=("Raw mahi-mahi", FISH, "4 oz", 113))
r(173717, "trout; trout fillet; rainbow trout", {"each": 79, "fillet": 79}, new=("Raw trout", FISH, "1 fillet", 79))
r(175165, "catfish; catfish fillet", {"each": 159, "fillet": 159}, new=("Raw catfish", FISH, "4 oz", 113))
r(173698, "chilean sea bass; =branzino; =sea bream; snapper; red snapper; snapper fillet; red snapper fillet; rockfish; grouper; grouper fillet; sea bass; sea bass fillet", {"each": 218, "fillet": 218}, new=("Raw snapper", FISH, "4 oz", 113))
r(173703, "swordfish; swordfish steak", {"each": 136}, new=("Raw swordfish", FISH, "4 oz", 113))
r(175159, "tuna steak; ahi tuna; fresh tuna; yellowfin tuna; ahi tuna steak", new=("Raw tuna", FISH, "4 oz", 113))
r(173709, "albacore white tuna; albacore white tuna in water; white albacore tuna; white albacore tuna in water; light tuna in water; solid white albacore tuna; tuna fish; lean tuna; canned albacore tuna; solid white tuna; white tuna; chunk white tuna; tuna packed in water; water packed tuna; canned chunk tuna; albacore; tuna can; canned tuna in water; tuna; canned tuna; chunk light tuna; light tuna; tuna in water; can tuna; albacore tuna", {"can": 165})
r(173724, "canned salmon; can salmon", {"can": 242})
r(174210, "black tiger shrimp; tiger shrimp; frozen shrimp; jumbo raw shrimp; medium shrimp; extra large shrimp; colossal shrimp; =prawn meat; shrimp count; king prawns; gulf shrimp; wild shrimp; shell on shrimp; shrimp; prawn; large shrimp; jumbo shrimp; raw shrimp; king prawn; peeled shrimp; raw prawn; tiger prawn", {"each": 6, "large": 7, "medium": 6, "small": 5, "jumbo": 7}, new=("Raw shrimp", FISH, "4 oz", 113),
  also={"jumbo": "USDA's large, its biggest"})
r(174220, "dry sea scallop; dry scallop; scallop; sea scallop; bay scallop", {"each": 15, "large": 15, "small": 6}, new=("Raw scallops", FISH, "4 oz", 113),
  also={"each": "USDA: 2 large or 5 small are 30 g", "large": "USDA: 2 large or 5 small are 30 g", "small": "USDA: 2 large or 5 small are 30 g"})
r(174216, "mussel", {"each": 16}, new=("Raw mussels", FISH, "4 oz", 113))
r(174214, "~minced clam juice; ~chopped clam juice; ~canned clam juice; ~whole clam juice; clam; littleneck clam", {"each": 14.5, "small": 9, "large": 20}, new=("Raw clams", FISH, "4 oz", 113))
r(171966, "=crab; =jumbo lump crab; claw crab meat; fresh crab meat; blue crab meat; crab meat; crabmeat; lump crab meat; lump crabmeat; canned crab", {"can": 125}, new=("Crab, canned", FISH, "1/2 cup", 67.5))
r(174183, "anchovy paste; oil packed anchovy; anchovy fillet in oil; anchovy in olive oil; anchovy; anchovy fillet; anchovy filet; anchovies", {"each": 4, "fillet": 4}, new=("Anchovies, canned", FISH, "5 anchovies", 20), trace=True)
r(171985, "cold smoked salmon; hot smoked salmon; smoked salmon slice; smoked salmon; lox")

# ------------------------------------------------------------------ Broths, soups and drinks
r(172888, "reduced salt chicken stock; low salt chicken broth; low salt chicken stock; chicken broth low sodium; low sodium stock; =low sodium turkey broth; reduced sodium broth; fat free less sodium chicken broth; low sodium chicken bone broth; reduced salt stock; low sodium chicken broth; reduced sodium chicken broth; low sodium chicken stock; reduced sodium chicken stock; less sodium chicken broth; lower sodium chicken broth; "
          "low sodium broth; ", {"can": 411}, new=("Chicken broth, reduced sodium", PREP, "1 cup", 240),
  also={"can": "14.5 oz"})
r(174536, "=hot stock; =beef or chicken broth; =pork stock; =pork broth; =duck stock; =seafood stock; =fish stock; =fish broth; =shrimp stock; =low fodmap chicken stock; rotisserie chicken stock; chicken bone stock; hot broth; =lobster stock; =turkey bone broth; clear chicken stock; rich chicken stock; chicken broth; chicken stock; broth; stock; bone broth; chicken bone broth; turkey stock; turkey broth; hot chicken stock; hot chicken broth", {"can": 411, "carton": 946},
  new=("Chicken broth, regular", PREP, "1 cup", 249), also={"can": "14.5 oz", "carton": "32 fl oz"})
r(172889, "low sodium beef broth; reduced sodium beef broth; low sodium beef stock; less sodium beef broth; lower sodium beef broth; ", {"can": 407, "carton": 923},
  new=("Beef broth, reduced sodium", PREP, "1 cup", 219))
r(171538, "beef broth; beef stock; beef bone broth", {"can": 435, "carton": 960}, new=("Beef broth, regular", PREP, "1 cup", 240))
r(171583, "veg stock; veg broth; reduced salt vegetable stock; vegetable stock broth; =no chicken broth; mushroom stock; hot vegetable stock; hot vegetable broth; =vegan chicken broth; vegetable broth low sodium; vegetable broth; vegetable stock; veggie stock; veggie broth; low sodium vegetable broth; low sodium vegetable stock; reduced sodium vegetable broth; mushroom broth", {"can": 390, "carton": 926},
  new=("Vegetable broth", PREP, "1 cup", 221))
r(171563, "chinese chicken stock powder; chinese chicken powder; =vegetable bouillon cube; =vegetable stock cube; =beef bouillon cube; =beef bouillon; =beef stock cube; =vegetable bouillon; =vegetable bouillon powder; =mushroom bouillon powder; =vegetable stock powder; chinese style chicken bouillon powder; chinese chicken bouillon powder; =beef bouillon powder; =beef bouillon granule; chicken boullion; chicken stock powder; chicken powder; =vegetable bouillon granule; =veg stock cube; =oxo cube; =beef stock powder; chicken broth powder; =mushroom seasoning; chicken stock concentrate powder; chicken bouillon; bouillon cube; chicken bouillon cube; chicken stock cube; stock cube; bouillon; bouillon powder; chicken bouillon powder; "
          "chicken stock pot; ~better than bouillon; chicken bouillon granule; ~chicken base", {"each": 4.8, "cube": 4.8}, new=("Bouillon cube, chicken", COND, "1 cube", 4.8),
  cup=96, also={"cup": "1 teaspoon is 2 g, fdc 171562"})
r(171155, "cream of mushroom soup; condensed cream of mushroom soup; cream mushroom soup; condensed cream mushroom soup", {"can": 298}, new=("Soup, cream of mushroom, condensed", PREP, "1/2 cup", 126), also={"can": "10.5 oz"})
r(171146, "cream of chicken soup; condensed cream of chicken soup; cream chicken soup; condensed cream chicken soup", {"can": 305}, new=("Soup, cream of chicken, condensed", PREP, "1/2 cup", 126))
r(173647, "boiling hot water; ice cold water; very hot water; iced water; sparkling mineral water; mineral water; pasta cooking liquid; starchy pasta water; just boiled water; =rose water; =orange blossom water; =orange flower water; =rosewater; soaking water; distilled water; water ice; spring water; water; warm water; cold water; hot water; boiling water; ice water; pasta water; lukewarm water; ice; ice cube; tap water; tepid water; room temperature water; cool water; filtered water; "
          "reserved pasta water; crushed ice; pasta cooking water", cup=237, also={"cup": "8 fl oz"}, trace=True)
r(174837, "light white wine; light dry white wine; clear rice wine; michiu; dry sparkling wine; dry wine; chinese cooking wine; brut; chardonnay; sauvignon blanc; pinot grigio; pinot gris; riesling; shaoxing rice wine; shaoxing; shaoxing cooking wine; chinese rice wine; dry marsala; dry marsala wine; sparkling wine; dry vermouth wine; vermouth; dry white vermouth; dry sake; cooking sake; rose wine; shaohsing rice wine; =rice cooking wine; cava; chinese cooking rice wine; dry sherry wine; shao hsing wine; white wine; dry white wine; wine; rice wine; shaoxing wine; sake; dry sherry; sherry; prosecco; champagne; dry vermouth; shaohsing wine; chinese cooking wine")
r(173190, "cabernet sauvignon; pinot noir; merlot; burgundy wine; burgundy; dry red table wine; red table wine; full bodied red wine; spanish red wine; hearty red wine; bordeaux; zinfandel; shiraz; chianti; hearty red table wine; good red wine; light red wine; wine burgandy; wine burgundy; red wine; dry red wine")
r(174815, "spiced rum; light rum; coconut rum; silver tequila; reposado tequila; apple brandy; calvados; white tequila; gold tequila; rye whiskey; irish whiskey; scotch; bourbon whisky; spanish brandy; =ouzo; =pisco; mezcal; =kirsch; dry gin; london dry gin; gold rum; vodka; rum; whiskey; bourbon; brandy; tequila; gin; cognac; whisky; dark rum; white rum; blanco tequila; bourbon whiskey")
r(168746, "guinness; dark ale; amber ale; light beer; mexican beer; wheat beer; mexican lager; ale; guinness beer; guinness stout; ipa; pilsner; beer; lager; stout; pale ale; dark beer", {"can": 356, "bottle": 356, "each": 356}, also={"bottle": "USDA's can"})
r(171890, "strong black coffee; black coffee; cold coffee; hot strong coffee; cooled coffee; brewed espresso coffee; coffee; brewed coffee; strong coffee; hot coffee; cold brew coffee; strong brewed coffee; cold brew; hot brewed coffee")
r(171891, "espresso", {"shot": 30, "each": 30})
r(171893, "instant coffee crystal; instant espresso coffee powder; espresso coffee powder; coffee granule; coffee powder; instant coffee granules; espresso powder; instant coffee; instant espresso powder; instant coffee granule; instant espresso; instant coffee powder", new=("Coffee, instant, dry", BEV, "1 tsp", 1), trace=True)
r(174842, "plain sparkling water; plain seltzer; unflavored sparkling water; seltzer water; carbonated water; club soda; soda water; sparkling water; seltzer")
r(174846, "ginger ale")
r(174831, "coconut water")

# ------------------------------------------------------------------ More of what real recipes ask for
r(173033, "grapefruit; pink grapefruit", {"each": 256, "small": 200, "medium": 256, "large": 332}, also={"each": "2 times USDA's half", "small": "2 times USDA's half", "medium": "2 times USDA's half", "large": "2 times USDA's half"})
r(173039, "grapefruit juice; fresh grapefruit juice", {"each": 196}, new=("Grapefruit juice, fresh", BEV, "1/2 cup", 123.5))
r(169949, "cherry plum; black plum; plum; red plum", {"each": 66})
r(169914, "nectarine", {"each": 142, "small": 129, "medium": 142, "large": 156})
r(169130, "plantain; green plantain; ripe plantain", {"each": 270})
r(174665, "dried fig", {"each": 8.4}, new=("Figs, dried", FRUIT, "1 fig", 8.4))
r(167555, "hard pretzel; pretzel crisp; crushed pretzel; =pretzel snap; salted pretzel; pretzel piece; pretzel; mini pretzel; pretzel twist; pretzel stick; pretzel crumb", {"each": 6}, also={"each": "10 twists = 60 g"})
r(2708722, "gnocchi; potato gnocchi; shelf stable gnocchi; =cauliflower gnocchi; packaged gnocchi; =sweet potato gnocchi", new=("Gnocchi, potato", GRAIN, "1 cup", 170))
r(174946, "french vanilla cake mix; lemon cake mix; =strawberry cake mix; butter cake mix; =spice cake mix; =red velvet cake mix; =chocolate cake mix; =devils food cake mix; =gluten free cake mix; =gluten free yellow cake mix; =carrot cake mix; =confetti cake mix; =funfetti cake mix; packaged yellow cake mix; dry cake mix; yellow cake mix; box yellow cake mix; vanilla cake mix; white cake mix; cake mix", {"package": 524, "box": 524, "each": 524}, new=("Cake mix, yellow, dry", GRAIN, "1/12 package", 43.7),
  also={"each": "the package", "box": "the package"})
r(168784, "french vanilla pudding mix; =banana pudding mix; instant french vanilla pudding mix; =cheesecake pudding mix; =instant banana pudding mix; =instant cheesecake pudding mix; =butterscotch pudding mix; =lemon pudding mix; =instant lemon pudding mix; vanilla flavor instant pudding pie filling mix; vanilla flavor instant pudding pie filling; vanilla instant pudding pie filling; =instant butterscotch pudding mix; =pistachio pudding mix; =instant pistachio pudding mix; =white chocolate pudding mix; vanilla pudding; instant vanilla pudding; vanilla pudding mix; instant vanilla pudding mix; vanilla instant pudding mix; vanilla instant pudding", {"package": 99, "box": 99}, new=("Pudding mix, vanilla, instant, dry", SWEET, "1/4 package", 25),
  also={"box": "the package"})
r(168779, "chocolate pudding; instant chocolate pudding; chocolate pudding mix; instant chocolate pudding mix; chocolate instant pudding mix", {"package": 99, "box": 99}, new=("Pudding mix, chocolate, instant, dry", SWEET, "1/4 package", 25),
  also={"box": "the package"})
r(168458, "nori seaweed; nori seaweed sheet; ao nori; aonori; roasted seaweed; roasted seaweed sheet; =dulse; toasted nori sheet; roasted nori; =kelp powder; nori; nori sheet; seaweed; sushi nori", {"sheet": 2.6, "each": 2.6}, new=("Seaweed, nori (laver)", VEG, "1 sheet", 2.6), also={"sheet": "10 sheets = 26 g", "each": "10 sheets = 26 g"}, trace=True)
r(172704, "pound cake", {}, new=("Pound cake", SWEET, "1 piece", 49))
r(172694, "angel food cake", {"each": 340})
r(175290, "ground veal; veal mince", new=("Raw ground veal", MEAT, "4 oz", 113))
r(175303, "goat meat; goat", new=("Raw goat meat", MEAT, "4 oz", 113))
r(168570, "dried morita chili; morita chili; dry red chile; whole dry red chili; dried chile pepper; dried chili pepper; arbol chile; arbol chili; thai dried chili; dried hot chili; japones chile; dried red chile; dried chile; dried red chili; dried chili; dried red chilli; dried chilli; dry red chili; dry red chilli; chile de arbol; dried chile de arbol; dried red pepper", {"each": 0.5, "small": 0.5, "large": 0.5}, new=("Chili pepper, dried", COND, "1 pepper", 0.5), trace=True)
r(169396, "=ancho pepper; =dried ancho pepper; ancho chile; dried ancho chile; ancho chili; ~dried chipotle", {"each": 17}, new=("Ancho chile, dried", VEG, "1 pepper", 17))
r(168436, "=dried porcini mushroom; =dried porcini; =dried wood ear mushroom; =dried wild mushroom; =porcini powder; =dried mixed mushroom; dried shiitake mushroom; dried shiitake; dried mushroom", {"each": 3.6}, new=("Mushrooms, shiitake, dried", VEG, "4 mushrooms", 15))
r(172668, "flaky buttermilk biscuit; =crescent roll dough; refrigerated buttermilk biscuit; =crescent dough sheet; =refrigerated crescent roll; =crescent roll; =crescent dough; flaky layer biscuit; biscuit; biscuit dough; refrigerated biscuit; refrigerated biscuit dough; buttermilk biscuit; flaky biscuit; canned biscuit; canned refrigerated biscuit", {"each": 58, "can": 398, "package": 398}, new=("Biscuit dough, refrigerated", GRAIN, "1 biscuit", 58), also={"can": "the package"})
r(171165, "onion soup mix; dry onion soup mix", {"package": 39, "envelope": 39, "each": 39}, new=("Onion soup mix, dry", COND, "1 tbsp", 7.5), also={"envelope": "the packet", "each": "the packet", "package": "the packet"})
r(169926, "papaya", {"small": 157, "large": 781})
r(169092, "cantaloupe; cantaloupe melon", {"each": 552, "medium": 552, "large": 814})
r(173665, "coffee flavored liqueur; espresso liqueur; coffee liqueur; kahlua", new=("Coffee liqueur", BEV, "1 fl oz", 34.8))
r(167974, "caramel bit; caramel square; caramel candy square; kraft caramel; chewy caramel; caramel; soft caramel; caramel candy", {"each": 10.1})
r(172094, "fresh tortellini; fresh cheese tortellini; =ravioli; =cheese ravioli; frozen cheese tortellini; =spinach tortellini; =frozen ravioli; =fresh ravioli; =spinach ricotta tortellini; =tortelloni; three cheese tortellini; refrigerated cheese tortellini; refrigerated tortellini; =mushroom ravioli; =spinach ravioli; tortelleni; =butternut squash ravioli; =mini ravioli; cheese tortellini; tortellini", new=("Cheese tortellini, fresh", GRAIN, "3/4 cup", 81))
r(168559, "pimento; pimiento; diced pimento; jarred pimento", new=("Pimento, canned", VEG, "1 tbsp", 12), trace=True)
r(168569, "heart palm; palm heart", {"each": 33}, new=("Hearts of palm, canned", VEG, "1/2 cup", 73))
r(174956, "gingersnap; gingersnap cookie; ginger snap; ginger biscuit", {"each": 7}, new=("Gingersnap cookies", SWEET, "4 cookies", 28), cup=112, also={"cup": "chocolate wafer crumbs, fdc 172714"})
r(174974, "vanilla wafer; nilla wafer; vanilla wafer cookie", {"each": 3.75}, also={"each": "8 wafers = 30 g"})
r(170904, "kefir; plain kefir; milk kefir", new=("Kefir, plain, low fat", DAIRY, "1 cup", 243))
r(172408, "duck; whole duck", {"each": 1268}, new=("Raw duck, meat and skin", MEAT, "4 oz", 113), also={"each": "2 times USDA's half duck, bone removed"}, bone=0.72, bones=True)
r(168403, "black eyed pea; frozen black eyed pea", new=("Black-eyed peas, frozen", VEG, "1/2 cup", 80))
r(173961, "cranberry sauce; whole berry cranberry sauce; jellied cranberry sauce", new=("Cranberry sauce, canned", COND, "1/4 cup", 69))
r(168824, "cherry pie filling; canned cherry pie filling", {"can": 595}, cup=264, also={"cup": "the light one, fdc 169062"}, new=("Cherry pie filling, canned", SWEET, "1/3 cup", 85))
r(168822, "apple pie filling; canned apple pie filling", {"can": 595}, new=("Apple pie filling, canned", SWEET, "1/3 cup", 85))
r(170053, "rotel; rotel tomato; tomato with green chile; tomato green chile; diced tomato green chile; diced tomato with green chile; tomato green chili; diced tomato green chili; rotel diced tomato; diced tomato green chilies", {"can": 283},
  new=("Tomatoes with green chiles, canned", VEG, "1/2 cup", 120.5), also={"can": "the usual 10 oz"})
r(168844, "=frosting; vanilla frosting; =icing; =prepared icing; =buttercream; =buttercream frosting; =vanilla buttercream; =buttercream icing; white frosting; white icing; =decorator icing; =chocolate buttercream frosting; =chocolate frosting; =vanilla buttercream frosting; whipped vanilla frosting", new=("Frosting, vanilla", SWEET, "2 tbsp", 33))
r(167687, "whipped topping frozen; =extra creamy cool whip; light whipped topping; lite cool whip; =sugar free cool whip; lite whipped topping; light cool whip; whipped topping; cool whip; frozen whipped topping", new=("Whipped topping, frozen", DAIRY, "2 tbsp", 9.4))
r(169378, "bread butter pickle; sweet pickle; sweet gherkin; gherkin", {"each": 25, "slice": 7.5}, new=("Pickles, sweet", COND, "4 chips", 30), also={"slice": "a chip"})
r(173470, "fresh thyme; thyme leaves; thyme sprig; fresh thyme leaves; fresh thyme sprig; lemon thyme", new=("Thyme, fresh", VEG, "1 tsp", 0.8), trace=True)
r(174288, "chickpea flour; besan; gram flour; garbanzo bean flour", new=("Flour, chickpea (besan)", GRAIN, "1/4 cup", 23))
r(169717, "tapioca pearl; tapioca; instant tapioca; quick cooking tapioca; minute tapioca; small pearl tapioca", new=("Tapioca pearls, dry", GRAIN, "1/4 cup", 38))
r(168883, "glutinous rice; sweet rice; sticky rice", new=("Dry rice, glutinous", GRAIN, "1/4 cup", 46.25))
r(172673, "challah; challah bread; brioche; brioche bread; brioche loaf; egg bread", {"slice": 40}, cup=35, also={"cup": "cubes of white bread, fdc 174924"}, new=("Bread, egg (challah)", GRAIN, "1 slice", 40))
r(174223, "squid; calamari", new=("Raw squid", FISH, "3 oz", 85))
r(167972, "butterscotch candy; ~butterscotch chip", {"each": 5.3}, new=("Butterscotch candies", SWEET, "3 pieces", 16), also={"each": "3 pieces = 16 g"})
r(168000, "nutella; chocolate hazelnut spread; hazelnut spread", new=("Chocolate hazelnut spread", SWEET, "2 tbsp", 37), cup=296, also={"cup": "16 tbsp of 18.5 g"})
r(172821, "ladyfinger; ladyfinger cookie; savoiardi; savoiardi biscuit; lady finger; sponge finger", {"each": 11}, new=("Ladyfinger cookies", SWEET, "3 cookies", 33))
r(172800, "taco shell; hard taco shell; corn taco shell; crunchy taco shell", {"each": 12.9}, new=("Taco shells, corn", GRAIN, "2 shells", 26))
r(170190, "chestnut; roasted chestnut; cooked chestnut", {"each": 8.4}, new=("Chestnuts, roasted", NUT, "1/4 cup", 36))
r(168424, "kohlrabi", new=("Kohlrabi, raw", VEG, "1 cup", 135))
r(173879, "polish kielbasa; smoked kielbasa; =turkey kielbasa; kielbasa; polish sausage", {"each": 396, "link": 396}, new=("Kielbasa", MEAT, "3 oz", 85))
r(172553, "boneless lamb shoulder; lamb shoulder chop; lamb chop; lamb loin chop; lamb shoulder; stewing lamb; diced lamb; lamb stew meat", new=("Raw lamb, shoulder", MEAT, "4 oz", 113), bone=0.78)
r(171978, "oyster; shucked oyster", {"each": 14}, new=("Raw oysters", FISH, "6 medium", 84))

# ------------------------------------------------------------------ Foods real recipes asked for that had only a stand-in
r(172243, "taco seasoning; taco seasoning mix; taco mix; =fajita seasoning; =fajita seasoning mix; =mexican seasoning; =mexican spice mix; =burrito seasoning; =taco spice", {"package": 28.35, "envelope": 28.35, "each": 28.35},
  new=("Taco seasoning mix", COND, "2 tsp", 5.7), also={"package": "the usual 1 oz packet", "envelope": "the usual 1 oz packet", "each": "the usual 1 oz packet"}, unknown=("phosphorus_mg",))
r(174272, "tempeh", {"package": 227, "block": 227}, new=("Tempeh", NUT, "1/2 cup", 83), also={"package": "the usual 8 oz", "block": "the usual 8 oz"})
r(170392, "kimchi; napa cabbage kimchi; vegan kimchi; cabbage kimchi; kimchee", new=("Kimchi", VEG, "1/2 cup", 75))
r(170277, "agave; agave nectar; agave syrup; light agave syrup; light agave; light agave nectar; agave honey", new=("Agave syrup", SWEET, "1 tbsp", 20.7))
r(167743, "=golden syrup; cane syrup; =lyles golden syrup", new=("Cane syrup", SWEET, "1 tbsp", 21), cup=336, also={"cup": "16 of USDA's 21 g serving, which is a tablespoon"})
r(168836, "dark corn syrup", new=("Corn syrup, dark", SWEET, "1 tbsp", 20))
r(168838, "pancake syrup; =breakfast syrup; =table syrup")
r(2710276, "chocolate syrup; chocolate sauce; =hot fudge sauce; =hot fudge; =fudge sauce", new=("Chocolate syrup", SWEET, "1 tbsp", 20))
r(168088, "grenadine; grenadine syrup", new=("Grenadine syrup", SWEET, "1 tbsp", 20))
r(174074, "=adobo sauce; =adobo sauce from canned chipotle; enchilada sauce; red enchilada sauce; mild enchilada sauce; mild red enchilada sauce; canned enchilada sauce", {"can": 283}, new=("Enchilada sauce, red", COND, "1/4 cup", 56))
r(174070, "peanut sauce; thai peanut sauce; =satay sauce", new=("Peanut sauce", COND, "1 tbsp", 18))
r(172879, "plum sauce; =duck sauce", new=("Plum sauce", COND, "1 tbsp", 19))
r(174066, "sweet sour sauce", new=("Sweet and sour sauce", COND, "2 tbsp", 35))
r(171191, "cheese sauce; nacho cheese; nacho cheese sauce; =queso; =queso dip; =salsa con queso")
r(2705809, "alfredo sauce; alfredo; =alfredo pasta sauce", new=("Alfredo sauce", COND, "1/4 cup", 60))
r(2705879, "prosciutto; prosciutto slice; parma ham; =serrano ham; =jamon serrano; proscuitto; =bresaola", {"slice": 9.2, "each": 9.2}, new=("Prosciutto", MEAT, "2 slices", 18.4))
r(2709307, "guacamole", new=("Guacamole", VEG, "2 tbsp", 30))
r(2705448, "tzatziki; tzatziki sauce; tzatziki dip", new=("Tzatziki", COND, "2 tbsp", 30))
r(2710334, "sprinkle; rainbow sprinkle; nonpareil; jimmy; chocolate sprinkle; christmas sprinkle; holiday sprinkle; assorted sprinkle; colored sprinkle; mini sprinkle; colored nonpareil; red heart sprinkle; festive sprinkle; valentine sprinkle; halloween sprinkle; sugar sprinkle; confetti sprinkle",
  new=("Sprinkles", SWEET, "1 tbsp", 10))
r(170898, "cotija; cotija cheese; queso cotija; cotija cheeese", new=("Cheese, cotija", DAIRY, "2 tsp", 5), cup=100, also={"cup": "FNDDS 2705746"})
r(2705412, "oat milk; unsweetened oat milk; full fat oat milk; barista oat milk", new=("Oat milk", DAIRY, "1 cup", 244))
r(2705403, "=non dairy milk; =plant milk; =plant based milk; =dairy free milk; =nut milk; =vegan milk; =unsweetened plant milk; =nondairy milk; =milk substitute; =unsweetened non dairy milk; =unsweetened plant based milk; =unsweetened dairy free milk; =unsweetened nondairy milk; =alternative milk; =unsweetened unflavored plant milk; =vegan buttermilk; =milk alternative; =hemp milk; =coconut milk beverage",
  new=("Non-dairy milk, plain", DAIRY, "1 cup", 244))
r(2705598, "whipped cream; homemade whipped cream; fresh whipped cream; stabilized whipped cream; sweetened whipped cream; whipped cream topping; =canned whipped cream; =chantilly cream; lightly sweetened whipped cream", new=("Whipped cream", DAIRY, "1/4 cup", 10))
r(170857, "single cream; light cream; table cream; =cooking cream; coffee cream; =half cream", new=("Cream, light", DAIRY, "1 tbsp", 15))
r(172212, "fat free half half; fat free half half creamer; nonfat half half", new=("Half and half, fat free", DAIRY, "2 tbsp", 29))
r(171256, "low fat sour cream; =fat free sour cream; =nonfat sour cream; lowfat sour cream; lite sour cream", new=("Sour cream, reduced fat", DAIRY, "2 tbsp", 30))
r(170580, "coconut cream; canned coconut cream; unsweetened coconut cream; canned unsweetened coconut cream; full fat coconut cream; thick coconut cream", {"can": 383}, new=("Coconut cream, unsweetened", COND, "1/4 cup", 60), also={"can": "the usual 13.5 fl oz"})
r(2710205, "vegan mayonnaise; vegan mayo; vegenaise; =egg free mayonnaise; =eggless mayonnaise; =plant based mayo", new=("Vegan mayonnaise", COND, "1 tbsp", 14.1))
r(170902, "vanilla greek yogurt; nonfat vanilla greek yogurt; vanilla nonfat greek yogurt; vanilla non fat greek yogurt; =flavored greek yogurt; =strawberry greek yogurt; =honey greek yogurt; low fat vanilla greek yogurt", new=("Greek yogurt, vanilla, nonfat", DAIRY, "1/2 cup", 122.5), cup=245, also={"cup": "a cup of plain yogurt, fdc 170887"})
r(170906, "vanilla yogurt; nonfat vanilla yogurt; low fat vanilla yogurt; vanilla yoghurt; =strawberry yogurt; =fruit yogurt", new=("Yogurt, vanilla, nonfat", DAIRY, "1/2 cup", 122.5))
r(171284, "whole milk yogurt; plain whole milk yogurt; full fat yogurt; full fat plain yogurt; full fat yoghurt; whole milk plain yogurt; full fat natural yogurt; full fat natural yoghurt; plain full fat yogurt", new=("Yogurt, plain, whole milk", DAIRY, "1/2 cup", 122.5))
r(170887, "nonfat yogurt; fat free yogurt; nonfat plain yogurt; fat free natural yogurt; fat free plain yogurt; plain nonfat yogurt; fat free yoghurt; plain fat free yogurt; 0% yogurt; fat free natural yoghurt", new=("Yogurt, plain, nonfat", DAIRY, "1/2 cup", 122.5))
r(171292, "reduced fat cheddar cheese; reduced fat cheddar; low fat cheddar cheese; low fat cheddar; reduced fat sharp cheddar cheese; reduced fat shredded cheddar cheese; =reduced fat cheese; reduced fat shredded cheese; =low fat cheese; light cheddar; reduced fat mild cheddar cheese; =light cheese; light cheddar cheese",
  new=("Cheese, cheddar, reduced fat", DAIRY, "1 oz", 28.35), cup=113, also={"cup": "shredded cheddar, fdc 173414"})
r(167766, "maraschino cherry; maraschino cherries; =cocktail cherry; =glazed cherries; jarred maraschino cherries", {"each": 5}, new=("Maraschino cherries", FRUIT, "3 cherries", 15))
r(167781, "candied fruit; =glace cherry; =glace cherries; =candied cherries; =candied cherry; =candied orange peel; =mixed peel; =candied citrus peel; =candied peel; =candied ginger; =crystallized ginger; =crystallised ginger; =stem ginger; =candied orange", new=("Candied fruit", SWEET, "1 oz", 28.35), cup=200, also={"cup": "chopped like glace cherries: 1 cup is about 200 g"})
r(171708, "dried cherry; dried cherries; dried tart cherries; dried tart cherry; dried sour cherries; dried sour cherry; =dried blueberries; =dried blueberry; dried sweet cherries", new=("Cherries, dried, sweetened", FRUIT, "1/4 cup", 40))
r(173735, "cooked black bean; home cooked black bean; boiled black bean")
r(173757, "cooked chickpea; cooked garbanzo bean; boiled chickpea; home cooked chickpea")
r(173740, "cooked kidney bean; cooked red bean; cooked red kidney bean")
r(175203, "cooked white bean; cooked cannellini bean; cooked navy bean; cooked great northern bean; cooked butter bean", new=("White beans, cooked from dry", NUT, "1/2 cup", 89.5))
r(175200, "cooked pinto bean; cooked bean")
r(169967, "cooked broccoli; steamed broccoli; steamed broccoli floret; cooked broccoli floret; blanched broccoli; roasted broccoli")
r(170397, "cooked cauliflower; cooked cauliflower rice; steamed cauliflower; steamed cauliflower rice; cooked cauliflower floret; roasted cauliflower")
r(168483, "cooked sweet potato; mashed cooked sweet potato; baked sweet potato; mashed sweet potato; sweet potato puree; cooked mashed sweet potato; roasted sweet potato; cooked sweet potato puree", {"each": 114, "small": 60, "medium": 114, "large": 180})
r(169146, "cooked beet; precooked beet; roasted beet; steamed beet; boiled beet; cooked beetroot", {"each": 50})
r(168897, "cooked wild rice; =cooked wild rice blend", new=("Wild rice, cooked", GRAIN, "1/2 cup", 82))
r(168919, "cooked egg noodle; hot cooked egg noodle; cooked wide egg noodle; =cooked noodle")
r(168914, "cooked rice noodle; cooked rice vermicelli; cooked vermicelli noodle", new=("Rice noodles, cooked", GRAIN, "1/2 cup", 88))
r(170546, "tomato puree; canned tomato puree; pureed tomato; =tomato pulp", {"can": 822}, new=("Tomato puree, canned", VEG, "1/4 cup", 62.5), spoon=170459)
r(170138, "no salt added diced tomato; no salt added canned tomato; diced tomato no salt added; no salt diced tomato; no salt added canned diced tomato; no salt added petite diced tomato; unsalted diced tomato; canned no salt added diced tomato; no salt added whole tomato; low sodium diced tomato; no salt added tomato; no salt added fire roasted diced tomato; no salt added crushed tomato; no salt added stewed tomato",
  {"can": 411}, new=("Tomatoes, canned, no salt added", VEG, "1/2 cup", 120), also={"can": "the usual 14.5 oz"})
r(169074, "no salt added tomato sauce; low sodium tomato sauce; unsalted tomato sauce; no salt tomato sauce; no salt added canned tomato sauce", {"can": 411}, new=("Tomato sauce, no salt added", VEG, "1/4 cup", 61.25), also={"can": "14.5 oz"})
r(170425, "pea carrot; frozen pea carrot; pea carrot mix; frozen pea carrot mix", {"package": 284}, new=("Peas and carrots, frozen", VEG, "1/2 cup", 70))
r(170043, "hash brown; frozen hash brown; shredded hash brown; frozen shredded hash brown; shredded hash brown potato; frozen shredded hash brown potato; hash brown potato; frozen hash brown potato; =frozen diced potato; =frozen southern style hash brown; diced hash brown",
  {"package": 340}, new=("Hash brown potatoes, frozen", VEG, "1/2 cup", 105))
r(170489, "kabocha; kabocha squash; winter squash; =hubbard squash; =red kuri squash; =buttercup squash; =pumpkin squash; kabocha pumpkin; =hokkaido pumpkin; =japanese pumpkin", new=("Winter squash, raw", VEG, "1 cup, cubes", 116))
r(169298, "spaghetti squash", new=("Spaghetti squash, raw", VEG, "1 cup, cubes", 101))
r(168448, "fresh pumpkin; pumpkin flesh; sugar pumpkin; pie pumpkin; raw pumpkin; =pumpkin chunk", new=("Pumpkin, raw", VEG, "1 cup, cubes", 116))
r(168412, "escarole; endive; curly endive; belgian endive; =radicchio; endive leaf; chicory", {"head": 513}, new=("Endive or escarole, raw", VEG, "1/2 cup, chopped", 25))
r(169256, "mustard green; =turnip green; =broccoli rabe leaf; =dandelion green; =beet green", new=("Mustard greens, raw", VEG, "1 cup, chopped", 56))
r(169394, "banana pepper; =pepperoncini; =pepperoncini pepper; =pepperoncini ring; =pepperoncino; =pickled banana pepper; =jarred pepperoncini; =banana pepper ring; =hungarian wax pepper", {"each": 46, "medium": 46, "small": 33}, new=("Banana pepper, raw", VEG, "1 medium", 46))
r(170080, "=chipotle; =chipotle pepper; =chipotle chile; =chipotle chili; =chipotle chilli; =chipotle pepper adobo; =chipotle chile adobo; =chipotle chili adobo; =chipotle chilli adobo; =chipotle pepper adobo sauce; =chipotle chile adobo sauce; =chipotle chili adobo sauce; =chipotle chilli adobo sauce; =chipotle adobo; =chipotle adobo sauce; =canned chipotle pepper; =canned chipotle chile; pickled jalapeno; canned jalapeno; jarred jalapeno; pickled jalapeno slice; pickled jalapeno pepper; pickled jalapeno ring; jarred pickled jalapeno; jalapeno in brine; =pickled chile; =pickled chili; =pickled red chili", {"each": 22}, new=("Jalapeno peppers, pickled or canned", VEG, "1/4 cup, sliced", 26))
r(169911, "honeydew; honeydew melon; =melon", {"each": 1280, "small": 1000, "large": 1280})
r(169105, "tangerine; clementine; mandarin; satsuma; mandarin orange; =can mandarin orange; =mandarin orange segment", {"each": 88, "small": 76, "medium": 88, "large": 120})
r(168886, "rye flour; medium rye flour; dark rye flour; light rye flour; whole rye flour; wholemeal rye flour", new=("Flour, rye", GRAIN, "1/4 cup", 25.5))
r(168147, "vital wheat gluten; wheat gluten; vital wheat gluten flour", new=("Vital wheat gluten", GRAIN, "1 oz", 28.35))
r(169722, "wheat bran", new=("Wheat bran", GRAIN, "2 tbsp", 7.25))
r(170687, "buckwheat flour", new=("Flour, buckwheat", GRAIN, "1/4 cup", 30))
r(169702, "millet; uncooked millet; hulled millet", new=("Dry millet", GRAIN, "1/4 cup", 50))
r(2515382, "coconut flour; fine coconut flour; organic coconut flour", new=("Flour, coconut", GRAIN, "1 oz", 28.35), cup=112, also={"cup": "makers' labels give 14 g for 2 tablespoons"})
r(2710828, "farro; pearled farro; semi pearled farro; semi pearled; uncooked farro; dry farro; =spelt; =spelt berry; =wheat berry; quick cooking farro; =emmer; =einkorn; =whole farro", new=("Dry farro, pearled", GRAIN, "1/4 cup", 45), cup=180, also={"cup": "pearled barley of the same size is 200 g and spelt 174 g (fdc 170284, 169745)"})
r(168899, "=gluten free pasta; =gluten free penne; =gluten free spaghetti; =gluten free penne pasta; =gluten free macaroni; =gluten free elbow macaroni; =gluten free fusilli; =gluten free noodle; =gluten free lasagna noodle; =gluten free elbow pasta; =gluten free rotini; =corn pasta; =brown rice pasta; =gluten free linguine",
  new=("Dry pasta, gluten-free (corn)", GRAIN, "2 oz", 57), cup=122, also={"cup": "elbows, fdc 169736"})
r(2707797, "gluten free bread; gluten free sandwich bread; =gluten free toast; gluten free bread slice; =gluten free white bread", {"slice": 28, "each": 28}, new=("Bread, gluten free", GRAIN, "1 slice", 28))
r(168905, "crispy chow mein noodle; crunchy chow mein noodle; =crispy noodle; crunchy chow mein; =wonton strip; =crunchy wonton strip; =crispy wonton strip; =fried wonton strip; fried chow mein noodle", new=("Chow mein noodles, crisp", GRAIN, "1/2 cup", 28))
r(174930, "stuffing mix; dry stuffing mix; bread stuffing mix; =cornbread stuffing mix; =herb stuffing mix; =herb seasoned stuffing mix; =stove top stuffing mix; =chicken stuffing mix; =seasoned stuffing mix; =stovetop stuffing mix", {"package": 170, "box": 170, "each": 170}, new=("Stuffing mix, dry", GRAIN, "1 oz", 28.35), also={"package": "6 oz", "box": "6 oz", "each": "6 oz"})
r(174908, "cornbread mix; corn muffin mix; jiffy corn muffin mix; box cornbread mix; box corn muffin mix; jiffy cornbread mix; corn bread mix; jiffy mix", {"package": 241, "box": 241, "each": 241}, new=("Cornbread mix, dry", GRAIN, "1 oz", 28.35), also={"package": "8.5 oz", "box": "8.5 oz", "each": "8.5 oz"})
r(174899, "bagel; plain bagel; everything bagel; =bagel thin; =sesame bagel", {"each": 105, "large": 131, "medium": 105, "small": 69, "mini": 26})
r(174987, "croissant; butter croissant; =mini croissant; day old croissant", {"each": 57, "small": 42, "medium": 57, "large": 67})
r(169677, "potato chip; crushed potato chip; plain potato chip; =kettle chip; salted potato chip; =ruffles potato chip; ruffled potato chip", cup=25, also={"cup": "FNDDS 2709422"})
r(170246, "popped popcorn; popcorn; air popped popcorn; plain popcorn; popped corn", new=("Popcorn, air-popped", SWEET, "1 cup", 8))
r(174585, "smoked sausage; =andouille sausage; =andouille; smoked link sausage; =cajun style smoked sausage; =cajun sausage; =andouille chicken sausage; =smoked turkey sausage; =conecuh sausage; =cajun andouille sausage; =smoked chicken sausage; smoked pork sausage; =precooked sausage; =chicken sausage; =turkey sausage; =chicken apple sausage; =cooked sausage; =smoked sausage rope",
  new=("Smoked sausage", MEAT, "3 oz", 85))
r(172385, "chicken thigh with skin; skin on chicken thigh", {"each": 193}, new=("Raw chicken thigh, with skin", MEAT, "4 oz", 113), bone=0.73)
r(171474, "chicken breast with skin; split chicken breast; skin on chicken breast", {"each": 145, "half": 145}, new=("Raw chicken breast, with skin", MEAT, "4 oz", 113), also={"each": "USDA's half breast, bone removed, as shops sell them split", "half": "USDA's half breast, bone removed"}, bone=0.8, bones=True)
r(172378, "chicken leg quarter; whole chicken leg; chicken quarter; leg quarter; chicken leg thigh; chicken drumstick thigh", {"each": 344}, new=("Raw chicken leg, with skin", MEAT, "4 oz", 113), bone=0.73, bones=True)
r(171081, "whole turkey; =turkey; fresh turkey; frozen turkey; turkey thawed; bone in turkey; whole frozen turkey; whole raw turkey", {"each": 3551}, new=("Raw whole turkey, meat and skin", MEAT, "4 oz", 113), also={"each": "USDA's 5,002 g bird without its 29% of bone"}, bone=0.71, bones=True)
r(174372, "leg lamb; lamb leg; boneless leg lamb; boneless lamb leg; =rack lamb; =lamb rack; butterflied leg lamb; =lamb cutlet", new=("Raw lamb, leg", MEAT, "4 oz", 113), bone=0.78)
r(172547, "lamb shank", new=("Raw lamb shank", MEAT, "4 oz", 113), bone=0.48, bones=True)
r(169439, "short rib; beef short rib; bone in short rib; bone in beef short rib; english cut short rib; flanken short rib; flanken style short rib; flanken beef short rib; =beef rib; =korean short rib; =flanken cut short rib", new=("Raw beef, short ribs, bone-in", MEAT, "4 oz", 113), bone=0.73, bones=True)
r(175301, "elk; elk steak; =venison; =venison steak; elk meat; =venison stew meat", new=("Raw elk", MEAT, "4 oz", 113))
r(175293, "ground bison; bison; =bison meat; ground buffalo", new=("Raw ground bison", MEAT, "4 oz", 113))
r(171638, "meatball; frozen meatball; italian style meatball; frozen italian meatball; cooked meatball; italian meatball; beef meatball; homestyle meatball; =turkey meatball; prepared meatball; =mini meatball; precooked meatball; fully cooked frozen meatball", {"each": 18.7}, new=("Meatballs, frozen", MEAT, "3 meatballs", 56), also={"each": "3 pieces = 56 g"})
r(172934, "breakfast sausage; pork breakfast sausage link; breakfast sausage link; ground breakfast sausage; =sage sausage; =maple breakfast sausage; =ground pork breakfast sausage; =ground sage sausage", {"each": 25}, new=("Raw breakfast sausage, pork", MEAT, "2 links", 50), also={"each": "1 link"})
r(169086, "lychee; litchi", {"each": 9.6}, new=("Lychee, raw", FRUIT, "10 fruits", 96))
r(169642, "jelly; grape jelly; strawberry jelly; apple jelly; =red pepper jelly; =hot pepper jelly; =jalapeno jelly; red currant jelly; currant jelly; =redcurrant jelly; =lychee jelly; raspberry jelly; =pepper jelly; seedless jelly", cup=336, also={"cup": "16 of USDA's tablespoons"})
r(168816, "apple butter; =pumpkin butter", new=("Apple butter", SWEET, "1 tbsp", 17))
r(167738, "blueberry pie filling; canned blueberry pie filling; =strawberry pie filling; =blackberry pie filling; =peach pie filling; =pie filling", {"can": 595}, new=("Blueberry pie filling, canned", SWEET, "1/3 cup", 87), also={"can": "the usual 21 oz"})
r(169664, "marshmallow fluff; marshmallow cream; marshmallow creme; fluff", {"jar": 198}, new=("Marshmallow cream", SWEET, "1 oz", 28.35), cup=96, also={"cup": "7 oz fill about 2 cups"})
r(169619, "cream cheese frosting; cream cheese icing", {"can": 462}, new=("Frosting, cream cheese", SWEET, "2 tbsp", 33), also={"can": "16 oz"})
r(169691, "jello; jell o; gelatin dessert mix; strawberry jello; strawberry gelatin; strawberry jell o; raspberry jello; lemon jello; lime jello; cherry jello; orange jello; strawberry flavored gelatin; raspberry gelatin; lemon gelatin; lime gelatin; cherry gelatin; flavored gelatin; jell o strawberry flavored gelatin; raspberry flavored jell o; lemon jell o; lime jell o; cherry jell o; jello powder; jello mix; orange gelatin; =pineapple jello; =peach jello; =strawberry jello mix; strawberry flavored jell o; flavored jello; =sugar cookie jello",
  {"package": 85, "box": 85, "each": 85}, new=("Gelatin dessert mix, dry", SWEET, "1/4 package", 21), also={"box": "the 3 oz package", "each": "the 3 oz package"})
r(170593, "candied walnut; =candied pecan; glazed walnut; =candied nut; =glazed pecan; =candied almond; =honey roasted nut", new=("Walnuts, glazed", SWEET, "1 oz", 28.35), unknown=("phosphorus_mg",), cup=117, also={"cup": "plain walnuts, chopped, fdc 170187"})
r(169420, "smoked almond; =salted almond; =roasted salted almond; =tamari almond", new=("Almonds, smoked, salted", NUT, "1 oz", 28.35), unknown=("phosphorus_mg",))
r(173727, "adzuki bean; aduki bean; dried adzuki bean; =azuki bean; red adzuki bean", new=("Dry adzuki beans", NUT, "1/4 cup", 49.25))
r(174256, "mung bean; green mung bean; dried mung bean; moong dal; whole green mung bean; =split mung bean; =yellow moong dal; moong", new=("Dry mung beans", NUT, "1/4 cup", 51.75))
r(174852, "cola; coca cola; coke; pepsi; =dr pepper; =cherry coke; regular coke; =root beer; =root beer soda", {"can": 370, "each": 370, "bottle": 492})
r(173205, "lemon lime soda; sprite; 7up; 7 up; lemon lime soft drink; =orange soda; =lemonade; =sparkling lemonade", {"can": 368, "each": 368}, also={"can": "12 fl oz", "each": "12 fl oz"})
r(173176, "port; port wine; ruby port; tawny port; marsala; marsala wine; sweet marsala wine; sweet marsala; =sweet vermouth; =sweet sherry; =cream sherry; dessert wine; =madeira; =madeira wine", new=("Dessert wine", BEV, "3.5 fl oz", 103))
r(169070, "cooking wine; cooking sherry; white cooking wine; red cooking wine", new=("Cooking wine, salted", COND, "1 fl oz", 29))
r(2710623, "=frangelico liqueur; =cointreau liqueur; =chambord liqueur; liqueur; orange liqueur; amaretto; triple sec; cointreau; grand marnier; amaretto liqueur; limoncello; =schnapps; =peach schnapps; =peppermint schnapps; =elderflower liqueur; =st germain; =chambord; =raspberry liqueur; =creme de cacao; =aperol; =campari; =frangelico; =maraschino liqueur; orange liquor; =blue curacao; =st germaine elderflower liqueur; =galliano; =sambuca; =midori; =chocolate liqueur; =creme de menthe; =creme de menthe liqueur; =melon liqueur; =cherry liqueur",
  new=("Liqueur", BEV, "1 fl oz", 30))
r(2710624, "irish cream; irish cream liqueur; baileys; baileys irish cream; cream liqueur; bailey irish cream; =rumchata", new=("Cream liqueur", BEV, "1 fl oz", 30))
r(173180, "protein powder; vanilla protein powder; whey protein powder; whey protein; chocolate protein powder; unflavored protein powder; vanilla whey protein; vanilla whey protein powder; chocolate whey protein powder; =vegan protein powder; =vegan vanilla protein powder; =plant based protein powder; =vegan chocolate protein powder; =pea protein powder; whey protein isolate; isopure unflavored protein powder",
  {"scoop": 32}, new=("Protein powder, whey", BEV, "1/3 cup", 32), also={"scoop": "USDA's serving, a third of a cup"})
r(170679, "stevia; liquid stevia; stevia powder; stevia packet; =splenda; =equal; =sucralose; =calorie free sweetener; =no calorie sweetener; =zero calorie sweetener; stevia drop; vanilla stevia; =splenda packet",
  {"package": 1, "each": 1, "drop": 0.05}, new=("Stevia sweetener", SWEET, "1 packet", 1), also={"each": "the packet", "drop": "20 drops a gram"}, trace=True)
r(170002, "dried minced onion; dried onion flake; minced dried onion; dried onion; onion flake; dehydrated onion; dehydrated minced onion; dried chopped onion; instant minced onion; dry minced onion; onion granule; dried minced onion flake; =fried onion; =crispy fried onion; =french fried onion; =fried shallot; =crispy shallot; =crispy fried shallot", new=("Onion flakes, dried", COND, "1 tbsp", 5), trace=True)
r(168567, "dry sun dried tomato; dry packed sun dried tomato; sun dried tomato not in oil; dehydrated sun dried tomato; sun dried tomato not packed in oil", {"each": 2}, new=("Tomatoes, sun-dried, dry", VEG, "1/4 cup", 13.5))
r(169765, "pickled ginger; sushi ginger; =pink pickled ginger", new=("Pickled ginger", COND, "1 tbsp", 12.5), trace=True)
r(2710076, "=pickled red onion; =pickled onion; =pickled red cabbage; pickled cabbage; =pickled vegetable; =pickled carrot; =pickled radish; =pickled shallot; =pickled scallion; =pickled cucumber onion; =pickled daikon", new=("Pickled red cabbage", VEG, "1/4 cup", 37.5))
r(169055, "caesar dressing; caesar salad dressing; creamy caesar dressing; caesar")
r(173562, "blue cheese dressing", new=("Blue cheese dressing", COND, "2 tbsp", 30))
r(171006, "sesame dressing; =asian salad dressing; =sesame ginger dressing; =roasted sesame dressing; =sesame salad dressing; =asian sesame dressing", new=("Sesame dressing", COND, "2 tbsp", 30.6))
r(2709735, "=tomato chili sauce; heinz chili sauce; bottled chili sauce; =tomato relish", new=("Tomato chili sauce", COND, "1 tbsp", 17))
r(171564, "beef gravy; =brown gravy; =gravy; jarred beef gravy; canned beef gravy; =mushroom gravy")
r(171565, "brown gravy mix; =gravy mix; =au jus mix; =pork gravy mix; =turkey gravy mix; =chicken gravy mix; =dry brown gravy mix; =mushroom gravy mix; =au jus gravy mix packet", {"package": 24, "envelope": 24, "each": 24}, new=("Brown gravy mix, dry", COND, "1 tbsp", 6), also={"each": "the packet", "package": "the packet", "envelope": "the packet"})

r(-20, "mirin; aji mirin; hon mirin; =mirin rice wine; =sweet rice wine; =japanese sweet rice wine; =sweet cooking rice wine; =mirin seasoning", {}, cup=288, also={"cup": "a tablespoon is 18 g"})
r(170927, "mace; ground mace; mace powder", new=("Mace, ground", COND, "1 tsp", 1.7), trace=True)
r(172772, "pancake mix; complete pancake mix; =waffle mix; =bisquick; =baking mix; =biscuit mix; =bisquick mix; =pancake waffle mix; dry pancake mix; buttermilk pancake mix", new=("Pancake mix, dry", GRAIN, "1/3 cup", 52))
r(169923, "orange juice concentrate; frozen orange juice concentrate; thawed orange juice concentrate", new=("Orange juice, frozen concentrate", BEV, "1 fl oz", 33))
r(171977, "clam juice; bottled clam juice; =clam broth; =clam stock", {"bottle": 237}, new=("Clam juice, canned", COND, "1/4 cup", 60), also={"bottle": "8 fl oz"})
r(2705590, "malted milk powder; malt powder; =chocolate malt powder; =chocolate malted milk powder", new=("Malted milk powder", BEV, "1 tbsp", 5.5))
r(168579, "=guajillo chile; =dried guajillo chile; =guajillo chili; pasilla chile; dried pasilla chile; =guajillo pepper; =mulato chile; =new mexico chile; =dried new mexico chile; =dried guajillo chili; =guajillo chilis; =dried california chile; =dried guajillo pepper", {"each": 7}, new=("Pasilla chile, dried", VEG, "1 pepper", 7))
r(169727, "fresh pasta; fresh lasagna sheet; fresh lasagne sheet; fresh lasagna noodle; fresh fettuccine; fresh tagliatelle; fresh linguine; fresh egg pasta; =fresh ramen noodle; =fresh egg noodle; =fresh udon noodle; =fresh yakisoba noodle; fresh pasta sheet; fresh spaghetti; fresh pappardelle; =fresh chinese egg noodle; refrigerated linguine; refrigerated fettuccine",
  new=("Pasta, fresh, uncooked", GRAIN, "4 1/2 oz", 128))
r(175238, "low sodium black bean; reduced sodium black bean; no salt added black bean; canned low sodium black bean; canned no salt added black bean; unsalted black bean; canned reduced sodium black bean", {"can": 266}, new=("Black beans, canned, low sodium", NUT, "1/2 cup", 120), also={"can": "a 15 oz can, drained like fdc 174286"}, drained=0.61)
r(175250, "low sodium chickpea; reduced sodium chickpea; no salt added chickpea; canned low sodium chickpea; canned no salt added chickpea; low sodium garbanzo bean; no salt added garbanzo bean; unsalted chickpea; canned reduced sodium chickpea; reduced sodium garbanzo bean",
  {"can": 240}, new=("Chickpeas, canned, low sodium", NUT, "1/2 cup", 120), also={"can": "a 15 oz can, drained"}, drained=0.565)
r(175245, "low sodium kidney bean; reduced sodium kidney bean; no salt added kidney bean; canned low sodium kidney bean; canned no salt added kidney bean; unsalted kidney bean; low sodium red kidney bean; no salt added red kidney bean", {"can": 266}, new=("Kidney beans, canned, low sodium", NUT, "1/2 cup", 128), also={"can": "a 15 oz can, drained"}, drained=0.61)
r(173791, "=low sodium white bean; =no salt added white bean; =low sodium cannellini bean; =no salt added cannellini bean; low sodium great northern bean; no salt added great northern bean; =no salt added navy bean; =reduced sodium cannellini bean; =canned low sodium cannellini bean; =unsalted cannellini bean", {"can": 262}, new=("White beans, canned, low sodium", NUT, "1/2 cup", 131), also={"can": "a 15 oz can, drained"}, drained=0.615)
r(173708, "tuna in oil; tuna in olive oil; oil packed tuna; tuna packed in oil; tuna packed in olive oil; canned tuna in oil; chunk tuna in oil; canned chunk tuna in oil; tuna in extra virgin olive oil; canned tuna in olive oil; light tuna in oil", {"can": 171}, new=("Tuna, light, canned in oil, drained", FISH, "3 oz", 85), drained=0.8)
r(173147, "pita chip crushed; pita chip; plain pita chip; salted pita chip; =pita cracker; =bagel chip; =baked pita chip", new=("Pita chips, salted", GRAIN, "1 oz", 28.35), cup=30, also={"cup": "tortilla chips are about 26 g a cup, FNDDS 2708206; pita chips are a little thicker"})
r(172749, "whole wheat cracker; =whole grain cracker; =triscuit; =wheat cracker; =whole wheat butter cracker; =wheat thin", {"each": 4.6})
r(171826, "tartar sauce; tartare sauce")
r(171402, "thousand island dressing; thousand island; russian dressing; =marie rose; =marie rose sauce; =fry sauce; =burger sauce; =big mac sauce; =special sauce", new=("Thousand Island dressing", COND, "2 tbsp", 30))
r(2709753, "cocktail sauce; seafood cocktail sauce; =seafood sauce; shrimp cocktail sauce", new=("Cocktail sauce", COND, "2 tbsp", 34))
r(174209, "cooked lobster; lobster meat; cooked lobster meat; lobster; lobster tail meat; =cooked crayfish; =crayfish; =crawfish tail; =langoustine; =crawfish; =crawfish tail meat")
r(175139, "sardine; canned sardine; sardine in olive oil; sardine in oil", {"each": 12, "can": 92})
r(173758, "dried black eyed pea; dry black eyed pea; dried black eye pea", new=("Dry black-eyed peas", NUT, "1/4 cup", 41.75))
r(170878, "fat free evaporated milk; nonfat evaporated milk; evaporated skim milk; evaporated skimmed milk; =reduced fat evaporated milk; =low fat evaporated milk; =2 evaporated milk; light evaporated milk", {"can": 384}, new=("Milk, evaporated, nonfat", DAIRY, "1/2 cup", 128), also={"can": "the usual 12 fl oz"})

# ------------------------------------------------------------------ What 4,000 more recipes from 50 sites asked for (December 2026)
FNDDS = "USDA's survey foods (FNDDS)"
more(169997, "coriander stem; coriander root; cilantro root; cilantro sprig; coriander sprig; bunch coriander", tsp=170922)
more(170922, "dried coriander; whole coriander seed; coriander seed powder")
more(170938, "dried thyme leaf; dried thyme leaves; thyme powder")
more(170379, own={"broccolini": {}, "tenderstem broccoli": {}, "broccoli rabe": {}, "rapini": {}, "gai lan": {}, "chinese broccoli": {}})
more(169228, own={"japanese eggplant": {}, "chinese eggplant": {}, "asian eggplant": {}, "baby eggplant": {}, "graffiti eggplant": {}})
more(168421, "kale stem; green kale; dinosaur kale; purple kale", {"leaf": 10}, also={"leaf": FNDDS + " 2709599"})
more(169387, "watercress leaf; arugula leaf; rocket salad", {"handful": 20}, also={"handful": "about a cup of leaves"})
more(171241, "gouda slice; aged gouda", {"slice": 21, "each": 21}, cup=113, also={"slice": FNDDS + " 2705717", "each": FNDDS + " 2705717", "cup": "shredded cheddar, fdc 173414"})
more(168451, "daikon root; white radish; korean radish; =korean mu; =mu radish", {"inch": 48}, also={"inch": "USDA's 7 inch radish is 338 g"})
more(167555, "pretzel rod; pretzel square; tiny pretzel; pretzel thin; gluten free pretzel; =pretzel goldfish", {"cup crushed": 0, "cup ground": 0, "cup chopped": 0}, cup=40,
     also={"cup": FNDDS + " 2708249", "cup crushed": "no USDA weight", "cup ground": "no USDA weight", "cup chopped": "no USDA weight"})
more(167974, "soft caramel candy; caramel piece; wrapped caramel; baking caramel", {"square": 10.1})
more(172802, "wonton wrap; dumpling skin; gyoza skin; potsticker wrapper; wonton; square wonton wrapper; round dumpling wrapper; egg roll skin; eggroll wrapper; =spring roll wrapper; =frozen spring roll wrapper; =lumpia wrapper",
     own={"egg roll wrapper": {"each": 32}, "eggroll wrapper": {"each": 32}, "egg roll skin": {"each": 32}, "spring roll wrapper": {}, "frozen spring roll wrapper": {}, "lumpia wrapper": {}})
more(169736, "lasagna noodle; dried lasagna noodle; lasagne noodle; lasagna; mezzi rigatoni; short cut pasta; pasta spiral; spiral pasta; spiral noodle; cannelloni; cannelloni tube; dried spaghetti; alphabet pasta; farfalle pasta; casarecce; calamarata; trofie; bow tie",
     own={"lasagna noodle": {"each": 19}, "dried lasagna noodle": {"each": 19}, "no boil lasagna noodle": {"each": 19}, "oven ready lasagna noodle": {"each": 19}, "lasagne noodle": {"each": 19}})
more(169738, own={"whole wheat lasagna noodle": {"each": 19}})
more(167558, "tortilla chip choice; =nacho cheese tortilla chip; fritos; doritos; white corn tortilla chip", {"each": 3, "handful": 26, "cup crushed": 63}, cup=26,
     also={"each": FNDDS + " 2708202", "handful": "about a cup", "cup crushed": "fdc 168137", "cup": "fdc 168116"})
more(167995, "large marshmallow; jumbo marshmallow; regular marshmallow; vegan marshmallow; =vegan mini marshmallow; miniature marshmallows", {"each": 7.2, "large": 7.2},
     own={"mini marshmallow": {"each": 0.7}, "miniature marshmallow": {"each": 0.7}, "vegan mini marshmallow": {"each": 0.7}, "jumbo marshmallow": {}})
more(174575, "mini pepperoni; =turkey pepperoni; pepperonis; sliced pepperoni", cup=140, also={"cup": FNDDS + " 2706185"}, own={"mini pepperoni": {}})
more(174582, "italian salami; soppressata; =calabrese salame; =capocollo; salame; genoa salame", cup=140, also={"cup": FNDDS + " 2706195"})
more(167871, "leg ham; spiral cut bone in ham; fully cooked smoked ham; ham bone in", {"slice": 28}, also={"slice": "fdc 168295"})
more(171496, "turkey meat; diced turkey; shredded turkey; cooked turkey meat; leftover roast turkey; leftover cooked turkey; roasted turkey", cup=135, also={"cup": FNDDS + " 2706113"})
more(170187, "assorted nut", {"half": 2, "handful": 28}, also={"half": "14 halves an ounce", "handful": "an ounce"})
more(169420, "smoked salted almond; =honey roasted almond; =roasted salted marcona almond; salted roasted almond", cup=138, also={"cup": "dry roasted, fdc 168596"})
more(168147, "gluten; gluten flour", cup=120, also={"cup": "maker's label: a quarter cup is 30 g"})
more(174286, "=spicy pinto bean; =ranch style bean; =bush chili bean")
more(174987, "all butter croissant; day old croissant", {"mini": 28})
more(168564, "radicchio leaf") if any(row["fdc_id"] == 168564 for row in RECIPE_FOODS) else None
more(168894, "bleached white flour; canadian flour; all purpose flour gluten free or regular; all purpose; maida; plain white flour; white all purpose flour; unbleached plain flour; bleached flour")
more(168895, "self raising white flour")
more(168896, "strong bread white flour; strong white bread flour; italian 00 flour; tipo 00 flour; double zero flour; pizza flour")
more(169714, "=gluten free plain white flour; =gluten free measure for measure flour; =gluten free measure; =measure measure flour; =gluten free all purpose baking flour; =1 to 1 gluten free flour; =gluten free 1 1 baking flour; =gf flour; =gf flour blend; =gf all purpose flour; =gluten free 1 1 flour")
more(175043, "dry active yeast; fast action dried yeast; fast action yeast; dried active yeast; platinum yeast; platinum yeast from red star; rapid rise; fast rise yeast; dried fast action yeast; dry instant yeast; easy bake yeast; easy blend yeast; quick rise yeast; bread machine yeast; yeast packet; quick yeast; =nutritional yeast; =nutritional yeast flake; =nooch",
     own={"nutritional yeast": {"cup": 80, "tbsp": 5, "tsp": 1.7}, "nutritional yeast flake": {"cup": 80, "tbsp": 5, "tsp": 1.7}, "nooch": {"cup": 80, "tbsp": 5, "tsp": 1.7}})
more(169655, "=coconut sugar; =coconut palm sugar; =pearl sugar; =sugar pearl; additional sugar; baker special sugar; extra fine granulated sugar; white granulated "
     "sugar; raw cane sugar; turbinado")
more(168833, "=demerara; golden brown sugar; light dark brown sugar")
more(169656, "powder sugar; snow sugar")
more(174278, "gluten free tamari")
more(174277, "thai soy sauce; thai thin soy sauce; chinese light soy sauce; light soy sauce; dark soy sauce; thin soy sauce; =black soy sauce; =thai black soy "
     "sauce; =golden mountain sauce; =seasoning soy sauce; japanese soy sauce; mushroom soy sauce; =soy seasoning sauce; =kecap asin")
more(174266, "all natural peanut butter; all natural creamy peanut butter; no stir peanut butter")
more(167976, "dairy free semisweet chocolate chip; dairy free bittersweet chocolate chip; dairy free mini chocolate chip; non dairy chocolate chip; non dairy "
     "semisweet chocolate chip; dairy free semi sweet chocolate chip; vegan chocolate; vegan chocolate chunk; vegan semisweet chocolate chip; vegan mini "
     "chocolate chip; miniature chocolate chip; miniature semisweet chocolate chip; miniature semi sweet chocolate chip; =mexican chocolate; =mexican "
     "chocolate tablet; =melting chocolate; =chocolate melting wafer; =semisweet chocolate melting wafer; =chocolate candy melting wafer; semi sweet "
     "chocolate morsel; semisweet chocolate morsel; chocolate morsel; mini chocolate morsel; dairy free chocolate; semisweet chocolate disc; dairy free "
     "chocolate chunk; chocolate baking chip; =chocolate kiss; =chocolate kiss candy; =chocolate egg")
more(170273, "dairy free dark chocolate; vegan dark chocolate; vegan dark chocolate chip; dairy free dark chocolate chip; dark chocolate melting wafer; gluten free "
     "dark chocolate; dark chocolate disc; dark chocolate wafer")
more(167571, "=white chocolate melting wafer; =white chocolate candy melting wafer; =white melting wafer; =white chocolate candy; white chocolate baking chip; "
     "=candy melting wafer; =melting wafer; white baking chip; vegan white chocolate chip; =vanilla almond bark; =white almond bark; white chocolate morsel; "
     "white chocolate wafer")
more(171890, "strong hot coffee; strongly brewed coffee; strongly brewed hot coffee; fresh brewed coffee")
more(171891, "strong espresso; brewed espresso")
more(174815, "blanco tequila; tequila blanco; reposado; tequila reposado; anejo tequila; =absinthe")
more(169641, "shred marmalade; =low sugar strawberry preserves; =low sugar jam; =yuzu jam")
more(170108, "sweet red bell pepper; sweet red pepper; mini sweet pepper; miniature sweet pepper; mixed bell pepper",
     own={"mini sweet pepper": {}, "miniature sweet pepper": {}, "piquillo pepper": {}})
more(171288, "=mexican shredded cheese; =mexican style shredded cheese")
more(173414, "=italian cheese blend; =italian blend cheese; =melting cheese; american cheddar; =hard cheese; white cheddar cheese; mature cheddar; mature cheddar "
     "cheese; extra mature cheddar", {"stick": 28}, also={"stick": "an ounce"})
more(170847, "mozzarella cheese shred; mozzarella shred; low moisture part skim mozzarella cheese; =shredded "
     "whole milk mozzarella cheese; =ball mozzarella; =fresh mozzarella ball; =mini mozzarella ball; =small mozzarella ball; string cheese; mozzarella stick",
     {"stick": 28}, also={"stick": "an ounce"}, own={"mini mozzarella ball": {}, "small mozzarella ball": {}, "mozzarella pearl": {}, "ciliegine": {}, "string cheese": {"each": 28, "stick": 28}, "mozzarella stick": {}})
more(170859, "=mexican cream; =mexican table cream; thickened cream; full fat cream; whipping cream; heavy; =clotted cream")
more(172182, "=whole milk cottage cheese; =4 cottage cheese; =full fat cottage cheese; small curd cottage cheese; =4 milk small curd cottage cheese; =4 milk fat "
     "small curd cottage cheese; large curd cottage cheese")
more(170894, "nonfat greek yogurt; 0 greek yogurt; fat free greek yogurt")
more(170902, "vanilla greek yogurt")
more(173418, "brick cream cheese; =vegan cream cheese; =dairy free cream cheese; whipped cream cheese; =cream cheese spread")
more(171009, "kewpie mayonnaise; kewpie mayo; japanese mayonnaise; japanese mayo; =light mayo; =low fat mayonnaise; =reduced fat mayo; real mayo; =vegan mayo "
     "mayonnaise")
more(172336, "neutral oil; neutral flavored oil; neutral flavoured oil; flavorless oil; neutral cooking oil; neutral tasting oil; high heat oil; =canola oil spray; "
     "olive oil cooking spray; neutral high heat oil; neutral flavored high heat oil; mild oil; mild flavored oil; =rice bran oil; vegetable light olive oil")
more(171413, "mild flavored olive oil; light flavored olive oil; light flavor olive oil; light olive oil; mild olive oil; =garlic olive oil; =garlic infused olive "
     "oil; =garlic flavored olive oil; =lemon olive oil; =basil oil")
more(168573, "stalk lemongrass")
more(168820, "=black treacle; =pomegranate molasses; blackstrap molasses")
more(168579, "=dried guajillo chili pepper; =guajillo chili pepper; dried pasilla chili pepper")
more(169396, "dried ancho chili pepper; ancho chili pepper; =dried mulato chili pepper")
more(171186, "=thai chili paste; =sambal oelak; =sambal; =harissa paste; =rose harissa; =peri peri sauce; =piri piri sauce")
more(174527, "sriracha hot sauce; cayenne pepper sauce; =buffalo sauce; =buffalo wing sauce; frank red hot original cayenne pepper sauce; red hot sauce")
more(170931, "whole pepper; mixed peppercorn; cracked black peppercorn; fresh pepper; =pink peppercorn; grind black pepper; grind pepper; =black "
     "pepper powder")
more(171321, "pc clove; whole clove spice; clove whole")
more(172231, "=turmeric root; =fresh turmeric; =fresh turmeric root")
more(171325, "=garlic flake; =dried garlic; =dried minced garlic; =minced dried garlic; =dried garlic flake")
more(171328, "dried italian herb; mixed italian herb; dried mixed italian herb; =herb de provence; dried italian seasoning; =dried herb de provence; dried oregano "
     "leaf; =zaatar seasoning; =epazote; =dried epazote; =epazote leaf")
more(170924, "madras curry powder; =madras curry; malaysian curry powder; =baharat; =baharat spice mix; =tandoori spice mix; =tandoori spice; =shawarma seasoning; "
     "=shawarma spice; =berbere")
more(172243, "=southwest seasoning; =southwestern seasoning; =fajita seasoning; =fajita seasoning mix; =chili seasoning; =chili seasoning mix; =taco spice")
more(173468, "=kala namak; =black salt; =celtic sea salt; =crazy salt")
more(170472, "stir fry vegg; frozen stir fry vegg; =california blend vegetable; =mixed pea; =soup vegetable; =vegetable medley")
more(172442, "yellow miso; white miso; red miso; =saikyo miso")
more(173647, "boil water; hot off boil water; off boil water; filtered water; warm filtered water; cold filtered water; pasta water; pasta cooking water; mushroom "
     "soaking water; shiitake mushroom soaking water; ice water; lukewarm water; chilled water")
more(174928, "=gluten free bread crumb")
more(172806, "seasoned bread crumb; seasoned breadcrumb; seasoned italian bread crumb; =seasoned whole wheat breadcrumb")
more(172673, "challah bread; brioche bread; =hawaiian bread; =hawaiian sweet bread")
more(172793, "crusty roll; sourdough bread roll; =sourdough roll")
more(174915, "greek pita bread; =whole wheat pita bread; =whole wheat pita; =wholemeal pita; =wholemeal pita bread; flat bread pita; white pita bread; toasted pita")
more(167932, "pre baked pie crust; prebaked pie crust; pie pastry; vegan pie crust; double pie crust; single pie crust; =gluten free pie crust; =quiche crust; "
     "=whole wheat pie crust; butter pie crust; flaky pie crust; all butter pie crust; pie crust dough; pie dough; pastry dough; pastry")
more(172790, "all butter puff pastry; rough puff pastry; ready rolled puff pastry; puff pastry dough")
more(169727, "pan fried noodle; =hong kong style pan fried noodle; =hong kong style noodle; =fresh wheat noodle; =fresh white wheat noodle; =fresh thin wheat "
     "noodle; fresh lasagne; =wheat noodle; =white wheat noodle; =chinese wheat noodle")
more(168906, "=dried chinese wheat noodle; =dried wheat noodle")
more(169742, "stir fry rice noodle; mei fun; mei fun dried rice noodle; =mung bean vermicelli")
more(168877, "white short long grain rice; raw rice; raw white rice")
more(168878, "steamed jasmine rice; cooked white brown rice; cooked rice serving; microwave jasmine rice; =spanish rice; =cilantro lime rice; =coconut rice; "
     "=mexican rice; cooked sticky rice; steamed basmati rice")
more(169704, "cooked cooled brown rice")
more(173904, "quick cook rolled oat; quick cooking rolled oat; quick cooking oatmeal; =muesli; quick cook oat; rolled porridge oat; instant quick oat; quick oatmeal")
more(169741, "gluten free oat flour; blended oat flour")
more(174648, "cornflake cereal; corn flake cereal; crushed cornflake; corn flake crumb; frosted flake; cornflake crumb; =chex cereal; =corn chex; =corn chex cereal; "
     "=rice chex; =rice chex cereal; =chex; =bran flake")
more(173887, "rice crisp cereal; rice crispy cereal; crispy brown rice cereal; =brown rice crisp cereal")
more(169998, "cooked corn; cooked corn kernel; cooked fresh corn kernel; cooked yellow corn; yellow corn kernel; white corn kernel; fresh yellow corn; fresh sweet "
     "corn")
more(169214, "tin sweetcorn; sweetcorn in water; tin sweetcorn in water; =mexicorn")
more(169126, "pineapple ring in juice; pineapple slice in juice; pineapple chunk in juice; pineapple chunk packed in juice; pineapple tidbit in juice; crushed "
     "pineapple in juice; canned pineapple ring; canned pineapple slice; canned pineapple tidbit; canned diced pineapple; pineapple packed in juice; crushed "
     "pineapple with juice; crushed pineapple in 100 pineapple juice; canned crushed pineapple in juice")
more(170051, "fire roasted diced tomato in juice; diced tomato in juice; fire roasted diced tomato in their juice; whole peeled tomato in juice; whole tomato in "
     "juice; whole plum tomato in thick puree; whole peeled tomato in puree; whole tomato in puree; canned plum tomato; diced tomato garlic; plum tomato in "
     "juice; whole peeled san marzano tomato with juice; plum tomato in puree; can cherry tomato; canned cherry tomato; canned chopped tomato; tinned cherry "
     "tomato; tinned plum tomato; canned stewed tomato; diced tomato no drain")
more(169384, "sun dried tomato packed in oil; sundried tomato packed in oil; sundried tomato in oil; sun dried tomato packed in olive oil; sun dried tomato strip in "
     "oil; sun dried tomato packed in extra virgin olive oil; sun dried tomato in olive oil; julienned sun dried tomato packed in oil; =semi dried tomato; "
     "sun dried tomato packed in oil drained")
more(174183, "anchovy packed in oil; anchovy filet packed in oil; anchovy fillet packed in oil; anchovy fillet in olive oil; anchovy fillet packed in olive oil; "
     "anchovy filet in oil")
more(173709, "canned tuna in water; tuna in spring water; chunk light tuna in water")
more(171955, "firm white fish; cod filet; filet cod; white fish filet; fish filet; =ono; =ono fillet")
more(175167, "filet salmon; atlantic salmon; atlantic salmon fillet; wild alaskan salmon")
more(175176, "tilapia filet")
more(175159, "sushi grade tuna; sashimi grade tuna; sashimi tuna; =yellowtail tuna; ahi")
more(174210, "sashimi grade shrimp; tail on shrimp; tail off shrimp; raw tail off shrimp; raw prawn; raw king prawn; =rock shrimp; medium raw shrimp; large raw "
     "shrimp; easy peel shrimp")
more(174220, "sashimi grade scallop; =sashimi grade sea scallop; dry packed scallop; dry packed sea scallop")
more(171966, "cooked lump crab meat; =cooked crab meat; =dungeness crab meat; jumbo lump crabmeat")
more(171631, "=chicken italian sausage; =italian turkey sausage; =hot italian turkey sausage; =turkey italian sausage; =italian chicken sausage; =spicy italian "
     "chicken sausage; =spicy italian turkey sausage; =sweet italian turkey sausage; =sweet italian chicken sausage; =hot italian chicken sausage")
more(174585, "=turkey smoked sausage; =cajun style andouille sausage; =andouille smoked sausage; =little smokie; =cocktail smokie")
more(173879, "kielbasa sausage; smoked kielbasa; smoked kielbasa sausage; =turkey kielbasa sausage; polish kielbasa; polish kielbasa sausage; polish sausage; beef "
     "kielbasa")
more(171638, "=chicken meatball; =teriyaki chicken meatball; =asian style beef meatball; =asian style chicken meatball; italian style meatball")
more(167843, "pork shoulder butt roast; pork butt shoulder; boneless pork shoulder butt roast; boneless pork shoulder butt; boston butt pork roast; pork shoulder "
     "blade roast")
more(168286, "pork leg meat; boneless pork sirloin; pork sirloin; pork sirloin roast; pork sirloin tip roast; boneless pork sirloin roast; =pork loin meat")
more(167853, "pork belly spare rib; riblet; pork riblet; country pork rib")
more(173402, "=rib eye roast; =ribeye roast; scotch fillet")
more(173982, "boneless beef rump; =boneless beef shoulder roast; =shoulder roast")
more(174515, "boneless skinless turkey breast roast")
more(171077, "chicken breast filet; skinless boneless chicken breast; =chicken breast thigh")
more(171477, "baked chicken; cubed baked chicken; grilled chicken; cooked grilled chicken; =cooked chicken strip; fully cooked shredded chicken; smoked chicken; "
     "shredded poached chicken; poached chicken; cooked shredded chicken meat; rotisserie chicken breast; shredded rotisserie chicken; chopped cooked "
     "chicken; cooked rotisserie chicken; pulled chicken; leftover chicken; =cooked chicken turkey")
more(171287, "chicken egg; brown egg; fried egg; poached egg; pasteurised egg")
more(172183, "carton egg white; liquid egg white; pasteurized egg white; egg white from carton")
more(169247, "heart romaine; heart romaine lettuce; =spring mix lettuce; =spring mix salad green; =spring mix salad; =spring lettuce; =spring salad mix; =baby "
     "spring lettuce blend; dark lettuce; =herb salad")
more(168450, "solid pack pumpkin; canned pure pumpkin")
more(169295, "=butternut squash puree; butternut; =honeynut squash; cubed butternut squash")
more(170026, "jersey royal potato; jersey royal; purple potato; baby red potato; small red potato; =hash brown potato fresh; little potato; tiny potato; small "
     "yellow potato; small waxy potato; small baby potato; small new potato; dutch yellow potato; honey gold potato; baby gold potato; baby dutch yellow "
     "potato",
     own={"baby potato": {}, "baby red potato": {}, "baby gold potato": {}, "small baby potato": {}, "little potato": {}, "tiny potato": {}, "new potato": {}, "small new potato": {}, "creamer potato": {}, "fingerling potato": {}, "jersey royal potato": {}, "baby dutch yellow potato": {}, "petite potato": {}, "dutch baby potato": {}, "baby yukon gold potato": {}, "small waxy potato": {}})
more(170043, "=tater tot frozen")
more(169231, "=galangal root; =fresh galangal; knob ginger; =ginger garlic paste; =garlic ginger paste")
more(169230, "=garlic scape")
more(169994, "=garlic chive; =chinese garlic chive; =chinese chive; =nira")
more(170005, "=tokyo negi; =negi; =long green onion; =ramp")
more(169246, "baby leek; leek white; leek white part")
more(170000, "vidalia; walla walla onion")
more(170499, "asian shallot; thai shallot; banana shallot; french shallot; red shallot; echalion shallot")
more(170002, "=crispy asian shallot; =crispy asian fried shallot")
more(169957, "beansprout; fresh beansprout; mung beansprout; mung sprout")
more(170591, "pinenut; toasted pinenut; raw pine nut")
more(171330, "poppyseed; =white poppy seed")
more(169414, "flaxmeal; flaxseed meal ground; =golden linseed; ground linseed; golden flaxmeal; golden flax meal")
more(169291, "zucchinis; italian zucchini; baby courgette; green courgette; green zucchini; yellow zucchini; golden zucchini; pattypan squash; =patty pan squash; "
     "=crookneck squash")
more(168153, "kiwis; golden kiwi; kiwi fruit; green kiwi")
more(169394, "pepperoncinis; pickled pepperoncini; pickled pepperoncinis; =sliced banana pepper")
more(168837, "karo syrup; light karo syrup; karo light corn syrup; karo; white corn syrup; =maltose")
more(169698, "=custard powder; =instant clearjel; =clearjel")
more(169599, "=collagen peptide; =collagen; =collagen powder", own={"collagen peptide": {}, "collagen": {}, "collagen powder": {}})
more(173180, "=peanut butter protein powder; =collagen protein powder; =pea protein")
more(173592, "ranch dip; =light ranch dressing; =vegan ranch dressing; =vegan ranch")
more(171019, "italian vinaigrette; =red wine vinaigrette; =champagne vinaigrette; =light italian dressing")
more(174523, "=japanese barbecue sauce; =yakiniku sauce; =korean bbq sauce; =bulgogi sauce; =tonkatsu sauce; honey barbecue sauce; =char siu sauce")
more(171167, "teriyaki marinade; teriyaki glaze; =unagi sauce; =eel sauce; =soy vay teriyaki")
more(174529, "=vegetarian oyster sauce; =vegan oyster sauce; =mushroom oyster sauce; =vegetarian stir fry sauce")
more(174531, "thai fish sauce; vietnamese fish sauce; asian fish sauce; =vegan fish sauce")
more(172473, "low sodium light soy sauce; light sodium soy sauce")
more(171610, "vegan worcestershire sauce; worscestershire sauce; worchestershire sauce; worcester sauce; worchester sauce; worstershire sauce; lea perrin")
more(172234, "=karashi hot mustard; =karashi mustard; =karashi; =chinese hot mustard; american yellow mustard")
more(168561, "=dill relish; =dill pickle relish")
more(168558, "baby dill pickle; mini dill pickle; hamburger dill pickle", own={"baby dill pickle": {}, "mini dill pickle": {}})
more(170080, "pickled jalapano; =hot pickled cherry pepper; =pickled cherry pepper; =hot cherry pepper; =cherry pepper; =chipotle paste; =chipotle chili paste; "
     "=sauce from can chipotle in adobo sauce")
more(169096, "spanish green olive; pitted spanish green olive; pimento stuffed spanish olive; =manzanilla olive; pimiento stuffed spanish olive; pimento green "
     "olive; pitted green olive")
more(171985, "nova lox; nova smoked salmon; extra smoked salmon")
more(172448, "firm tofu cutlet; high protein tofu; super firm high protein tofu; =baked tofu; marinated tofu; pressed extra firm tofu; =marinated pressed tofu",
     own={"baked tofu": {}})
more(172449, "silken firm tofu; silken soft tofu; firm silken tofu; extra firm silken tofu; medium tofu; medium firm tofu; silken tofu firm; =egg tofu")
more(173800, "roasted chickpea; canned chick pea; chick pea; can garbanzo")
more(175204, "white northern bean; northern bean; =mixed bean; =three bean mix; =four bean mix")
more(173745, "dry white bean; dried large white bean; dried butter bean; =dry royal corona bean; =dried lima bean; =dried gigante bean; dry great northern bean; dry "
     "cannellini bean; =dried haricot bean; =dry lima bean")
more(170016, "=split green pea fresh; frozen baby pea; frozen petite pea; petite sweet pea; frozen petite green pea; frozen petit pois")
more(170010, "sugar pea")
more(170577, "sweetened flake coconut; sweetened coconut shred; angel flake coconut; sweetened desiccated coconut")
more(170170, "dried shredded coconut; shredded unsweetened coconut; =creamed coconut; unsweetened coconut chip; dried coconut flake; dried unsweetened coconut; "
     "dried unsweetened shredded coconut; unsweetened dried coconut")
more(170173, "canned full fat coconut milk; unsweetened coconut milk")
more(174832, "almond breeze almond milk; almondmilk; unsweetened almondmilk; vanilla almondmilk; unsweetened vanilla almondmilk; almond breeze; almond breeze "
     "almondmilk; almond breeze almondmilk coconutmilk; almond breeze almondmilk vanilla; almond breeze almondmilk coconutmilk original unsweetened; almond "
     "breeze almondmilk cashewmilk; almond breeze almondmilk cashewmilk original unsweetened; almond breeze original unsweetened almond milk")
more(2705403, "=vegan milk")
more(175215, "vanilla soy milk; plain soy milk")
more(170886, "low fat natural yogurt")
more(171284, "whole plain yogurt; plain whole yogurt; full fat natural yogurt")
more(171257, "full fat sour cream")
more(172346, "vegan butter stick; dairy free butter; =butter with canola oil spread; non dairy butter; vegan buttery stick; vegan margarine")
more(173430, "european style butter; european style unsalted butter; european butter; irish butter; =whipped butter")
more(173584, "all vegetable shortening; =vegan shortening; butter flavored crisco; =butter flavored shortening; vegetable shortening; =vegetable shortening butter "
     "flavored; =palm shortening; =palm oil shortening")
more(171401, "=beef dripping; =beef tallow; =tallow; =goose fat; =chicken fat; =schmaltz; =chicken schmaltz; =pork fat; =dripping; leaf lard; =suet; =beef suet; "
     "=beef fat")
more(174536, "=pork chicken stock; hot chicken broth; hot chicken stock; warm chicken broth; =homemade turkey stock; =veal stock; clear chicken broth; chicken stock "
     "broth; chicken broth stock; =no chicken stock; =vegetable chicken broth")
more(171563, "=concentrated vegetable stock; chicken bouillon paste; =beef bouillon paste; =beef stock powder; =beef bouillon powder; =vegeta; =chicken stock "
     "concentrate; =beef stock concentrate; =veggie stock concentrate; =vegetable stock concentrate; =mushroom stock concentrate; =mushroom stock cube")
more(174074, "=sauce from can chipotle chili in adobo sauce; =adobo sauce from can; =ranchero sauce")
more(171192, "=arrabbiata sauce; tomato basil pasta sauce; =red pasta sauce")
more(174524, "fresh tomato salsa; mild salsa; hot salsa; medium salsa; red salsa; restaurant style salsa; fresh salsa; chunky salsa; =peach salsa; =mango salsa; "
     "=corn salsa; =black bean salsa; easy red salsa; jarred salsa; roasted salsa; =pineapple salsa")
more(174289, "garlic hummus; roasted red pepper hummus; =jalapeno hummus; =jalapeno lime hummus; plain hummus; classic hummus; =sabra hummus; =red pepper hummus; "
     "roasted garlic hummus")
more(171579, "=pistachio pesto; =kale pesto; =vegan pesto; =arugula pesto; =cilantro pesto; =walnut pesto; =pesto genovese; =red pesto; =sun dried tomato pesto; "
     "prepared basil pesto; jarred pesto")
more(172718, "oreos; chocolate sandwich cookie; chocolate creme filled cookie; =golden oreo; =golden oreo cookie; =mint oreo; mini oreo; mini oreo cookie; oreo "
     "crumb; oreo cookie crumb; =chocolate cookie crumb; =chocolate wafer cookie; =chocolate graham cracker crumb; =gluten free oreo; oreo thin; =birthday "
     "cake oreo; =peanut butter oreo; =chocolate cream filled sandwich cookie", own={"mini oreo": {}, "mini oreo cookie": {}, "oreo thin": {}})
more(174957, "honey graham cracker; honey graham cracker crumb; honey graham; honey maid graham cracker; =gluten free graham cracker; =gluten free graham cracker "
     "crumb; =cinnamon graham cracker; graham crumb; graham wafer crumb; graham wafer; =teddy graham")
more(174974, "nilla wafer crumb; vanilla wafer cookie", {"cup crushed": 80}, cup=80, also={"cup crushed": "crumbs, fdc 174973", "cup": "crumbs, fdc 174973"})
more(167766, "cherry for garnish; maraschino cherry; luxardo cherry; =cocktail cherry", cup=160, also={"cup": FNDDS + " 2709229"})
more(174982, "buttery cracker; ritz style cracker; ritz cracker crushed; =crackers such as ritz; ritz brand cracker; crushed ritz cracker; buttery round cracker; "
     "=town house cracker; reduced fat ritz cracker")
more(172746, "=water cracker; =gluten free cracker; =matzo; =matzoh", own={"matzo": {"each": 28, "sheet": 28}, "matzoh": {"each": 28, "sheet": 28}})
more(168784, "french vanilla instant pudding mix; =banana cream pudding mix; =instant banana cream pudding mix; =banana cream instant pudding mix; =banana pudding "
     "mix; =cheesecake pudding mix; =instant cheesecake pudding mix; =lemon pudding mix; =instant lemon pudding mix; =butterscotch pudding mix; =instant "
     "butterscotch pudding mix; =pistachio pudding mix; =instant pistachio pudding mix; =coconut cream pudding mix; =instant coconut cream pudding mix; "
     "=white chocolate pudding mix; =instant white chocolate pudding mix; jell o vanilla pudding; =instant pudding mix; =cooky n cream instant pudding mix; "
     "=cooky cream instant pudding mix")
more(168779, "=instant chocolate fudge pudding mix; =chocolate fudge pudding mix; =chocolate fudge instant pudding mix; jell o chocolate pudding")
more(174946, "=dark chocolate cake mix; =dark chocolate fudge cake mix; =chocolate fudge cake mix; =german chocolate cake mix; =triple chocolate cake mix; =milk "
     "chocolate cake mix; =pumpkin cake mix")
more(169594, "=dark chocolate cocoa powder; =double dark cocoa; =double dark cocoa blend; =triple cocoa blend")
more(169593, "baking cocoa; =cacao; =raw cacao; =raw cacao powder")
more(168844, "=decorating icing; =white decorating icing; =vanilla buttercream; =strawberry frosting; =lemon frosting; =cookie icing")
more(2710276, "=light chocolate syrup; =chocolate fudge sauce; =chocolate fudge topping; =fudge topping")
more(167687, "whip topping; =coconut whipped topping; =truwhip; non dairy whipped topping; dairy free whipped topping")
more(2705598, "=coconut whipped cream; =vegan whipped cream; =dairy free whipped cream; fresh whipped cream; sweetened whipped cream; homemade whipped cream; light "
     "whipped cream")
more(167575, "=chocolate ice cream; =coffee ice cream; =vegan vanilla ice cream; =strawberry ice cream; =vegan ice cream; =gelato; =vanilla frozen yogurt; =dairy "
     "free ice cream; =dairy free vanilla ice cream; =coconut ice cream; =peppermint ice cream; =mint chocolate chip ice cream; vanilla bean ice cream; "
     "=caramel ice cream; =pistachio ice cream; =vanilla gelato; =cooky cream ice cream; =cherry ice cream; =butter pecan ice cream; =cinnamon ice cream; "
     "=frozen yogurt; light vanilla ice cream")
more(170898, "=crumbled cotija")
more(171247, "vegetarian parmesan; parmigianno reggiano; parmesan shred; parmesan wedge; =vegetarian italian style hard cheese; =italian style hard cheese; "
     "=vegetarian hard cheese")
more(171251, "=reduced fat swiss cheese; swiss cheese slice; swiss slice; baby swiss; baby swiss cheese")
more(170844, "=hot pepper monterey jack cheese; hot pepper jack cheese; pepperjack; pepperjack cheese; =habanero jack cheese")
more(168458, "=crispy seaweed; =seaweed snack; =seaweed snack chip; =roasted seaweed snack; =korean seaweed; nori strip; shredded nori; =shredded nori seaweed; "
     "=nori flake")
more(168436, "=mushroom powder; =dried wild mushroom; =dried mixed mushroom; =dried forest mushroom; =shiitake powder; =shiitake mushroom powder; =porcini powder; "
     "=porcini mushroom powder")
more(170182, "raw pecan half; roasted pecan half")
more(170184, "pistachio nut; pistachio kernel; roasted shelled pistachio; raw shelled pistachio")
more(169640, "=hot honey; =hot honey sauce; set honey")
more(169661, "real maple syrup; =honey or maple syrup")
more(171903, "sweetened cranberry juice; =white cranberry juice")
more(168412, "radicchio head; escarole leaf")
more(170406, "collard leaf; collard green leaf")
more(168566, "fresh tomatillo; green tomatillo; husked tomatillo")
more(169949, "=pluot; stone plum; =damson; =damson plum")
more(171688, "crisp apple; semi sweet apple; eating apple; sweet crisp apple; crisp red apple; crisp sweet apple; pink lady; granny smith; honeycrisp; cosmic crisp "
     "apple; jazz apple; grated apple; cooked apple; dessert apple; =crab apple; opal apple; empire apple; rome apple; jonathan apple; russet apple")
more(174683, "black grape; white grape; purple grape; seedless green grape; seedless red grape; seedless black grape; red green grape; cotton candy grape; red globe "
     "grape")
more(171719, "dark red cherry; bing cherry; dark cherry; red cherry; rainier cherry; frozen dark cherry; frozen dark sweet cherry")
more(174665, "black mission dried fig; dried black mission fig; dried mission fig; dried turkish fig; dried black fig; =dried calimyrna fig")
more(173021, "black mission fig; mission fig; fresh black mission fig; black fig; fresh black fig; brown turkey fig; ripe fig; purple fig")
more(171722, "whole cranberr; raw cranberr; fresh or frozen cranberr; whole fresh cranberr")
more(171723, "dried sweetened cranberr; sweetened dried cranberr; =reduced sugar dried cranberr; =50 less sugar craisin; =less sugar craisin")
more(168165, "dried sultana; =mixed dried fruit; =dried mixed fruit; =dried fruit")
more(171711, "=boysenberr; =mulberr")
more(170150, "white black sesame seed; hulled sesame seed; unhulled sesame seed; =benne seed; toasted black sesame seed; white toasted sesame seed; roasted white "
     "sesame seed")
more(170189, "tahini sesame seed paste; tahini sesame paste; sesame seed paste; sesame tahini")
more(168588, "=sunflower seed butter; =sunflower butter; =sun butter; =sunbutter; =creamy sunflower seed butter; =hazelnut butter; =unsweetened almond butter; "
     "=walnut butter; =creamy cashew butter; =raw almond butter; =pistachio butter")
more(170581, "raw hazelnut; peeled hazelnut; skinned hazelnut; =filbert; blanched roasted hazelnut; whole hazelnut")
more(172430, "roasted salted peanut; unsalted dry roasted peanut half; lightly salted peanut; roasted unsalted peanut; cocktail peanut; =honey roasted peanut; dry "
     "roasted salted peanut; salted roasted peanut; salted dry roasted peanut; skinless peanut; blanched peanut")
more(170162, "roasted salted cashew; salted cashew; raw unsalted cashew; roasted unsalted cashew; raw whole cashew; cashew piece; salted roasted cashew; raw cashew "
     "piece; cashew half; whole raw cashew; lightly salted cashew; dry roasted cashew")
more(170562, "roasted sunflower seed; toasted sunflower seed; hulled sunflower seed; raw sunflower kernel")

# Foods USDA lists that recipes ask for and the app did not have.
r(175199, "dried pinto bean; dry pinto bean; pinto bean dried; pinto bean dry; uncooked pinto bean", new=("Dry pinto beans", NUT, "1/4 cup", 48.25))
r(169583, "m m; milk chocolate m m; m m candy; mini m m; miniature m m; plain m m; holiday m m; pastel m m; easter m m; christmas m m; red green m m; =chocolate "
  "candy; =candy coated chocolate; =smarties", {"each": 0.7}, new=("M&M's, milk chocolate", SWEET, "1/4 cup", 52))
r(169582, "peanut m m", {"each": 2}, new=("M&M's, peanut", SWEET, "1/4 cup", 42.5))
r(168763, "peanut butter cup; reese peanut butter cup; reese; reeses peanut butter cup; mini peanut butter cup; miniature peanut butter cup; miniature reeses "
  "peanut butter cup; mini reese peanut butter cup; reese peanut butter cup miniature; =vegan peanut butter cup; chocolate peanut butter cup; mini reese "
  "cup",
  {"each": 17}, own={"mini peanut butter cup": {"each": 7}, "miniature peanut butter cup": {"each": 7}, "miniature reeses peanut butter cup": {"each": 7}, "mini reese peanut butter cup": {"each": 7}, "reese peanut butter cup miniature": {"each": 7}, "mini reese cup": {"each": 7}})
r(168764, "reese piece; =peanut butter candy", {"each": 0.8}, new=("Reese's Pieces", SWEET, "1/4 cup", 47), cup=188, also={"cup": "4 times USDA's quarter cup"})
r(167565, "butterfinger; butterfinger candy bar; butterfinger candy; butterfinger bar; crushed butterfinger",
  {"each": 60, "bar": 60}, new=("Butterfinger bar", SWEET, "1 fun size bar", 18))
r(168757, "=toffee; =toffee bit; =heath toffee bit; =heath bit; =heath bar; =heath toffee; =english toffee bit; =english toffee; =heath candy bar; =heath milk "
  "chocolate toffee bit; skor bar; =chocolate toffee bit; =toffee piece; =toffee chip", {"each": 39, "bar": 39}, new=("Toffee, chocolate-covered", SWEET, "1 bar", 39))
r(168765, "rolo; rolo candy; rolo caramel", {"each": 6}, new=("Rolo candies", SWEET, "7 pieces", 42))
r(167990, "candy cane; crushed candy cane; peppermint candy; crushed peppermint candy; peppermint candy cane; crushed peppermint candy cane; =crushed peppermint; "
  "hard candy; starlight mint; peppermint crunch; =peppermint crunch piece; =peppermint bit; crushed candy cane piece; =peppermint piece; =jolly rancher; "
  "mini candy cane; butterscotch hard candy; peppermint stick; peppermint hard candy; =peppermint baking chip",
  {"each": 6}, own={"candy cane": {}, "peppermint candy cane": {}, "mini candy cane": {}, "peppermint stick": {}})
r(167991, "jelly bean; jellybean; mini jelly bean; easter jelly bean", {"each": 2.8, "small": 1.1, "large": 2.8})
r(167989, "gumdrop; gummy bear; gummy worm; =gummy candy; =jelly candy; =gummy; =spice drop",
  {"each": 3.6}, own={"gummy bear": {"each": 2.2}, "gummy worm": {"each": 7.4}, "gummy candy": {}, "jelly candy": {}, "gummy": {}, "spice drop": {}})
r(174948, "brownie mix; fudge brownie mix; dry brownie mix; box brownie mix; boxed brownie mix; chocolate brownie mix; dark chocolate brownie mix; milk chocolate "
  "brownie mix; =gluten free brownie mix; family size brownie mix; chewy fudge brownie mix; brownie mix plus ingredient",
  {"package": 610, "box": 610, "each": 610}, new=("Brownie mix, dry", GRAIN, "1 oz", 28.35), also={"package": "21.5 oz", "box": "21.5 oz", "each": "the box, 21.5 oz"})
r(172713, "brownie; chocolate brownie; baked brownie; cooked brownie; fudge brownie; brownie bite; prepared brownie",
  {"large": 56, "each": 56}, own={"brownie bite": {}})
r(2705699, "dulce de leche; dulce leche; =cajeta; canned dulce de leche; =caramel sauce dulce de leche",
  new=("Dulce de leche", SWEET, "1 tbsp", 19), cup=300, also={"cup": "USDA's cup"})
r(173044, "guava; fresh guava; ripe guava", {"each": 55}, new=("Guava, raw", FRUIT, "1 fruit", 55))
r(170400, "celeriac; celery root; celery root bulb", new=("Celeriac, raw", VEG, "1/2 cup", 78))
r(168571, "nopale; nopal; nopales; cactus paddle; nopal cactus; nopales cactus paddle; nopale cactus paddle; fresh nopale; cooked nopale; =canned nopale",
  new=("Nopales (cactus), raw", VEG, "1 cup, sliced", 86))
r(169108, "passionfruit; passion fruit; passion fruit pulp; passionfruit pulp; ripe passionfruit; =passion fruit puree; =passionfruit puree; fresh passion fruit "
  "pulp", {"each": 18}, new=("Passion fruit, raw", FRUIT, "1 fruit", 18))
r(169941, "persimmon; fuyu persimmon; hachiya persimmon; ripe persimmon; =persimmon pulp; =persimmon puree; ripe fuyu persimmon",
  {"each": 168}, new=("Persimmon, raw", FRUIT, "1 fruit", 168))
r(171258, "eggnog; egg nog; prepared eggnog; light eggnog; =vegan eggnog; =dairy free eggnog; store bought eggnog", new=("Eggnog", BEV, "1/2 cup", 127))
r(167787, "pomegranate juice; unsweetened pomegranate juice; 100 pomegranate juice; pom juice; =pomegranate blueberry juice",
  new=("Pomegranate juice", BEV, "1/2 cup", 124.5))
r(171697, "apricot; fresh apricot; ripe apricot; whole apricot", {"each": 35})
r(168442, "french fry; frozen french fry; frozen fry; french fries; frozen french fries; fries; =frozen steak fry; =waffle fry; =frozen crinkle cut fry; "
  "shoestring french fry; =crinkle cut french fry; =frozen waffle fry; =crinkle cut fry; oven fry; =steak fry; frozen shoestring fry",
  {"each": 8.9, "strip": 8.9}, new=("French fries, frozen, unprepared", VEG, "10 fries", 89))
r(170402, "chayote; chayote squash; =mirliton", {"each": 203}, new=("Chayote, raw", VEG, "1 cup, pieces", 132))
r(169974, "gobo; burdock root; burdock; gobo burdock root", {"each": 156}, new=("Burdock root, raw", VEG, "1 cup, pieces", 118))
r(167525, "tostada; tostada shell; corn tostada; corn tostada shell; crispy corn tostada", {"each": 12.3}, new=("Tostada shells, corn", GRAIN, "1 tostada", 12.3))
r(170377, "fava bean; broad bean; fresh fava bean; frozen broad bean; shelled fava bean; podded broad bean; frozen fava bean; shelled fresh fava bean; =double "
  "podded broad bean", new=("Fava beans, fresh", NUT, "1/2 cup", 54.5))
r(174218, "octopus; baby octopus; =boiled octopus; octopus tentacle; =sashimi octopus", new=("Raw octopus", FISH, "3 oz", 85))
r(175163, "yellowtail; =hamachi; sashimi grade yellowtail; yellowtail fillet; =amberjack; =buri", new=("Raw yellowtail", FISH, "3 oz", 85))
r(175119, "mackerel; mackerel fillet; atlantic mackerel; =horse mackerel; =atlantic horse mackerel; =aji",
  {"each": 112, "fillet": 112}, new=("Raw mackerel", FISH, "1 fillet", 112))
r(172951, "spam; =luncheon meat; =pork luncheon meat", new=("Spam, canned", MEAT, "2 oz", 56))
r(2710103, "wasabi paste; wasabi; prepared wasabi; =wasabi powder; =horseradish wasabi", new=("Wasabi paste", COND, "1 tsp", 5), trace=True)
r(171646, "granola; homemade granola; healthy granola; vanilla granola; =gluten free granola; =grain free granola; =maple granola; =granola choice; =favorite "
  "granola; =honey granola; =chocolate granola; =vegan granola", new=("Homemade granola", GRAIN, "1/4 cup", 30.5))
r(2707811, "cornbread; prepared cornbread; cooked cornbread; crumbled cornbread; baked cornbread; =cornbread cube; =cubed cornbread; day old cornbread; stale "
  "cornbread; corn bread; =cornbread crumb; =cornbread muffin; cooled cornbread", new=("Cornbread", GRAIN, "1 piece", 65), own={"cornbread muffin": {}})
r(171414, "french dressing; =catalina dressing; =french salad dressing; =catalina salad dressing", new=("French dressing", COND, "2 tbsp", 32))
r(167577, "=sherbet; orange sherbet; =lime sherbet; =rainbow sherbet; =raspberry sherbet; =pineapple sherbet; =sorbet; =raspberry sorbet; =lemon sorbet; =mango "
  "sorbet")
r(168178, "fruit cocktail; canned fruit cocktail; =canned fruit; =tropical fruit cocktail; =canned mixed fruit",
  new=("Fruit cocktail, canned, drained", FRUIT, "1/2 cup", 107))
r(170685, "buckwheat groat; raw buckwheat groat; buckwheat; kasha; buckwheat kernel; hulled buckwheat; =raw buckwheat; roasted buckwheat; toasted buckwheat; "
  "=whole buckwheat", new=("Dry buckwheat groats", GRAIN, "1/4 cup", 41))
r(169773, "potsticker; frozen potsticker; =frozen dumpling; =dumpling; frozen wonton; =gyoza; =frozen gyoza; =frozen chicken potsticker; =pot sticker; =frozen "
  "pot sticker; =frozen vegetable potsticker; =frozen vegetable dumpling; =frozen mini wonton; =semolina dumpling",
  {"each": 29}, new=("Potstickers, pork and vegetable, frozen", PREP, "5 pieces", 145), own={"frozen mini wonton": {}, "dumpling": {}, "semolina dumpling": {}, "frozen dumpling": {}})
r(169779, "pierogy; pierogi; frozen pierogy; =mini pierogy; cheese pierogi; =pierogies; =frozen pierogies",
  {"each": 38}, new=("Pierogies, potato or cheese, frozen", PREP, "3 pierogies", 114), own={"mini pierogy": {}})
r(174687, "ripe jackfruit; fresh jackfruit", new=("Jackfruit, raw", FRUIT, "1 cup, sliced", 165))
r(174902, "=biscuit baking mix; =all purpose baking mix; buttermilk biscuit mix; =gluten free baking mix; =gluten free bisquick; =heart smart bisquick; =baking "
  "mix bisquick; =biscuit baking mix bisquick; =red lobster biscuit mix; =gluten free biscuit mix; =gluten free all purpose baking mix; =original "
  "bisquick; =bisquick baking mix", new=("Biscuit mix, dry", GRAIN, "1/3 cup", 40))
r(172811, "graham cracker crust; graham cracker pie crust; prepared graham cracker crust; =graham crust; =premade graham cracker crust; =ready made graham "
  "cracker crust; =9 inch graham cracker crust; =oreo pie crust; =chocolate graham cracker crust; =oreo crust; =gluten free graham cracker crust; "
  "=chocolate cookie pie crust; =chocolate cookie crust; =shortbread pie crust; =shortbread crust; =prepared chocolate cookie pie crust; =oreo cookie "
  "crust; =cooky crumb crust", {"each": 244}, new=("Pie crust, graham cracker", GRAIN, "1/8 of a 9 inch crust", 30))
r(170199, "corned beef brisket; corned beef brisket flat; =uncooked corned beef; raw corned beef brisket; =corned beef roast; =corned beef round",
  new=("Raw corned beef brisket", MEAT, "4 oz", 113))
r(170200, "corned beef; cooked corned beef; deli corned beef; sliced corned beef; leftover corned beef; =shredded corned beef; =chopped corned beef; cooked "
  "corned beef brisket; corned beef cooked", {"slice": 28}, also={"slice": "an ounce"})
r(170204, "pastrami; beef pastrami; deli pastrami; sliced pastrami", {"slice": 28}, new=("Pastrami, beef", MEAT, "2 slices", 56))
r(173702, "imitation crab; imitation crab meat; surimi; crab stick; imitation crab stick; kanikama; flake style imitation crab; seafood stick; crab flavored "
  "seafood", own={"crab stick": {}, "imitation crab stick": {}, "seafood stick": {}})
r(173227, "black tea; brewed black tea; hot black tea; brewed tea; strong black tea; strong brewed black tea; hot tea; cold tea; =earl grey tea; =chai tea; "
  "=brewed chai tea; =breakfast tea; =english breakfast tea; =strong tea; =hot chai tea; freshly brewed black tea; =brewed earl grey tea",
  {"cup": 237}, also={"cup": "a cup"}, own={"black tea": {"cup": 237}, "chai tea": {"cup": 237}})
r(171917, "brewed green tea; hot green tea; =brewed white tea; =brewed jasmine tea")
r(171540, "cream of celery soup; condensed cream of celery soup; cream of celery; condensed cream celery soup",
  {"can": 305}, new=("Soup, cream of celery, condensed", PREP, "1/2 cup", 126))
r(168841, "caramel sauce; caramel topping; =salted caramel sauce; =salted caramel topping; butterscotch sauce; butterscotch topping; =caramel syrup; caramel ice "
  "cream topping; =coconut caramel sauce; =sea salt caramel sauce", new=("Caramel or butterscotch sauce", SWEET, "2 tbsp", 41))
r(174783, "sweet potato chip", {"each": 2}, new=("Sweet potato chips, unsalted", GRAIN, "1 oz", 28.35), cup=25, also={"each": FNDDS + " 2709710", "cup": FNDDS + " 2709710"})
r(173344, "pulled pork in barbecue sauce; bbq pulled pork; barbecue pulled pork; cooked barbecue pulled pork", new=("Pulled pork in barbecue sauce", MEAT, "1/2 cup", 124.5))
r(2706366, "dried shrimp; dry shrimp; =dried mini shrimp; =dried baby shrimp; small dried shrimp; =dried shrimp powder; chinese dried shrimp; =sakura shrimp; "
  "=dried sakura shrimp", new=("Shrimp, dried", FISH, "2 tbsp", 16.9))
r(172216, "reduced fat mexican cheese; reduced fat mexican cheese blend; reduced fat mexican blend cheese; low fat mexican cheese; reduced fat mexican blend; "
  "reduced fat shredded mexican cheese; shredded reduced fat mexican cheese; light mexican cheese; =reduce fat mexican cheese blend; 2 mexican cheese; "
  "=reduced fat shredded mexican blend cheese", new=("Cheese, Mexican blend, reduced fat", DAIRY, "1/4 cup", 28))
r(172344, "light butter; reduced fat butter; low fat butter; light unsalted butter; light butter spread", new=("Butter, light, unsalted", DAIRY, "1 tbsp", 14))
r(2705762, "light cream cheese; light plain cream cheese; reduced fat cream cheese; low fat cream cheese; less fat cream cheese; neufchatel; neufchatel cheese; 1 "
  "3 less fat cream cheese; 1 3 fat cream cheese; light cream cheese spread; =whipped light cream cheese; light soft cheese",
  {"package": 226.8, "block": 226.8, "brick": 226.8}, also={"package": "8 oz", "block": "8 oz", "brick": "8 oz"}, new=("Cream cheese, light", DAIRY, "2 tbsp", 30))
r(170682, "amaranth; amaranth grain; whole grain amaranth; dry amaranth", new=("Dry amaranth", GRAIN, "1/4 cup", 48.25))
r(167785, "mango nectar; =mango juice", new=("Mango nectar, canned", BEV, "1/2 cup", 125.5))
r(169893, "vegan bacon bit; meatless bacon bit; =imitation bacon bit; =bacon flavored bit; =vegetarian bacon bit; =bac os", new=("Bacon bits, meatless", PREP, "1 tbsp", 7))
r(167763, "tamarind; tamarind pulp; tamarind pod; fresh tamarind; =seedless tamarind pulp", {"each": 2}, new=("Tamarind pulp", FRUIT, "1/4 cup", 30))
more(170043, "tater tot; frozen potato puff; potato tot")
more(169214, "cream style corn; creamed corn; canned cream style corn; canned creamed corn")
more(169230, "fat garlic; fat garlic clove; juicy garlic clove; plump garlic; plump garlic clove; juicy garlic")
more(170499, "fat shallot; extra fat shallot")
more(171009, "japanese kewpie mayonnaise; japanese kewpie mayo; kewpie japanese mayonnaise; kewpie japanese mayo")
more(170108, "sweet mini bell pepper; mixed colour pepper; mixed color bell pepper", own={"sweet mini bell pepper": {}})
more(170457, "sweet cherry tomato; mixed colour tomato; mixed colour cherry tomato", own={"sweet cherry tomato": {"each": 17, "small": 17}})
more(170000, "mixed colour onion")
more(169291, "mixed colour courgette; mixed colour zucchini")
more(168570, "whole dried red chili pepper; dried red chili pepper")
more(168877, "raw jasmine rice")
more(172806, "=whole wheat seasoned bread crumb")
more(169742, "pad thai rice noodle; thai rice vermicelli noodle; thai rice noodle; thai rice vermicelli")
more(171401, "=fat dripping; =turkey fat")
more(174832, "unflavored almond milk; unsweetened unflavored almond milk")
more(173757, "cooked chickpea; cooked garbanzo bean; home cooked chickpea; cooked drained chickpea")
more(168917, "cooked red quinoa; cooked white quinoa; cooked tri color quinoa; cooked tricolor quinoa")
more(172421, "cooked puy lentil; cooked french lentil; cooked green lentil; cooked brown lentil; cooked black lentil; cooked beluga lentil; cooked black beluga "
     "lentil; steamed lentil")
r(171971, "small cooked prawn; cooked peeled prawn; frozen cooked prawn; cooked king prawn; frozen cooked peeled prawn; cooked prawn; small frozen cooked peeled "
     "prawn; cooked shrimp; cooked baby shrimp; salad shrimp")
more(172420, "black beluga lentil; beluga lentil; dry black lentil; dried puy lentil; dried french lentil")
more(168448, "pumpkin flesh; diced pumpkin; pumpkin cube; pumpkin seeded")
r(168184, "canned mandarin orange; mandarin orange in juice; canned mandarin orange segment; mandarin segment in juice; canned mandarin; canned mandarin segment",
  new=("Mandarin oranges, canned, drained", FRUIT, "1/2 cup", 94.5), drained=-1)
r(170069, "winter melon; wax gourd; waxgourd; ash gourd; fresh winter melon", new=("Winter melon (wax gourd), raw", VEG, "1 cup, cubes", 132))
r(168393, "bitter melon; bitter gourd; goya melon", {"each": 124}, new=("Bitter melon, raw", VEG, "1 cup, pieces", 93))
more(172553, "~lamb")
more(174372, "=lamb rib chop; =lamb rib")
more(168570, "=piquin pepper; =piquin chili pepper")
more(170932, "pepper flake; hot pepper flake")
more(168372, "~chinese sausage; ~lap cheong; ~lean chinese sausage")
more(170847, "=light mozzarella cheese; =light mozzarella; =reduced fat mozzarella cheese; =reduced fat mozzarella; =low fat mozzarella cheese; =reduced fat grated mozzarella cheese; "
     "=light grated mozzarella cheese; =reduced fat shredded mozzarella cheese; =low fat grated mozzarella cheese; =low fat shredded mozzarella cheese")
more(2705762, "light or regular cream cheese; low fat soft cheese; reduced fat soft cheese")
more(171206, "~beef bone; ~marrow bone; ~beef marrow bone; ~soup bone; ~beef soup bone; ~beef neck bone; ~oxtail")
more(172448, "~bean curd skin; ~tofu skin; ~yuba; ~bean curd stick; ~dried bean curd; ~fermented bean curd; ~dried tofu")
more(170393, "~carrot top; ~carrot green")
more(171320, "~cinnamon sweet bit; ~cinnamon bit")
# A leaf of fenugreek weighs what a leaf of oregano does (fdc 171328): a teaspoon is a gram, not the 3.7 of the seed.
more(171324, "=fenugreek leaf; =dried fenugreek leaf; =kasoori methi; =kasuri methi; =methi leaf", own={k: {"tsp": 1, "tbsp": 3} for k in ("fenugreek leaf", "dried fenugreek leaf", "kasoori methi", "kasuri methi", "methi leaf")})
# What is left of these when the liquid of the can is poured off is not in USDA's tables, so a drained can asks.
for _wet in (168386, 169094, 169096, 169126, 169145, 169210, 169701, 170016, 170067, 168569, 172421):
    more(_wet, drained=-1)
# From a can: more salt than the fresh ones, so they are foods of their own. ``drained`` is USDA's can without its liquid over the whole can.
r(169254, "canned mushroom; canned sliced mushroom; canned button mushroom; can mushroom; can sliced mushroom", {"can": 132}, new=("Mushrooms, canned, drained", VEG, "1/2 cup", 78))
r(170013, "canned pea; canned green pea; canned sweet pea; can pea; can green pea; can sweet pea", {"can": 313}, new=("Peas, green, canned, drained", VEG, "1/2 cup", 87.5), drained=0.65)
r(169966, "canned beet; canned sliced beet; canned diced beet; can beet; can sliced beet; canned beetroot", {"can": 294, "slice": 8}, new=("Beets, canned, drained", VEG, "1/2 cup, slices", 85), drained=0.67)
r(169143, "canned green bean; can green bean; canned cut green bean; canned french cut green bean; canned french style green bean", {"can": 262}, new=("Green beans, canned, drained", VEG, "1/2 cup", 67.5), drained=0.62)
r(170396, "canned carrot; can carrot; canned sliced carrot", {"can": 284}, new=("Carrots, canned, drained", VEG, "1/2 cup, slices", 73), drained=0.625)
r(170444, "canned potato; can potato; canned whole potato; canned new potato; canned sliced potato", {"each": 35}, new=("Potatoes, canned, drained", VEG, "1/2 cup", 90), drained=-1)
r(169286, "canned spinach; can spinach", new=("Spinach, canned, drained", VEG, "1/2 cup", 107), drained=-1)
r(169207, "canned asparagus; can asparagus; canned asparagus spear", {"can": 248, "spear": 18}, new=("Asparagus, canned, drained", VEG, "1/2 cup", 121), drained=0.6)
r(169930, "canned peach; can peach; canned sliced peach; canned diced peach; peach in juice; canned peach slice; sliced peach in juice; can sliced peach; =peach in syrup; canned peach half", drained=-1)
r(169936, "canned pear; can pear; canned sliced pear; canned diced pear; pear in juice; =pear in syrup; canned pear half", drained=-1)
r(172882, "condensed tomato soup; tomato soup; can tomato soup; canned tomato soup; canned condensed tomato soup", {"can": 294}, new=("Soup, tomato, condensed", PREP, "1/2 cup", 121), also={"can": "10.75 oz"}, cup=242)
r(170569, "brazil nut; brazilnut", {"each": 5}, new=("Brazil nuts", NUT, "1 oz (6 nuts)", 28.35))
r(170160, "almond paste; =marzipan", new=("Almond paste", SWEET, "1 oz", 28.35))
r(168446, "potato flour", new=("Potato flour", GRAIN, "1/4 cup", 40))
more(169214, "canned yellow corn; can yellow corn; can cream corn; canned cream corn; yellow corn drained")
more(171247, "freshly grated parmesan cheese")
more(170932, "korean pepper flake; =korean red pepper flake")
more(168570, "=arbol pepper; =arbol chili pepper; =chile de arbol pepper")
more(170106, "fresno chili pepper")
more(171688, "honey crisp apple; honey crisp")
more(173435, "chevre cheese")
more(169247, "romain lettuce; romain")
more(173904, "rolled old fashioned oat; old fashioned rolled oat")
r(173760, "canned black eyed pea; can black eyed pea; canned blackeyed pea; canned black eye pea; canned cowpea; can blackeyed pea", {"can": 266}, new=("Black-eyed peas, canned", NUT, "1/2 cup", 120), also={"can": "drained kidney beans, fdc 174285"}, drained=0.61)

# ------------------------------------------------------------------ Marks, as on the same kind of food in the built-in list
_BROTHS = ("Chicken broth, reduced sodium", "Chicken broth, regular", "Beef broth, reduced sodium", "Beef broth, regular", "Vegetable broth")
# Without added salt is far less than "reduced sodium": USDA's low sodium chicken broth has 72 mg a cup, the reduced one 554.
r(171609, "unsalted chicken broth; unsalted chicken stock; unsalted broth; unsalted stock; no salt added chicken broth; no salt added chicken stock; no salt added broth; no salt added stock; "
          "no sodium chicken broth; salt free chicken broth; salt free chicken stock; =unsalted vegetable broth; =unsalted vegetable stock; =no salt added vegetable broth; =no salt added vegetable stock; "
          "=salt free vegetable broth; =salt free vegetable stock; =unsalted beef broth; =unsalted beef stock; =no salt added beef broth; =no salt added beef stock; =unsalted turkey stock; =unsalted bone broth; =unsalted chicken bone broth")
r(171278, "goat milk", new=("Milk, goat", DAIRY, "1 cup", 244))
more(172223, "=paneer cheese; =paneer cube; ~halloumi cheese")
r(171541, "cheddar soup; cheddar cheese soup; condensed cheddar cheese soup; condensed cheese soup; condensed cheddar soup; nacho cheese soup", {"can": 305}, new=("Soup, cheese, condensed", PREP, "1/2 cup", 124), also={"can": "10.75 oz"}, cup=248)
r(171304, "whole milk greek yogurt; full fat greek yogurt; whole milk plain greek yogurt; plain whole milk greek yogurt; greek yogurt whole milk; full fat plain greek yogurt; plain full fat greek yogurt", new=("Greek yogurt, plain, whole milk", DAIRY, "1 cup", 245), cup=245,
  also={"cup": "a cup of plain yogurt, fdc 170887"})
r(170845, "whole milk mozzarella; whole milk mozzarella cheese; bocconcini; bocconcini mozzarella; fresh bocconcini mozzarella; bocconcini cheese", new=("Cheese, mozzarella, whole milk", DAIRY, "1 oz", 28.35), cup=112,
  also={"cup": "shredded"}, own={k: {} for k in ("bocconcini", "bocconcini mozzarella", "fresh bocconcini mozzarella", "bocconcini cheese")})
r(175247, "low sodium pinto bean; reduced sodium pinto bean; no salt added pinto bean; unsalted pinto bean", {"can": 277}, new=("Pinto beans, canned, low sodium", NUT, "1/2 cup", 120), also={"can": "drained pinto beans, fdc 174286"}, drained=0.627)
r(168174, "sweetened strawberry; frozen sweetened strawberry; frozen sweetened sliced strawberry; sweetened sliced strawberry; strawberry in syrup", {"package": 284}, new=("Strawberries, frozen, sweetened", FRUIT, "1/2 cup", 127.5))
r(171696, "sweetened applesauce", new=("Applesauce, sweetened", FRUIT, "1/2 cup", 123))
more(169736, "rigatoni pasta; rigatoni noodle")
more(170051, "fire roasted diced tomato in juice; diced tomato in juice; tomato in juice; whole tomato in juice")
more(169714, "=1 1 gluten free flour blend; =1 1 gluten free flour; =shiratamako; =joshinko; =mochiko")
more(169583, "m ms minis; m ms; mini m ms; m m minis; m m s minis")
more(168434, "baby portabello mushroom; portabella baby mushroom; cremini baby bella mushroom; baby portabella mushroom")
more(173988, "filet mignon beef tenderloin steak; beef tenderloin filet mignon; filet mignon steak")
more(168726, "beef top sirloin; beef top sirloin steak; top sirloin beef")
more(168906, "buckwheat soba noodle; buckwheat noodle; buckwheat soba")
more(173190, "merlot wine; cabernet wine; pinot noir wine; malbec; malbec wine")
more(169709, "minute white rice")
more(174536, "canned chicken broth; canned chicken stock")
more(169736, "fettuccini pasta; fettuccini; fettuccini noodle")
_SOUPS = ("Soup, cream of mushroom, condensed", "Soup, cream of chicken, condensed", "Soup, cream of celery, condensed", "Soup, tomato, condensed", "Soup, cheese, condensed")
_CURED = ("Raw turkey bacon", "Canadian bacon", "Kielbasa")
MARKS = {
    # A liquid counts toward a fluid limit in a recipe as it does in a glass.
    "counts_as_fluid": (*_BROTHS, *_SOUPS, "Milk, goat", "Milk, evaporated", "Milk, evaporated, nonfat", "Oat milk", "Non-dairy milk, plain", "Kefir, plain, low fat",
                        "Coconut milk, canned", "Grapefruit juice, fresh", "Clam juice, canned", "Coffee liqueur", "Cream liqueur", "Liqueur", "Dessert wine", "Eggnog", "Pomegranate juice", "Mango nectar, canned"),
    # Phosphate leavening, cured meat, shellfish kept moist with phosphates, instant pudding, the stabiliser in canned milk.
    "phosphate_additive": (*_CURED, "Flour, self-rising", "Cake mix, yellow, dry", "Biscuit dough, refrigerated", "Tortilla, whole-wheat",
                           "Pudding mix, vanilla, instant, dry", "Pudding mix, chocolate, instant, dry", "Raw shrimp", "Raw scallops",
                           "Milk, evaporated", "Milk, evaporated, nonfat", "Oat milk", "Non-dairy milk, plain", "Half and half, fat free", "Smoked sausage",
                           "Cornbread mix, dry", "Pancake mix, dry", "Hash brown potatoes, frozen", "Gelatin dessert mix, dry", "Biscuit mix, dry", "Spam, canned",
                           "Raw corned beef brisket", "Pastrami, beef", "Potstickers, pork and vegetable, frozen", "Cornbread", "Bacon bits, meatless", "Pulled pork in barbecue sauce"),
    "high_gi": ("Sugar, powdered", "Molasses", "Corn syrup, light", "Milk, sweetened condensed", "Frosting, vanilla", "Cake mix, yellow, dry",
                "Pudding mix, vanilla, instant, dry", "Pudding mix, chocolate, instant, dry", "Butterscotch candies", "Pound cake",
                "Gingersnap cookies", "Ladyfinger cookies", "Cherry pie filling, canned", "Apple pie filling, canned", "Cranberry sauce, canned",
                "Chocolate, white", "Chocolate, semisweet (chips)", "Chocolate hazelnut spread", "Bread, French or sourdough", "Bread, gluten free",
                "Cane syrup", "Corn syrup, dark", "Chocolate syrup", "Grenadine syrup", "Gelatin dessert mix, dry", "Frosting, cream cheese",
                "Marshmallow cream", "Candied fruit", "Sprinkles", "Cornbread mix, dry", "Pancake mix, dry", "Pita chips, salted", "Brownie mix, dry",
                "M&M's, milk chocolate", "Reese's Pieces", "Rolo candies", "Dulce de leche", "Pie crust, graham cracker", "Caramel or butterscotch sauce", "French fries, frozen, unprepared"),
    "processed": (*_BROTHS, *_SOUPS, *_CURED, "Chorizo", "Raw Italian sausage, pork", "Bouillon cube, chicken", "Onion soup mix, dry",
                  "Cake mix, yellow, dry", "Biscuit dough, refrigerated", "Pudding mix, vanilla, instant, dry", "Tortilla, whole-wheat",
                  "Pudding mix, chocolate, instant, dry", "Frosting, vanilla", "Soy sauce, tamari", "Fish sauce", "Oyster sauce", "Hoisin sauce",
                  "Whipped topping, frozen", "Croutons, seasoned", "Taco seasoning mix", "Enchilada sauce, red", "Alfredo sauce", "Peanut sauce", "Sweet and sour sauce",
                  "Plum sauce", "Thousand Island dressing", "Blue cheese dressing", "Sesame dressing", "Vegan mayonnaise", "Tomato chili sauce",
                  "Cocktail sauce", "Cooking wine, salted", "Brown gravy mix, dry", "Stuffing mix, dry", "Cornbread mix, dry", "Pancake mix, dry",
                  "Prosciutto", "Smoked sausage", "Raw breakfast sausage, pork", "Meatballs, frozen", "Hash brown potatoes, frozen", "Pita chips, salted",
                  "Chow mein noodles, crisp", "Almonds, smoked, salted", "Gelatin dessert mix, dry", "Frosting, cream cheese", "Marshmallow cream",
                  "Sprinkles", "Chocolate syrup", "Protein powder, whey", "Brownie mix, dry", "Biscuit mix, dry", "Spam, canned", "Raw corned beef brisket",
                  "Pastrami, beef", "Potstickers, pork and vegetable, frozen", "Pierogies, potato or cheese, frozen", "French dressing",
                  "M&M's, milk chocolate", "M&M's, peanut", "Reese's Pieces", "Butterfinger bar",
                  "Toffee, chocolate-covered", "Rolo candies", "Pie crust, graham cracker", "French fries, frozen, unprepared", "Tostada shells, corn", "Bacon bits, meatless",
                  "Pulled pork in barbecue sauce", "Caramel or butterscotch sauce", "Sweet potato chips, unsalted"),
    "alcohol": ("Coffee liqueur", "Liqueur", "Cream liqueur", "Dessert wine", "Cooking wine, salted"),
}
NOTES = {
    "Egg yolk, raw": "For recipes: cook eggs until the white and yolk are firm (raw egg can carry Salmonella).",
    "Grapefruit juice, fresh": "Grapefruit interacts with several medicines (statins, some transplant and blood-pressure drugs), so ask your "
                               "pharmacist first.",
}
