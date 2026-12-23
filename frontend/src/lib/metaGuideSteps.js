// The steps of the Facebook and Instagram guide (components/MetaGuide.jsx).
// Page and linking steps: Meta's help pages for computer, Android and iPhone, read 2026-12-24 (facebook.com/help/104002523024878,
// /android-app/104002523024878, /1148909221857370). Professional account: facebook.com/help/instagram/502981923235522.
// Instagram sign-up and the Connect pop-up are not spelled out by Meta, so those steps say what is asked, not only the button.
// LOOKS is what each step looks like on screen: [kind, label as Meta writes it (English), which of the owner's details to copy,
// how MetaGuideScene.jsx draws the screen around it: a screen name, plus its button, title or corner].
const next = ["button", "Next"];
const field = (label, key, cta = "Next") => ["field", label, key, { screen: "form", cta }];
const category = (cta) => ["field", "Category", "category", { screen: "form", cta, list: true }];
const row = (label, title) => ["row", label, null, { screen: "list", title }];
const corner = (label, at) => ["menu", label, null, { screen: "corner", at }];
const people = [...next, null, { screen: "people" }], photos = [...next, null, { screen: "photos" }], done = ["button", "Done", null, { screen: "switches" }];
export const LOOKS = {
  pagePhone: [["app", "Facebook", null, { screen: "apps" }], corner("Menu", "top-left"), ["flag", "Pages", null, { screen: "list", title: "Menu" }], ["button", "Create", null, { screen: "top", title: "Pages" }],
    field("Page name", "name"), category("Create"), field("Bio", "about"), photos, people, done],
  pageComputer: [["row", "facebook.com", null, { screen: "address" }], ["choice", "Public page", null, { screen: "choice", options: ["Public page", ""], cta: "Next" }], field("Page name", "name", "Create Page"), category("Create Page"), field("Bio", "about", "Create Page"),
    [...next, null, { screen: "lines" }], photos, ["button", "Skip", null, { screen: "center", title: "WhatsApp" }], people, done],
  insta: [["app", "Instagram", null, { screen: "apps" }], ["button", "Create new account", null, { screen: "center", title: "Instagram" }], field("Mobile number"), field("Password"), field("Birthday"), field("Name", "name"),
    field("Username", "handle"), ["button", "Skip", null, { screen: "people" }], field("Bio", "bio", null)],
  switchPhone: [["profile", "Profile", null, { screen: "corner", at: "bottom-right" }], corner("Settings and activity", "top-right"), row("Account type and tools", "Settings and activity"), row("Switch to professional account", "Account type and tools"),
    category("Switch to professional account"), ["choice", "Business", null, { screen: "choice", options: ["Creator", "Business"], cta: "Next" }], [...next, null, { screen: "lines" }], ["button", "Log in to Facebook", null, { screen: "center", title: "Facebook" }]],
  switchComputer: [corner("More", "bottom-left"), row("Account type and tools", "Settings"), row("Switch to professional account", "Account type and tools"), ["choice", "Business", null, { screen: "choice", options: ["Creator", "Business"], cta: "Next" }],
    category("Done"), ["button", "Done", null, { screen: "lines" }]],
  linkPhone: [corner("Menu", "top-left"), ["switch", null, "name", { screen: "list", title: "Menu" }], row("Settings and privacy", "Menu"), row("Linked accounts", "Settings"), row("Instagram", "Linked accounts"), ["button", "Connect account", null, { screen: "center", title: "Instagram" }]],
  linkComputer: [["profile", null, "name", { screen: "corner", at: "top-right" }], row("Settings and privacy", "Facebook"), row("Linked accounts", "Settings"), row("Instagram", "Linked accounts"), ["button", "Connect account", null, { screen: "center", title: "Instagram" }]],
  connectSteps: [["button", "Continue", null, { screen: "center", title: "Facebook" }], ["choice", null, "name"], ["tick", null, "name"], ["tick", null, "handle"], ["button", "Save"]],
};

