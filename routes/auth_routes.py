"""
backend/routes/auth_routes.py
"""
import logging
from datetime import datetime

from flask import Blueprint, request, jsonify

from services.firebase_auth_service import FirebaseAuthService, token_required, get_current_user
from services.firebase_service import FirebaseService

logger   = logging.getLogger(__name__)
auth_bp  = Blueprint('auth', __name__, url_prefix='/api/auth')
firebase_service = FirebaseService()


@auth_bp.route('/verify', methods=['POST'])
def verify_token():
    """Verify a Firebase ID token and auto-create a user profile if needed."""
    try:
        data  = request.get_json(silent=True) or {}
        token = data.get('token')

        if not token:
            return jsonify({'success': False, 'error': 'Token is required'}), 400

        result = FirebaseAuthService.verify_token(token)

        if result['success']:
            uid = result['uid']
            if not firebase_service.get_user_profile(uid):
                firebase_service.create_user_profile(uid, {
                    'email':      result.get('email', ''),
                    'created_at': datetime.utcnow(),
                    'farms':      [],
                })
            return jsonify({'success': True, 'user': {'uid': uid, 'email': result.get('email')}})

        return jsonify(result), 401

    except Exception as e:
        logger.error(f"verify_token error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': 'Internal server error'}), 500


@auth_bp.route('/profile', methods=['GET'])
@token_required
def get_profile():
    """Return the current user's Firestore profile."""
    try:
        uid     = get_current_user()['uid']
        profile = firebase_service.get_user_profile(uid)
        if not profile:
            return jsonify({'success': False, 'error': 'Profile not found'}), 404
        return jsonify({'success': True, 'profile': profile})
    except Exception as e:
        logger.error(f"get_profile error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@auth_bp.route('/profile', methods=['PUT'])
@token_required
def update_profile():
    """Update the current user's Firestore profile."""
    try:
        uid  = get_current_user()['uid']
        data = request.get_json(silent=True) or {}
        if firebase_service.update_user_profile(uid, data):
            return jsonify({'success': True, 'message': 'Profile updated'})
        return jsonify({'success': False, 'error': 'Failed to update profile'}), 500
    except Exception as e:
        logger.error(f"update_profile error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@auth_bp.route('/farms', methods=['GET'])
@token_required
def get_user_farms():
    """Return all farms owned by the current user."""
    try:
        uid   = get_current_user()['uid']
        farms = firebase_service.get_user_farms(uid)
        return jsonify({'success': True, 'farms': farms})
    except Exception as e:
        logger.error(f"get_user_farms error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@auth_bp.route('/farms', methods=['POST'])
@token_required
def create_farm():
    """Create a new farm for the current user."""
    try:
        uid  = get_current_user()['uid']
        data = request.get_json(silent=True) or {}

        required = ['name', 'location', 'area']
        missing  = [f for f in required if not data.get(f)]
        if missing:
            return jsonify({'success': False, 'error': f'Missing fields: {", ".join(missing)}'}), 400

        farm_id = firebase_service.create_farm(uid, data)
        if not farm_id:
            return jsonify({'success': False, 'error': 'Failed to create farm'}), 500
        return jsonify({'success': True, 'farm_id': farm_id, 'message': 'Farm created'}), 201

    except Exception as e:
        logger.error(f"create_farm error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@auth_bp.route('/sessions', methods=['POST'])
@token_required
def create_session():
    """Log a new user session for analytics."""
    try:
        uid  = get_current_user()['uid']
        data = request.get_json(silent=True) or {}

        session_id = firebase_service.create_session(uid, {
            'login_time': datetime.utcnow().isoformat(),
            'ip_address': request.remote_addr,
            'user_agent': request.headers.get('User-Agent', ''),
            **data,
        })
        return jsonify({'success': True, 'session_id': session_id}), 201

    except Exception as e:
        logger.error(f"create_session error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@auth_bp.route('/sessions/<session_id>', methods=['PUT'])
@token_required
def update_session(session_id: str):
    """Update a session record (e.g., logout time)."""
    try:
        data = request.get_json(silent=True) or {}
        if firebase_service.update_session(session_id, {'logout_time': datetime.utcnow().isoformat(), **data}):
            return jsonify({'success': True, 'message': 'Session updated'})
        return jsonify({'success': False, 'error': 'Failed to update session'}), 500
    except Exception as e:
        logger.error(f"update_session error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500