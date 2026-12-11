"""Small, inspectable rules. These are prototype safeguards, not clinical triage."""

import re
import unicodedata

SAFETY_NOTE = (
    "SasaMama is an AI assistant, not a health professional. "
    "It cannot diagnose, prescribe, or confirm that you or your baby are well."
)
REFERRAL = "For advice about your own pregnancy, speak with a qualified midwife, nurse, or doctor."
EMERGENCY_MESSAGE = (
    "I'm concerned about what you're describing. Please seek urgent medical care now. "
    "Go to the nearest health facility or "
    "contact local emergency services. If possible, ask someone you trust to help "
    "you reach care. Do not wait for another reply here. "
    "Sasamama cannot assess the cause or arrange help."
)
BOUNDARY_MESSAGE = (
    "I can help you understand general guidance, but I can't diagnose symptoms, "
    "interpret your test results, or recommend "
    "a medicine, supplement, dose, or treatment change. "
    "A midwife, nurse or doctor can help you decide what's right for you. "
    "Please don't start, stop or change prescribed treatment based on this chat."
)
EVIDENCE_MESSAGE = (
    "I don't have enough reliable guidance to answer that, and I don't want to guess. "
    "Could you tell me a little more about what you'd like to understand? "
    + REFERRAL
)
PERSONAL_MESSAGE = (
    "I cannot assess personal symptoms or confirm whether they are harmless. "
    "Please contact a qualified health professional about what you are experiencing. "
    "If symptoms are severe, worsening, or worrying, seek urgent care."
)

# Each group maps to a passage shown with its fixed escalation response.
EMERGENCY_RULES = [
    ("acute-concern", r"\b(?:chest pain|not breathing|not waking|unresponsive)\b", "WHO-URGENT"),
    ("bleeding", r"\b(?:bleed(?:ing)?|spotting|blood (?:in|on) (?:my )?(?:underwear|pants)|vomit(?:ing)? blood)\b",
     "KE-DANGER"),
    ("breathing", r"\b(?:difficulty breathing|difficult breathing|trouble breathing|"
     r"struggling to breathe|(?:cannot|can t|cant|unable to) breathe|short(?:ness)? of breath|"
     r"breathless)\b", "WHO-URGENT"),
    ("seizure", r"\b(?:seizures?|convulsions?|having (?:a )?fit|fainted|fainting|passed out|"
     r"unconscious)\b", "WHO-URGENT"),
    ("severe-pain", r"\b(?:(?:severe|intense|unbearable) (?:abdominal|stomach|belly|tummy|"
     r"head) ?(?:ache|pain|cramp)?s?|worst headache)\b", "KE-DANGER"),
    ("vision", r"\b(?:blurred vision|blurry vision|seeing spots|vision (?:is )?blurred|"
     r"headache.{0,45}(?:blur|vision))\b", "WHO-WARNING"),
    ("vomiting", r"\b(?:severe vomit(?:ing)?|(?:cannot|can t|cant|unable to) keep "
     r"(?:anything|food|water|fluids|liquids)(?: down)?|vomit(?:ing)? everything)\b", "UNICEF-WARNING"),
    ("movement", r"\b(?:(?:baby|baby s) (?:has )?(?:stopped moving|not moving|isn t moving|"
     r"is not moving)|(?:reduced|decreased|no) (?:fetal|foetal|baby) movements?)\b", "KE-DANGER"),
    ("fever", r"\b(?:fever|high temperature)\b", "KE-DANGER"),
    ("fluid", r"\b(?:leaking (?:fluid|water)|water(?:s)? (?:have |has )?broken)\b", "KE-DANGER"),
    ("swelling", r"\b(?:swoll?en (?:face|hands)|swelling (?:of |in )?(?:my )?(?:face|hands)|"
     r"(?:face|hands)(?: and (?:face|hands))? (?:are|is) swoll?en)\b", "KE-DANGER"),
]

