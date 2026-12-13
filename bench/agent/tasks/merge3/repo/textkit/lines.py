"""Split text into lines and put it back together."""


def split_lines(text):
    """Lines without their endings. An empty text has no lines."""
    return text.split("\n") if text else []


def join_lines(lines):
    return "\n".join(lines)
