"""Text the iPad shows in its own language: English with {name} placeholders, plus the values that fill them."""


def fill(text, values):
    """The English text with its placeholders filled, for logs, scripts and older iPads."""
    for key, value in values.items():
        text = text.replace('{%s}' % key, str(value))
    return text
