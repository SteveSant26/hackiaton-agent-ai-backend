import asyncio
from infrastructure.dependencies.services.social_scrapers import get_social_scrapers


facebook_client = get_social_scrapers()['facebook']


async def main():
    result = await facebook_client.fetch("365broker.inmo")
    # result = await facebook_client.fetch("nike")
    print("Resultado:", result)


if __name__ == "__main__":
    asyncio.run(main())


