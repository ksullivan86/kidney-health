/* Kidney Diet Log — "How to use this page" (owner, 2026-12-23: each page should show people how to use its features).

   The ? button in the header (#help-open) opens one sheet about the page the person is on. Nothing pops up by itself.
   * TOPICS holds the words, one list per page. The Kitchen has one per place (recipes, one recipe, the editor, shopping, pantry, prep).
   * [[Double brackets]] mark the name of a button or a card as the screen shows it. They are drawn bold, and tests/test_help_ui.py
     checks that each name is still in the app, so the help can't go stale when a button is renamed.
   * `at` is the part of the page an item is about. When it is on screen the item has a "Show me" button, which closes the sheet,
     scrolls there and marks it for a moment.
   * `device` items are for the iPhone app only, `web` items for the web app only.
   * `needs` leaves an item out while that part is hidden (a feature that is off). `kidney` items are not in the general edition.
   * "Help for another page" opens the other lists, and the link to the handbook is at the end when there is one.

   Text only, built with h(). Nothing is read or stored. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, state, router, sheets } = KH;
  const sheet = $('#sheet-help');
  if (!sheet) return;

  const GENERAL = !!(KH.brand && KH.brand.edition === 'general');
  const DEVICE = !!(KH.flags && KH.flags.DEVICE);

  const NAME = KH.brand ? KH.brand.name : 'this app';
  const TOPICS = {
    add: { title: 'Add', intro: 'Log what you eat and drink here.', items: [
      { t: 'Find a food', at: '#food-search', b: 'Type a word or two, such as "white rice". One search looks through foods, your saved meals, recipes and pantry. Tap a result, set the amount, then tap [[Add to meal]].' },
      { t: 'Use the camera', at: '#btn-scan', b: '[[Scan]] opens the camera. Point it at a barcode and it reads by itself. With photo AI on, you can also take a photo of your meal or of a nutrition label. To use a photo you already have, close the camera with the X.' },
      { t: 'Log with Siri', device: true, b: `Say "Hey Siri, log food in ${NAME}", then what you had, such as "two eggs for breakfast". It works while the phone is locked. Every phrase is in Settings under [[Siri, hands free]].` },
      { t: 'Fix wrong numbers', b: 'Open the food and tap [[Your package says something else?]] or [[Not right? Correct the numbers]]. Copy them from the label. The next scan and search find yours. A packaged food also links to its page at USDA and Open Food Facts, so you can compare.' },
      { t: 'What the red Open Food Facts tag means', b: 'Volunteers fill in Open Food Facts, so its numbers can be wrong. Open the food and compare it with your label. If it is right, tap [[They match my label]] and the red tag goes away. Settings, under [[Food data]], says how accurate each source is.' },
      { t: 'USDA does not have the barcode', at: '#btn-scan', b: 'Tap [[Find it in USDA by name]]. The same product in another package is often there. You check its numbers against your label, and the next scan finds it.' },
      { t: 'Share the fix with everyone', b: 'Open your own food that has a barcode and tap [[Send to Open Food Facts]]. You see what will be public before you send it. It shows only when the server is set up for it.' },
      { t: 'Weigh it', b: 'With a kitchen scale set up, [[Use the kitchen scale]] shows when you set the amount. The weight fills in when it holds still.' },
      { t: 'Add a food the app does not know', at: '#btn-quick', b: '[[New food]] walks you through the pack: barcode, front, label, then check. You can also type it all in.' },
      { t: 'Make a meal step by step', at: '#btn-make', b: '[[Make it]] shows your saved meals and recipes, sorted by what your pantry has. It takes you through one ingredient at a time, then logs the meal.' },
      { t: 'Plan the rest of your day', at: '#add-plan-open', b: '[[Plan my day]] suggests foods for the meals you have left. Nothing goes in your plan until you say so.' },
      { t: 'Put food in the pantry', at: '#add-pantry-card', b: '[[Add to pantry]] adds what you bought. It does not log it as eaten.' },
      { t: 'See what fits', at: '#guidance-fits', b: 'Under [[What fits now]], pick a meal to see foods that fit what is left of your day.' },
      { t: 'Reuse a meal', at: '#saved-shortcuts', b: 'Tap one under [[Meals & combos]] to log the whole meal at once.' },
      { t: 'What the colors mean', at: '#results-heading', b: 'Green, yellow and red rate one serving of a food for a kidney diet. Open the food to see why.',
        general: 'Green means nothing to watch. Yellow and red mean more sodium or carbs in one serving. Open the food to see why.' },
    ] },
    today: { title: 'Today', intro: 'See how your day adds up, and change what you logged.', items: [
      { t: 'Change the day', at: '#date-label', b: 'Use the arrows, or tap the date to pick one.' },
      { t: 'Read the bars', at: '#status-card', b: '[[Daily status]] shows how much you have had against each target. The striped part is food you planned but have not eaten yet.' },
      { t: 'Ask Siri what is left', device: true, b: `Say "Hey Siri, what's left today in ${NAME}". Unlock the phone first, so nobody else hears your numbers.` },
      { t: 'Change or delete a food', at: '#meals', b: 'Tap the food. You can change the amount, the meal or the day, or delete it. [[Left some]] takes off what you did not eat.' },
      { t: 'Mark planned food as eaten', at: '#meals', b: 'Tap [[Eaten]] next to a planned food, or [[Mark all eaten]] for the whole meal.' },
      { t: 'Treat a low blood sugar', at: '#guidance-today', b: '[[Treating a low]] shows what to take. It works offline. Treat the low first and log it later.' },
      { t: 'Get ideas', at: '#guidance-today', b: '[[Plan the rest of my day]] and [[What fits]] suggest foods that suit what is left of your targets.' },
      { t: 'Save a meal you eat often', at: '#meals', b: 'Tap [[Save as meal]] under a meal. Next time you can add it in one tap.' },
      { t: 'Share a meal with someone eating the same thing', at: '#meals', b: 'Tap [[Share this meal]] under a meal and check who is eating it too. They get your foods and numbers, choose how much they had, and tap once to add it. You both need to be in one household (Settings).' },
      { t: 'Write in your journal', at: '#symptoms-today', b: 'Under [[Journal]], note a symptom, your mood, energy or sleep, or anything about the day.' },
      { t: 'Log weight and blood pressure', at: '#body-today', b: 'Use [[Add weight]] and [[Add blood pressure]].' },
      { t: 'See how you are doing over time', at: '#week-strip-trends', b: '[[See Trends]] opens charts and the page to print for a visit. [[Health history]] looks at everything over months and years.' },
      { t: 'Put the cards in your order', at: '#today-arrange', b: '[[Arrange]] moves cards up or down and hides the ones you do not use.' },
    ] },
    plan: { title: 'Plan', intro: 'Plan meals ahead, for one day or a whole week.', items: [
      { t: 'Move between weeks', at: '#week-label', b: 'Use the arrows. The bars show each day\'s total, eaten and planned together. Tap a day to open it.' },
      { t: 'Plan one day', at: '#btn-plan-day', b: '[[Plan a day…]] suggests foods for every meal. Swap what you do not like, then add it.' },
      { t: 'Plan several days', at: '#btn-plan-days', b: '[[Plan several days…]] fills several days at once. You check it before it is saved.' },
      { t: 'Repeat a day', at: '#btn-copy-day', b: '[[Copy day…]] copies one day\'s food to another day.' },
      { t: 'Save meals and combos', at: '#saved-meals-heading', b: '[[New meal or combo]] keeps foods you eat together. [[Add to a day]] puts one in your plan, and [[Fit to my targets]] adjusts the portions.' },
      { t: 'Plan for the household', at: '#plan-house-h', needs: '#plan-house', b: '[[What the household is cooking]] is your household\'s plan. Tap [[Mark cooked]] to take the food out of the pantry, and [[Log my share]] to log what you ate.' },
      { t: 'Suggest a swap for someone', b: 'When someone lets you suggest meals, pick their name at the top. Next to a food they planned, tap [[Suggest a swap]]. Their plan changes only if they tap [[Swap it]].' },
      { t: 'Shop for the plan', at: '#plan-open-shopping', b: '[[Open in Kitchen]] shows everything the week needs.' },
    ] },
    'kitchen/recipes': { title: 'Recipes', intro: 'Your recipe book.', items: [
      { t: 'Move around the Kitchen', at: '.kx-switch', b: '[[Recipes]], [[Shopping]], [[Pantry]] and [[Prep]] each have their own page.' },
      { t: 'Write a recipe', at: '#recipes-new', b: '[[New recipe]] opens a full page for the foods, steps, photo and notes.' },
      { t: 'Bring in a recipe', at: '#btn-import-recipe', b: '[[From the web, a link or text]] finds a recipe on the web when your server can search, or reads a link or text you paste. You check each ingredient before it is saved. If a food is not found, look it up at USDA or add it from its label.' },
      { t: 'Get a new idea', at: '#btn-ai-recipes', needs: '#ai-recipes-row', b: '[[Suggest recipes with AI]] makes recipes from foods you like. Nothing is saved until you save it.' },
      { t: 'Find one', at: '#recipes-chips', b: 'Search by name, tap a tag, or pick [[Favorites]], [[Want to try]] or [[I can make now]].' },
      { t: 'Cook one', b: 'Open a recipe and tap [[Cook]]. It shows one step at a time in large text.' },
    ] },
    'kitchen/recipe': { title: 'One recipe', intro: 'Cook it, shop for it or change it.', items: [
      { t: 'Change how much it makes', b: 'Change the servings and every amount changes with them.' },
      { t: 'Find your way on a phone', b: '[[Ingredients]], [[Steps]] and [[More]] show one part at a time. More has the numbers for one serving and when you cooked it.' },
      { t: 'Cook', b: '[[Start cooking]] shows one step at a time. It can weigh each food on the kitchen scale, and a step that names a time has a timer.' },
      { t: 'Cook with others', b: '[[Cook together]] puts this recipe in a pot that everyone in your household can add to.' },
      { t: 'Make several at once', b: '[[Meal prep]] splits it over containers for the days ahead.' },
      { t: 'When you are done', b: '[[Cooked it]] keeps the day, and can take what you used out of the pantry.' },
      { t: 'Buy what is missing', b: 'The page shows what your pantry has. You can put the rest on a shopping list.' },
    ] },
    'kitchen/edit': { title: 'Writing a recipe', intro: 'Only the name is needed to start. You can come back and add more.', items: [
      { t: 'Add the foods', b: 'Under [[Ingredients]], search for a food and set the amount. The app works out the numbers per serving from these.' },
      { t: 'Set the servings', b: '[[Makes (servings)]] divides the whole recipe into portions.' },
      { t: 'Write the steps', b: 'Write a time in a step, such as "simmer 20 minutes", and cooking shows a timer for it.' },
      { t: 'Save it', b: 'Nothing is kept until you tap [[Save recipe]].' },
    ] },
    'kitchen/lists': { title: 'Shopping', intro: 'Lists for the store, for you or your household.', items: [
      { t: 'Add something', at: '#lists-add', b: 'Type the item and the amount, then tap [[Add]]. Adding the same thing twice joins the amounts.' },
      { t: 'Add with Siri', device: true, b: `Say "Hey Siri, add to my shopping list in ${NAME}", then one thing or several.` },
      { t: 'In the store', at: '#kitchen-lists', b: 'Check things off as you go. [[Move checked to pantry]] then puts them away.' },
      { t: 'Keep more than one list', at: '#lists-new', b: '[[New list]] makes another, such as Costco run. A household list is seen by everyone in your household.' },
      { t: 'Fill the list quickly', at: '#shop-again', b: '[[Buy again]], [[Running low in the pantry]] and [[From a recipe]] add things with a tap. Each shows once it has something to offer.' },
      { t: 'Shop for your plan', at: '#shopping-heading', b: '[[What the plan needs]] adds up the week. [[Add to my list]] puts what your pantry does not have on your list.' },
    ] },
    'kitchen/pantry': { title: 'Pantry', intro: 'Keep track of the food you have.', items: [
      { t: 'Add by scanning', at: '#kp-scan', b: '[[Scan to add]] keeps going, so you can scan many packs in a row. When you check them, pick fridge, cupboard or freezer.' },
      { t: 'Add by hand', at: '#kp-add', b: '[[Add by hand]] is for things with no barcode. Type a name and the app picks the closest food.' },
      { t: 'Add a photo', b: 'Tap the camera on an item, or tap its photo to change it. With [[Also use Open Food Facts]] on in Settings, scanned products get their photo by themselves.' },
      { t: 'See what is left in a box', b: 'Tap [[Weigh]] on an item. Weigh the full box once. After that, [[I took some]] works out what you took and logs it.' },
      { t: 'Check nobody ate some', b: 'Tap [[Weigh]], then [[Check the amount]]. If some is missing, log it or correct the pantry.' },
      { t: 'Fix wrong numbers', b: 'Open an item and tap [[Correct the numbers]] next to its food.' },
      { t: 'See what is ready to eat', b: 'Batches and prepped containers show at the top. Tap one to log it in Prep.' },
      { t: 'Use food before it goes off', b: 'Give an item a best before date and it shows under [[Use soon]] in time.' },
      { t: 'Save prices from a receipt', b: '[[Add a receipt]] reads a receipt when your server\'s own AI is on. You check each line first.' },
      { t: 'Let cooking update it', b: 'When you finish [[Make it]] or [[Cooked it]], the app can take out what you used.' },
      { t: 'Share it', at: '#kp-household', b: 'People in one household share a pantry. Tap [[Join or start a household]], or [[Invite someone]] if you are in one already.' },
      { t: 'Two locations, two pantries', b: 'Add a location, such as the lake, in Settings under [[Household]]. Each one then has a button here, so you can look into its pantry from anywhere. In the iPhone app, tap [[Use my location]] and the pantry opens where you are.' },
    ] },
    'kitchen/prep': { title: 'Meal prep', intro: 'Make a few meals at once, then grab one each day.', items: [
      { t: 'Start a prep', at: '#prep-new', b: '[[New prep]] starts from a recipe, a food you scan, or your pantry. Then say how many containers and what goes in each. A scanned food does not have to be in the pantry.' },
      { t: 'Leave something for the day', b: 'Tap [[On the day]] for milk or anything that should go in fresh. Everything else stays on [[Now]].' },
      { t: 'Weigh each container', b: 'With a kitchen scale, [[Weigh each container]] takes you through one container at a time. Put it on, tap [[Zero]], then add each food.' },
      { t: 'Cook with others', at: '#cook-new', b: '[[Cook together]] starts one pot. Everyone in your household opens it on their own phone, taps [[Add]] and weighs or types what they put in. Tap [[Everything is in]] when it is done.' },
      { t: 'Log a bowl', b: 'A finished pot is under [[Batches]]. Tap [[Log a bowl]] and weigh yours.' },
      { t: 'Labels', b: 'Open a prep and tap [[Print labels]] in a browser. The iPhone app cannot print them.' },
      { t: 'Prep it another day', b: '[[Save for later]] keeps it under [[To prep]]. Tap [[Start]] when you are ready.' },
      { t: 'Eat one', b: '[[Eat one]] shows what to add, then logs that container. If it is on your plan, marking it [[Eaten]] on Today counts too.' },
      { t: 'Put them on your plan', b: 'When they are ready, check [[Put one a day on my plan]] and pick the first day.' },
      { t: 'Share them', b: 'People in one household see the same containers. Each person logs only what they eat.' },
    ] },
    history: { title: 'Health history', intro: 'Look closely at everything you recorded, over months and years.', items: [
      { t: 'See your years', at: '#hh-tabs', b: '[[Overview]] opens with a card each for Body, Food, Sleep and recovery, and Activity, over all your years. Tap one for its charts.' },
      { t: 'Find what you eat most, and when', at: '#hh-tabs', b: 'Tap the Food card. It lists the foods you eat most, and your calories by meal, time of day and day of the week.' },
      { t: 'See what changed', at: '#hh-ranges', b: 'Below the years is what changed most against the days before, and a small chart for each thing you record. Tap one to look closer.' },
      { t: 'Get older data', b: 'Connect Whoop or Withings in Settings. The app fetches everything they kept, a little at a time. Settings shows how far back it is.' },
      { t: 'Pick how far back', at: '#hh-ranges', b: 'Choose 30 days, 90 days, 6 months, 1 year or [[All]].' },
      { t: 'Look at one thing', at: '#hh-tabs', b: '[[One measure]] shows its chart, average, direction, days of the week, a calendar, and what moved with it. Touch the chart to read a day.' },
      { t: 'Put two things side by side', at: '#hh-tabs', b: '[[Compare]] draws two charts over the same days and says if they move together, on the same day or a day apart.' },
      { t: 'Check what a change did', at: '#hh-tabs', b: 'In [[Before and after]], pick the day something changed, or one from your peptide log. It shows your averages before and after that day.' },
      { t: 'Go into one day', at: '#hh-tabs', b: '[[One day]] lists all you recorded that day next to what is usual for you.' },
      { t: 'What it cannot tell you', b: 'Two things that move together are not proof that one causes the other. Ask your care team before you change a treatment.' },
    ] },
    peptides: { title: 'Peptides', intro: 'Keep a record of each peptide you take, a GLP-1 or any other.', items: [
      { t: 'Log the same again', b: 'Tap [[Log again]], here or on Add. It saves what you logged last, with the time now. Tap [[Undo]] if that was a slip.' },
      { t: 'Log something different', at: '#peptides-new', b: 'Tap [[Change]] to start from your last log, or [[Log a peptide]] and pick one of your earlier logs. Change what you like, then save.' },
      { t: 'Remember where', b: 'After [[Log again]], pick the place under Where. The app shows the place you used last time.' },
      { t: 'Set how often', b: 'Type a number of days under [[I take it every (days)]]. Today then shows when the next one is, by your own schedule.' },
      { t: 'Get a reminder', b: 'Check [[Remind me when it is due]] and pick a time. It needs phone notifications. You get one notification that day. It says it is time to log, and nothing else. It is off until you turn it on.' },
      { t: 'See what changed', b: '[[See charts]] opens Health history. A dashed line marks each first log and each new amount.' },
      { t: 'Fix a mistake', b: 'Tap [[Edit]] beside a log, on Add, Today or here. Open "Every log" for older ones.' },
      { t: 'What it will not do', b: 'It never suggests an amount or how to mix one, and it does not say if a peptide works. It is not for insulin.' },
    ] },
    trends: { title: 'Trends', intro: 'Look back over days and weeks.', items: [
      { t: 'Pick how far back', at: '#trends-title', b: 'Choose 7, 14 or 30 days. [[Health history]] goes back years.' },
      { t: 'Read the charts', at: '#charts', b: 'Each bar is one day and the dashed line is your target. [[Show as table]] lists the numbers.' },
      { t: 'Get ready for a visit', at: '#visit-open', b: '[[Get ready for a visit: one printable page]] puts your averages, results and questions on one page.' },
      { t: 'Share the numbers', at: '#export-csv', b: '[[Export CSV]] saves a file a dietitian can open in a spreadsheet.' },
      { t: 'Bring in older readings', at: '#body-trends', b: '[[Import from Apple Health]] adds weights and blood pressure you recorded before.' },
    ] },
    ask: { title: 'Ask AI', intro: 'Ask about your food in your own words.', items: [
      { t: 'Things to try', at: '#ask-composer', b: '"What can I have for lunch?", "Plan my week", or "Put milk and eggs on my list".' },
      { t: 'It asks before it saves', at: '#ask-trust', b: 'When Ask wants to save something it shows you a card first. You can choose to let it save food by itself.' },
      { t: 'Which AI answers', at: '#ask-ai-switch', b: 'Check the AIs to use here. In the iPhone and iPad app, Ask can use Apple\'s AI on the device or your own AI, with no server.' },
      { t: 'Undo', at: '#ask-undo-all', b: '[[Undo AI work]] takes back everything Ask saved today.' },
      { t: 'Start over', at: '#ask-new', b: '[[New conversation]] clears the chat.' },
      { t: 'What it will not do', b: 'It never gives insulin or medicine doses. It can be wrong, so check what matters.' },
    ] },
    profile: { title: 'Profile', intro: 'Tell the app about you, so its targets suit you.', items: [
      { t: 'Fill in about you', at: '#pf-about-h', b: 'Age, height, weight and activity are used to suggest targets. Leave out what you do not want to say.' },
      { t: 'Kidneys and diabetes', at: '#pf-kidney-h', kidney: true, b: 'Your CKD stage and dialysis change the suggested limits. Family members with healthy kidneys can pick [[No kidney disease]].' },
      { t: 'Diabetes', at: '#pf-kidney-h', generalOnly: true, b: 'If you have diabetes, choose the type here. Blood sugar logging then shows on Add and Today.' },
      { t: 'Gout', at: '#pf-gout', generalOnly: true, b: 'Pick [[Yes]] and meal ideas put meat, organ meat and fish a little lower. It changes no target.' },
      { t: 'Get suggested targets', at: '#btn-suggest', b: '[[Suggest targets]] fills in starting numbers and says where each comes from. The numbers your care team gives you always come first, so type over them.' },
      { t: 'Active days', at: '#targets-active', b: 'Check [[Raise my targets on active days]]. Whoop then raises them by itself, or tap [[I was more active today]] on Today.' },
      { t: 'Set a min and a max', at: '#pf-targets-h', b: 'Tap [[Min/max]] beside a nutrient for two boxes instead of one. It changes that nutrient only.' },
      { t: 'Turn off a target', at: '#pf-targets-h', b: 'Leave a target empty and the app does not track you against it.' },
      { t: 'Add lab results', at: '#pf-open-labs', b: '[[Lab results]] keeps your blood and urine tests.', general: '[[Lab results]] keeps your HbA1c results.' },
      { t: 'Save', at: '#btn-save-profile', b: 'Nothing changes until you tap [[Save profile]].' },
    ] },
    labs: { title: 'Lab results', intro: 'Keep your test results in one place.', items: [
      { t: 'Type one in', at: '#lab-add-h', b: 'Pick the test, enter the result, the unit and the date, then tap [[Save result]].' },
      { t: 'Bring in many', at: '#lab-import', b: 'Use a spreadsheet, a file from Apple Health or one from your patient portal. You check each row before it is saved.' },
      { t: 'Read a report', at: '#lab-photo', needs: '#lab-photo', b: '[[Read a lab report photo or PDF]] uses only the AI on your own network.' },
      { t: 'What it means for your kidneys', at: '#kf-h', kidney: true, b: '[[Kidney function]] shows your eGFR and the stage it points to. Your care team decides your stage.' },
    ] },
    visit: { title: 'Visit prep', intro: 'Make one page to take to an appointment.', items: [
      { t: 'Pick the time it covers', at: '#visit-periods', b: 'Choose 2 weeks, 4 weeks or 3 months.' },
      { t: 'Write your questions', at: '#visit-q-h', b: 'Add them under [[My questions]] as you think of them. They are printed too.' },
      { t: 'Print it', at: '#visit-print', b: '[[Print / Save as PDF]] prints the page or saves it to send.' },
    ] },
    notes: { title: 'Notes', intro: 'Notes from the people you invited to your Care team.', items: [
      { t: 'Read them', at: '#notes-list', b: 'Newest first. A note can be about one day, and you can tap it to open that day.' },
      { t: 'Reply', b: '[[Reply]] sends an answer to the person who wrote the note. Nobody else sees it. You can change it until they read it.' },
      { t: 'Hear about new notes', b: 'In Settings, under [[Care team]], check email or notifications. You get at most one of each a day.' },
      { t: 'Choose who may write', b: 'In Settings, under [[Care team]], open a person to say what they may see and do.' },
    ] },
    settings: { title: 'Settings', intro: 'Everything here is optional. The buttons at the top jump to each part.', items: [
      { t: 'Keep your devices the same', at: '#set-icloud', needs: '#set-icloud', b: '[[Turn on iCloud sync]] keeps your food log, foods, saved meals, recipes, pantry, shopping lists, meal prep, Journal notes and settings the same on all your devices. Turn it on on each one. Weight, blood pressure, symptoms, your profile and goals stay on each device.' },
      { t: 'Use Siri', at: '#set-siri', device: true, b: '[[Siri, hands free]] lists what you can say. There is nothing to set up.' },
      { t: 'Put the app on your iPhone', at: '#set-iphone', needs: '#set-iphone', web: true, b: '[[Connect the iPhone app]] shows a code to scan. Nothing to type.' },
      { t: 'Use a kitchen scale', at: '#set-scales', b: '[[Kitchen scales]] lists the scales the app can use.' },
      { t: 'Share with family or a helper', at: '#set-care', b: 'Invite someone under [[Care team]]. You choose what they may see and do.' },
      { t: 'Say what you like to eat', at: '#set-guidance', b: 'Under [[Your food preferences]], choose how you eat, spicy or not, and low acid. Meal ideas follow it.' },
      { t: 'Join a household, or invite someone', at: '#set-household', needs: '#set-household', b: '[[Household]] shares a pantry and lists with the people you live with. To join, ask someone in it to tap [[Invite]] next to your name. Then tap [[Join]] here or on Today. Nobody has one yet? Tap [[Start a household]].' },
      { t: 'Turn AI on or off', at: '#set-ai', b: 'Under [[AI features]], check the AIs you want. Cloud AI sends more outside your home, and the page says what.' },
      { t: 'Get reminders', at: '#set-reminders', needs: '#set-reminders', b: '[[Reminders]] sends a notification at times you pick.' },
      { t: 'Take your data with you', at: '#set-export', b: '[[Export my data (.zip)]] saves everything you logged.' },
      { t: 'Run the server', at: '#set-admin-link', needs: '#set-admin-link', b: 'Admins add people and set up AI in [[Open server administration]].' },
      { t: 'Run the server', at: '#settings-nav-admin', needs: '#settings-nav-admin', b: '[[Server administration]] opens your server\'s own page. Sign in there to add people and set up AI.' },
    ] },
    admin: { title: 'Server administration', intro: 'For the person who runs the server.', items: [
      { t: 'Add people', at: '#set-admin', b: 'Make an invite link and send it to the person. You can\'t read anyone\'s log.' },
      { t: 'Set up AI', at: '#set-admin-ai', b: 'Under [[AI providers]], add a local or cloud AI, then pick which ones each feature may use.' },
      { t: 'Back up first', b: 'Back up the database before each update. The deployment guide has the command.' },
    ] },
    app: { title: 'Finding your way', intro: 'What the buttons on every page do.', items: [
      { t: 'The tabs', b: '[[Add]] logs food. [[Today]] shows your day. [[Plan]] is for later days. [[Kitchen]] has recipes, shopping and the pantry. [[Profile]] holds your details and targets.' },
      { t: 'The speech bubble', at: '#feedback-open', needs: '#feedback-open', b: '[[Report a problem or suggest something]] sends a message to the person who runs your server. [[Add screenshots]] shows them what you saw, up to 10.' },
      { t: 'The sun or moon', at: '#theme-toggle', b: 'Switches between light and dark.' },
      { t: 'The gear', at: '#settings-open', b: 'Opens [[Settings]].' },
      { t: 'No connection?', b: 'You can still log food. A badge at the top shows what is waiting, and it is sent when you are back online.' },
    ] },
  };

  // The topic for where the person is.
  function currentKey() {
    if (state.view !== 'kitchen') return TOPICS[state.view] ? state.view : 'app';
    const place = KH.views.kitchen ? KH.views.kitchen.place() : 'recipes';
    if (place.startsWith('recipe/')) return 'kitchen/recipe';
    if (place === 'new' || place.startsWith('edit/')) return 'kitchen/edit';
    if (place.startsWith('lists')) return 'kitchen/lists';
    return ['pantry', 'prep'].includes(place) ? `kitchen/${place}` : 'kitchen/recipes';
  }

  const onScreen = (el) => !!el && el.getClientRects().length > 0;
  function wanted(item) {
    if (item.kidney && GENERAL) return false;
    if (item.generalOnly && !GENERAL) return false;
    if ((item.web && DEVICE) || (item.device && !DEVICE)) return false;
    const part = item.needs ? $(item.needs) : null;
    return !item.needs || (!!part && !part.hidden);
  }
  // "Tap [[Scan]]" → text with the name in bold.
  const words = (text) => text.split(/\[\[(.+?)\]\]/).map((part, i) => (i % 2 ? h('b', {}, part) : part));

  function showPart(el) {
    sheet.addEventListener('close', () => {
      const bar = $('.topbar');
      const under = (bar ? bar.getBoundingClientRect().bottom : 0) + 72; // the header and the "On this page" row
      window.scrollTo({ top: Math.max(0, el.getBoundingClientRect().top + window.scrollY - under) });
      if (!el.matches('a, button, input, select, textarea, [tabindex]')) el.setAttribute('tabindex', '-1');
      el.focus({ preventScroll: true });
      el.classList.add('help-spot');
      setTimeout(() => el.classList.remove('help-spot'), 3000);
    }, { once: true });
    sheet.close();
  }

  function draw(key) {
    const topic = TOPICS[key];
    const here = key === currentKey() || key === 'app';
    $('#sheet-help-title').textContent = topic.title;
    $('#sheet-help-sub').textContent = topic.intro;
    const list = h('ul', { class: 'help-list' });
    for (const item of topic.items.filter(wanted)) {
      const part = here && item.at ? $(item.at) : null;
      list.append(h('li', { class: 'help-item' },
        h('h3', { class: 'help-item-title' }, item.t),
        h('p', {}, ...words(GENERAL && item.general ? item.general : item.b)),
        onScreen(part) ? h('button', { class: 'link-btn', type: 'button', 'aria-label': `Show me: ${item.t}`, onclick: () => showPart(part) }, 'Show me') : null));
    }
    const pick = h('select', { id: 'help-pick', onchange: (e) => { draw(e.target.value); $('#help-pick').focus(); } });
    for (const [k, t] of Object.entries(TOPICS)) {
      if (k === 'ask' && $('#tab-ask').hidden) continue;
      if (k === 'admin' && $('#admin-open').hidden) continue;
      pick.append(h('option', { value: k }, t.title));
    }
    pick.value = key;
    const book = KH.learn ? KH.learn.href('') : null;
    const body = clear($('#sheet-help .sheet-body'));
    body.append(list, h('div', { class: 'field' }, h('label', { for: 'help-pick' }, 'Help for another page'), pick));
    if (book) body.append(h('p', {}, h('a', { class: 'btn secondary', href: book }, 'Open the handbook')));
    body.scrollTop = 0;
  }

  function open(trigger) {
    draw(currentKey());
    sheets.open(sheet, trigger, $('#sheet-help-title'));
  }
  $('#help-open').addEventListener('click', (e) => open(e.currentTarget));
  sheets.setup(sheet);

  KH.help = { open, TOPICS, currentKey };
})();
