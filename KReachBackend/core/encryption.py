"""
Encryption for secrets stored in the database. FIELD_ENCRYPTION_KEY may hold
several comma separated keys: the first encrypts, all of them decrypt, so a
key can be replaced without losing what was saved under the old one.
"""
import json

from django.conf import settings

from cryptography.fernet import Fernet, MultiFernet


def _fernet():
    return MultiFernet(
        [Fernet(key) for key in settings.FIELD_ENCRYPTION_KEYS])


def encrypt(values):
    """Encrypt a dictionary of secrets to text."""
    return _fernet().encrypt(json.dumps(values).encode()).decode()


def decrypt(token):
    if not token:
        return {}
    return json.loads(_fernet().decrypt(token.encode()))
