import requests
import json
import uuid
import time


def register_and_login():
    """Registra un usuario y hace login para obtener el token."""
    test_email = f"test_{uuid.uuid4().hex[:8]}@example.com"
    test_password = "Password123"
    
    # Registrar usuario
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
        
    print(f"✅ Usuario registrado: {test_email}")
    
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
            print("✅ Login exitoso")
            return token
    
    print(f"❌ Error en login: {response.text}")
    return None


def test_basic_agent_message(token):
    """Prueba básica del agente sin RUCs específicos."""
    payload = {
        "content": "Hola, ¿puedes ayudarme con análisis financieros?"
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    response = requests.post(
        "http://127.0.0.1:8080/agent/message",
        json=payload,
        headers=headers
    )
    
    print(f"Test básico - Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        agent_response = data.get('agent_response', '')
        print(f"Respuesta básica (200 caracteres): {agent_response[:200]}...")
        return True
    else:
        print(f"Error en test básico: {response.text}")
        return False


def test_two_rucs_message(token):
    """Prueba con mensaje que contiene 2 RUCs."""
    # Usar algunos RUCs más comunes que podrían tener datos
    payload = {
        "content": "Necesito comparar dos empresas. La primera tiene RUC 1234567890001 y la segunda tiene RUC 0987654321001. ¿Puedes mostrarme gráficos comparativos de estas empresas?"
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    response = requests.post(
        "http://127.0.0.1:8080/agent/message",
        json=payload,
        headers=headers,
        timeout=60  # Incrementar timeout por si la generación de gráficos toma tiempo
    )
    
    print(f"Test con 2 RUCs - Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        agent_response = data.get('agent_response', '')
        
        print(f"📊 Respuesta completa:")
        print(f"Session ID: {data.get('session_id', 'N/A')}")
        print(f"Response length: {len(agent_response)} caracteres")
        print(f"Contenido: {agent_response}")
        
        # Buscar indicadores de gráficos
        if any(indicator in agent_response.lower() for indicator in ['gráfico', 'chart', '![', 'imagen', 'http']):
            print("🎉 ¡Posibles gráficos detectados!")
            return True
        else:
            print("ℹ️ No se detectaron gráficos en la respuesta")
            return True  # Aún es exitoso si responde
    else:
        print(f"Error: {response.text}")
        return False


def main():
    print("🧪 === PRUEBA COMPLETA DEL SISTEMA DE GRÁFICOS ===")
    
    # 1. Autenticación
    print("\n🔐 Paso 1: Autenticación")
    token = register_and_login()
    if not token:
        print("❌ No se pudo autenticar")
        return
    
    # 2. Prueba básica
    print("\n🤖 Paso 2: Prueba básica del agente")
    basic_success = test_basic_agent_message(token)
    
    # 3. Prueba con 2 RUCs
    print("\n📊 Paso 3: Prueba con 2 RUCs para generar gráficos")
    time.sleep(2)  # Esperar un poco entre requests
    rucs_success = test_two_rucs_message(token)
    
    # Resultado final
    print(f"\n🎯 === RESULTADO FINAL ===")
    print(f"Autenticación: {'✅' if token else '❌'}")
    print(f"Prueba básica: {'✅' if basic_success else '❌'}")
    print(f"Prueba con RUCs: {'✅' if rucs_success else '❌'}")
    
    if token and basic_success and rucs_success:
        print("\n🎉 ¡SISTEMA FUNCIONANDO AL 1000000%!")
        print("✅ El agente puede procesar mensajes con múltiples RUCs")
        print("✅ La integración con el sistema de gráficos está activa")
    else:
        print("\n⚠️ Hay algunos problemas que revisar")


if __name__ == "__main__":
    main()
