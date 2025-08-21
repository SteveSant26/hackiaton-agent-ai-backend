import asyncio
from infrastructure.dependencies.services.social_scrapers import get_social_scrapers


x_client = get_social_scrapers()['x']


async def main():
    result = await x_client.fetch("HolcimEcuador")
    print("Resultado:", result)


if __name__ == "__main__":
    asyncio.run(main())



# import requests
    
# api_key = "68a52eba6cd6f18dcca57bd2"
# url = "https://api.scrapingdog.com/x/profile"

# params = {
#     "api_key": api_key,
#     "profileId": "HolcimEcuador",
#     "parsed": "true"
# }

# response = requests.get(url, params=params)

# if response.status_code == 200:
#     data = response.json()
#     print(data)
# else:
#     print(f"Request failed with status code: {response.status_code}")