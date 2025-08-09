import requests, json, sys, datetime, random
url='http://127.0.0.1:8080/auth/register'
suffix = datetime.datetime.now(datetime.timezone.utc).strftime('%H%M%S') + str(random.randint(100,999))
email = f'user{suffix}@example.com'
payload={'email':email,'password':'Secret123!'}
resp=requests.post(url,json=payload)
print('EMAIL', email)
print('STATUS', resp.status_code)
print(resp.text)
