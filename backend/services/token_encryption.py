
from cryptography.fernet import Fernet, InvalidToken

from backend.core.config import settings


fernet = Fernet(
    settings.fernet_encryption_key.encode()
)


def encrypt_token(token: str) -> str:
    encrypted_token = fernet.encrypt(
        token.encode("utf-8")
    )

    return encrypted_token.decode("utf-8")


def decrypt_token(encrypted_token: str) -> str:
    try:
        decrypted_token = fernet.decrypt(
            encrypted_token.encode("utf-8")
        )

        return decrypted_token.decode("utf-8")

    except InvalidToken:
        raise ValueError(
            "Token decryption failed. "
            "Check the encryption key or encrypted data."
        ) from None
