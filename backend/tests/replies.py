import json

MISSING = json.dumps({"about_exams": True, "found": False})
OTHER = json.dumps({"about_exams": False})


def blank(*pieces):
    return json.dumps({"about_exams": True, "found": False, "not_given": list(pieces)})


def found(answer, *sources):
    return json.dumps(
        {"about_exams": True, "found": True, "sources": list(sources), "answer": answer}
    )