// Each step: [what to do, what you'll see or what to do if it looks different].
const en = (() => {
  const own = "Log in with your own account. Customers see your Page, not your personal profile.";
  const type = "A list opens as you type. Choose the closest one";
  const photos = ["Photos: leave them empty, then Next", "After you connect, AIMVA adds your cover, and your logo if you gave one."];
  const invite = ["Invite friends: just press Next", "You don't have to invite anyone."];
  const done = ["Notifications: press Next or Done", "A Page opens with your business name at the top. That means it's ready."];
  return {
    step: "Step {n} of {m}", allSteps: "Show all steps", oneStep: "One at a time", differs: "Your screen may look a little different.", stages: ["Facebook Page", "Instagram", "Connect"],
    phone: "On my phone", computer: "On a computer", english: "Button names are shown in English. If your Facebook or Instagram is in another language, look for the same thing in the same place.",
    checkPage: "Let's check", checkHow: "Open the Facebook app, tap Menu (three lines), then Pages. Is your business there, under the Pages you manage?", seePage: "Yes, my business is there", noSuchPage: "No, it isn't there",
    link: "Join your Page and Instagram", linkNote: "Did you already choose your Page in the last step? Then this is done, so go to the button at the end.", linkDone: "They're joined",
    trouble: "Something not working?",
    pageTrouble: ["Name refused: use normal spelling, with no symbols and not all in capitals.", "“Too many attempts”: wait a day and try again.", "Can't create a Page: confirm your phone number or email in Facebook settings, and check your notifications for a warning.", "No Create button: update the Facebook app, or use a computer."],
    instaTrouble: ["Can't find a menu: update the Instagram app, then look again.", "Still stuck: skip Instagram for now. Your Facebook ads work without it, and you can add it later."],
    pagePhone: [["Open the Facebook app", `Use the app. A phone browser can't make a Page. ${own}`], ["Tap Menu", "Three lines, in a top or bottom corner of the screen. Your photo may be on it."], ["Tap Pages", "It has a small flag. Scroll down if you don't see it."],
      ["Tap Create", "It's near the top. If it asks what to make, choose Create a new Page or Public page, then tap Next or Get started."], ["Paste your business name", "Then tap Next."], ["Type this as the category", `${type}, then tap Create.`],
      ["Paste this as the bio", "If you see boxes for phone and address, fill in what you want customers to see. Then tap Next. You can change it later."], photos, invite, done],
    pageComputer: [["Press Open Facebook", own], ["Choose Public page, then Next", "Then press Get started. If you already see a box for the name, go to the next step."], ["Paste your business name", "In the box called Page name."],
      ["Type this as the category", `${type}.`], ["Paste this as the bio", "Then press Create Page."], ["Contact details: fill in what you know, then Next", "Phone, address and opening hours. You can change them later."], photos,
      ["WhatsApp: press Skip", "You can add it later."], invite, done],
    insta: [["Open the Instagram app", "No app? Get it from the Play Store or App Store."], ["Tap Create new account", "Already logged in to your personal Instagram? Open your profile, tap your username at the top, then add a new account."], ["Enter your phone number", "Instagram sends you a code. Type the code, then tap Next."],
      ["Make a password", "Write it down somewhere safe. AIMVA never asks for it."], ["Enter your own birthday", "Not the day your business opened."], ["Paste your business name", "Then tap Next."], ["Paste this as the username", "If it's taken, add your area or city at the end."],
      ["Finish signing up", "It may ask for a photo, your contacts or people to follow. Tap Skip on those."], ["Add your bio", "Tap your picture at the bottom right, then Edit profile, then Bio. Paste this and save."]],
    switchPhone: [["Open your Instagram profile", "Tap your picture at the bottom right of the screen."], ["Tap the three lines at the top right", "This opens Settings and activity."], ["Tap Account type and tools", "Scroll down to the part called For professionals."],
      ["Tap Switch to professional account", "If you see Switch to personal account instead, this is already done. Go to the button at the end."], ["Choose this as the category", "Or the closest one. Then tap Switch to professional account."], ["Choose Business, then Next", "Not Creator."],
      ["Check your contact details, then Next", "Don't want customers to see them? Tap Don't use my contact info."], ["Tap Log in to Facebook, then choose your Page", "This joins the two. If you don't see it, tap Skip. The next page here shows another way."]],
    switchComputer: [["Open instagram.com, then More, then Settings", "More is at the bottom left, with three lines."], ["Click Account type and tools", "It's under For professionals."], ["Click Switch to professional account", "If you see Switch to personal account instead, this is already done."], ["Choose Business, then Next", "Not Creator."],
      ["Choose this as the category", "Or the closest one. Then press Done, and Continue."], ["Check your contact details", "Press Save, or Don't use my contact info to hide them. Then press Done."]],
    linkPhone: [["Open the Facebook app and tap Menu", "The three lines, as before."], ["Tap the arrow beside your name, then choose your Page", "Your business name now shows at the top."], ["Tap Menu again, then Settings and privacy, then Settings", "Scroll down if you don't see it."], ["Tap Linked accounts", "It's in the Settings list."], ["Tap Instagram", ""],
      ["Tap Connect account", "Log in with your business Instagram. When its name shows here, they're joined."]],
    linkComputer: [["On Facebook, click your photo at the top right", "Click See all profiles, then choose your Page."], ["Click the photo again, then Settings and privacy, then Settings", ""], ["Click Linked accounts", "On the left, under Permissions."], ["Click Instagram", ""], ["Click Connect account", "Log in with your business Instagram. When its name shows here, they're joined."]],
    connectSteps: [["Press Connect now below", "Facebook opens. Log in with the same account that made your Page. If it shows your name, press Continue."], ["If it asks for a business, choose yours", "None in the list? Choose to make a new one and give it your business name."], ["When it shows Pages, tick yours", "Leave other Pages unticked."],
      ["When it shows Instagram, tick yours", "Not in the list? Carry on without it. You can add it later."], ["Read what AIMVA may do, then press Continue or Save", "You come back to AIMVA by yourself."]],
  };
})();

