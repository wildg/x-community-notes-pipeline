import requests
import concurrent.futures
from google.cloud import storage
from datetime import datetime, timedelta
import functions_framework
import time

# ——— CONFIG ———
BUCKET_NAME = "birdwatch_raw_data"

CATEGORIES = {
    "notes": "notes",
    "noteStatusHistory": "noteStatusHistory",
    "userEnrollment": "userEnrollment",
    "batSignals": "batSignals",
    "noteRatings": "ratings"
}

client = storage.Client()
bucket = client.bucket(BUCKET_NAME)


def get_blob_prefix(target_date: datetime) -> str:
    """
    Generate blob prefix matching your convention: MMDD-MMDD-
    Example: For Dec 4, returns '1204-1201-' (target date - 3 days prior)
    """
    prev_date = target_date - timedelta(days=3)
    return f"{target_date.month:02d}{target_date.day:02d}-{prev_date.month:02d}{prev_date.day:02d}-"


def probe_category_shards(session: requests.Session, base_url: str, cat_folder: str, filename_prefix: str) -> list:
    """
    Sequentially check shard index URLs (0, 1, 2, ...) using lightweight GET requests (stream=True),
    stopping when we receive a 404 response. Retries transient connection errors.
    """
    shards = []
    idx = 0
    # Add a safety limit of 200 shards to prevent infinite loops
    while idx < 200:
        shard_str = f"{idx:05d}"
        url = f"{base_url}/{cat_folder}/{filename_prefix}-{shard_str}.zip"
        
        status_code = None
        last_err = None
        retries = 5
        for attempt in range(retries):
            try:
                # Use GET with stream=True, 45s timeout. Fail fast on network errors.
                resp = session.get(url, stream=True, timeout=45)
                status_code = resp.status_code
                resp.close() # Close response stream immediately after checking status
                break
            except Exception as e:
                last_err = e
                backoff = 3 * (attempt + 1)
                print(f"Attempt {attempt+1} probing {url} failed: {e}. Retrying in {backoff}s...")
                if attempt < retries - 1:
                    time.sleep(backoff)
        
        # Gentle baseline sleep to prevent rate limiting
        time.sleep(1.0)
        
        if status_code == 200:
            shards.append((url, idx))
            idx += 1
        elif status_code == 404:
            break
        elif status_code is None:
            raise RuntimeError(f"Probing {url} failed due to network error: {last_err}")
        else:
            raise RuntimeError(f"Probing {url} failed with status {status_code}")
            
    return shards


def download_and_upload_shard(session: requests.Session, url: str, blob_name: str) -> tuple:
    """
    Downloads a shard zip from CDN and streams it directly to GCS.
    Uses optimized chunk size and retry configurations to handle large uploads.
    """
    retries = 3
    for attempt in range(retries):
        try:
            blob = bucket.blob(blob_name)
            # Set to 2MB chunk size for stability on slow connections
            blob.chunk_size = 2 * 1024 * 1024
            
            with session.get(url, stream=True, timeout=600) as resp:
                resp.raise_for_status()
                # upload_from_file reads chunks from resp.raw and streams to GCS
                blob.upload_from_file(
                    resp.raw,
                    content_type="application/zip",
                    timeout=600
                )
            print(f"✓ Successfully uploaded {blob_name}")
            return True, blob_name, None
        except Exception as e:
            backoff = 5 * (attempt + 1)
            print(f"Attempt {attempt+1} failed for {blob_name}: {e}. Retrying in {backoff}s...")
            if attempt < retries - 1:
                time.sleep(backoff)
            else:
                return False, blob_name, str(e)


def download_snapshot(target_date: datetime) -> dict:
    """
    Downloads all shards for a given date in parallel.
    First probes each category to find how many shards exist.
    """
    year = target_date.year
    month = f"{target_date.month:02d}"
    day = f"{target_date.day:02d}"
    
    base_url = f"https://ton.twimg.com/birdwatch-public-data/{year}/{month}/{day}"
    blob_prefix = get_blob_prefix(target_date)
    
    # 1. Probing Phase: Find all shards sequentially (using a fail-fast session)
    probe_session = requests.Session()
    probe_session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5"
    })
    # Disable automatic retries for probing to prevent hanging on timeouts
    probe_adapter = requests.adapters.HTTPAdapter(max_retries=0)
    probe_session.mount("https://", probe_adapter)
    
    shards_to_download = []
    for cat_folder, filename_prefix in CATEGORIES.items():
        print(f"Probing {cat_folder} ({filename_prefix})...")
        found_shards = probe_category_shards(probe_session, base_url, cat_folder, filename_prefix)
        for url, idx in found_shards:
            blob_name = f"{blob_prefix}{filename_prefix}-{idx:05d}.zip"
            shards_to_download.append((url, blob_name))
            
    print(f"Probing completed. Found {len(shards_to_download)} total shards to download.")
    
    results = {
        "date": target_date.isoformat(),
        "success": 0,
        "failed": 0,
        "files": [],
        "errors": []
    }
    
    if not shards_to_download:
        print("No shards found for this date.")
        return results
        
    # 2. Parallel Downloading/Uploading Phase (3 workers to prevent throttling)
    download_session = requests.Session()
    download_session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5"
    })
    download_adapter = requests.adapters.HTTPAdapter(
        pool_connections=10,
        pool_maxsize=10,
        max_retries=3
    )
    download_session.mount("https://", download_adapter)
    
    max_workers = min(3, len(shards_to_download))
    print(f"Starting parallel download/upload with {max_workers} threads...")
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all download tasks
        futures = {
            executor.submit(download_and_upload_shard, download_session, url, blob_name): (url, blob_name)
            for url, blob_name in shards_to_download
        }
        
        for future in concurrent.futures.as_completed(futures):
            url, blob_name = futures[future]
            try:
                success, b_name, err = future.result()
                if success:
                    results["success"] += 1
                    results["files"].append(b_name)
                else:
                    results["failed"] += 1
                    results["errors"].append(f"{b_name}: {err}")
            except Exception as exc:
                results["failed"] += 1
                results["errors"].append(f"{blob_name}: {exc}")
                print(f"Future for {blob_name} generated an exception: {exc}")
                
    return results


@functions_framework.http
def download_daily_snapshot(request):
    """HTTP Cloud Function entry point."""
    request_json = request.get_json(silent=True)
    request_args = request.args
    
    if request_json and 'date' in request_json:
        target_date = datetime.strptime(request_json['date'], '%Y-%m-%d')
    elif request_args and 'date' in request_args:
        target_date = datetime.strptime(request_args['date'], '%Y-%m-%d')
    else:
        target_date = datetime.now()
    
    print(f"Downloading snapshot for {target_date.strftime('%Y-%m-%d')}")
    print(f"Blob prefix: {get_blob_prefix(target_date)}")
    
    results = download_snapshot(target_date)
    
    # Fail the function run if any shard download/upload failed
    if results["failed"] > 0:
        raise RuntimeError(f"Failed to download/upload {results['failed']} shards. Errors: {results['errors']}")
    
    return {
        "status": "complete",
        "date": results["date"],
        "blob_prefix": get_blob_prefix(target_date),
        "files_downloaded": results["success"],
        "files_failed": results["failed"],
        "errors": results["errors"]
    }


if __name__ == "__main__":
    # Local dry-run test
    import sys
    test_date_str = "2026-05-22"
    if len(sys.argv) > 1:
        test_date_str = sys.argv[1]
    
    test_date = datetime.strptime(test_date_str, '%Y-%m-%d')
    print(f"Running local test for {test_date_str}...")
    results = download_snapshot(test_date)
    print("Results:", results)