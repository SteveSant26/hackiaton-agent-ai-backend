"""
Script de prueba para el sistema de generación automática de gráficos.

Este script simula el envío de un mensaje con múltiples RUCs para probar
la generación automática de gráficos.
"""

import requests
import json

# URL base del API
BASE_URL = "http://127.0.0.1:8080"

def test_chart_generation():
    """Prueba la generación automática de gráficos."""
    
    # Datos de prueba con múltiples RUCs de empresas
    test_message = """
    Hola, necesito analizar las siguientes empresas:
    
    1. RUC: 1234567890123 - Empresa de tecnología
    2. RUC: 9876543210987 - Empresa de construcción
    3. RUC: 5555666677778 - Empresa de servicios
    
    ¿Puedes ayudarme con un análisis comparativo?
    """
    
    # Datos de ejemplo para el usuario (en un escenario real, necesitarías autenticación)
    payload = {
        "content": test_message,
        "session_id": "test-session-charts",
        "user_id": "test-user-001"
    }
    
    print("🧪 Enviando mensaje de prueba...")
    print(f"Contenido: {test_message[:100]}...")
    
    try:
        # Enviar mensaje al agent
        response = requests.post(
            f"{BASE_URL}/agent/send-message",
            json=payload,
            timeout=60  # Dar tiempo suficiente para generar gráficos
        )
        
        if response.status_code == 200:
            data = response.json()
            
            print("✅ Mensaje enviado exitosamente!")
            print(f"Session ID: {data.get('session_id')}")
            print(f"Title: {data.get('title')}")
            
            agent_message = data.get('agent_message', {})
            content = agent_message.get('content', '')
            
            print("\n📤 Respuesta del agente:")
            print(content[:500] + "..." if len(content) > 500 else content)
            
            # Verificar si se generaron gráficos
            if "![" in content and "](" in content:
                print("\n🎉 ¡Gráficos detectados en la respuesta!")
                # Extraer URLs de imágenes
                import re
                image_pattern = r'!\[([^\]]*)\]\(([^)]+)\)'
                matches = re.findall(image_pattern, content)
                
                if matches:
                    print(f"Número de gráficos generados: {len(matches)}")
                    for i, (alt_text, url) in enumerate(matches, 1):
                        print(f"  {i}. {alt_text}: {url}")
                else:
                    print("⚠️ No se encontraron URLs de imágenes válidas")
            else:
                print("❌ No se detectaron gráficos en la respuesta")
                
        else:
            print(f"❌ Error en la respuesta: {response.status_code}")
            print(f"Detalles: {response.text}")
            
    except requests.exceptions.RequestException as e:
        print(f"❌ Error de conexión: {e}")
    except Exception as e:
        print(f"❌ Error inesperado: {e}")

def test_server_status():
    """Verifica que el servidor esté ejecutándose."""
    try:
        response = requests.get(f"{BASE_URL}/app-info/health", timeout=5)
        if response.status_code == 200:
            print("✅ Servidor ejecutándose correctamente")
            return True
        else:
            print(f"⚠️ Servidor responde pero con estado: {response.status_code}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"❌ No se puede conectar al servidor: {e}")
        return False

if __name__ == "__main__":
    print("🚀 Iniciando pruebas del sistema de gráficos automáticos...")
    
    # Verificar servidor
    if test_server_status():
        print("\n" + "="*50)
        # Probar generación de gráficos
        test_chart_generation()
    else:
        print("❌ Servidor no disponible. Asegúrate de que esté ejecutándose en http://127.0.0.1:8080")
    
    print("\n🔚 Pruebas completadas")
