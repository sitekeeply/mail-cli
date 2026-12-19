"""Reusable subject/body templates. Rendering only looks up literal variable names."""

import re

from mail_config import check_name, edit_store, read_store

TEMPLATES = "templates.json"
TOKEN = re.compile(r"\{\{[ \t]*([\w][\w.-]{0,63})[ \t]*\}\}")


def check_message(subject, body):
    if not isinstance(subject, str) or not subject.strip() or any(c in subject for c in "\r\n\x00"):
        raise ValueError("subject must be a non-empty single line")
    if body is None:
        raise ValueError("body text is required")
    if not isinstance(body, str):
        raise TypeError("body must be text")


def _details(name, text):
    if not isinstance(text, dict):
        raise TypeError(f"invalid template: {name}")
    subject, body = text.get("subject"), text.get("body")
    check_message(subject, body)
    keys = set()
    for part in (subject, body):
        rest = TOKEN.sub("", part)
        if "{{" in rest or "}}" in rest:
            raise ValueError("invalid template placeholder: use {{name}}")
        keys.update(TOKEN.findall(part))
    return {"name": name, "subject": subject, "body": body, "variables": sorted(keys)}


def list_templates():
    rows = []
    for name, text in sorted(read_store(TEMPLATES).items()):
        row = _details(name, text)
        del row["body"]
        rows.append(row)
    return rows


def show_template(name):
    templates = read_store(TEMPLATES)
    if check_name(name) not in templates:
        raise ValueError(f"unknown template: {name}")
    return _details(name, templates[name])


def save_template(name, *, subject=None, body=None, update=False):
    check_name(name)
    with edit_store(TEMPLATES) as templates:
        if update and name not in templates:
            raise ValueError(f"unknown template: {name}")
        if not update and name in templates:
            raise ValueError(f"template already exists: {name} (use 'template update')")
        if subject is None and body is None:
            raise ValueError("provide a subject or body to update")
        text = templates.setdefault(name, {})
        if not isinstance(text, dict):
            raise TypeError(f"invalid template: {name}")
        if subject is not None:
            text["subject"] = subject
        if body is not None:
            text["body"] = body
        return _details(name, text)


def remove_template(name):
    with edit_store(TEMPLATES) as templates:
        if check_name(name) not in templates:
            raise ValueError(f"unknown template: {name}")
        del templates[name]
    return {"removed": name}


def render_template(name, variables=None):
    template = show_template(name)
    values = {} if variables is None else variables
    if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
        raise ValueError("variables must be a mapping of names to strings")
    expected = set(template["variables"])
    missing = expected - values.keys()
    extra = values.keys() - expected
    if missing:
        raise ValueError("missing template variables: " + ", ".join(sorted(missing)))
    if extra:
        raise ValueError("unknown template variables: " + ", ".join(sorted(extra)))
    rendered = {key: TOKEN.sub(lambda match: values[match[1]], template[key]) for key in ("subject", "body")}
    check_message(**rendered)
    return rendered


def compose(subject=None, body=None, template=None, variables=None):
    if template is not None:
        if subject is not None or body is not None:
            raise ValueError("use either a template or an explicit subject and body")
        return render_template(template, variables)
    if variables:
        raise ValueError("variables require a template")
    check_message(subject, body)
    return {"subject": subject, "body": body}
