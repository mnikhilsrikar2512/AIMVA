// The words of /start in the owner's chosen language (design.md 3.1: a small picker beside the step count).
// Hindi, Telugu and Tamil are Claude translations: they need a native speaker's check before launch.
// App screens follow the same choice through lib/i18n.js (Hindi so far; other screens stay English).
const KEY = "aimva_ui_lang";

export const UI_LANGS = [["en", "English"], ["hi", "हिन्दी"], ["te", "తెలుగు"], ["ta", "தமிழ்"]];

const COPY = {
  en: {
    sections: { you: "You", business: "Business", brand: "Brand" }, skipPart: "Skip this part", later: "You can finish this later from Home.",
    youTitle: "What should we call you?", readIn: "Read AIMVA in",
    phone: "Can customers call or WhatsApp you on a number?", phonePlaceholder: "+91 98480 22338", phoneBad: "Enter a phone number, like +91 98480 22338.",
    yes: "Yes", no: "No",
    logo: "Do you have a logo?", logoDrop: "Drop your logo here, or tap to choose", logoColours: "Colours from your logo",
    colours: "Pick your colours", fromLogo: "From your logo", suggested: "Suggested for you", own: "Your own",
    photos: "Do you have photos of your work or products?", photosDrop: "Add photos", photosNo: "AIMVA will make pictures for you.",
    fileHint: "PNG, JPG or WebP · up to 5 MB",
    of: "of", skip: "Skip", cancel: "Cancel", back: "Back", continue: "Continue",
    idea: "What are you building or selling?",
    ideaHint: "Write it the way you'd tell a friend. Any language is fine.",
    ideaPlaceholder: "A dental clinic in Kukatpally. Implants and braces, mostly families nearby.",
    addFile: "Add a brochure or photo of one (optional)", addingFile: "Adding…", foundLogo: "Is this your logo?",
    addLink: "Add your website or Instagram (optional)",
    settingUp: "Setting up your workspace…",
    customer_languages: "Which languages do your customers speak?",
    customer_area: "Where are your customers?",
    reply_owner: "When someone asks about you, who should reply first?",
    ads_today: "Are you running ads right now?",
    business_name: "What is your business called?", namePlaceholder: "Glow Studio",
    reply: { aimva: "AIMVA replies, then hands to me", me: "Only me", someone: "My team" },
    ads: { self: "Yes", none: "Not yet" },
    areas: { "All of India": "All of India", "Online only": "Online only" },
    language: "Language",
  },
  hi: {
    sections: { you: "आप", business: "बिज़नेस", brand: "ब्रांड" }, skipPart: "यह हिस्सा छोड़ें", later: "इसे बाद में होम से पूरा कर सकते हैं।",
    youTitle: "हम आपको किस नाम से बुलाएँ?", readIn: "AIMVA इस भाषा में पढ़ें",
    phone: "क्या ग्राहक आपको किसी नंबर पर कॉल या WhatsApp कर सकते हैं?", phonePlaceholder: "+91 98480 22338", phoneBad: "फ़ोन नंबर लिखें, जैसे +91 98480 22338।",
    yes: "हाँ", no: "नहीं",
    logo: "क्या आपके पास लोगो है?", logoDrop: "अपना लोगो यहाँ डालें, या चुनने के लिए टैप करें", logoColours: "आपके लोगो के रंग",
    colours: "अपने रंग चुनें", fromLogo: "आपके लोगो से", suggested: "आपके लिए सुझाए गए", own: "अपने रंग",
    photos: "क्या आपके पास अपने काम या प्रोडक्ट की फ़ोटो हैं?", photosDrop: "फ़ोटो जोड़ें", photosNo: "AIMVA आपके लिए तस्वीरें बनाएगा।",
    fileHint: "PNG, JPG या WebP · 5 MB तक",
    of: "में से", skip: "छोड़ें", cancel: "रद्द करें", back: "पीछे", continue: "आगे",
    idea: "आप क्या बना रहे हैं या बेच रहे हैं?",
    ideaHint: "जैसे किसी दोस्त को बताते हैं, वैसे लिखिए। कोई भी भाषा चलेगी।",
    ideaPlaceholder: "कुकटपल्ली में एक डेंटल क्लिनिक। इम्प्लांट और ब्रेसेस, ज़्यादातर आस-पास के परिवार।",
    addFile: "ब्रोशर या उसकी फ़ोटो जोड़ें (ज़रूरी नहीं)", addingFile: "जोड़ रहे हैं…", foundLogo: "क्या यह आपका लोगो है?",
    addLink: "अपनी वेबसाइट या इंस्टाग्राम जोड़ें (ज़रूरी नहीं)",
    settingUp: "आपका वर्कस्पेस तैयार हो रहा है…",
    customer_languages: "आपके ग्राहक कौन-सी भाषाएँ बोलते हैं?",
    customer_area: "आपके ग्राहक कहाँ हैं?",
    reply_owner: "कोई आपके बारे में पूछे, तो सबसे पहले कौन जवाब दे?",
    ads_today: "क्या आप अभी विज्ञापन चला रहे हैं?",
    business_name: "आपके बिज़नेस का नाम क्या है?", namePlaceholder: "ग्लो स्टूडियो",
    reply: { aimva: "AIMVA जवाब दे, फिर मुझे सौंपे", me: "सिर्फ़ मैं", someone: "मेरी टीम" },
    ads: { self: "हाँ", none: "अभी नहीं" },
    areas: { "All of India": "पूरा भारत", "Online only": "सिर्फ़ ऑनलाइन" },
    language: "भाषा",
  },
  te: {
    sections: { you: "మీరు", business: "వ్యాపారం", brand: "బ్రాండ్" }, skipPart: "ఈ భాగం దాటవేయండి", later: "దీన్ని తర్వాత హోమ్ నుండి పూర్తి చేయవచ్చు.",
    youTitle: "మిమ్మల్ని ఏ పేరుతో పిలవాలి?", readIn: "AIMVA ను ఈ భాషలో చదవండి",
    phone: "కస్టమర్లు మీకు ఏదైనా నంబర్‌కు కాల్ లేదా WhatsApp చేయగలరా?", phonePlaceholder: "+91 98480 22338", phoneBad: "ఫోన్ నంబర్ ఇవ్వండి, ఉదా. +91 98480 22338.",
    yes: "అవును", no: "లేదు",
    logo: "మీకు లోగో ఉందా?", logoDrop: "మీ లోగోను ఇక్కడ వేయండి, లేదా ఎంచుకోవడానికి నొక్కండి", logoColours: "మీ లోగోలోని రంగులు",
    colours: "మీ రంగులు ఎంచుకోండి", fromLogo: "మీ లోగో నుండి", suggested: "మీ కోసం సూచించినవి", own: "మీ సొంత రంగులు",
    photos: "మీ పని లేదా ఉత్పత్తుల ఫోటోలు ఉన్నాయా?", photosDrop: "ఫోటోలు జోడించండి", photosNo: "AIMVA మీ కోసం చిత్రాలు తయారు చేస్తుంది.",
    fileHint: "PNG, JPG లేదా WebP · 5 MB వరకు",
    of: "లో", skip: "దాటవేయి", cancel: "రద్దు", back: "వెనక్కి", continue: "కొనసాగించు",
    idea: "మీరు ఏమి తయారు చేస్తున్నారు లేదా అమ్ముతున్నారు?",
    ideaHint: "స్నేహితుడికి చెప్పినట్టు రాయండి. ఏ భాష అయినా పర్వాలేదు.",
    ideaPlaceholder: "కూకట్‌పల్లిలో ఒక డెంటల్ క్లినిక్. ఇంప్లాంట్స్, బ్రేసెస్, ఎక్కువగా దగ్గరలోని కుటుంబాలు.",
    addFile: "బ్రోచర్ లేదా దాని ఫోటో జోడించండి (ఐచ్ఛికం)", addingFile: "జోడిస్తోంది…", foundLogo: "ఇది మీ లోగోనా?",
    addLink: "మీ వెబ్‌సైట్ లేదా ఇన్‌స్టాగ్రామ్ జోడించండి (ఐచ్ఛికం)",
    settingUp: "మీ వర్క్‌స్పేస్ సిద్ధమవుతోంది…",
    customer_languages: "మీ కస్టమర్లు ఏ భాషలు మాట్లాడతారు?",
    customer_area: "మీ కస్టమర్లు ఎక్కడ ఉన్నారు?",
    reply_owner: "ఎవరైనా మీ గురించి అడిగితే, ముందుగా ఎవరు జవాబివ్వాలి?",
    ads_today: "మీరు ఇప్పుడు ప్రకటనలు నడుపుతున్నారా?",
    business_name: "మీ బిజినెస్ పేరు ఏమిటి?", namePlaceholder: "గ్లో స్టూడియో",
    reply: { aimva: "AIMVA జవాబిచ్చి, తర్వాత నాకు అప్పగిస్తుంది", me: "నేను మాత్రమే", someone: "నా టీమ్" },
    ads: { self: "అవును", none: "ఇంకా లేదు" },
    areas: { "All of India": "భారతదేశం అంతా", "Online only": "ఆన్‌లైన్ మాత్రమే" },
    language: "భాష",
  },
  ta: {
    sections: { you: "நீங்கள்", business: "வணிகம்", brand: "பிராண்ட்" }, skipPart: "இந்தப் பகுதியைத் தவிர்", later: "இதைப் பிறகு முகப்பிலிருந்து முடிக்கலாம்.",
    youTitle: "உங்களை எப்படி அழைக்கலாம்?", readIn: "AIMVA-வை இந்த மொழியில் படிக்க",
    phone: "வாடிக்கையாளர்கள் உங்களை ஒரு எண்ணில் அழைக்கவோ WhatsApp செய்யவோ முடியுமா?", phonePlaceholder: "+91 98480 22338", phoneBad: "தொலைபேசி எண்ணை உள்ளிடுங்கள், எ.கா. +91 98480 22338.",
    yes: "ஆம்", no: "இல்லை",
    logo: "உங்களிடம் லோகோ உள்ளதா?", logoDrop: "உங்கள் லோகோவை இங்கே விடுங்கள், அல்லது தேர்வு செய்யத் தட்டுங்கள்", logoColours: "உங்கள் லோகோவின் நிறங்கள்",
    colours: "உங்கள் நிறங்களைத் தேர்ந்தெடுங்கள்", fromLogo: "உங்கள் லோகோவிலிருந்து", suggested: "உங்களுக்குப் பரிந்துரை", own: "உங்கள் சொந்த நிறங்கள்",
    photos: "உங்கள் வேலை அல்லது பொருட்களின் புகைப்படங்கள் உள்ளனவா?", photosDrop: "புகைப்படங்களைச் சேர்", photosNo: "AIMVA உங்களுக்காகப் படங்களை உருவாக்கும்.",
    fileHint: "PNG, JPG அல்லது WebP · 5 MB வரை",
    of: "இல்", skip: "தவிர்", cancel: "ரத்து", back: "பின்", continue: "தொடர்",
    idea: "நீங்கள் என்ன உருவாக்குகிறீர்கள் அல்லது விற்கிறீர்கள்?",
    ideaHint: "நண்பரிடம் சொல்வது போல எழுதுங்கள். எந்த மொழியும் சரி.",
    ideaPlaceholder: "குகட்பள்ளியில் ஒரு பல் மருத்துவமனை. இம்ப்ளாண்ட், பிரேஸஸ், பெரும்பாலும் அருகிலுள்ள குடும்பங்கள்.",
    addFile: "சிற்றேடு அல்லது அதன் புகைப்படத்தைச் சேர்க்கவும் (விருப்பம்)", addingFile: "சேர்க்கிறது…", foundLogo: "இது உங்கள் லோகோவா?",
    addLink: "உங்கள் இணையதளம் அல்லது இன்ஸ்டாகிராம் சேர்க்கவும் (விருப்பம்)",
    settingUp: "உங்கள் பணியிடம் தயாராகிறது…",
    customer_languages: "உங்கள் வாடிக்கையாளர்கள் எந்த மொழிகள் பேசுகிறார்கள்?",
    customer_area: "உங்கள் வாடிக்கையாளர்கள் எங்கே இருக்கிறார்கள்?",
    reply_owner: "யாராவது உங்களைப் பற்றி கேட்டால், முதலில் யார் பதில் சொல்ல வேண்டும்?",
    ads_today: "நீங்கள் இப்போது விளம்பரங்கள் நடத்துகிறீர்களா?",
    business_name: "உங்கள் தொழிலின் பெயர் என்ன?", namePlaceholder: "க்ளோ ஸ்டுடியோ",
    reply: { aimva: "AIMVA பதில் சொல்லி, பிறகு என்னிடம் தரும்", me: "நான் மட்டும்", someone: "என் குழு" },
    ads: { self: "ஆம்", none: "இன்னும் இல்லை" },
    areas: { "All of India": "இந்தியா முழுவதும்", "Online only": "ஆன்லைன் மட்டும்" },
    language: "மொழி",
  },
};

export function readUiLang() {
  try { const v = localStorage.getItem(KEY); return COPY[v] ? v : "en"; } catch { return "en"; }
}

export function saveUiLang(code) {
  try { localStorage.setItem(KEY, code); } catch { /* private window: the choice lasts for this visit */ }
  document.documentElement.lang = code;
  window.dispatchEvent(new Event("aimva:lang"));  // app screens follow at once (lib/i18n.js)
}

export const setupCopy = (code) => COPY[code] || COPY.en;
