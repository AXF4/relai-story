import os
import requests
from flask import Flask, request, jsonify, send_from_directory
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder='public', static_url_path='')

ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD')
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
PORT = int(os.getenv('PORT', 8080))


@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


# 1. 어드민 비밀번호 검증 엔드포인트
@app.route('/api/admin/verify', methods=['POST'])
def verify_admin():
    data = request.get_json(silent=True) or {}
    password = data.get('password', '')
    if password and password == ADMIN_PASSWORD:
        return jsonify({'ok': True})
    return jsonify({'ok': False, 'error': '비밀번호가 일치하지 않습니다.'}), 401


# 2. Gemini API 프록시 엔드포인트 (.env의 GEMINI_API_KEY 보호)
@app.route('/api/gemini', methods=['POST'])
def gemini_proxy():
    if not GEMINI_API_KEY:
        return jsonify({'error': '서버 .env에 GEMINI_API_KEY가 설정되지 않았습니다.'}), 500

    url = f'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent?key={GEMINI_API_KEY}'
    try:
        res = requests.post(
            url,
            headers={'Content-Type': 'application/json'},
            json=request.get_json(silent=True),
            timeout=30
        )
        return jsonify(res.json()), res.status_code
    except Exception as e:
        print('Gemini proxy error:', e)
        return jsonify({'error': 'AI 서버 통신 중 오류가 발생했습니다.'}), 500


if __name__ == '__main__':
    print(f'✅ RelAI Story 파이썬 서버 가동 중: http://localhost:{PORT}')
    app.run(host='0.0.0.0', port=PORT)