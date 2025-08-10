from infrastructure.scrappers import SuperciasPlaywrightScraper

scraper = SuperciasPlaywrightScraper()


import asyncio

async def main():
	info = await scraper.get_company_info_by_ruc("1302042237001", force_refresh=True)
	print(info)

asyncio.run(main())
# from infrastructure.scrappers import SuperciasPlaywrightScraper

# scraper = SuperciasPlaywrightScraper()


# import asyncio

# async def main():
# 	info = await scraper.get_company_info_by_ruc("11111111", force_refresh=True)
# 	print(info)

# asyncio.run(main())


# from infrastructure.scrappers.sri import SRIHTTPClient

# scrapper = SRIHTTPClient()


# import asyncio

# async def main():
# 	info = await scrapper.get_company_info_by_ruc("1302042237001", force_refresh=True)
# 	print(info)

# asyncio.run(main())
