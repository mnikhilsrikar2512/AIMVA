// App screens in the owner's language (design.md 13.2 / 14). The owner picks it in /start ("Read AIMVA in") or in
// Settings → Profile; it is kept on this device (aimva_ui_lang). Strings are keyed by their English text, so anything
// not translated yet simply stays English. Hindi is a Claude translation: it needs a native speaker's check before
// launch. Telugu and Tamil cover /start only for now. The landing page never names languages (owner rule).
import { useSyncExternalStore } from "react";
import { readUiLang } from "./uiLang";

const HI = {
  // Menu and frame
  Home: "होम", Leads: "लीड्स", Create: "बनाएँ", Ads: "विज्ञापन", Results: "नतीजे", Settings: "सेटिंग्स", Projects: "प्रोजेक्ट",
  "Search (Ctrl/Cmd+K)": "खोजें (Ctrl/Cmd+K)", Search: "खोजें", Calendar: "कैलेंडर", Calls: "कॉल", Pages: "पेज", Pictures: "तस्वीरें",
  Videos: "वीडियो", Posts: "पोस्ट", "Web address": "वेब पता", Campaigns: "कैंपेन", Charts: "चार्ट", "Brand kit": "ब्रांड किट", Brand: "ब्रांड",
  Account: "अकाउंट", "Menu and account": "मेनू और अकाउंट", "All pages": "सभी पेज", "Plan and usage": "प्लान और इस्तेमाल", "Sign out": "साइन आउट", "Keep the menu open": "मेनू खुला रखें", "Let the menu close": "मेनू बंद होने दें",
  // Home
  "Good morning": "सुप्रभात", "Good afternoon": "नमस्ते", "Good evening": "शुभ संध्या", "Welcome, {name}": "स्वागत है, {name}",
  "1 thing needs you today": "आज 1 काम आपका इंतज़ार कर रहा है", "{n} things need you today": "आज {n} काम आपका इंतज़ार कर रहे हैं",
  "You're all caught up": "सब काम पूरे हैं", "To do": "करने को", "See the numbers": "आँकड़े देखें",
  "Nothing needs you right now. New leads and ads that need a look show up here first.": "अभी आपके लिए कोई काम नहीं है। नई लीड और जिन विज्ञापनों को देखना हो, वे पहले यहाँ दिखेंगे।",
  "Your ad is ready to post": "आपका विज्ञापन पोस्ट के लिए तैयार है", "Post my ad": "मेरा विज्ञापन पोस्ट करें",
  "{budget} a day plus GST, on {where}.": "रोज़ {budget} + GST, {where} पर।",
  "Nothing is spent until you press Spend.": "जब तक आप \"खर्च करें\" नहीं दबाते, कुछ खर्च नहीं होगा।",
  "{n} person is waiting": "{n} व्यक्ति इंतज़ार कर रहा है", "{n} people are waiting": "{n} लोग इंतज़ार कर रहे हैं",
  "Reply now": "अभी जवाब दें", "See all": "सब देखें", "Fix it": "ठीक करें", "Pause it": "रोकें", "Make the ad": "विज्ञापन बनाएँ",
  "Connect WhatsApp": "WhatsApp जोड़ें", "Send it yourself": "खुद भेजें",
  "An ad is spending without leads": "एक विज्ञापन बिना लीड के खर्च कर रहा है", "An ad's leads cost too much": "एक विज्ञापन की लीड बहुत महँगी पड़ रही है",
  "An ad needs a look": "एक विज्ञापन को देखना ज़रूरी है",
  "A festival offer brings more enquiries. AIMVA writes the ad and you check it before it goes live.": "त्योहार का ऑफ़र ज़्यादा पूछताछ लाता है। AIMVA विज्ञापन लिखता है, और लाइव होने से पहले आप उसे देखते हैं।",
  "What's running": "क्या चल रहा है", "Nothing is live yet. Pages and ads show here the moment they go live.": "अभी कुछ लाइव नहीं है। पेज और विज्ञापन लाइव होते ही यहाँ दिखेंगे।",
  "Nothing scheduled for later today.": "आज बाद के लिए कुछ तय नहीं है।",
  // Leads
  Filters: "फ़िल्टर", on: "चालू", "All sources": "सभी स्रोत", "Any status": "कोई भी स्थिति", "Waiting first": "इंतज़ार वाले पहले", "Newest first": "नए पहले",
  Source: "स्रोत", Language: "भाषा", Status: "स्थिति", "Last message": "आख़िरी मैसेज", Name: "नाम", "No message": "कोई मैसेज नहीं",
  Test: "टेस्ट", "Asked again": "फिर से पूछा", "Follow up today": "आज फ़ॉलो-अप करें", "Follow up": "फ़ॉलो-अप", "Remind me to follow up": "फ़ॉलो-अप की याद दिलाएँ",
  "In 3 days": "3 दिन में", "In a week": "एक हफ़्ते में", "Pick a day": "दिन चुनें", "Edit contact details": "संपर्क जानकारी बदलें",
  "They bought": "इन्होंने ख़रीदा", "How much was the sale? (₹)": "बिक्री कितने की हुई? (₹)", "Why didn't they buy?": "इन्होंने क्यों नहीं ख़रीदा?",
  "Mark as won": "बिक्री हुई", "Mark as lost": "बिक्री नहीं हुई", "Too expensive": "बहुत महँगा", "Bought elsewhere": "कहीं और से ख़रीदा",
  "Never answered": "जवाब नहीं दिया", "Another reason": "कोई और वजह",
  "your list": "आपकी सूची", "From your customer list": "आपकी ग्राहक सूची से", "Add your customer list": "अपनी ग्राहक सूची जोड़ें", "Have a customer list already?": "पहले से ग्राहक सूची है?", "Add Excel sheet": "Excel शीट जोड़ें",
  "Choose your Excel or CSV file": "अपनी Excel या CSV फ़ाइल चुनें", "It needs a phone number or email for each person": "हर व्यक्ति का फ़ोन नंबर या ईमेल होना चाहिए",
  "Nobody gets a message or a call when you add them.": "जोड़ने पर किसी को मैसेज या कॉल नहीं जाता।", "Add only people who agreed to hear from you.": "सिर्फ़ उन्हें जोड़ें जो आपसे मैसेज पाने के लिए राज़ी हैं।",
  "{n} to add": "{n} जोड़ने के लिए", "Nobody new in this list": "इस सूची में कोई नया नहीं है", "Left out:": "छोड़े गए:", "already in your leads": "पहले से आपकी लीड में", "listed twice": "दो बार लिखे हुए",
  "with no phone or email": "बिना फ़ोन या ईमेल के", "No name": "नाम नहीं", "and {n} more": "और {n}", "Who are they?": "ये कौन हैं?", "They bought from me": "इन्होंने मुझसे ख़रीदा है", "They only asked": "इन्होंने सिर्फ़ पूछा था",
  "Add {n}": "{n} जोड़ें", "Choose another file": "दूसरी फ़ाइल चुनें", "{n} added to your leads": "{n} आपकी लीड में जुड़े", "{n} removed": "{n} हटाए गए", "Undo": "वापस लें", "person": "व्यक्ति", "people": "लोग",
  "Show older leads": "पुरानी लीड दिखाएँ", "They bought again": "इन्होंने फिर से ख़रीदा", "Add this sale": "यह बिक्री जोड़ें", "Sale added": "बिक्री जुड़ गई", "Sale removed": "बिक्री हटा दी गई",
  "Did they use a coupon?": "क्या इन्होंने कूपन इस्तेमाल किया?", "Coupons used:": "इस्तेमाल हुए कूपन:", "once": "एक बार", "{n} times": "{n} बार", "We sent them a WhatsApp message.": "हमने उन्हें WhatsApp मैसेज भेजा।", "A WhatsApp message is ready for you to send.": "आपके भेजने के लिए WhatsApp मैसेज तैयार है।", "Open the WhatsApp message": "WhatsApp मैसेज खोलें",
  "Tomorrow": "कल", "Change": "बदलें", "Remove": "हटाएँ", "Save": "सेव करें", "Cancel": "रद्द करें", "Phone": "फ़ोन", "Email": "ईमेल",
  "Contact details saved": "संपर्क जानकारी सेव हो गई", "Reminder removed": "याद दिलाना हटा दिया", "We'll remind you that morning": "हम उस सुबह आपको याद दिलाएँगे",
  "Your results use this to show what your ads earned.": "आपके विज्ञापनों से कितनी कमाई हुई, यह दिखाने में इसका इस्तेमाल होता है।",
  "Add a phone number to call or WhatsApp this lead": "कॉल या WhatsApp करने के लिए फ़ोन नंबर जोड़ें", "Marked as won": "बिक्री दर्ज हुई", "Opted out": "मना कर दिया", "Clear filters": "फ़िल्टर हटाएँ", "Add lead": "लीड जोड़ें",
  "Make a page with a lead form": "लीड फ़ॉर्म वाला पेज बनाएँ", "Mark as test": "टेस्ट के रूप में चिह्नित करें", "Not a test": "टेस्ट नहीं है",
  "Search name, email, phone": "नाम, ईमेल, फ़ोन से खोजें", Cards: "कार्ड", List: "सूची", "Done!": "हो गया!", Off: "बंद", On: "चालू",
  New: "नई", Contacted: "संपर्क हुआ", Qualified: "पक्की", Won: "बिक गया", Lost: "हाथ से गया",
  Ready: "तैयार", Interested: "रुचि है", "Not sure yet": "अभी पक्का नहीं", Fake: "नकली", "Mark as fake": "नकली बताएँ", "Not fake": "नकली नहीं है",
  "How ready each lead is": "हर लीड कितनी तैयार है", "Show all leads": "सभी लीड दिखाएँ", "No leads here right now": "अभी यहाँ कोई लीड नहीं",
  "Leads move between colours as they reply, book or go quiet.": "जवाब, बुकिंग या चुप्पी के साथ लीड का रंग बदलता है।",
  "Only fake leads so far": "अब तक सिर्फ़ नकली लीड", "Press the red number to see them.": "उन्हें देखने के लिए लाल नंबर दबाएँ।",
  "They replied on WhatsApp": "WhatsApp पर जवाब दिया", "They messaged you first": "पहले उन्होंने मैसेज किया", "They talked to your assistant": "आपके असिस्टेंट से बात की",
  "You moved them forward": "आपने आगे बढ़ाया", "This number can't be real": "यह नंबर असली नहीं हो सकता", "You marked them as fake": "आपने नकली बताया",
  "Not on WhatsApp. Call them": "WhatsApp पर नहीं हैं। कॉल करें", "Got your message, hasn't replied": "मैसेज मिला, जवाब नहीं आया", "Booked a visit": "विज़िट बुक की",
  "Asked for a call back": "कॉल बैक माँगा", "Asked to speak to a person": "किसी से बात करना चाहते हैं", "Asked about price or a visit": "दाम या विज़िट के बारे में पूछा",
  "Just arrived": "अभी आई", "No answer from them yet": "अभी तक जवाब नहीं",
  "lead is": "लीड", "leads are": "लीड",
  "{n} waiting for a reply. They're at the top.": "{n} जवाब का इंतज़ार कर रही हैं। वे सबसे ऊपर हैं।",
  "{n} waiting on you. They're at the top.": "{n} आपका इंतज़ार कर रही हैं। वे सबसे ऊपर हैं।",
  "Everyone who asked, from every channel, in one list.": "हर जगह से पूछने वाले सभी लोग, एक ही सूची में।",
  Make: "बनाएँ", Reach: "पहुँचें", Sales: "बिक्री",
  "Everyone who asks, from your pages, ads, WhatsApp or calls, lands here. Reply fast: the first business to answer usually wins.": "आपके पेज, विज्ञापन, WhatsApp या कॉल से पूछने वाला हर व्यक्ति यहाँ आता है। जल्दी जवाब दें: जो बिज़नेस पहले जवाब देता है, अक्सर वही जीतता है।",
  "Reply to new leads for me": "नई लीड को मेरी तरफ़ से जवाब दें",
  "Welcomes every new lead on WhatsApp within seconds, then follows up on day 2 and day 7 until they reply. If they reply and then go quiet, it checks in once more.": "हर नई लीड को कुछ ही सेकंड में WhatsApp पर नमस्ते, फिर जवाब आने तक दूसरे और सातवें दिन याद दिलाना। जवाब देकर चुप हो जाएँ, तो एक बार और पूछना।",
  "Waiting for your WhatsApp number. Until then AIMVA writes each message and you send it from your phone.": "आपके WhatsApp नंबर का इंतज़ार है। तब तक AIMVA हर मैसेज लिखता है और आप उसे अपने फ़ोन से भेजते हैं।",
  "Waiting for an approved first message. WhatsApp needs one before a business can write first.": "पहले मैसेज की मंज़ूरी का इंतज़ार है। WhatsApp पर बिज़नेस तभी पहले लिख सकता है जब मैसेज मंज़ूर हो।",
  "Add your template": "अपना टेम्पलेट जोड़ें",
  // Launch on Meta
  "Launch on Meta?": "Meta पर लॉन्च करें?", "Resume on Meta?": "Meta पर फिर से चलाएँ?", Launch: "लॉन्च", Resume: "फिर से चलाएँ",
  "Ad spend": "विज्ञापन खर्च", "AIMVA fee": "AIMVA फ़ीस", "Included in your plan": "आपके प्लान में शामिल", "Charged by Meta": "Meta लेगा",
  "{amount}/day": "{amount}/दिन", "Spend {amount} a day": "रोज़ {amount} खर्च करें", "Not now": "अभी नहीं",
  "Meta bills your own card or UPI, about {month} a month. Pause anytime.": "Meta आपके अपने कार्ड या UPI से पैसे लेता है, महीने में लगभग {month}। कभी भी रोक सकते हैं।",
  "It shows on {where}, and you'll find it in your own Meta Ads Manager.": "यह {where} पर दिखेगा, और आप इसे अपने Meta Ads Manager में देख सकते हैं।",
  "Change picture": "तस्वीर बदलें", "Pick a picture for this ad": "इस विज्ञापन के लिए तस्वीर चुनें",
  "None of your pictures show “{offer}”, so this ad has no picture yet.": "आपकी किसी तस्वीर में “{offer}” नहीं दिखता, इसलिए इस विज्ञापन में अभी तस्वीर नहीं है।",
  "This ad has no picture yet.": "इस विज्ञापन में अभी तस्वीर नहीं है।", "Make a picture for it": "इसके लिए तस्वीर बनाएँ", "Pick one of mine": "मेरी तस्वीरों में से चुनें",
  "Check this picture: it may not show “{offer}” well. You can make another or pick one of yours.": "यह तस्वीर देख लें: हो सकता है इसमें “{offer}” ठीक से न दिखे। आप दूसरी बना सकते हैं या अपनी चुन सकते हैं।",
  "Making one uses a picture from your plan.": "नई बनाने पर आपके प्लान से एक तस्वीर इस्तेमाल होगी।",
  "Add a photo": "फ़ोटो जोड़ें", "Make a new picture": "नई तस्वीर बनाएँ", "In use": "इस्तेमाल में",
  "You have no pictures yet. Add a photo or make one.": "अभी कोई तस्वीर नहीं है। फ़ोटो जोड़ें या नई बनाएँ।", "Your photo": "आपकी फ़ोटो",
  "Checking your Meta account…": "आपका Meta अकाउंट जाँच रहे हैं…", "Connect your Meta account so the ad runs from it.": "अपना Meta अकाउंट जोड़ें ताकि विज्ञापन उसी से चले।",
  "Connect Meta": "Meta जोड़ें", "Choose the ad account it runs from.": "वह ऐड अकाउंट चुनें जिससे यह चलेगा।",
  "Choose the Facebook page it shows as.": "वह Facebook पेज चुनें जिसके नाम से यह दिखेगा।", Choose: "चुनें",
  "Meta shows no card or UPI on this account yet. Add one there, or go ahead if you use prepaid balance.": "इस अकाउंट पर Meta में अभी कोई कार्ड या UPI नहीं दिख रहा। वहाँ जोड़ें, या प्रीपेड बैलेंस हो तो आगे बढ़ें।",
  "Add in Meta": "Meta में जोड़ें", "Setting up your ad account on Meta…": "Meta पर आपका ऐड अकाउंट तैयार हो रहा है…",
  "Check again": "फिर से देखें", "Accept in Meta": "Meta में स्वीकार करें",
  "Accept Meta's lead ads terms for your page. It's one tap.": "अपने पेज के लिए Meta की लीड ऐड शर्तें स्वीकार करें। बस एक टैप।", Done: "हो गया", "Facebook and Instagram": "Facebook और Instagram", and: "और",
  "Connect {name} to launch": "लॉन्च के लिए {name} जोड़ें", "See results": "नतीजे देखें",
  // Settings
  "App screens in": "ऐप की भाषा", "Menus, Home, Leads and Launch follow this. Other screens are still English.": "मेनू, होम, लीड्स और लॉन्च इस भाषा में दिखेंगे। बाकी स्क्रीन अभी अंग्रेज़ी में हैं।",
  // Questions AIMVA passes to the owner
  "Questions for you": "आपके लिए सवाल",
  "This customer": "इस ग्राहक",
  "Sent to {name}": "{name} को भेज दिया",
  "Opened in your WhatsApp and noted here.": "आपके WhatsApp में खुल गया और यहाँ दर्ज हुआ।",
  "{name} asked something AIMVA doesn't know:": "{name} ने कुछ पूछा जो AIMVA को नहीं पता:",
  "Your answer": "आपका जवाब",
  "Type the answer in your own words": "अपने शब्दों में जवाब लिखें",
  "Use this answer when other customers ask": "दूसरे ग्राहक पूछें तो यही जवाब दें",
  "Send answer": "जवाब भेजें",
  "Send from my WhatsApp": "मेरे WhatsApp से भेजें",
  "No answer needed": "जवाब की ज़रूरत नहीं",
  "Answers you gave AIMVA": "AIMVA को दिए आपके जवाब",
  "AIMVA uses these when customers ask. Change one when it is no longer true.": "ग्राहक पूछते हैं तो AIMVA यही जवाब देता है। जो अब सही न हो, उसे बदल दें।",
};

const DICT = { hi: HI };
const EVENT = "aimva:lang";

/** The words of `text` in the app language, with {name} slots filled from `vars`. Untranslated text stays English. */
export function tr(text, vars) {
  const s = DICT[readUiLang()]?.[text] ?? text;
  return vars ? s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? "")) : s;
}

const subscribe = (cb) => { window.addEventListener(EVENT, cb); window.addEventListener("storage", cb); return () => { window.removeEventListener(EVENT, cb); window.removeEventListener("storage", cb); }; };

/** Re-render when the language changes; returns tr and the current code. */
export function useT() {
  const lang = useSyncExternalStore(subscribe, readUiLang, () => "en");
  return { t: tr, lang, locale: lang === "en" ? undefined : `${lang}-IN` };
}

export const APP_LANGS = [["en", "English"], ["hi", "हिन्दी"]];
