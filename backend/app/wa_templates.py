"""The WhatsApp templates AIMVA sends, ready to create in a business's own WhatsApp account.

Outside 24 hours of a customer's last message WhatsApp only delivers a template it has approved. Each business needs its
own copies, so one press by the owner creates them (create), and refresh() notes which languages are approved and
switches AIMVA to them. A template the owner named themselves is never replaced.

Meta's rules these follow (checked 2027-01-01, developers.facebook.com/documentation/business-messaging/whatsapp/templates):
- names a-z 0-9 _, body up to 1024 characters, footer up to 60 with no variables, a sample for every variable
- a body can't start or end with a variable
- a utility template is about something the person asked for and has no promotion; anything else is marketing. Meta moves
  a template to marketing itself when it disagrees, so the category here is a request
- an unverified business can have 250 templates, and each language counts as one; 100 can be created in an hour
"""
import logging
import re
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import Integration, User, utcnow
from .provider_errors import refused
from .security import decrypt_json
from .services import get_integration
from .wa_connect import _graph

log = logging.getLogger("aimva.wa_templates")

FOOTER = {"en": "Reply STOP to stop these messages", "hi": "ये मैसेज रोकने के लिए STOP लिखें",
          "te": "ఈ మెసేజ్‌లు ఆపడానికి STOP అని పంపండి", "ta": "இந்த செய்திகளை நிறுத்த STOP என அனுப்பவும்"}
NAME, TIME, OFFER = "Priya", "Sat 9 Jan, 11:00 am", "20% off all services until Sunday"
LINK = "https://g.page/r/your-business/review"

