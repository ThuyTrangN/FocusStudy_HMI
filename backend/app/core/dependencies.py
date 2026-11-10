from .errors import unavailable

def require_identity():
    """Fail closed until cookie validation, CSRF and ownership checks exist."""
    raise unavailable("auth.identity")
