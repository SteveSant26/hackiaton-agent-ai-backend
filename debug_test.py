import requests
import json
import uuid


def register_and_get_token():
    """Registra un nuevo usuario y obtiene el token."""
    test_email = f"test_{uuid.uuid4().hex[:8]}@example.com"
    test_password = "Password123"
    
    register_payload = {
        "email": test_email,
        "password": test_password,
        "username": f"testuser_{uuid.uuid4().hex[:8]}"
    }
    
    response = requests.post(
        "http://127.0.0.1:8080/auth/register",
        json=register_payload,
        headers={"Content-Type": "application/json"}
    )
    
    if response.status_code != 200:
        print(f"❌ Error en registro: {response.text}")
        return None
    
    # Login
    login_payload = {
        "email": test_email,
        "password": test_password
    }
    
    response = requests.post(
        "http://127.0.0.1:8080/auth/login",
        json=login_payload,
        headers={"Content-Type": "application/json"}
    )
    
    if response.status_code == 200:
        data = response.json()
        token = data.get('token', {}).get('access_token')
        if token:
            print(f"✅ Usuario registrado y autenticado: {test_email}")
            return token
    
    print(f"❌ Error en login: {response.text}")
    return None


def test_simple_message_with_logs(token):
    """Test simple que nos permitirá ver los logs."""
    payload = {
        "content": "hola"
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    print("📤 Enviando mensaje simple...")
    
    try:
        response = requests.post(
            "http://127.0.0.1:8080/agent/message",
            json=payload,
            headers=headers,
            timeout=20
        )
        
        print(f"📥 Respuesta recibida - Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Session ID: {data.get('session_id')}")
            print(f"✅ Response length: {len(data.get('agent_response', ''))}")
            return True
        else:
            print(f"❌ Error: {response.text}")
            return False
            
    except Exception as e:
        print(f"⚠️ Exception: {e}")
        return False


if __name__ == "__main__":
    print("=== Test con logs detallados ===")
    
    token = register_and_get_token()
    if not token:
        print("No se pudo obtener token")
        exit(1)
    
    success = test_simple_message_with_logs(token)
    print(f"Resultado: {'✅ ÉXITO' if success else '❌ FALLO'}")
    
    print("\n🔍 Ahora revisa los logs del servidor para ver dónde se está deteniendo...")
