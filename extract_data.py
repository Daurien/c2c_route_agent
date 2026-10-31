import json
import os
import re
import urllib.request
import unicodedata



def get_outings(document_number: int) -> dict:
    url = f"https://api.camptocamp.org/outings?r={document_number}"
    with urllib.request.urlopen(url) as response:
        return json.loads(response.read().decode())

def get_outing(outing_id: int) -> dict:
    url = f"https://api.camptocamp.org/outings/{outing_id}"
    with urllib.request.urlopen(url) as response:
        return json.loads(response.read().decode())

def get_route(route_id: int) -> dict:
    url = f"https://api.camptocamp.org/routes/{route_id}"
    with urllib.request.urlopen(url) as response:
        return json.loads(response.read().decode())

def sanitize_path_string(text: str) -> str:
    """Sanitizes a string to be used in a Windows file path."""
    if not text or not text.strip():
        return 'untitled'
    text = text.replace(' - ', '_')
    text = text.replace(' ', '_')
    text = text.replace('\'', '_')
    text = re.sub(r'[\\/:*?"<>|!@#$%^&()+=\[\]{};]', '', text)
    text = re.sub(r'_+', '_', text).strip('_')
    return text if text else 'untitled'

def extract_external_links(text: str) -> list[str]:
    return re.findall(r'\[.*?\]\((https?://[^\)]+)\)', text) + re.findall(r'<(https?://[^>]+)>', text)

def remove_accents(text: str) -> str:
    """
    Convert every accentuated character in a French (or other Latin-based) 
    string to its non-accentuated equivalent.
    Example: "Café à Noël" -> "Cafe a Noel"
    """
    # NFD = Normalization Form Decomposition: splits accented chars 
    # into a base letter + a separate combining accent mark
    normalized = unicodedata.normalize('NFD', text)
    
    # Keep only characters that are NOT combining marks (category 'Mn')
    without_accents = ''.join(
        char for char in normalized
        if unicodedata.category(char) != 'Mn'
    )
    
    return without_accents

def get_infos_for_route(route_id: int, max_outings: int = 15) -> tuple[dict, list[dict], list[tuple[str, str]], list[str], list[int]]:
    route_data = get_route(route_id)
    infos = {}
    images = []
    external_links = []
    contains_GPX = []
    for locale in route_data['locales']:
        if locale['lang'] == 'fr':
            infos = locale
            infos['full_name'] = f"{sanitize_path_string(infos['title_prefix'])}_{sanitize_path_string(infos['title'])}"
            if 'external_resources' in locale and locale['external_resources']:
                external_links.extend(extract_external_links(locale['external_resources']))

    for image in route_data['associations']['images']:
        image_title = ""
        for locale in image['locales']:
            if locale['lang'] == 'fr':
                image_title = locale['title']
        images.append((image['filename'], remove_accents(image_title)))
    

    relates_outings_ids = []

    contains_GPX = []

    for outings in get_outings(route_id)['documents'][:max_outings]:
        relates_outings_ids.append(outings['document_id'])

    related_outings_locales = []

    for outing_id in relates_outings_ids:
        outing_data = get_outing(outing_id)
        for locale in outing_data['locales']:
            if locale['lang'] == 'fr':
                related_outings_locales.append(locale)
        geom_raw = (outing_data.get('geometry') or {}).get('geom_detail')
        geom = json.loads(geom_raw) if isinstance(geom_raw, str) else geom_raw
        if isinstance(geom, dict) and geom.get('type') in ['LineString', 'MultiLineString']:
            contains_GPX.append(outing_id)
        for image in outing_data['associations']['images']:
            image_title = ""
            for locale in image['locales']:
                if locale['lang'] == 'fr':
                    image_title = locale['title']
            images.append((image['filename'], remove_accents(image_title)))

    return infos, related_outings_locales, images, external_links, contains_GPX



def download_images(image_names: list[tuple[str, str]], route_name: str, download_path: str = "./images/") -> None:
    for nb, (image, image_title) in enumerate(image_names):
        image_url = f'https://media.camptocamp.org/c2corg-active/{image}'
        image_extension = image_url.split('.')[-1]
        image_filename = f"{download_path}{route_name}/{nb + 1}-{sanitize_path_string(image_title)}.{image_extension}"
        if os.path.exists(image_filename):
            print(f"{nb + 1}/{len(image_names)} Skipped {image_filename} (already exists)")
            continue
        os.makedirs(os.path.dirname(image_filename), exist_ok=True)
        urllib.request.urlretrieve(image_url, image_filename)
        print(f"{nb + 1}/{len(image_names)} Downloaded {image_filename}")


if __name__ == "__main__":
    route_id = 1548407  # Replace with the desired route ID
    route_data = get_route(route_id)
    # print(route_data['locales'][2])
    infos, related_outings_locales, images, external_links, contains_GPX = get_infos_for_route(route_id)

    print("Route Infos:", infos)
    print("\n ################################ \n")
    print(f"Related Outings Locales({len(related_outings_locales)}): \n")
    for outing in related_outings_locales:
        print(f"  - {outing}")
    print("\n ################################ \n")
    print(f"Images({len(images)}): {images}")
    print("\n ################################ \n")
    print(f"External Links({len(external_links)}): {external_links}")
    print(f"Contains GPX({len(contains_GPX)}): {contains_GPX}")

    download_images(images, infos['full_name'])
