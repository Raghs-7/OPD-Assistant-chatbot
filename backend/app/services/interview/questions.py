"""Bounded follow-ups. An inference engine may select a topic, never issue advice."""

from app.schemas import Response
from app.services.conversation.models import Intake, Prompt
from app.services.conversation.prompts import current
from app.services.languages import localize

from .state import Interview

# The clinician sees only what the patient reports. These questions do not assign
# a medical interpretation to an unfamiliar sensation or suggest a new test.
QUESTIONS = {
    "symptoms": (
        "Tell me what’s been happening, in your own words. What brought you here today?",
        "अपनी बात अपने शब्दों में बताइए। आज आप किस तकलीफ़ के लिए आए हैं?",
    ),
    "reason": (
        "What would you like the doctor to know about how you’re feeling?",
        "आप अपनी तबीयत के बारे में डॉक्टर को क्या बताना चाहेंगे?",
    ),
    "onset": ("When did you first notice this?", "आपने पहली बार ऐसा कब महसूस किया?"),
    "course": ("How has this changed since it started?", "शुरू होने के बाद से इसमें क्या बदलाव आया है?"),
    "episode": (
        "How long does it usually last each time?",
        "हर बार यह तकलीफ़ आम तौर पर कितनी देर रहती है?",
    ),
    "trigger": (
        "What seems to bring it on or make it better?",
        "किस चीज़ से यह तकलीफ़ शुरू होती है या कम होती है?",
    ),
    "impact": (
        "What has been harder to do in daily life because of this?",
        "इससे रोज़मर्रा के किन कामों में दिक्कत हो रही है?",
    ),
    "pattern": ("How often does this happen now?", "अभी ऐसा कितनी बार होता है?"),
    "visit": (
        "Have you seen a doctor or visited a clinic or hospital for this before?",
        "क्या आपने पहले इस तकलीफ़ के लिए किसी डॉक्टर, क्लिनिक या अस्पताल में दिखाया है?",
    ),
    "visit_details": (
        "Where did you go, and how many times have you been there for this?",
        "आप इस तकलीफ़ के लिए कहाँ गए थे और कितनी बार वहाँ दिखाया?",
    ),
    "visit_count": (
        "How many times have you seen someone about this?",
        "इस परेशानी के लिए आपने कितनी बार दिखाया है?",
    ),
    "visit_place": ("Where was that consultation?", "आपने कहाँ दिखाया था?"),
    "test": (
        "Were any tests or scans already done? You can share what you remember.",
        "क्या पहले कोई जाँच या स्कैन हुआ है? जो याद हो, बता सकते हैं।",
    ),
    "treatment": (
        "What have you tried for this so far, including any medicines?",
        "इस तकलीफ़ के लिए आपने अब तक क्या आज़माया है, जैसे कोई दवा?",
    ),
    "medicine_name": (
        "Do you remember the medicine name or strength? It’s fine if you don’t.",
        "क्या आपको दवा का नाम या उसकी मात्रा याद है? याद न हो तो कोई बात नहीं।",
    ),
    "schedule": (
        "How often did you use that treatment, and for how long?",
        "आपने यह इलाज कितनी बार और कितने दिन तक लिया?",
    ),
    "response": (
        "What changed after you tried it? Was anything still bothering you?",
        "इसे आज़माने के बाद क्या बदला? क्या कोई तकलीफ़ बनी रही?",
    ),
    "recurrence": (
        "Did the problem return after you felt better? If so, how long did the relief last?",
        "आराम मिलने के बाद क्या परेशानी फिर हुई? अगर हाँ, तो कितनी देर आराम रहा?",
    ),
    "history": (
        "What past illnesses, operations or family health history should your doctor know about?",
        "पहले की बीमारियों, ऑपरेशन या परिवार के स्वास्थ्य के बारे में आप डॉक्टर को क्या बताना चाहेंगे?",
    ),
    "medications": (
        "What other medicines or supplements do you take regularly, if any?",
        "आप नियमित रूप से कोई और दवा या सप्लीमेंट लेते हैं?",
    ),
    "lifestyle": (
        "Any changes in sleep, routine or habits that you’d like the doctor to know about?",
        "नींद, दिनचर्या या आदतों में कोई बदलाव है जिसके बारे में आप डॉक्टर को बताना चाहेंगे?",
    ),
    "other": (
        "Is there anything else you want to make sure the doctor hears?",
        "क्या आप डॉक्टर को कुछ और ज़रूर बताना चाहेंगे?",
    ),
    "replace": (
        "What should this entry say? You can also remove it.",
        "इस जानकारी की जगह क्या लिखें? आप इसे हटा भी सकते हैं।",
    ),
}

