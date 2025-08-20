import requests
import json


# Usar las credenciales del usuario ya registrado de la prueba anterior
token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI2OGE2NDExZjRhZmZiNTcxMzM4ZDZjNmEiLCJleHAiOjE3NTU5NDIxMDUsImlhdCI6MTc1NTcyNjEwNSwidHlwZSI6ImFjY2Vzc190b2tlbiJ9.oiWs6XUVN6pj0kfHiclD5XLN1TLPvd_7YZjrQQFB6j4"

def test_simple_message():
    """Test simple sin RUCs."""
    payload = {
        "content": "Hola"
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    try:
        response = requests.post(
            "http://127.0.0.1:8080/agent/message",
            json=payload,
            headers=headers,
            timeout=10
        )
        
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            print(f"Session ID: {data.get('session_id')}")
            print(f"Response: {data.get('agent_response', '')[:200]}...")
            return True
        else:
            print(f"Error: {response.text}")
            return False
    except Exception as e:
        print(f"Exception: {e}")
        return False

def test_message_with_rucs():
    """Test con RUCs pero más simple."""
    payload = {
        "content": "¿Puedes comparar RUC 1234567890001 con RUC 0987654321001?"
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    try:
        response = requests.post(
            "http://127.0.0.1:8080/agent/message",
            json=payload,
            headers=headers,
            timeout=30  # Timeout más corto
        )
        
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            print(f"Session ID: {data.get('session_id')}")
            agent_response = data.get('agent_response', '')
            print(f"Response length: {len(agent_response)}")
            print(f"Response: {agent_response}")
            return True
        else:
            print(f"Error: {response.text}")
            return False
    except Exception as e:
        print(f"Exception: {e}")
        return False

if __name__ == "__main__":
    print("=== Test Simple ===")
    test_simple_message()
    
    print("\n=== Test con RUCs ===")
    test_message_with_rucs()
