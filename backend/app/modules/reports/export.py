import csv
import io

def safe(value):
    if value is None:
        return ""
    value = str(value)
    leading = value[:len(value)-len(value.lstrip())]
    dangerous = value.lstrip().startswith(("=", "+", "-", "@")) or any(c in leading for c in "\t\r\n")
    return "'" + value if dangerous else value

def encode_csv(report, timeline):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["section", "field", "value", "unit"])
    def add(section, name, value, unit=""):
        writer.writerow([safe(section), safe(name), safe(value), safe(unit)])
    def walk(section, value, prefix=""):
        if isinstance(value, dict):
            for key, item in value.items():
                walk(section, item, f"{prefix}.{key}" if prefix else key)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                walk(section, item, f"{prefix}[{i}]")
        else:
            add(section, prefix, value, "ms" if prefix.endswith("_ms") else "")
    for key, value in report.model_dump(mode="json").items():
        walk(key, value)
    for i, event in enumerate(timeline):
        walk("timeline", event.model_dump(mode="json"), str(i))
    return stream.getvalue().encode("utf-8-sig")
