"""
backend/routes/vegetation_routes.py
"""
import logging

from flask import Blueprint, request, jsonify

from services.firebase_auth_service import token_required, get_current_user
from services.firebase_service import FirebaseService
from services.vegetation_service import VegetationService

logger         = logging.getLogger(__name__)
vegetation_bp  = Blueprint('vegetation', __name__, url_prefix='/api/vegetation')
firebase_svc   = FirebaseService()
vegetation_svc = VegetationService()


@vegetation_bp.route('/map', methods=['POST'])
@token_required
def get_vegetation_map():
    """
    Fetch satellite vegetation map for given coordinates.
    Body JSON: { latitude, longitude, farm_id }
    """
    try:
        user = get_current_user()
        data = request.get_json(silent=True)

        if not data:
            return jsonify({'success': False, 'error': 'No JSON body'}), 400

        try:
            latitude  = float(data.get('latitude',  0))
            longitude = float(data.get('longitude', 0))
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'latitude and longitude must be numbers'}), 400

        farm_id = str(data.get('farm_id', f'farm_{user["uid"][:8]}'))

        if not (-90 <= latitude <= 90):
            return jsonify({'success': False, 'error': 'Latitude must be between -90 and 90'}), 400
        if not (-180 <= longitude <= 180):
            return jsonify({'success': False, 'error': 'Longitude must be between -180 and 180'}), 400

        result = vegetation_svc.get_vegetation_analysis(latitude, longitude, farm_id)

        if result.get('success'):
            # Persist map metadata to Firestore (strip large base64 map_url)
            record = {k: v for k, v in result.items() if k != 'map_url'}
            try:
                firebase_svc.save_vegetation_map(farm_id, record)
            except Exception as save_err:
                logger.warning(f"Could not persist vegetation map: {save_err}")

        return jsonify(result)

    except ValueError as e:
        return jsonify({'success': False, 'error': f'Invalid coordinate value: {e}'}), 400
    except Exception as e:
        logger.error(f"Vegetation map error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@vegetation_bp.route('/history', methods=['GET'])
@token_required
def get_vegetation_history():
    """Return historical vegetation map data for a farm."""
    try:
        farm_id = request.args.get('farm_id')
        limit   = int(request.args.get('limit', 10))

        if not farm_id:
            return jsonify({'success': False, 'error': 'farm_id is required'}), 400

        history = firebase_svc.get_vegetation_history(farm_id, limit=limit)
        return jsonify({'success': True, 'history': history, 'count': len(history)})

    except Exception as e:
        logger.error(f"Vegetation history error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500