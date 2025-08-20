"""Script simple para probar la generación de gráficos por HTTP."""

import requests
import json

BASE_URL = "http://127.0.0.1:8080"

def main():
    print("🧪 Probando generación de gráficos...")
    
    # Verificar servidor
    try:
        response = requests.get(f"{BASE_URL}/app-info/health", timeout=5)
        if response.status_code == 200:
            print("✅ Servidor funcionando")
        else:
            print(f"⚠️ Servidor responde con estado: {response.status_code}")
            return
    except Exception as e:
        print(f"❌ No se puede conectar al servidor: {e}")
        print("Asegúrate de que el servidor esté ejecutándose en http://127.0.0.1:8080")
        return

    # Mensaje de prueba con múltiples RUCs
    test_message = """
    Necesito analizar estas empresas:
    
    1. RUC: 1791253164001 - Empresa ABC S.A.
    2. RUC: 0992398317001 - Empresa XYZ Ltda.
    
    ¿Puedes hacer un análisis comparativo de riesgo?
    """
    
    payload = {
        "content": test_message,
        "session_id": "test-charts-" + str(hash(test_message))[:8],
    }
    
    print(f"📤 Enviando mensaje con {len([x for x in test_message.split() if len(x) == 13 and x.isdigit()])} RUCs...")
    
    try:
        response = requests.post(
            f"{BASE_URL}/agent/send-message",
            json=payload,
            timeout=60
        )
        
        print(f"Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            agent_content = data.get('agent_message', {}).get('content', '')
            
            print(f"✅ Respuesta recibida ({len(agent_content)} caracteres)")
            
            # Verificar si hay gráficos
            if "![" in agent_content and "](" in agent_content:
                print("🎉 ¡Gráficos detectados!")
                import re
                matches = re.findall(r'!\[([^\]]*)\]\(([^)]+)\)', agent_content)
                print(f"Gráficos generados: {len(matches)}")
                for i, (alt, url) in enumerate(matches, 1):
                    print(f"  {i}. {alt}: {url}")
            else:
                print("❌ No se encontraron gráficos")
                
            print(f"\n📋 Muestra de respuesta:\n{agent_content[:300]}...")
                
        else:
            print(f"❌ Error: {response.status_code}")
            print(response.text[:500])
            
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()