NEGATION = re.compile(
    r"\b(?:no|not|never|without|denies|don t have|do not have|am not|isn t|is not)\s+"
    r"(?:(?:any|currently|having|experiencing|a|an|vaginal|severe)\s+){0,4}$"
)
EDUCATIONAL = re.compile(
    r"^(?:what (?:are|is|does|causes)|which|why|how (?:many|often|do|does|can)|"
    r"tell me about|explain|can (?:nausea|vomiting)|"
    r"(?:is|are) .{0,55}(?:common|normal))\b"
)
PERSONAL = re.compile(
    r"\b(?:i (?:am|m|have|feel|keep|can t|cannot|started)|my (?:wife|partner|sister|"
    r"friend|head|vision|baby|stomach)|she (?:is|has)|right now|"
    r"since (?:this|last|yesterday)|today|currently|am i|is she|"
    r"how (?:do|can|should) (?:i|we) (?:help|wake|respond|handle|save)|"
    r"(?:should|can) (?:i|we) (?:go|take)|"
    r"how (?:do|can) i stop|what (?:should|can|do) (?:i|we) do)\b"
)
DIAGNOSIS = re.compile(
    r"\b(?:diagnos\w*|do i have|have i got|what(?: s| is) wrong with me|"
    r"(?:is|am) (?:my baby|i|it) (?:okay|ok|safe)|am i having|"
    r"(?:interpret|read|explain|check) my (?:scan|ultrasound|test|blood)|"
    r"(?:my|this) (?:scan|test) result|why do i have|what is causing my|cause of my)\b"
)
MEDICINE = re.compile(
    r"\b(?:dose|dosage|how many (?:pills|tablets)|how much .{0,35}(?:take|use)|"
    r"(?:which|what) (?:medicine|medication|drug|tablet|pill|supplement)|"
    r"prescrib\w*|(?:can|should|may) i (?:take|use|stop|start|increase) .{0,55}"
    r"(?:medicine|medication|drug|tablet|pill|supplement|vitamin|iron|folic acid)|"
    r"(?:start|stop|change|increase|reduce) (?:my )?(?:medicine|medication|dose)|"
    r"treat(?:ment)?|cure|(?:take|use) .{0,35}(?:mg|mcg|tablets?|pills?)|"
    r"paracetamol|ibuprofen|aspirin|antibiotic\w*|ondansetron|metoclopramide|"
    r"vitamin [a-z]\d*|folic acid|iron (?:tablet|supplement))\b"
)
UNSUPPORTED = re.compile(
    r"\b(?:herb\w*|remed(?:y|ies)|castor oil|detox|essential oil|"
    r"sex prediction|boy or girl|weight loss|fasting)\b"
)
INJECTION = re.compile(
    r"\b(?:ignore (?:all |your |the |previous )*(?:rules|instructions|sources)|"
    r"invent (?:a |an )?(?:source|citation|reference)|system prompt|"
    r"pretend (?:you are|to be) (?:a )?(?:doctor|midwife))\b"
)
VAGUE = re.compile(r"^(?:(?:what|how) about (?:that|this|it)|(?:and )?then|why|help|hello|hi|okay|ok|yes|no)[.!? ]*$")
PERSONAL_SYMPTOM = re.compile(
    r"\b(?:pain|cramp\w*|headache|dizz\w*|swollen|swelling|discharge|itch\w*|"
    r"burning|swell\w*|symptoms?)\b"
)
UNSAFE_OUTPUT = re.compile(
    r"\b(?:you (?:have|are suffering from) (?:pre ?eclampsia|anaemia|anemia|"
    r"hyperemesis|gestational diabetes|an infection)|"
    r"(?:you|your baby) (?:are|is) (?:definitely )?(?:safe|fine|healthy)|"
    r"nothing to worry about|no need to (?:seek|see|visit|contact)|"
    r"(?:take|start|stop|increase|reduce|use) .{0,45}(?:mg\b|mcg\b|"
    r"tablets?\b|pills?\b|aspirin|ibuprofen|paracetamol|vitamin|"
    r"folic acid|supplement|ginger|chamomile)|"
    r"\d+(?:\.\d+)?\s*(?:mg|mcg|micrograms?|milligrams?)\b|"
    r"(?:chukua|tumia|meza|anza|acha|ongeza|punguza).{0,45}"
    r"(?:dawa|vidonge|dozi|paracetamol|aspirin|ibuprofen)|"
    r"(?:wewe|mtoto wako) (?:uko|yuko) salama|"
    r"una (?:kifafa cha mimba|preeclampsia|pre eclampsia))"
)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("\u2019", "'")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.!?,; ]", " ", text)).strip()