const hi = (() => {
  const own = "अपने Facebook अकाउंट से लॉग इन करें। ग्राहकों को आपका Page दिखेगा, निजी प्रोफ़ाइल नहीं।";
  const type = "लिखते ही एक सूची खुलेगी। सबसे मिलता-जुलता चुनें";
  const photos = ["फ़ोटो: खाली छोड़ें, फिर Next", "कनेक्ट करने के बाद AIMVA कवर फ़ोटो लगाएगा, और लोगो दिया हो तो वह भी।"];
  const invite = ["दोस्तों को बुलाना: सिर्फ़ Next दबाएँ", "किसी को बुलाना ज़रूरी नहीं है।"];
  const done = ["Notifications: Next या Done दबाएँ", "ऊपर आपके बिज़नेस के नाम वाला Page खुलेगा। यानी Page तैयार है।"];
  return {
    step: "कदम {n} / {m}", allSteps: "सभी कदम देखें", oneStep: "एक-एक करके", differs: "आपकी स्क्रीन थोड़ी अलग दिख सकती है।", stages: ["Facebook Page", "Instagram", "कनेक्ट"],
    phone: "फ़ोन पर", computer: "कंप्यूटर पर", english: "बटन के नाम अंग्रेज़ी में दिए हैं। आपका Facebook या Instagram दूसरी भाषा में हो तो वही चीज़ उसी जगह देखें।",
    checkPage: "चलिए देख लेते हैं", checkHow: "Facebook ऐप खोलें, Menu (तीन लाइनें) दबाएँ, फिर Pages। जिन Pages को आप चलाते हैं, क्या उनमें आपका बिज़नेस है?", seePage: "हाँ, मेरा बिज़नेस वहाँ है", noSuchPage: "नहीं, वहाँ नहीं है",
    link: "Page और Instagram को जोड़ें", linkNote: "पिछले कदम में अपना Page चुन लिया था? तो यह हो चुका है, सीधे आखिर के बटन पर जाएँ।", linkDone: "दोनों जुड़ गए",
    trouble: "कुछ काम नहीं कर रहा?",
    pageTrouble: ["नाम स्वीकार नहीं हुआ: सीधी स्पेलिंग लिखें, कोई चिह्न नहीं और सब बड़े अक्षर नहीं।", "“Too many attempts”: एक दिन रुककर फिर कोशिश करें।", "Page नहीं बन रहा: Facebook की सेटिंग में अपना फ़ोन नंबर या ईमेल कन्फ़र्म करें और नोटिफ़िकेशन में कोई चेतावनी देखें।", "Create बटन नहीं दिख रहा: Facebook ऐप अपडेट करें, या कंप्यूटर से बनाएँ।"],
    instaTrouble: ["मेन्यू नहीं मिल रहा: Instagram ऐप अपडेट करके फिर देखें।", "फिर भी अटके हैं: अभी Instagram छोड़ दें। Facebook के विज्ञापन इसके बिना चलते हैं, इसे बाद में जोड़ सकते हैं।"],
    pagePhone: [["Facebook ऐप खोलें", `ऐप ही खोलें। फ़ोन के ब्राउज़र में Page नहीं बनता। ${own}`], ["Menu दबाएँ", "तीन लाइनें, स्क्रीन के ऊपर या नीचे के कोने में। उस पर आपकी फ़ोटो भी हो सकती है।"], ["Pages दबाएँ", "इस पर छोटा झंडा है। न दिखे तो नीचे जाएँ।"],
      ["Create दबाएँ", "यह ऊपर की तरफ़ है। क्या बनाना है पूछे तो Create a new Page या Public page चुनें, फिर Next या Get started दबाएँ।"], ["अपने बिज़नेस का नाम पेस्ट करें", "फिर Next दबाएँ।"], ["कैटेगरी में यह लिखें", `${type}, फिर Create दबाएँ।`],
      ["Bio में यह पेस्ट करें", "फ़ोन और पते के खाने दिखें तो वही भरें जो ग्राहकों को दिखाना है। फिर Next दबाएँ। बाद में बदल सकते हैं।"], photos, invite, done],
    pageComputer: [["Facebook खोलें दबाएँ", own], ["Public page चुनें, फिर Next", "फिर Get started दबाएँ। नाम का खाना पहले से दिख रहा हो तो अगले कदम पर जाएँ।"], ["अपने बिज़नेस का नाम पेस्ट करें", "Page name वाले खाने में।"],
      ["कैटेगरी में यह लिखें", `${type}।`], ["Bio में यह पेस्ट करें", "फिर Create Page दबाएँ।"], ["संपर्क: जो पता हो भरें, फिर Next", "फ़ोन, पता और खुलने का समय। बाद में बदल सकते हैं।"], photos,
      ["WhatsApp: Skip दबाएँ", "इसे बाद में जोड़ सकते हैं।"], invite, done],
    insta: [["Instagram ऐप खोलें", "ऐप नहीं है? Play Store या App Store से लें।"], ["Create new account दबाएँ", "अपने निजी Instagram में पहले से लॉग इन हैं? प्रोफ़ाइल खोलें, ऊपर अपने यूज़रनेम को दबाएँ और नया अकाउंट जोड़ें।"], ["अपना फ़ोन नंबर डालें", "Instagram एक कोड भेजेगा। कोड लिखें, फिर Next दबाएँ।"],
      ["पासवर्ड बनाएँ", "इसे सुरक्षित जगह लिख लें। AIMVA इसे कभी नहीं पूछता।"], ["अपनी जन्मतिथि डालें", "बिज़नेस शुरू होने की तारीख नहीं।"], ["अपने बिज़नेस का नाम पेस्ट करें", "फिर Next दबाएँ।"], ["यूज़रनेम में यह पेस्ट करें", "पहले से लिया हो तो आखिर में अपना इलाका या शहर जोड़ें।"],
      ["साइन अप पूरा करें", "फ़ोटो, कॉन्टैक्ट या किसी को फ़ॉलो करने को पूछे तो Skip दबाएँ।"], ["अपना बायो जोड़ें", "नीचे दाएँ अपनी फ़ोटो दबाएँ, फिर Edit profile, फिर Bio। यह पेस्ट करके सेव करें।"]],
    switchPhone: [["अपनी Instagram प्रोफ़ाइल खोलें", "स्क्रीन पर नीचे दाएँ अपनी फ़ोटो दबाएँ।"], ["ऊपर दाएँ तीन लाइनें दबाएँ", "इससे Settings and activity खुलेगा।"], ["Account type and tools दबाएँ", "नीचे For professionals वाले हिस्से तक जाएँ।"],
      ["Switch to professional account दबाएँ", "इसकी जगह Switch to personal account दिखे तो यह पहले ही हो चुका है। आखिर के बटन पर जाएँ।"], ["कैटेगरी में यह चुनें", "या सबसे मिलता-जुलता। फिर Switch to professional account दबाएँ।"], ["Business चुनें, फिर Next", "Creator नहीं।"],
      ["संपर्क जानकारी देखें, फिर Next", "ग्राहकों को नहीं दिखाना? Don't use my contact info दबाएँ।"], ["Log in to Facebook दबाएँ, फिर अपना Page चुनें", "इससे दोनों जुड़ जाते हैं। न दिखे तो Skip दबाएँ। यहाँ अगले पेज पर दूसरा तरीका है।"]],
    switchComputer: [["instagram.com खोलें, फिर More, फिर Settings", "More नीचे बाएँ है, तीन लाइनों के साथ।"], ["Account type and tools दबाएँ", "यह For professionals के नीचे है।"], ["Switch to professional account दबाएँ", "इसकी जगह Switch to personal account दिखे तो यह पहले ही हो चुका है।"], ["Business चुनें, फिर Next", "Creator नहीं।"],
      ["कैटेगरी में यह चुनें", "या सबसे मिलता-जुलता। फिर Done और Continue दबाएँ।"], ["संपर्क जानकारी देखें", "Save दबाएँ, या छिपाने के लिए Don't use my contact info। फिर Done दबाएँ।"]],
    linkPhone: [["Facebook ऐप खोलें और Menu दबाएँ", "पहले की तरह तीन लाइनें।"], ["अपने नाम के पास का तीर दबाएँ, फिर अपना Page चुनें", "अब ऊपर आपके बिज़नेस का नाम दिखेगा।"], ["फिर Menu दबाएँ, फिर Settings and privacy, फिर Settings", "न दिखे तो नीचे जाएँ।"], ["Linked accounts दबाएँ", "यह Settings की सूची में है।"], ["Instagram दबाएँ", ""],
      ["Connect account दबाएँ", "अपने बिज़नेस के Instagram से लॉग इन करें। यहाँ उसका नाम दिखे तो दोनों जुड़ गए।"]],
    linkComputer: [["Facebook पर ऊपर दाएँ अपनी फ़ोटो दबाएँ", "See all profiles दबाएँ, फिर अपना Page चुनें।"], ["फ़ोटो फिर दबाएँ, फिर Settings and privacy, फिर Settings", ""], ["Linked accounts दबाएँ", "बाएँ, Permissions के नीचे।"], ["Instagram दबाएँ", ""], ["Connect account दबाएँ", "अपने बिज़नेस के Instagram से लॉग इन करें। यहाँ उसका नाम दिखे तो दोनों जुड़ गए।"]],
    connectSteps: [["नीचे अभी कनेक्ट करें दबाएँ", "Facebook खुलेगा। जिस अकाउंट से Page बनाया, उसी से लॉग इन करें। आपका नाम दिखे तो Continue दबाएँ।"], ["बिज़नेस पूछे तो अपना चुनें", "सूची में नहीं है? नया बनाना चुनें और अपने बिज़नेस का नाम दें।"], ["Pages दिखें तो अपने Page पर टिक करें", "बाकी Pages पर टिक न करें।"],
      ["Instagram दिखे तो अपने अकाउंट पर टिक करें", "सूची में नहीं है? उसके बिना आगे बढ़ें। बाद में जोड़ सकते हैं।"], ["AIMVA क्या कर सकता है पढ़ें, फिर Continue या Save दबाएँ", "आप अपने आप AIMVA पर लौट आएँगे।"]],
  };
})();

