from playwright.sync_api import sync_playwright
from datetime import datetime, timezone
import pandas as pd
import re

URL = "https://www.glossier.com/collections/all"
BASE_URL = "https://www.glossier.com"


def normalize_url(href: str) -> str:
    href = href.split("?")[0]
    if href.startswith("/"):
        return BASE_URL + href
    return href


def extract_price(text: str) -> str:
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    price_pattern = re.compile(r"([€$£]\s?\d[\d.,]*)|(\d[\d.,]*\s?[€$£])")

    for line in lines:
        if "shipping" in line.lower():
            continue
        if len(line) > 30:
            continue
        if price_pattern.search(line):
            return line

    return "N/A"


def extract_name(text: str, fallback_product_id: str) -> str:
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    bad_phrases = (
        "verify you are human",
        "your connection needs to be verified",
        "free standard shipping",
        "shop now",
    )

    for line in lines:
        low = line.lower()

        if any(p in low for p in bad_phrases):
            continue

        if "€" in line or "$" in line or "£" in line:
            continue

        if len(line) > 45:
            continue

        return line

    return fallback_product_id.replace("-", " ").title()


def scrape_exercise_1():
    rows = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, slow_mo=100)
        page = browser.new_page()

        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        input("Solve CAPTCHA in the browser, then press ENTER here...")
        page.wait_for_timeout(5000)

        links = page.locator('a[href*="/products/"]')
        raw_count = links.count()
        print(f"Found {raw_count} raw links")

        seen_urls = set()

        for i in range(raw_count):
            try:
                link = links.nth(i)
                href = link.get_attribute("href")

                if not href:
                    continue

                full_url = normalize_url(href)

                if "glossier.com" not in full_url:
                    continue
                if "/products/" not in full_url:
                    continue
                if "onetrust" in full_url:
                    continue

                product_id = full_url.rstrip("/").split("/")[-1]

                if full_url in seen_urls:
                    continue
                seen_urls.add(full_url)

                text = link.inner_text().strip()
                name = extract_name(text, product_id)

                if not name:
                    continue

                # walk up one level for nearby text/image
                card = link.locator("xpath=ancestor::div[1]")
                card_text = card.inner_text().strip() if card.count() > 0 else text
                price = extract_price(card_text)

                image = "N/A"
                img = card.locator("img") if card.count() > 0 else link.locator("img")
                if img.count() > 0:
                    src = img.first.get_attribute("src")
                    if src:
                        if src.startswith("//"):
                            src = "https:" + src
                        # skip obvious UI icons
                        if "search-icon" not in src and "powered_by_logo" not in src:
                            image = src

                scraped_at = datetime.now(timezone.utc).isoformat()

                rows.append(
                    {
                        "product_name": name,
                        "product_id": product_id,
                        "image": image,
                        "url": full_url,
                        "price": price,
                        "scraped_at": scraped_at,
                    }
                )

                print(f"OK: {name}")

            except Exception as e:
                print(f"Skip row {i}: {e}")

        browser.close()

    return rows


if __name__ == "__main__":
    data = scrape_exercise_1()

    df = pd.DataFrame(data)

    if not df.empty:
        df = df.drop_duplicates(subset=["product_id"]).copy()
        df = df[df["product_name"].astype(str).str.strip() != ""].copy()

    df.to_csv("output.csv", index=False)
    print(f"\nSaved {len(df)} rows to output.csv")