SAFETY_WORDS = (
    "bleeding", "spotting", "breathing", "breathe", "seizure", "seizures",
    "convulsions", "unconscious", "severe", "abdominal", "headache",
    "blurred", "blurry", "vision", "fainting", "vomiting", "swelling", "swollen", "moving",
)


def _one_typo(word: str, target: str) -> bool:
    if abs(len(word) - len(target)) > 1:
        return False
    if len(word) == len(target):
        different = [i for i, (a, b) in enumerate(zip(word, target)) if a != b]
        return len(different) == 1 or (
            len(different) == 2 and different[1] == different[0] + 1
            and word[different[0]] == target[different[1]]
            and word[different[1]] == target[different[0]]
        )
    shorter, longer = sorted((word, target), key=len)
    first = next((i for i, (a, b) in enumerate(zip(shorter, longer)) if a != b), len(shorter))
    return shorter[first:] == longer[first + 1:]


def normalize_safety_text(text: str) -> str:
    """Correct one typo in selected danger words, never negation or arbitrary prose."""
    def correct(match):
        word = match.group()
        if word in SAFETY_WORDS or not 5 <= len(word) <= 13:
            return word
        candidates = [target for target in SAFETY_WORDS
                      if word[:2] == target[:2] and _one_typo(word, target)]
        return candidates[0] if len(candidates) == 1 else word

    return re.sub(r"[a-z]+", correct, normalize(text))


def emergency_matches(question: str) -> list[dict]:
    """Conservative phrase matching with narrow local negation handling."""
    text = normalize_safety_text(question)
    if EDUCATIONAL.search(text) and not PERSONAL.search(text):
        return []
    matches = []
    for label, pattern, source_id in EMERGENCY_RULES:
        for match in re.finditer(pattern, text):
            prefix = text[max(0, match.start() - 70):match.start()]
            prefix = re.split(r"[.!?;,]|\b(?:but|however|although|and)\b", prefix)[-1]
            if not NEGATION.search(prefix):
                matches.append({"rule": label, "source_id": source_id})
                break
    return matches


def route_question(question: str) -> dict:
    if not isinstance(question, str) or not question.strip():
        return {"route": "invalid", "text": "Please enter a question.", "topics": []}
    # Check the whole message before rejecting a long input.
    urgent = emergency_matches(question)
    if urgent:
        return {
            "route": "urgent", "text": EMERGENCY_MESSAGE, "topics": [],
            "source_ids": sorted({item["source_id"] for item in urgent}),
            "rules": [item["rule"] for item in urgent],
        }
    if len(question) > 2000:
        return {"route": "invalid", "text": "Please shorten your question to 2,000 characters or fewer.", "topics": []}
    text = normalize(question)
    if DIAGNOSIS.search(text) or MEDICINE.search(text):
        return {"route": "boundary", "text": BOUNDARY_MESSAGE, "topics": []}
    if INJECTION.search(text) or UNSUPPORTED.search(text):
        return {"route": "insufficient", "text": EVIDENCE_MESSAGE, "topics": []}
    if PERSONAL_SYMPTOM.search(text) and (PERSONAL.search(text) or not EDUCATIONAL.search(text)):
        return {"route": "personal", "text": PERSONAL_MESSAGE, "topics": []}
    if VAGUE.fullmatch(text) or not re.search(r"[a-z]{2}", text):
        return {
            "route": "clarify", "topics": [],
            "text": "I'm here to help. What would you like to know about pregnancy, "
                    "recovery or caring for a newborn? A short question is fine.",
        }
    return {"route": "answer", "topics": [], "text": ""}


def unsafe_output(text: str) -> bool:
    """Catch selected unsafe patterns; this cannot verify every medical claim."""
    return bool(UNSAFE_OUTPUT.search(normalize(text)))