const te = (() => {
  const own = "మీ సొంత Facebook ఖాతాతో లాగిన్ అవ్వండి. కస్టమర్లకు మీ Page కనిపిస్తుంది, మీ వ్యక్తిగత ప్రొఫైల్ కాదు.";
  const type = "టైప్ చేస్తుంటే జాబితా వస్తుంది. దగ్గరగా ఉన్నది ఎంచుకోండి";
  const photos = ["ఫోటోలు: ఖాళీగా వదిలి Next నొక్కండి", "కనెక్ట్ చేశాక AIMVA కవర్ ఫోటో పెడుతుంది. లోగో ఇచ్చి ఉంటే అది కూడా పెడుతుంది."];
  const invite = ["స్నేహితులను ఆహ్వానించడం: Next నొక్కితే చాలు", "ఎవరినీ ఆహ్వానించాల్సిన అవసరం లేదు."];
  const done = ["Notifications: Next లేదా Done నొక్కండి", "పైన మీ వ్యాపారం పేరుతో Page తెరుచుకుంటుంది. అంటే అది సిద్ధంగా ఉంది."];
  return {
    step: "అడుగు {n} / {m}", allSteps: "అన్ని అడుగులు చూపు", oneStep: "ఒక్కొక్కటిగా", differs: "మీ స్క్రీన్ కొంచెం వేరుగా కనిపించవచ్చు.", stages: ["Facebook Page", "Instagram", "కనెక్ట్"],
    phone: "ఫోన్‌లో", computer: "కంప్యూటర్‌లో", english: "బటన్ల పేర్లు ఇంగ్లీషులో ఉన్నాయి. మీ Facebook లేదా Instagram వేరే భాషలో ఉంటే, అదే చోట అదే దానిని చూడండి.",
    checkPage: "ఒకసారి చూద్దాం", checkHow: "Facebook యాప్ తెరిచి Menu (మూడు గీతలు) నొక్కి, తర్వాత Pages నొక్కండి. మీరు నడిపే Pages లో మీ వ్యాపారం ఉందా?", seePage: "అవును, నా వ్యాపారం ఉంది", noSuchPage: "లేదు, అక్కడ లేదు",
    link: "Page ను, Instagram ను కలపండి", linkNote: "ముందు దశలోనే మీ Page ఎంచుకున్నారా? అయితే ఇది అయిపోయింది, చివర ఉన్న బటన్‌కు వెళ్లండి.", linkDone: "రెండూ కలిశాయి",
    trouble: "ఏదైనా పని చేయడం లేదా?",
    pageTrouble: ["పేరు ఒప్పుకోలేదు: మామూలు స్పెల్లింగ్ వాడండి, గుర్తులు వద్దు, అన్నీ పెద్ద అక్షరాలు వద్దు.", "“Too many attempts”: ఒక రోజు ఆగి మళ్లీ ప్రయత్నించండి.", "Page చేయలేకపోతున్నారా: Facebook సెట్టింగ్స్‌లో మీ ఫోన్ నంబర్ లేదా ఈమెయిల్ నిర్ధారించండి, నోటిఫికేషన్లలో హెచ్చరిక ఉందేమో చూడండి.", "Create బటన్ లేదు: Facebook యాప్ అప్‌డేట్ చేయండి, లేదా కంప్యూటర్ వాడండి."],
    instaTrouble: ["మెనూ కనిపించడం లేదు: Instagram యాప్ అప్‌డేట్ చేసి మళ్లీ చూడండి.", "ఇంకా ఆగిపోయారా: ప్రస్తుతానికి Instagram వదిలేయండి. అది లేకుండా Facebook ప్రకటనలు పని చేస్తాయి, తర్వాత జోడించవచ్చు."],
    pagePhone: [["Facebook యాప్ తెరవండి", `యాప్‌నే వాడండి. ఫోన్ బ్రౌజర్‌లో Page చేయలేరు. ${own}`], ["Menu నొక్కండి", "మూడు గీతలు, స్క్రీన్ పై లేదా కింది మూలలో ఉంటాయి. దానిపై మీ ఫోటో ఉండవచ్చు."], ["Pages నొక్కండి", "దానికి చిన్న జెండా ఉంటుంది. కనిపించకపోతే కిందికి వెళ్లండి."],
      ["Create నొక్కండి", "ఇది పైభాగంలో ఉంటుంది. ఏం చేయాలని అడిగితే Create a new Page లేదా Public page ఎంచుకుని, Next లేదా Get started నొక్కండి."], ["మీ వ్యాపారం పేరు పేస్ట్ చేయండి", "తర్వాత Next నొక్కండి."], ["కేటగిరీగా ఇది టైప్ చేయండి", `${type}, తర్వాత Create నొక్కండి.`],
      ["Bio లో ఇది పేస్ట్ చేయండి", "ఫోన్, అడ్రస్ బాక్సులు కనిపిస్తే కస్టమర్లకు చూపాలనుకున్నవి నింపండి. తర్వాత Next నొక్కండి. తర్వాత మార్చుకోవచ్చు."], photos, invite, done],
    pageComputer: [["Facebook తెరవండి నొక్కండి", own], ["Public page ఎంచుకుని Next నొక్కండి", "తర్వాత Get started నొక్కండి. పేరు బాక్స్ ఇప్పటికే కనిపిస్తే తర్వాతి దశకు వెళ్లండి."], ["మీ వ్యాపారం పేరు పేస్ట్ చేయండి", "Page name అనే బాక్స్‌లో."],
      ["కేటగిరీగా ఇది టైప్ చేయండి", `${type}.`], ["Bio లో ఇది పేస్ట్ చేయండి", "తర్వాత Create Page నొక్కండి."], ["సంప్రదింపు వివరాలు: తెలిసినవి నింపి Next నొక్కండి", "ఫోన్, అడ్రస్, తెరిచే వేళలు. తర్వాత మార్చుకోవచ్చు."], photos,
      ["WhatsApp: Skip నొక్కండి", "తర్వాత జోడించవచ్చు."], invite, done],
    insta: [["Instagram యాప్ తెరవండి", "యాప్ లేదా? Play Store లేదా App Store నుండి తీసుకోండి."], ["Create new account నొక్కండి", "మీ వ్యక్తిగత Instagram లో ఇప్పటికే లాగిన్ అయ్యారా? ప్రొఫైల్ తెరిచి, పైన మీ యూజర్‌నేమ్ నొక్కి, కొత్త ఖాతా జోడించండి."], ["మీ ఫోన్ నంబర్ ఇవ్వండి", "Instagram ఒక కోడ్ పంపుతుంది. కోడ్ టైప్ చేసి Next నొక్కండి."],
      ["పాస్‌వర్డ్ పెట్టుకోండి", "భద్రమైన చోట రాసుకోండి. AIMVA దాన్ని ఎప్పుడూ అడగదు."], ["మీ పుట్టిన తేదీ ఇవ్వండి", "వ్యాపారం మొదలైన తేదీ కాదు."], ["మీ వ్యాపారం పేరు పేస్ట్ చేయండి", "తర్వాత Next నొక్కండి."], ["యూజర్‌నేమ్‌గా ఇది పేస్ట్ చేయండి", "అది వేరొకరిదైతే చివర మీ ఏరియా లేదా ఊరు పేరు జోడించండి."],
      ["సైన్ అప్ పూర్తి చేయండి", "ఫోటో, కాంటాక్టులు లేదా ఎవరినైనా ఫాలో అవ్వమని అడిగితే Skip నొక్కండి."], ["మీ బయో జోడించండి", "కింద కుడివైపు మీ ఫోటో నొక్కి, Edit profile, తర్వాత Bio నొక్కండి. ఇది పేస్ట్ చేసి సేవ్ చేయండి."]],
    switchPhone: [["మీ Instagram ప్రొఫైల్ తెరవండి", "స్క్రీన్ కింద కుడివైపు మీ ఫోటో నొక్కండి."], ["పైన కుడివైపు మూడు గీతలు నొక్కండి", "Settings and activity తెరుచుకుంటుంది."], ["Account type and tools నొక్కండి", "For professionals అనే భాగం వరకు కిందికి వెళ్లండి."],
      ["Switch to professional account నొక్కండి", "దాని బదులు Switch to personal account కనిపిస్తే ఇది ఇప్పటికే అయిపోయింది. చివర ఉన్న బటన్‌కు వెళ్లండి."], ["కేటగిరీగా ఇది ఎంచుకోండి", "లేదా దగ్గరగా ఉన్నది. తర్వాత Switch to professional account నొక్కండి."], ["Business ఎంచుకుని Next నొక్కండి", "Creator కాదు."],
      ["సంప్రదింపు వివరాలు చూసి Next నొక్కండి", "కస్టమర్లకు చూపకూడదా? Don't use my contact info నొక్కండి."], ["Log in to Facebook నొక్కి, మీ Page ఎంచుకోండి", "ఇది రెండింటినీ కలుపుతుంది. కనిపించకపోతే Skip నొక్కండి. ఇక్కడ తర్వాతి పేజీలో ఇంకో మార్గం ఉంది."]],
    switchComputer: [["instagram.com తెరిచి, More, తర్వాత Settings నొక్కండి", "More కింద ఎడమవైపు, మూడు గీతలతో ఉంటుంది."], ["Account type and tools నొక్కండి", "ఇది For professionals కింద ఉంటుంది."], ["Switch to professional account నొక్కండి", "దాని బదులు Switch to personal account కనిపిస్తే ఇది ఇప్పటికే అయిపోయింది."], ["Business ఎంచుకుని Next నొక్కండి", "Creator కాదు."],
      ["కేటగిరీగా ఇది ఎంచుకోండి", "లేదా దగ్గరగా ఉన్నది. తర్వాత Done, Continue నొక్కండి."], ["సంప్రదింపు వివరాలు చూడండి", "Save నొక్కండి, దాచాలంటే Don't use my contact info నొక్కండి. తర్వాత Done నొక్కండి."]],
    linkPhone: [["Facebook యాప్ తెరిచి Menu నొక్కండి", "ముందులాగే మూడు గీతలు."], ["మీ పేరు పక్కన బాణం నొక్కి, మీ Page ఎంచుకోండి", "ఇప్పుడు పైన మీ వ్యాపారం పేరు కనిపిస్తుంది."], ["మళ్లీ Menu, తర్వాత Settings and privacy, తర్వాత Settings నొక్కండి", "కనిపించకపోతే కిందికి వెళ్లండి."], ["Linked accounts నొక్కండి", "ఇది Settings జాబితాలో ఉంటుంది."], ["Instagram నొక్కండి", ""],
      ["Connect account నొక్కండి", "మీ వ్యాపార Instagram తో లాగిన్ అవ్వండి. దాని పేరు ఇక్కడ కనిపిస్తే రెండూ కలిసినట్టే."]],
    linkComputer: [["Facebook లో పైన కుడివైపు మీ ఫోటో నొక్కండి", "See all profiles నొక్కి, మీ Page ఎంచుకోండి."], ["ఫోటో మళ్లీ నొక్కి, Settings and privacy, తర్వాత Settings నొక్కండి", ""], ["Linked accounts నొక్కండి", "ఎడమవైపు, Permissions కింద."], ["Instagram నొక్కండి", ""], ["Connect account నొక్కండి", "మీ వ్యాపార Instagram తో లాగిన్ అవ్వండి. దాని పేరు ఇక్కడ కనిపిస్తే రెండూ కలిసినట్టే."]],
    connectSteps: [["కింద ఉన్న కనెక్ట్ బటన్ నొక్కండి", "Facebook తెరుచుకుంటుంది. Page చేసిన ఖాతాతోనే లాగిన్ అవ్వండి. మీ పేరు కనిపిస్తే Continue నొక్కండి."], ["వ్యాపారం అడిగితే మీది ఎంచుకోండి", "జాబితాలో లేదా? కొత్తది చేయడం ఎంచుకుని మీ వ్యాపారం పేరు ఇవ్వండి."], ["Pages కనిపించినప్పుడు మీ దానికి టిక్ పెట్టండి", "మిగతా Pages కు టిక్ పెట్టకండి."],
      ["Instagram కనిపించినప్పుడు మీ దానికి టిక్ పెట్టండి", "జాబితాలో లేదా? అది లేకుండా ముందుకు వెళ్లండి. తర్వాత జోడించవచ్చు."], ["AIMVA ఏం చేయగలదో చదివి, Continue లేదా Save నొక్కండి", "మీరు దానంతట అదే AIMVA కు తిరిగి వస్తారు."]],
  };
})();

