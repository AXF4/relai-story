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
        print("❌ [에러] .env 파일에서 GEMINI_API_KEY를 찾지 못했습니다!")
        return jsonify({'error': '서버 .env에 GEMINI_API_KEY가 설정되지 않았습니다.'}), 500

    # 무료 티어에서 확실히 작동하는 모델 우선순위 목록
    models_to_try = [
        'gemini-2.5-flash-lite',
        'gemini-3.5-flash-lite',
        'gemma-4-31b-it'
    ]
    
    payload = request.get_json(silent=True) or {}
    last_error = None

    for model_name in models_to_try:
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}'
        try:
            # Gemma 모델은 systemInstruction/responseSchema를 지원하지 않으므로 일반 텍스트 프롬프트로 변환
            current_payload = payload
            if model_name.startswith('gemma'):
                sys_text = payload.get('systemInstruction', {}).get('parts', [{}])[0].get('text', '')
                usr_text = payload.get('contents', [{}])[0].get('parts', [{}])[0].get('text', '')
                current_payload = {
                    'contents': [{'parts': [{'text': f"{sys_text}\n\n{usr_text}\n\n반드시 유효한 JSON 형식으로만 응답하세요."}]}]
                }

            res = requests.post(
                url,
                headers={'Content-Type': 'application/json'},
                json=current_payload,
                timeout=30
            )
            
            if res.ok:
                print(f"✅ [{model_name}] 호출 성공!")
                return jsonify(res.json()), 200
            else:
                print(f"⚠️ [{model_name}] 실패 ({res.status_code}): {res.text}")
                last_error = (res.json(), res.status_code)
        except Exception as e:
            print(f"❌ [{model_name}] 통신 예외:", e)

    return jsonify(last_error[0] if last_error else {'error': '모든 모델 호출 실패'}), (last_error[1] if last_error else 500)


if __name__ == '__main__':
    print(f'✅ RelAI Story 파이썬 서버 가동 중: http://localhost:{PORT}')
    app.run(host='0.0.0.0', port=PORT)
