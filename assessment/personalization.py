"""Optional session context; date estimates are not clinical pregnancy dating."""

from datetime import date, datetime, timedelta, timezone

JOURNEYS = {"pregnant": "pregnant", "trying": "unknown",
            "supporting": "supporting", "curious": "curious", "unknown": "unknown"}


def kenya_today():
    return datetime.now(timezone(timedelta(hours=3))).date()


def make_setup(body, today=None):
    today = today or kenya_today()
    journey = body.get("journey", "unknown")
    if not isinstance(journey, str) or journey not in JOURNEYS:
        raise ValueError("Please choose a journey, or skip setup.")
    setup = {"journey": journey}
    if journey == "supporting":
        role = body.get("supporter_role", "other")
        if not isinstance(role, str) or role not in {"friend", "partner", "family", "other"}:
            raise ValueError("Please choose a supporter relationship, or leave it unspecified.")
        setup["supporter_role"] = role
    age = body.get("age")
    if age is not None:
        if type(age) is not int or not 1 <= age <= 120:
            raise ValueError("Enter your age in whole years, or leave it blank.")
        setup["age_group"] = "under_18" if age < 18 else "18_to_34" if age < 35 else "35_and_over"
    method = body.get("date_method", "unknown")
    if not isinstance(method, str) or method not in {"unknown", "due_date", "lmp"}:
        raise ValueError("Choose an approximate due date, an LMP estimate, or I'm not sure.")
    if journey in {"pregnant", "supporting"} and method != "unknown":
        try:
            supplied = date.fromisoformat(body.get("date", ""))
        except (ValueError, TypeError):
            raise ValueError("Choose a valid date, or go back and select I'm not sure.") from None
        due = supplied + timedelta(days=280) if method == "lmp" else supplied
        days = 280 - (due - today).days
        if (method == "lmp" and supplied > today) or not 0 <= days <= 294:
            raise ValueError("This date is outside the estimate's range. Please check it, or choose I'm not sure and confirm with your midwife.")
        setup.update(approximate_due_date=due.isoformat(), date_method=method)
    return setup


def chat_profile(setup, today=None):
    today = today or kenya_today()
    profile = {"mode": JOURNEYS[setup["journey"]], "journey": setup["journey"]}
    if "supporter_role" in setup:
        profile["supporter_role"] = setup["supporter_role"]
    if "age_group" in setup:
        profile["age_group"] = setup["age_group"]
    if setup.get("approximate_due_date"):
        days = 280 - (date.fromisoformat(setup["approximate_due_date"]) - today).days
        if 0 <= days <= 294:
            profile.update(weeks=days // 7, weeks_estimated=True)
    return profile


def public_setup(setup, profile):
    if not setup:
        return None
    result = {key: setup[key] for key in ("id", "journey", "date_method", "supporter_role") if key in setup}
    if profile.get("weeks_estimated") and setup.get("approximate_due_date"):
        result.update(approximate_due_date=setup["approximate_due_date"], weeks=profile["weeks"])
    return result
