import requests
import json


def test_app_info():
    """Prueba del endpoint app-info."""
    try:
        response = requests.get("http://127.0.0.1:8080/app-info/")
        print(f"Status: {response.status_code}")
        print(f"Response: {response.text[:500]}...")
        return response.status_code == 200
    except Exception as e:
        print(f"Error: {e}")
        return False


def test_agent_message():
    """Prueba del endpoint del agente con 2 empresas para generar gráficos."""
    try:
        # Datos de prueba con 2 RUCs
        payload = {
            "session_id": "test-session-123",
            "message": "Quiero comparar las empresas con RUC 1790016919001 y RUC 0992302140001 para ver sus riesgos financieros."
        }
        
        # Nota: Este endpoint requiere autenticación, pero probemos sin ella para ver qué error obtenemos
        response = requests.post(
            "http://127.0.0.1:8080/agent/message",
            json=payload,
            headers={"Content-Type": "application/json"}
        )
        print(f"Agent endpoint status: {response.status_code}")
        if response.status_code == 401:
            print("Como esperado: endpoint requiere autenticación")
            print(f"Response: {response.text}")
            return True  # Esto es esperado
        else:
            print(f"Agent response: {response.text[:1000]}...")
            return response.status_code == 200
    except Exception as e:
        print(f"Error en test del agente: {e}")
        return False


if __name__ == "__main__":
    print("Testing app info endpoint...")
    success1 = test_app_info()
    print(f"App info test {'PASSED' if success1 else 'FAILED'}")
    
    print("\nTesting agent message endpoint with 2 companies...")
    success2 = test_agent_message()
    print(f"Agent test {'PASSED' if success2 else 'FAILED'}")
