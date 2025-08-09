from typing import Dict
from playwright.async_api import async_playwright

from domain.interfaces.company_scrapper import ICompanyDataSource


class SuperciasScraper(ICompanyDataSource):
    async def get_company_info_by_ruc(self, ruc: str) -> Dict:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(
                "https://appscvsmovil.supercias.gob.ec/PortalInformacion/sector_societario.html",
                wait_until="load",
            )

            # Aquí tu lógica para navegar y extraer datos
            await page.wait_for_timeout(1500)

            data = {
                "tax_id": ruc,
                "business_name": (await page.text_content("css=span#razonSocial"))
                or "",
                "legal_status": (await page.text_content("css=span#estado")) or "",
                "ciiu": (await page.text_content("css=span#ciiu")) or "",
                "company_type": (await page.text_content("css=span#tipo")) or "",
                "incorporation_date": (
                    await page.text_content("css=span#fechaIncorporacion")
                )
                or "",
                "address": (await page.text_content("css=span#domicilio")) or "",
                "representative": (await page.text_content("css=span#representante"))
                or "",
                "source_url": page.url,
            }
            await browser.close()
            return data
