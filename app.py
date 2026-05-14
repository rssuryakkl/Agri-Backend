import os
import logging
from flask import Flask, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Logging Configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)-8s %(name)s %(message)s'
)

logger = logging.getLogger(__name__)

# Create uploads folder automatically
os.makedirs("uploads", exist_ok=True)


def create_app():
    app = Flask(__name__)

    # Flask Configurations
    app.config['SECRET_KEY'] = os.getenv("SECRET_KEY", "smartcrop-secret-key")

    # -------------------- CORS CONFIG --------------------
    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": [
                    "http://localhost:3000",
                    "http://127.0.0.1:3000",
                    # Add your deployed frontend URL here later
                    # "https://your-frontend.onrender.com"
                ],
                "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
                "allow_headers": ["Content-Type", "Authorization"],
                "expose_headers": ["Content-Type"],
                "supports_credentials": False,
                "max_age": 3600,
            }
        }
    )

    # -------------------- REGISTER BLUEPRINTS --------------------
    try:
        from routes.sensor_routes import sensor_bp
        from routes.crop_health_routes import crop_health_bp
        from routes.vegetation_routes import vegetation_bp
        from routes.auth_routes import auth_bp

        app.register_blueprint(sensor_bp)
        app.register_blueprint(crop_health_bp)
        app.register_blueprint(vegetation_bp)
        app.register_blueprint(auth_bp)

        logger.info("All blueprints registered successfully.")

    except Exception as e:
        logger.error(f"Blueprint registration failed: {e}")

    # -------------------- ROOT ROUTE --------------------
    @app.route('/')
    def home():
        return jsonify({
            "success": True,
            "message": "SmartCrop AI Backend Running Successfully"
        })

    # -------------------- HEALTH CHECK --------------------
    @app.route('/health')
    def health():
        return jsonify({
            "status": "ok",
            "service": "SmartCrop AI Backend"
        })

    # -------------------- ERROR HANDLERS --------------------
    @app.errorhandler(401)
    def unauthorized(error):
        return jsonify({
            'success': False,
            'error': 'Unauthorized — invalid or missing token'
        }), 401

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({
            'success': False,
            'error': 'Endpoint not found'
        }), 404

    @app.errorhandler(500)
    def internal_server_error(error):
        logger.error(f"Server Error: {error}")

        return jsonify({
            'success': False,
            'error': 'Internal server error'
        }), 500

    return app


# Create Flask app instance for Gunicorn
app = create_app()

# -------------------- MAIN --------------------
if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host='0.0.0.0',
        port=port,
        debug=False
    )