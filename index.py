import asyncio
import json
from infrastructure.scrappers import SuperciasScraper


async def main():
    scraper = SuperciasScraper(save_dir="resultados_supercias")
    ruc_prueba = "0990004196001"  # Cambia por uno válido
    data = await scraper.get_company_info_by_ruc(ruc_prueba)
    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
