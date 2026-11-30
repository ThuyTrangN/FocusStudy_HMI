"""Pure SUS scoring. No imputation, interpretation bands or answer mutation."""
SUS_VERSIONS = {"sus-vi-pilot-v1", "sus-vi-pilot-v2"}


def sus_score(version, answers):
    if version not in SUS_VERSIONS:
        return {"status": "unsupported_version", "score": None}
    if not isinstance(answers, list) or len(answers) != 10 or any(
        type(a) is not int or not 1 <= a <= 5 for a in answers
    ):
        return {"status": "invalid_answers", "score": None}
    return {"status": "available", "score": sum(
        a-1 if i % 2 == 0 else 5-a for i, a in enumerate(answers)) * 2.5}
