"""Check request keys without interpreting values or changing caller dictionaries."""


def unknown_option_error(options, public, internal):
    """Return a diagnostic listing only the supported external choices."""
    unknown = set(options or ()) - public - internal
    if unknown:
        names = ", ".join(sorted(map(repr, unknown)))
        return ValueError(f"Unknown options: {names}. Available options: {', '.join(sorted(public))}")
    return None