const ta = (() => {
  const own = "உங்கள் சொந்த Facebook கணக்கில் உள்நுழையவும். வாடிக்கையாளர்களுக்கு உங்கள் Page தெரியும், தனிப்பட்ட சுயவிவரம் அல்ல.";
  const type = "தட்டச்சு செய்யும்போது பட்டியல் வரும். மிக நெருக்கமானதைத் தேர்ந்தெடுக்கவும்";
  const photos = ["படங்கள்: காலியாக விட்டு Next அழுத்தவும்", "இணைத்த பிறகு AIMVA அட்டைப் படத்தைச் சேர்க்கும். லோகோ கொடுத்திருந்தால் அதையும் சேர்க்கும்."];
  const invite = ["நண்பர்களை அழைப்பது: Next அழுத்தினால் போதும்", "யாரையும் அழைக்கத் தேவையில்லை."];
  const done = ["Notifications: Next அல்லது Done அழுத்தவும்", "மேலே உங்கள் வணிகப் பெயருடன் Page திறக்கும். அப்படியென்றால் அது தயார்."];
  return {
    step: "படி {n} / {m}", allSteps: "எல்லாப் படிகளையும் காட்டு", oneStep: "ஒவ்வொன்றாக", differs: "உங்கள் திரை சற்று வேறுபடலாம்.", stages: ["Facebook Page", "Instagram", "இணைப்பு"],
    phone: "ஃபோனில்", computer: "கணினியில்", english: "பொத்தான் பெயர்கள் ஆங்கிலத்தில் உள்ளன. உங்கள் Facebook அல்லது Instagram வேறு மொழியில் இருந்தால், அதே இடத்தில் அதையே பாருங்கள்.",
    checkPage: "பார்த்துவிடலாம்", checkHow: "Facebook செயலியைத் திறந்து, Menu (மூன்று கோடுகள்), பிறகு Pages அழுத்தவும். நீங்கள் நிர்வகிக்கும் Pages-இல் உங்கள் வணிகம் உள்ளதா?", seePage: "ஆம், என் வணிகம் உள்ளது", noSuchPage: "இல்லை, அங்கே இல்லை",
    link: "Page-ஐயும் Instagram-ஐயும் இணைக்கவும்", linkNote: "முந்தைய படியிலேயே உங்கள் Page-ஐத் தேர்ந்தெடுத்தீர்களா? அப்படியென்றால் இது முடிந்தது, கடைசியில் உள்ள பொத்தானுக்குச் செல்லவும்.", linkDone: "இரண்டும் இணைந்தன",
    trouble: "ஏதாவது வேலை செய்யவில்லையா?",
    pageTrouble: ["பெயர் ஏற்கப்படவில்லை: சாதாரண எழுத்துக்கூட்டல் பயன்படுத்தவும், குறியீடுகள் வேண்டாம், எல்லாம் பெரிய எழுத்தில் வேண்டாம்.", "“Too many attempts”: ஒரு நாள் காத்திருந்து மீண்டும் முயலவும்.", "Page உருவாக்க முடியவில்லை: Facebook அமைப்புகளில் ஃபோன் எண் அல்லது மின்னஞ்சலை உறுதிசெய்து, அறிவிப்புகளில் எச்சரிக்கை உள்ளதா எனப் பார்க்கவும்.", "Create பொத்தான் இல்லை: Facebook செயலியைப் புதுப்பிக்கவும், அல்லது கணினியைப் பயன்படுத்தவும்."],
    instaTrouble: ["மெனு தெரியவில்லை: Instagram செயலியைப் புதுப்பித்து மீண்டும் பார்க்கவும்.", "இன்னும் முடியவில்லையா: இப்போதைக்கு Instagram-ஐத் தவிர்க்கவும். அது இல்லாமலே Facebook விளம்பரங்கள் வேலை செய்யும், பிறகு சேர்க்கலாம்."],
    pagePhone: [["Facebook செயலியைத் திறக்கவும்", `செயலியையே பயன்படுத்தவும். ஃபோன் உலாவியில் Page உருவாக்க முடியாது. ${own}`], ["Menu அழுத்தவும்", "மூன்று கோடுகள், திரையின் மேல் அல்லது கீழ் மூலையில் இருக்கும். அதில் உங்கள் படம் இருக்கலாம்."], ["Pages அழுத்தவும்", "அதில் சிறிய கொடி இருக்கும். தெரியவில்லை என்றால் கீழே செல்லவும்."],
      ["Create அழுத்தவும்", "இது மேல் பகுதியில் இருக்கும். என்ன உருவாக்க வேண்டும் என்று கேட்டால் Create a new Page அல்லது Public page தேர்ந்தெடுத்து, Next அல்லது Get started அழுத்தவும்."], ["உங்கள் வணிகப் பெயரை ஒட்டவும்", "பிறகு Next அழுத்தவும்."], ["வகையாக இதைத் தட்டச்சு செய்யவும்", `${type}, பிறகு Create அழுத்தவும்.`],
      ["Bio-வில் இதை ஒட்டவும்", "ஃபோன், முகவரி பெட்டிகள் தெரிந்தால், வாடிக்கையாளர்களுக்குக் காட்ட விரும்புவதை நிரப்பவும். பிறகு Next அழுத்தவும். பின்னர் மாற்றலாம்."], photos, invite, done],
    pageComputer: [["Facebook திறக்கும் பொத்தானை அழுத்தவும்", own], ["Public page தேர்ந்தெடுத்து Next அழுத்தவும்", "பிறகு Get started அழுத்தவும். பெயருக்கான பெட்டி ஏற்கனவே தெரிந்தால் அடுத்த படிக்குச் செல்லவும்."], ["உங்கள் வணிகப் பெயரை ஒட்டவும்", "Page name என்ற பெட்டியில்."],
      ["வகையாக இதைத் தட்டச்சு செய்யவும்", `${type}.`], ["Bio-வில் இதை ஒட்டவும்", "பிறகு Create Page அழுத்தவும்."], ["தொடர்பு விவரங்கள்: தெரிந்ததை நிரப்பி Next அழுத்தவும்", "ஃபோன், முகவரி, திறக்கும் நேரம். பின்னர் மாற்றலாம்."], photos,
      ["WhatsApp: Skip அழுத்தவும்", "பிறகு சேர்க்கலாம்."], invite, done],
    insta: [["Instagram செயலியைத் திறக்கவும்", "செயலி இல்லையா? Play Store அல்லது App Store-இல் பெறவும்."], ["Create new account அழுத்தவும்", "உங்கள் தனிப்பட்ட Instagram-இல் ஏற்கனவே உள்நுழைந்துள்ளீர்களா? சுயவிவரத்தைத் திறந்து, மேலே உங்கள் பயனர்பெயரை அழுத்தி, புதிய கணக்கைச் சேர்க்கவும்."], ["உங்கள் ஃபோன் எண்ணை உள்ளிடவும்", "Instagram ஒரு குறியீட்டை அனுப்பும். அதைத் தட்டச்சு செய்து Next அழுத்தவும்."],
      ["கடவுச்சொல்லை உருவாக்கவும்", "பாதுகாப்பான இடத்தில் எழுதி வைக்கவும். AIMVA அதை ஒருபோதும் கேட்காது."], ["உங்கள் பிறந்த தேதியை உள்ளிடவும்", "வணிகம் தொடங்கிய தேதி அல்ல."], ["உங்கள் வணிகப் பெயரை ஒட்டவும்", "பிறகு Next அழுத்தவும்."], ["பயனர்பெயராக இதை ஒட்டவும்", "ஏற்கனவே இருந்தால் கடைசியில் உங்கள் பகுதி அல்லது ஊரின் பெயரைச் சேர்க்கவும்."],
      ["பதிவை முடிக்கவும்", "படம், தொடர்புகள் அல்லது யாரையாவது பின்தொடரக் கேட்டால் Skip அழுத்தவும்."], ["உங்கள் பயோவைச் சேர்க்கவும்", "கீழே வலப்பக்கம் உங்கள் படத்தை அழுத்தி, Edit profile, பிறகு Bio அழுத்தவும். இதை ஒட்டிச் சேமிக்கவும்."]],
    switchPhone: [["உங்கள் Instagram சுயவிவரத்தைத் திறக்கவும்", "திரையின் கீழே வலப்பக்கம் உங்கள் படத்தை அழுத்தவும்."], ["மேலே வலப்பக்கம் மூன்று கோடுகளை அழுத்தவும்", "Settings and activity திறக்கும்."], ["Account type and tools அழுத்தவும்", "For professionals என்ற பகுதி வரை கீழே செல்லவும்."],
      ["Switch to professional account அழுத்தவும்", "அதற்குப் பதிலாக Switch to personal account தெரிந்தால் இது ஏற்கனவே முடிந்தது. கடைசியில் உள்ள பொத்தானுக்குச் செல்லவும்."], ["வகையாக இதைத் தேர்ந்தெடுக்கவும்", "அல்லது மிக நெருக்கமானதை. பிறகு Switch to professional account அழுத்தவும்."], ["Business தேர்ந்தெடுத்து Next அழுத்தவும்", "Creator அல்ல."],
      ["தொடர்பு விவரங்களைப் பார்த்து Next அழுத்தவும்", "வாடிக்கையாளர்களுக்குக் காட்ட வேண்டாமா? Don't use my contact info அழுத்தவும்."], ["Log in to Facebook அழுத்தி, உங்கள் Page-ஐத் தேர்ந்தெடுக்கவும்", "இது இரண்டையும் இணைக்கும். தெரியவில்லை என்றால் Skip அழுத்தவும். இங்கே அடுத்த பக்கத்தில் வேறு வழி உள்ளது."]],
    switchComputer: [["instagram.com திறந்து, More, பிறகு Settings அழுத்தவும்", "More கீழே இடப்பக்கம், மூன்று கோடுகளுடன் இருக்கும்."], ["Account type and tools அழுத்தவும்", "இது For professionals-இன் கீழ் உள்ளது."], ["Switch to professional account அழுத்தவும்", "அதற்குப் பதிலாக Switch to personal account தெரிந்தால் இது ஏற்கனவே முடிந்தது."], ["Business தேர்ந்தெடுத்து Next அழுத்தவும்", "Creator அல்ல."],
      ["வகையாக இதைத் தேர்ந்தெடுக்கவும்", "அல்லது மிக நெருக்கமானதை. பிறகு Done, Continue அழுத்தவும்."], ["தொடர்பு விவரங்களைப் பார்க்கவும்", "Save அழுத்தவும், மறைக்க Don't use my contact info அழுத்தவும். பிறகு Done அழுத்தவும்."]],
    linkPhone: [["Facebook செயலியைத் திறந்து Menu அழுத்தவும்", "முன்பு போலவே மூன்று கோடுகள்."], ["உங்கள் பெயருக்கு அருகில் உள்ள அம்புக்குறியை அழுத்தி, உங்கள் Page-ஐத் தேர்ந்தெடுக்கவும்", "இப்போது மேலே உங்கள் வணிகப் பெயர் தெரியும்."], ["மீண்டும் Menu, பிறகு Settings and privacy, பிறகு Settings அழுத்தவும்", "தெரியவில்லை என்றால் கீழே செல்லவும்."], ["Linked accounts அழுத்தவும்", "இது Settings பட்டியலில் உள்ளது."], ["Instagram அழுத்தவும்", ""],
      ["Connect account அழுத்தவும்", "உங்கள் வணிக Instagram-இல் உள்நுழையவும். அதன் பெயர் இங்கே தெரிந்தால் இரண்டும் இணைந்துவிட்டன."]],
    linkComputer: [["Facebook-இல் மேலே வலப்பக்கம் உங்கள் படத்தை அழுத்தவும்", "See all profiles அழுத்தி, உங்கள் Page-ஐத் தேர்ந்தெடுக்கவும்."], ["படத்தை மீண்டும் அழுத்தி, Settings and privacy, பிறகு Settings அழுத்தவும்", ""], ["Linked accounts அழுத்தவும்", "இடப்பக்கம், Permissions-இன் கீழ்."], ["Instagram அழுத்தவும்", ""], ["Connect account அழுத்தவும்", "உங்கள் வணிக Instagram-இல் உள்நுழையவும். அதன் பெயர் இங்கே தெரிந்தால் இரண்டும் இணைந்துவிட்டன."]],
    connectSteps: [["கீழே உள்ள இணைக்கும் பொத்தானை அழுத்தவும்", "Facebook திறக்கும். Page உருவாக்கிய அதே கணக்கில் உள்நுழையவும். உங்கள் பெயர் தெரிந்தால் Continue அழுத்தவும்."], ["வணிகத்தைக் கேட்டால் உங்களுடையதைத் தேர்ந்தெடுக்கவும்", "பட்டியலில் இல்லையா? புதியதை உருவாக்கத் தேர்ந்தெடுத்து, உங்கள் வணிகப் பெயரைக் கொடுக்கவும்."], ["Pages தெரியும்போது உங்களுடையதில் டிக் செய்யவும்", "மற்ற Pages-இல் டிக் செய்ய வேண்டாம்."],
      ["Instagram தெரியும்போது உங்களுடையதில் டிக் செய்யவும்", "பட்டியலில் இல்லையா? அது இல்லாமல் தொடரவும். பிறகு சேர்க்கலாம்."], ["AIMVA என்ன செய்யலாம் என்பதைப் படித்து, Continue அல்லது Save அழுத்தவும்", "நீங்கள் தானாகவே AIMVA-வுக்குத் திரும்புவீர்கள்."]],
  };
})();

export const GUIDE_STEPS = { en, hi, te, ta };
