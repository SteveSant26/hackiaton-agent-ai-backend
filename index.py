from infrastructure.scrappers import SuperciasPlaywrightScraper

scraper = SuperciasPlaywrightScraper()


import asyncio

async def main():
	info = await scraper.get_company_info_by_ruc("0990004196001", force_refresh=True)
	print(info)

asyncio.run(main())
