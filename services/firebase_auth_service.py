"""
backend/services/firebase_auth_service.py
"""
import logging
from functools import wraps

import firebase_admin
from firebase_admin import auth
from flask import request, jsonify

logger = logging.getLogger(__name__)


class FirebaseAuthService:

    # Allow up to 10 seconds of clock skew between the client and server.
    # Fixes "Token used too early, X < X+1" errors caused by sub-second
    # timing differences between the browser clock and the Flask server.
    _CLOCK_SKEW_SECONDS = 10

    @staticmethod
    def verify_token(id_token: str) -> dict:
        """Verify a Firebase ID token string and return decoded payload."""
        if not id_token or id_token in ('null', 'undefined', ''):
            return {'success': False, 'error': 'Token is missing or null'}
        try:
            # clock_skew_seconds tolerates small differences between the
            # browser's clock (which mints the token) and the server clock.
            decoded = auth.verify_id_token(
                id_token,
                clock_skew_seconds=FirebaseAuthService._CLOCK_SKEW_SECONDS,
            )
            return {
                'success': True,
                'uid':     decoded['uid'],
                'email':   decoded.get('email'),
                'user':    decoded,
            }
        except auth.ExpiredIdTokenError as e:
            logger.warning(f"Expired token: {e}")
            return {'success': False, 'error': 'Authentication token has expired — please sign in again'}
        except auth.InvalidIdTokenError as e:
            logger.warning(f"Invalid token: {e}")
            return {'success': False, 'error': 'Invalid authentication token'}
        except auth.UserDisabledError:
            return {'success': False, 'error': 'This account has been disabled'}
        except Exception as e:
            logger.error(f"Token verification error: {e}")
            return {'success': False, 'error': 'Token verification failed'}

    @staticmethod
    def create_user(email: str, password: str, display_name: str = None) -> dict:
        try:
            user = auth.create_user(
                email=email,
                password=password,
                display_name=display_name,
            )
            return {'success': True, 'uid': user.uid, 'email': user.email}
        except auth.EmailAlreadyExistsError:
            return {'success': False, 'error': 'Email already in use'}
        except Exception as e:
            logger.error(f"create_user error: {e}")
            return {'success': False, 'error': str(e)}

    @staticmethod
    def get_user(uid: str) -> dict:
        try:
            user = auth.get_user(uid)
            return {
                'success': True,
                'user': {
                    'uid':          user.uid,
                    'email':        user.email,
                    'display_name': user.display_name,
                },
            }
        except auth.UserNotFoundError:
            return {'success': False, 'error': 'User not found'}
        except Exception as e:
            logger.error(f"get_user error: {e}")
            return {'success': False, 'error': str(e)}

    @staticmethod
    def generate_password_reset_link(email: str) -> dict:
        try:
            link = auth.generate_password_reset_link(email)
            return {'success': True, 'link': link}
        except Exception as e:
            logger.error(f"password_reset error: {e}")
            return {'success': False, 'error': str(e)}


# ── Decorator ─────────────────────────────────────────────────────────────────

def token_required(f):
    """
    Flask route decorator.
    Extracts the Firebase ID token from `Authorization: Bearer <token>`,
    verifies it, then stores the decoded user dict on `request.current_user`.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        token = None

        if auth_header.startswith('Bearer '):
            token = auth_header.split(' ', 1)[1].strip()

        if not token or token in ('null', 'undefined', ''):
            logger.warning(f"[token_required] Missing/null token on {request.method} {request.path}")
            return jsonify({'success': False, 'error': 'Authentication token is missing'}), 401

        result = FirebaseAuthService.verify_token(token)
        if not result['success']:
            logger.warning(f"[token_required] Token rejected on {request.path}: {result['error']}")
            return jsonify({'success': False, 'error': result['error']}), 401

        request.current_user = result['user']
        return f(*args, **kwargs)

    return decorated


def get_current_user() -> dict | None:
    """Call inside a @token_required route to retrieve the decoded user."""
    return getattr(request, 'current_user', None)