# key = the WhatsApp setting it fills (lead_reply.named_template, template_for). Change a text that is already approved
# only with a new name (_2): Meta reviews it again. {business} is written in when it is created.
# Hindi, Telugu and Tamil written by Claude, not yet checked by a native speaker.
TEMPLATES = [
    {"key": "first_message_template", "name": "aimva_first_message", "category": "UTILITY", "label": "First message to a new lead",
     "sample": [NAME], "body": {
        "en": "Hi {{1}}, thank you for contacting {business}. We have received your request and will help you here. When is a good time to talk?",
        "hi": "नमस्ते {{1}}, {business} से संपर्क करने के लिए धन्यवाद। हमें आपका अनुरोध मिल गया है और हम यहीं आपकी मदद करेंगे। आपसे बात करने का सही समय कब रहेगा?",
        "te": "నమస్కారం {{1}}, {business} ను సంప్రదించినందుకు ధన్యవాదాలు. మీ అభ్యర్థన మాకు అందింది, ఇక్కడే మీకు సహాయం చేస్తాము. మీతో మాట్లాడటానికి ఏ సమయం అనుకూలం?",
        "ta": "வணக்கம் {{1}}, {business} ஐ தொடர்பு கொண்டதற்கு நன்றி. உங்கள் கோரிக்கை கிடைத்தது, இங்கேயே உங்களுக்கு உதவுகிறோம். உங்களுடன் பேச எந்த நேரம் வசதியானது?"}},
    {"key": "follow_up_template", "name": "aimva_follow_up", "category": "MARKETING", "label": "Follow-up",
     "sample": [NAME], "body": {
        "en": "Hi {{1}}, this is {business}, following up on your enquiry. Do you have any questions? Reply here and our team will help you.",
        "hi": "नमस्ते {{1}}, {business} की ओर से आपकी पूछताछ के बारे में यह मैसेज है। क्या आपका कोई सवाल है? यहीं जवाब दीजिए, हमारी टीम आपकी मदद करेगी।",
        "te": "నమస్కారం {{1}}, మీ విచారణ గురించి {business} నుండి ఈ మెసేజ్. మీకు ఏమైనా ప్రశ్నలు ఉన్నాయా? ఇక్కడే రిప్లై ఇవ్వండి, మా టీమ్ మీకు సహాయం చేస్తుంది.",
        "ta": "வணக்கம் {{1}}, உங்கள் விசாரணை பற்றி {business} இலிருந்து இந்த செய்தி. உங்களுக்கு ஏதேனும் கேள்விகள் உள்ளதா? இங்கேயே பதில் அனுப்புங்கள், எங்கள் குழு உதவும்."}},
    {"key": "booking_template", "name": "aimva_booking_confirmed", "category": "UTILITY", "label": "Booking confirmation",
     "sample": [NAME, TIME], "body": {
        "en": "Hi {{1}}, your booking at {business} is confirmed. Time: {{2}}. Reply CHANGE for another time or CANCEL to cancel it.",
        "hi": "नमस्ते {{1}}, {business} में आपकी बुकिंग पक्की हो गई है। समय: {{2}}। समय बदलने के लिए CHANGE और रद्द करने के लिए CANCEL लिखकर भेजें।",
        "te": "నమస్కారం {{1}}, {business} లో మీ బుకింగ్ ఖరారైంది. సమయం: {{2}}. సమయం మార్చడానికి CHANGE అని, రద్దు చేయడానికి CANCEL అని రిప్లై ఇవ్వండి.",
        "ta": "வணக்கம் {{1}}, {business} இல் உங்கள் முன்பதிவு உறுதியானது. நேரம்: {{2}}. நேரத்தை மாற்ற CHANGE என்றும், ரத்து செய்ய CANCEL என்றும் பதில் அனுப்பவும்."}},
    {"key": "reminder_template", "name": "aimva_booking_reminder", "category": "UTILITY", "label": "Booking reminder",
     "sample": [NAME, TIME], "body": {
        "en": "Hi {{1}}, this is a reminder of your booking at {business}. Time: {{2}}. Reply CHANGE if you need another time.",
        "hi": "नमस्ते {{1}}, {business} में आपकी बुकिंग की याद दिला रहे हैं। समय: {{2}}। समय बदलना हो तो CHANGE लिखकर भेजें।",
        "te": "నమస్కారం {{1}}, {business} లో మీ బుకింగ్ గురించి గుర్తు చేస్తున్నాము. సమయం: {{2}}. వేరే సమయం కావాలంటే CHANGE అని రిప్లై ఇవ్వండి.",
        "ta": "வணக்கம் {{1}}, {business} இல் உங்கள் முன்பதிவை நினைவூட்டுகிறோம். நேரம்: {{2}}. வேறு நேரம் வேண்டுமெனில் CHANGE என பதில் அனுப்பவும்."}},
    # The same words for every customer, and a private reply open to all: see app/reviews.py for Google's rule.
    {"key": "review_template", "name": "aimva_review_request", "category": "UTILITY", "label": "Review request",
     "sample": [NAME, LINK], "body": {
        "en": "Hi {{1}}, thank you for your recent visit to {business}. How did it go? You can leave an honest review here: {{2}}\nOr reply to this message to tell us privately. Our team reads every reply.",
        "hi": "नमस्ते {{1}}, हाल ही में {business} आने के लिए धन्यवाद। आपका अनुभव कैसा रहा? आप यहाँ अपना सच्चा रिव्यू लिख सकते हैं: {{2}}\nया हमें निजी तौर पर बताने के लिए इसी मैसेज का जवाब दें। हमारी टीम हर जवाब पढ़ती है।",
        "te": "నమస్కారం {{1}}, ఇటీవల {business} కు వచ్చినందుకు ధన్యవాదాలు. మీ అనుభవం ఎలా ఉంది? మీ నిజమైన రివ్యూ ఇక్కడ రాయవచ్చు: {{2}}\nలేదా మాకు ప్రైవేట్‌గా చెప్పడానికి ఈ మెసేజ్‌కు రిప్లై ఇవ్వండి. మా టీమ్ ప్రతి రిప్లైను చదువుతుంది.",
        "ta": "வணக்கம் {{1}}, சமீபத்தில் {business} க்கு வந்ததற்கு நன்றி. உங்கள் அனுபவம் எப்படி இருந்தது? உங்கள் உண்மையான கருத்தை இங்கே எழுதலாம்: {{2}}\nஅல்லது எங்களிடம் தனிப்பட்ட முறையில் சொல்ல இந்த செய்திக்கு பதில் அனுப்புங்கள். எங்கள் குழு ஒவ்வொரு பதிலையும் படிக்கும்."}},
    {"key": "offer_template", "name": "aimva_offer", "category": "MARKETING", "label": "Offers",
     "sample": [NAME, OFFER], "body": {
        "en": "Hi {{1}}, here is an offer from {business}: {{2}}\nReply to this message if you would like to know more.",
        "hi": "नमस्ते {{1}}, {business} की ओर से आपके लिए एक ऑफ़र है: {{2}}\nऔर जानने के लिए इस मैसेज का जवाब दें।",
        "te": "నమస్కారం {{1}}, {business} నుండి మీ కోసం ఒక ఆఫర్: {{2}}\nమరిన్ని వివరాల కోసం ఈ మెసేజ్‌కు రిప్లై ఇవ్వండి.",
        "ta": "வணக்கம் {{1}}, {business} இலிருந்து உங்களுக்கு ஒரு சலுகை: {{2}}\nமேலும் அறிய இந்த செய்திக்கு பதில் அனுப்புங்கள்."}},
]
LANGS = tuple(FOOTER)
STATE = {"APPROVED": "approved", "PENDING": "waiting", "IN_APPEAL": "waiting", "REJECTED": "refused"}  # others: "stopped"
NEEDS_ONE_TAP = "AIMVA can only create these when WhatsApp was connected with the Connect button. Disconnect it in Settings and connect it again."


def payload(t: dict, lang: str, business: str) -> dict:
    """What Meta's create call takes for one template in one language."""
    clean = re.sub(r"[{}]", "", " ".join(business.split()))[:80]
    return {"name": t["name"], "language": lang, "category": t["category"], "components": [
        {"type": "BODY", "text": t["body"][lang].replace("{business}", clean), "example": {"body_text": [t["sample"]]}},
        {"type": "FOOTER", "text": FOOTER[lang]}]}