LABELS = {
    "description": ("Your concern", "आपकी परेशानी"),
    "course": ("Changes", "बदलाव"),
    "episode": ("Episodes", "अवधि"),
    "trigger": ("Triggers", "कब होता है"),
    "impact": ("Daily impact", "रोज़मर्रा पर असर"),
    "visit": ("Previous care", "पहले की सलाह"),
    "test": ("Tests", "जाँच"),
    "treatment": ("Treatment tried", "पहले का इलाज"),
    "response": ("Effect", "असर"),
    "recurrence": ("Return of symptoms", "फिर से परेशानी"),
    "other": ("Other", "अन्य"),
}


def preparation(memory: Interview, hi: bool) -> list[str]:
    """Bring existing material only. Never require paperwork or order a test."""
    items = []
    if not {"visit", "test"} <= memory.denied:
        items.append(
            (
                "If handy, bring previous visit notes and any test or scan reports you already have.",
                "अगर उपलब्ध हों तो पिछली पर्चियाँ और पहले से मौजूद जाँच या स्कैन की रिपोर्ट साथ लाएँ।",
            )[hi]
        )
    items.append(
        (
            "Bring medicine names and doses if you can. A prescription or photo of the packets is fine.",
            "हो सके तो दवाओं के नाम और मात्रा साथ रखें। पर्ची या पैकेट की फ़ोटो भी चलेगी।",
        )[hi]
    )
    items.append(
        (
            "It’s fine to come without these. Please don’t delay your visit.",
            "ये चीज़ें न हों तो भी आएँ। इनके लिए डॉक्टर से मिलने में देरी न करें।",
        )[hi]
    )
    return items


def entry(index: int, hi: bool) -> str:
    return ("जानकारी" if hi else "Entry") + f" {index + 1}"


def render(state: Intake, language: str) -> Response:
    memory = state.interview
    assert memory
    hi = language == "hi"
    field = state.field
    if (
        field == "followup"
        or field == "symptoms"
        or memory.topic in {"history", "medications", "lifestyle"}
        and field == memory.topic
    ):
        choices = [] if field == "symptoms" else ["छोड़ें" if hi else "Skip"]
        if memory.topic == "replace":
            choices = ["हटाएँ", "रद्द करें"] if hi else ["Remove", "Cancel"]
        elif memory.topic in {
            "visit",
            "test",
            "treatment",
            "other",
            "recurrence",
            "history",
            "medications",
            "lifestyle",
        }:
            choices.insert(0, "नहीं" if hi else "No")
        prompt = Prompt(field=field, text=QUESTIONS[memory.topic][hi], choices=choices)
    else:
        prompt = localize(current(state), state, language)
    if memory.topic == "visit" and state.symptoms and not hi:
        concerns = " or ".join(s.name for s in state.symptoms[:2])
        prompt.text = f"Have you seen a doctor or visited a clinic for the {concerns} before?"
    if state.retries and field == "severity" and not hi:
        prompt.text = "Please use a number from 1 to 10, or type Skip. " + prompt.text
    if field == "review" and memory.observations:
        lines = []
        for i, item in enumerate(memory.observations):
            context = " · ".join(x for x in (item.concern, item.treatment) if x and x != item.text)
            heading = LABELS[item.kind][hi] + (f" ({context})" if context else "")
            lines.append(f"{i + 1}. {heading} — {item.text}")
        prompt.text = prompt.text.strip() + "\n\n" + "\n".join(lines)
    if field == "edit" and not state.active:
        prompt.choices[-1:-1] = [entry(i, hi) for i in range(len(memory.observations))]
    return Response(
        **prompt.model_dump(),
        language=language,
        interview=True,
        limited=memory.limited,
        preparation=preparation(memory, hi) if field in {"review", "complete"} else [],
    )
