"""
backend/routes/crop_health_routes.py
"""
import logging

from flask import Blueprint, request, jsonify

from services.firebase_auth_service import token_required, get_current_user
from services.firebase_service import FirebaseService
from services.ml_service import MLService

logger         = logging.getLogger(__name__)
crop_health_bp = Blueprint('crop_health', __name__, url_prefix='/api/crop-health')
firebase_svc   = FirebaseService()
ml_svc         = MLService()


@crop_health_bp.route('/analyze', methods=['POST'])
@token_required
def analyze_crop_health():
    """
    Analyse crop health from an uploaded image.
    Form data: image (file), farm_id (string)
    """
    try:
        user = get_current_user()

        if 'image' not in request.files:
            return jsonify({'success': False, 'error': 'No image file in request'}), 400

        image_file = request.files['image']
        if image_file.filename == '':
            return jsonify({'success': False, 'error': 'Empty filename'}), 400

        # Validate file extension
        allowed = {'png', 'jpg', 'jpeg', 'tif', 'tiff'}
        ext = image_file.filename.rsplit('.', 1)[-1].lower()
        if ext not in allowed:
            return jsonify({'success': False, 'error': f'File type .{ext} not allowed'}), 400

        farm_id = request.form.get('farm_id', f'farm_{user["uid"][:8]}')

        analysis = ml_svc.analyze_crop_health(image_file)

        record = {
            'farm_id':         farm_id,
            'uid':             user['uid'],
            'health_status':   analysis['status'],
            'ndvi':            analysis['ndvi'],
            'confidence':      analysis['confidence'],
            'recommendations': analysis['recommendations'],
            'model':           analysis.get('model', 'CNN'),
        }
        doc_id = firebase_svc.save_crop_analysis(farm_id, record)

        logger.info(f"Crop health OK — farm={farm_id} status={analysis['status']} doc={doc_id}")

        return jsonify({
            'success':         True,
            'document_id':     doc_id,
            'health_status':   analysis['status'],
            'ndvi':            analysis['ndvi'],
            'confidence':      analysis['confidence'],
            'recommendations': analysis['recommendations'],
            'model':           analysis.get('model', 'CNN'),
        })

    except Exception as e:
        logger.error(f"Crop health analysis error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@crop_health_bp.route('/latest', methods=['GET'])
@token_required
def get_latest_health():
    """Return the most recent crop health analysis for a farm."""
    try:
        farm_id = request.args.get('farm_id')
        if not farm_id:
            return jsonify({'success': False, 'error': 'farm_id is required'}), 400

        result = firebase_svc.get_latest_crop_analysis(farm_id)
        return jsonify({'success': True, 'analysis': result})

    except Exception as e:
        logger.error(f"Latest crop health error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500