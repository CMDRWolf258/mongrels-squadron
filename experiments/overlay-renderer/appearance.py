"""Allowlisted renderer appearance; no config persistence or production settings."""
APPEARANCES=("standard","glass","contrast")
MOTION=("system","off","on")

def appearance_html(html,appearance="standard",motion="system"):
    if appearance not in APPEARANCES or motion not in MOTION:
        raise ValueError("unsupported_appearance")
    if html.count('<html lang="en">')!=1:
        raise ValueError("missing_document_root")
    return html.replace('<html lang="en">',
        '<html lang="en" data-appearance="'+appearance+'" data-motion="'+motion+'">',1)
