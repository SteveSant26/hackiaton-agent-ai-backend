import requests
import json

# Token de la prueba anterior
token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI2OGE2NDEyODRhZmZiNTcxMzM4ZDZjN2YiLCJleHAiOjE3NTU5NDIxNTEsImlhdCI6MTc1NTcyNjE1MSwidHlwZSI6ImFjY2Vzc190b2tlbiJ9.T2H5Ao_7dE8shnhiNiP1MV3_zGhkmhWcCZ0Kp1Q3nDE"

def test_simple():
    payload = {
        "content": "hola"
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    
    print("Enviando mensaje simple...")
    
    try:
        response = requests.post(
            "http://127.0.0.1:8080/agent/message",
            json=payload,
            headers=headers,
            timeout=10  # Timeout corto para ver si responde rápido
        )
        
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            print("✅ ¡Respuesta exitosa!")
            return True
        else:
            print(f"Error: {response.text}")
            return False
            
    except requests.exceptions.ReadTimeout:
        print("⏰ Timeout - el servidor está procesando pero toma más de 10 segundos")
        return "timeout"
    except Exception as e:
        print(f"Exception: {e}")
        return False

if __name__ == "__main__":
    result = test_simple()
    if result == "timeout":
        print("\n🔍 El servidor está procesando - revisa los logs para ver dónde se detiene")
    elif result:
        print("\n🎉 ¡Sistema funcionando!")
    else:
        print("\n❌ Error en el sistema")