def _account(db: Session, user_id: int) -> tuple:
    integ = get_integration(db, user_id, "whatsapp")
    if not integ:
        raise HTTPException(409, "Connect your WhatsApp number first.")
    waba = (integ.meta or {}).get("waba_id")
    if not waba:
        raise HTTPException(409, NEEDS_ONE_TAP)
    return integ, waba, decrypt_json(integ.secret).get("access_token", "")


def _existing(waba: str, token: str) -> dict:
    """{(name, language): template} of AIMVA's templates in this WhatsApp account."""
    found, after = {}, ""
    for _ in range(20):  # 20 pages of 100 is far past what a small business has
        r = _graph("GET", f"{waba}/message_templates", token, params={"fields": "name,language,status", "limit": 100, **({"after": after} if after else {})})
        if r.status_code >= 400:
            raise refused("WhatsApp", r, "the request for your templates")
        body = r.json()
        found.update({(x.get("name"), x.get("language")): x for x in body.get("data") or [] if str(x.get("name")).startswith("aimva_")})
        paging = body.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after") if paging.get("next") else ""
        if not after:
            break
    return found


def _use_approved(db: Session, integ: Integration, have: dict) -> None:
    """Switch AIMVA to the approved ones, and away from any that stopped being approved."""
    meta, ready = dict(integ.meta or {}), {}
    for t in TEMPLATES:
        langs = [l for l in LANGS if (have.get((t["name"], l)) or {}).get("status") == "APPROVED"]
        if langs:
            ready[t["name"]] = langs
        if not meta.get(t["key"]) or meta[t["key"]] == t["name"]:  # never over a name the owner typed
            meta[t["key"]] = t["name"] if langs else ""
    meta["template_ready"] = ready
    if meta != integ.meta:
        integ.meta = meta
        db.commit()


def refresh(db: Session, user_id: int) -> list:
    """Ask WhatsApp where each template stands, use the approved ones, and return one row per template."""
    integ, waba, token = _account(db, user_id)
    have = _existing(waba, token)
    _use_approved(db, integ, have)
    user = db.get(User, user_id)
    rows = []
    for t in TEMPLATES:
        states = {l: STATE.get(x.get("status"), "stopped") if (x := have.get((t["name"], l))) else "missing" for l in LANGS}
        rows.append({"name": t["name"], "label": t["label"], "states": states,
                     "text": payload(t, "en", _business(user))["components"][0]["text"]})
    return rows


def _business(user: Optional[User]) -> str:
    return (user.company or user.name or "our business") if user else "our business"


def run(user_id: int, create: bool = False) -> None:
    """Job entry point (app/jobs.py, kind wa_templates): create what's missing, or only look at what was approved.
    Safe to repeat: a template that is already there is left alone."""
    from .db import SessionLocal
    db = SessionLocal()
    try:
        integ, waba, token = _account(db, user_id)
        have = _existing(waba, token)
        if create:
            business = _business(db.get(User, user_id))
            problem = ""
            for t in TEMPLATES:
                for lang in LANGS:
                    if (t["name"], lang) in have:
                        continue
                    r = _graph("POST", f"{waba}/message_templates", token, json=payload(t, lang, business))
                    if r.status_code >= 400:
                        problem = str(refused("WhatsApp", r, f"the {t['label'].lower()} template").detail)
                    if r.status_code in (401, 403, 429) or r.status_code >= 500:
                        break  # it would refuse the rest too; the owner can press again
                else:
                    continue
                break
            integ.meta = {**(integ.meta or {}), "template_problem": problem}
            db.commit()
            have = _existing(waba, token)
        _use_approved(db, integ, have)
    except HTTPException as e:  # disconnected since, or WhatsApp refused: nothing to retry here
        log.warning("WhatsApp templates for account %s: %s", user_id, e.detail)
    finally:
        db.close()


CHECK_AFTER = (timedelta(minutes=10), timedelta(hours=2), timedelta(hours=26))  # Meta says a review can take up to a day


def start(db: Session, user_id: int, bg=None) -> None:
    """The owner pressed Create. Checks the connection now, then creates in the background."""
    from . import jobs
    integ, _, _ = _account(db, user_id)
    integ.meta = {**(integ.meta or {}), "template_problem": ""}
    db.commit()
    stamp = utcnow().strftime("%Y%m%d%H%M")
    jobs.start(bg, db, "wa_templates", {"user_id": user_id, "create": True}, user_id=user_id, key=f"wa_templates:{user_id}:{stamp}", max_attempts=2)
    for after in CHECK_AFTER:
        jobs.enqueue(db, "wa_templates", {"user_id": user_id}, user_id=user_id, delay_s=after.total_seconds(),
                     key=f"wa_templates:{user_id}:{stamp}:{int(after.total_seconds())}", max_attempts=2)
