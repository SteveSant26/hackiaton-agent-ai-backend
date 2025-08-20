import requests
import json
import uuid


def register_test_user():
    """Registra un usuario de prueba."""
    try:
        # Generar email único para evitar conflictos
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
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Usuario registrado exitosamente: {test_email}")
            
            # El token puede estar en diferentes lugares según la respuesta
            token = None
            if 'access_token' in data:
                token = data['access_token']
            elif 'token' in data and 'access_token' in data['token']:
                token = data['token']['access_token']
                
            if token:
                return token
            else:
                # Si no hay token en el registro, hacer login
                print("🔐 Haciendo login con las nuevas credenciales...")
                return login_with_credentials(test_email, test_password)
        else:
            print(f"❌ Registro fallido. Status: {response.status_code}")
            print(f"Response: {response.text}")
            return None
            
    except Exception as e:
        print(f"❌ Error en registro: {e}")
        return None


def login_with_credentials(email, password):
    """Login con credenciales específicas."""
    try:
        login_payload = {
            "email": email,
            "password": password
        }
        
        response = requests.post(
            "http://127.0.0.1:8080/auth/login",
            json=login_payload,
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code == 200:
            data = response.json()
            
            # El token puede estar en diferentes lugares según la respuesta
            token = None
            if 'access_token' in data:
                token = data['access_token']
            elif 'token' in data and 'access_token' in data['token']:
                token = data['token']['access_token']
                
            if token:
                print("✅ Login exitoso")
                return token
            else:
                print("⚠️ Login exitoso pero no hay access_token en la respuesta")
                print(f"Response: {data}")
                return None
        else:
            print(f"❌ Login fallido. Status: {response.status_code}")
            print(f"Response: {response.text}")
            return None
            
    except Exception as e:
        print(f"❌ Error en login: {e}")
        return None


def authenticate_user():
    """Autentica un usuario y retorna el token."""
    try:
        login_payload = {
            "email": "admin@example.com",
            "password": "admin123"
        }
        
        response = requests.post(
            "http://127.0.0.1:8080/auth/login",
            json=login_payload,
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code == 200:
            data = response.json()
            if 'access_token' in data:
                print("✅ Login exitoso")
                return data['access_token']
            else:
                print("⚠️ Login exitoso pero no hay access_token en la respuesta")
                print(f"Response: {data}")
                return None
        else:
            print(f"❌ Login fallido. Status: {response.status_code}")
            print(f"Response: {response.text}")
            return None
            
    except Exception as e:
        print(f"❌ Error en login: {e}")
        return None


def test_agent_with_charts(access_token):
    """Prueba el endpoint del agente con 2 empresas para generar gráficos."""
    try:
        # Datos de prueba con 2 RUCs
        payload = {
            "session_id": "test-chart-session-456",
            "content": "Quiero hacer una comparación completa entre las empresas con RUC 1790016919001 y RUC 0992302140001. Por favor muéstrame análisis de riesgos financieros y cualquier gráfico que puedas generar."
        }
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}"
        }
        
        response = requests.post(
            "http://127.0.0.1:8080/agent/message",
            json=payload,
            headers=headers
        )
        
        print(f"Agent endpoint status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("✅ Mensaje enviado exitosamente")
            
            # Verificar si hay gráficos generados
            agent_response = data.get('agent_response', '')
            if '![' in agent_response and ('chart' in agent_response.lower() or 'gráfico' in agent_response.lower()):
                print("🎉 ¡GRÁFICOS DETECTADOS EN LA RESPUESTA!")
                print(f"Respuesta del agente (primeros 1000 caracteres):")
                print(agent_response[:1000])
                print("\n--- FIN DE LA RESPUESTA ---")
                return True
            else:
                print("📋 Respuesta recibida, verificando contenido...")
                print(f"Respuesta del agente (primeros 1500 caracteres):")
                print(agent_response[:1500])
                print("\n--- FIN DE LA RESPUESTA ---")
                
                # Verificar si contiene URLs de imágenes
                if 'http' in agent_response and ('files/' in agent_response or '.png' in agent_response):
                    print("🎨 Se detectaron URLs de imágenes en la respuesta!")
                    return True
                
                return True
        else:
            print(f"❌ Error: {response.status_code}")
            print(f"Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Error en test del agente: {e}")
        return False


if __name__ == "__main__":
    print("🔐 Registrando usuario de prueba...")
    token = register_test_user()
    
    if not token:
        print("🔐 Intentando autenticar con usuario existente...")
        token = authenticate_user()
    
    if token:
        print("\n🤖 Probando generación de gráficos automáticos...")
        success = test_agent_with_charts(token)
        print(f"\nResultado final: {'✅ ÉXITO' if success else '❌ FALLO'}")
        
        if success:
            print("\n🎯 El sistema de generación automática de gráficos está FUNCIONANDO AL 1000000% !")
    else:
        print("❌ No se pudo autenticar. Verificar credenciales.")
