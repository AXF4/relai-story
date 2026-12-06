import os
import json
import requests
from flask import Flask, request, jsonify, send_from_directory
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder='public', static_url_path='')

ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD')
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
PORT = int(os.getenv('PORT', 8080))


def convert_gemini_schema_to_openai(schema):
    """Gemini의 대문자 타입(OBJECT, STRING 등) 스키마를 OpenAI/Groq JSON Schema로 변환"""
    if not isinstance(schema, dict):
        return schema

    converted = {}
    for k, v in schema.items():
        if k == 'type' and isinstance(v, str):
            converted[k] = v.lower()
        elif k == 'properties' and isinstance(v, dict):
            converted[k] = {pk: convert_gemini_schema_to_openai(pv) for pk, pv in v.items()}
        elif k == 'items' and isinstance(v, dict):
            converted[k] = convert_gemini_schema_to_openai(v)
        else:
            converted[k] = v

    if converted.get('type') == 'object':
        converted['additionalProperties'] = False
    return converted


@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


# 0. Firebase 설정 제공 엔드포인트 (.env에서 로드)
@app.route('/api/firebase-config', methods=['GET'])
def get_firebase_config():
    api_key = os.getenv('FIREBASE_API_KEY') or os.getenv('FIREBASE_API')
    if not api_key:
        return jsonify({'error': '.env에 FIREBASE_API_KEY가 설정되지 않았습니다.'}), 500

    return jsonify({
        'apiKey': api_key,
        'authDomain': os.getenv('FIREBASE_AUTH_DOMAIN', 'relai-story.firebaseapp.com'),
        'projectId': os.getenv('FIREBASE_PROJECT_ID', 'relai-story'),
        'storageBucket': os.getenv('FIREBASE_STORAGE_BUCKET', 'relai-story.firebasestorage.app'),
        'messagingSenderId': os.getenv('FIREBASE_MESSAGING_SENDER_ID', '70903807731'),
        'appId': os.getenv('FIREBASE_APP_ID', '1:70903807731:web:3db6d2e3d7072cbe548186'),
        'measurementId': os.getenv('FIREBASE_MEASUREMENT_ID', 'G-EPYWE1H1MH')
    })


# 1. 어드민 비밀번호 검증 엔드포인트
@app.route('/api/admin/verify', methods=['POST'])
def verify_admin():
    data = request.get_json(silent=True) or {}
    password = data.get('password', '')
    if password and password == ADMIN_PASSWORD:
        return jsonify({'ok': True})
    return jsonify({'ok': False, 'error': '비밀번호가 일치하지 않습니다.'}), 401


# 2. Groq API 프록시 엔드포인트
@app.route('/api/gemini', methods=['POST'])
def groq_proxy():
    if not GROQ_API_KEY:
        print("❌ [에러] .env 파일에서 GROQ_API_KEY를 찾지 못했습니다!")
        return jsonify({'error': '서버 .env에 GROQ_API_KEY가 설정되지 않았습니다.'}), 500

    models_to_try = [
        'openai/gpt-oss-120b',
        'qwen/qwen3.8-27b',
        'openai/gpt-oss-20b'
    ]

    payload = request.get_json(silent=True) or {}
    sys_text = payload.get('systemInstruction', {}).get('parts', [{}])[0].get('text', '')
    usr_text = payload.get('contents', [{}])[0].get('parts', [{}])[0].get('text', '')
    gen_config = payload.get('generationConfig', {})
    raw_schema = gen_config.get('responseSchema')
    temperature = gen_config.get('temperature', 0.9)

    messages = []
    if sys_text:
        messages.append({'role': 'system', 'content': sys_text})
    messages.append({'role': 'user', 'content': usr_text})

    json_schema_obj = convert_gemini_schema_to_openai(raw_schema) if raw_schema else None

    url = 'https://api.groq.com/openai/v1/chat/completions'
    headers = {
        'Authorization': f'Bearer {GROQ_API_KEY}',
        'Content-Type': 'application/json'
    }

    last_error = None

    for model_name in models_to_try:
        groq_payload = {
            'model': model_name,
            'messages': messages,
            'temperature': temperature
        }

        if json_schema_obj:
            groq_payload['response_format'] = {
                'type': 'json_schema',
                'json_schema': {
                    'name': 'relai_story_response',
                    'strict': True,
                    'schema': json_schema_obj
                }
            }
        else:
            groq_payload['response_format'] = {'type': 'json_object'}

        try:
            res = requests.post(url, headers=headers, json=groq_payload, timeout=20)

            if res.ok:
                groq_data = res.json()
                content_text = groq_data.get('choices', [{}])[0].get('message', {}).get('content', '')
                print(f"✅ [Groq - {model_name}] 호출 성공!")

                return jsonify({
                    'candidates': [{
                        'content': {
                            'parts': [{'text': content_text}]
                        }
                    }]
                }), 200
            else:
                print(f"⚠️ [Groq - {model_name}] 실패 ({res.status_code}): {res.text}")
                last_error = (res.json(), res.status_code)
        except Exception as e:
            print(f"❌ [Groq - {model_name}] 통신 예외:", e)

    return jsonify(last_error[0] if last_error else {'error': '모든 Groq 모델 호출 실패'}), (last_error[1] if last_error else 500)


if __name__ == '__main__':
    print(f'✅ RelAI Story 파이썬 서버 (Groq 엔진) 가동 중: http://localhost:{PORT}')
    app.run(host='0.0.0.0', port=PORT)
