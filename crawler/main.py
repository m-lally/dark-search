import redis
import requests
import socks
import socket
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time
import json

# --- CONFIGURATION ---
REDIS_HOST = 'redis'
REDIS_PORT = 6379
TOR_PROXY = 'socks5://tor:9050'
START_URL = 'http://torchdeedp3i2jigzjdmfpn5ttjhthh5cdmn4ahreqxm87g6qmhv2kkd.onion' # Example Directory

# --- SETUP REDIS ---
r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

# Setup Search Index (Run once)
try:
    r.execute_command('FT.CREATE', 'idx:onion', 'ON', 'HASH', 'PREFIX', '1', 'doc:', 'SCHEMA', 
                      'url', 'TEXT', 'title', 'TEXT', 'content', 'TEXT')
    print("Index created.")
except redis.exceptions.ResponseError:
    print("Index already exists.")

# --- SETUP TOR ---
proxies = {
    'http': 'socks5h://tor:9050',
    'https': 'socks5h://tor:9050'
}

def fetch_onion(url):
    try:
        print(f"Crawling: {url}")
        # Timeout is CRITICAL in Tor. 30s is generous.
        response = requests.get(url, proxies=proxies, timeout=30)
        if response.status_code == 200:
            return response.text
    except Exception as e:
        print(f"Failed {url}: {e}")
    return None

def index_document(url, html):
    soup = BeautifulSoup(html, 'html.parser')
    
    # 1. Extract Data
    title = soup.title.string if soup.title else "No Title"
    # Strip scripts and styles - SECURITY RISK
    for script in soup(["script", "style"]):
        script.extract()
    text = soup.get_text()
    
    # 2. Store in Redis (Hash)
    doc_id = f"doc:{url}"
    r.hset(doc_id, mapping={
        "url": url,
        "title": title,
        "content": text[:5000] # Truncate for demo
    })
    
    # 3. Find new links
    for link in soup.find_all('a'):
        href = link.get('href')
        if href:
            full_url = urljoin(url, href)
            parsed = urlparse(full_url)
            # Only follow .onion links
            if parsed.netloc.endswith('.onion'):
                # Check if visited
                if not r.sismember('visited', full_url):
                    r.rpush('frontier', full_url)

def worker():
    # Seed the frontier
    if not r.exists('frontier') and not r.exists('visited'):
        r.rpush('frontier', START_URL)

    while True:
        url = r.lpop('frontier')
        if url:
            r.sadd('visited', url)
            html = fetch_onion(url)
            if html:
                index_document(url, html)
        else:
            print("Frontier empty. Sleeping...")
            time.sleep(5)

if __name__ == "__main__":
    # Wait for services to stabilize
    time.sleep(5) 
    worker()