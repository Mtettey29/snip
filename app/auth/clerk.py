import os

from clerk_backend_api import Clerk
from clerk_backend_api.security.types import AuthenticateRequestOptions
from flask import current_app, request


class ClerkAuth:
    def __init__(self, secret_key: str, authorized_parties: list[str], publishable_key: str):
        self.secret_key = secret_key
        self.authorized_parties = authorized_parties
        self.publishable_key = publishable_key

    def user_id(self, flask_request):
        if not self.secret_key:
            return None
        try:
            clerk = Clerk(bearer_auth=self.secret_key)
            state = clerk.authenticate_request(
                flask_request,
                AuthenticateRequestOptions(
                    secret_key=self.secret_key,
                    authorized_parties=self.authorized_parties or None,
                ),
            )
        except Exception:  # noqa: BLE001 — a bad token or a Clerk outage is signed out, not a crash
            return None
        if not state.is_signed_in or not state.payload:
            return None
        return state.payload.get("sub")


def current_user_id():
    return current_app.config["AUTH"].user_id(request)


def publishable_key():
    return current_app.config["AUTH"].publishable_key


def from_env():
    parties = os.environ.get("CLERK_AUTHORIZED_PARTIES", "")
    names = [part.strip() for part in parties.split(",") if part.strip()]
    return ClerkAuth(
        secret_key=os.environ.get("CLERK_SECRET_KEY", ""),
        authorized_parties=names,
        publishable_key=os.environ.get("CLERK_PUBLISHABLE_KEY", ""),
    )
