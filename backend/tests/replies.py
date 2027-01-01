import json

MISSING = json.dumps({"about_exams": True, "found": False})
OTHER = json.dumps({"about_exams": False})


def blank(row, value="not given"):
    return json.dumps({"about_exams": True, "row": row, "value": value, "found": False})


def found_in_row(row, value, answer, *sources):
    return json.dumps(
        {
            "about_exams": True,
            "row": row,
            "value": value,
            "found": True,
            "sources": list(sources),
            "answer": answer,
        }
    )


def found(answer, *sources):
    return json.dumps(
        {"about_exams": True, "found": True, "sources": list(sources), "answer": answer}
    )
