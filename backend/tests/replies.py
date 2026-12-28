import json

MISSING = json.dumps({"about_exams": True, "found": False})
OTHER = json.dumps({"about_exams": False})


def blank(row):
    return json.dumps({"about_exams": True, "row": row, "found": False})


def found(answer, *sources):
    return json.dumps(
        {"about_exams": True, "found": True, "sources": list(sources), "answer": answer}
    )
