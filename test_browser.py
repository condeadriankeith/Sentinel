import asyncio
from playwright.async_api import async_playwright
import os

async def main():
    print("TEST: Starting Playwright check...")
    try:
        async with async_playwright() as p:
            print("TEST: Playwright driver loaded.")
            print("TEST: Launching Chromium (Headless=False)...")
            browser = await p.chromium.launch(headless=False)
            print("TEST: Browser launched successfully.")
            
            page = await browser.new_page()
            print("TEST: Page created.")
            
            await page.goto("http://example.com")
            print("TEST: Navigated to example.com")
            
            await asyncio.sleep(5)
            await browser.close()
            print("TEST: Browser closed.")
            
    except Exception as e:
        print(f"TEST FAILED: {e}")
        # Check for common error: "Executable doesn't exist" => install needed
        if "Executable doesn't exist" in str(e):
            print("\nSOLUTION: Run 'playwright install' in your terminal.")

if __name__ == "__main__":
    asyncio.run(main())
