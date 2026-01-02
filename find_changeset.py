# replication_search.py
import gzip
import os
import requests
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

BASE_URL = "https://planet.openhistoricalmap.org/replication/minute"
LOCAL_TMP = "/tmp/minute_replication"


def download_replication_file(sequence_number: int) -> str | None:
    subdir = f"{sequence_number:09d}"
    parts = [subdir[:3], subdir[3:6], subdir[6:]]
    url = f"{BASE_URL}/{'/'.join(parts)}.osc.gz"
    local_path = os.path.join(LOCAL_TMP, f"{sequence_number}.osc.gz")

    os.makedirs(LOCAL_TMP, exist_ok=True)

    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        with open(local_path, "wb") as f:
            f.write(r.content)
        return local_path
    except requests.HTTPError:
        return None


def matches(elem, *, changeset=None, user=None,
            node_id=None, way_id=None, rel_id=None) -> bool:
    if changeset is not None and int(elem.attrib.get("changeset", -1)) != changeset:
        return False
    if user is not None and elem.attrib.get("user") != user:
        return False

    t = elem.tag
    if node_id is not None and (t != "node" or int(elem.attrib.get("id", -1)) != node_id):
        return False
    if way_id is not None and (t != "way" or int(elem.attrib.get("id", -1)) != way_id):
        return False
    if rel_id is not None and (t != "relation" or int(elem.attrib.get("id", -1)) != rel_id):
        return False

    return True


def file_contains_target(filepath, **criteria) -> bool:
    with gzip.open(filepath, "rt", encoding="utf-8") as f:
        tree = ET.parse(f)
        root = tree.getroot()
        for elem in root.findall(".//*[@changeset]"):
            if matches(elem, **criteria):
                return True
    return False


def process_sequence(seq: int, criteria: dict, is_specific_search: bool, 
                     is_user_search: bool, found_lock: Lock, found_sequences: list,
                     stop_flag: dict) -> int | None:
    """Process a single sequence and return the number if found"""
    if stop_flag.get("stop", False):
        return None
        
    path = download_replication_file(seq)
    if not path:
        return None
    
    try:
        if file_contains_target(path, **criteria):
            with found_lock:
                found_sequences.append(seq)
                # If specific search, activate stop flag
                if is_specific_search and not is_user_search:
                    stop_flag["stop"] = True
            return seq
    except Exception as e:
        print(f"\nError parsing sequence {seq:09d}: {e}")
    finally:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    
    return None


def find_in_replication(start: int, end: int, **criteria):
    print(f"Searching sequences {start}–{end} with criteria: {criteria}")
    
    # Determine if we should search for only the first or all matches
    is_user_search = "user" in criteria and criteria["user"] is not None
    is_specific_search = any(k in criteria and criteria[k] is not None 
                           for k in ["changeset", "node_id", "way_id", "rel_id"])
    
    found_sequences = []
    found_lock = Lock()
    stop_flag = {"stop": False}
    batch_size = 20
    total_sequences = end - start + 1
    processed = 0
    
    # Process in batches of 20
    with ThreadPoolExecutor(max_workers=batch_size) as executor:
        seq = start
        
        while seq <= end and not stop_flag.get("stop", False):
            # Create a batch of up to 20 sequences
            batch = []
            for _ in range(batch_size):
                if seq > end or stop_flag.get("stop", False):
                    break
                batch.append(seq)
                seq += 1
            
            if not batch:
                break
            
            # Submit all tasks in the batch in parallel
            futures = {
                executor.submit(
                    process_sequence, s, criteria, is_specific_search, 
                    is_user_search, found_lock, found_sequences, stop_flag
                ): s for s in batch
            }
            
            # Wait for all tasks in the batch to complete
            for future in as_completed(futures):
                processed += 1
                seq_num = futures[future]
                try:
                    result = future.result()
                    if result:
                        print(f"\n✅ Found in sequence {result:09d}")
                except Exception as e:
                    print(f"\nError processing sequence {seq_num:09d}: {e}")
                
                print(f"Processing: {processed}/{total_sequences} ({processed*100//total_sequences}%)", end="\r")
                
                # If found in specific search, stop
                if stop_flag.get("stop", False):
                    # Cancel pending futures in current batch
                    for f in futures:
                        if not f.done():
                            f.cancel()
                    break
    
    if found_sequences:
        print(f"\n✅ Found {len(found_sequences)} file(s): {found_sequences}")
        return found_sequences
    else:
        print(f"\n❌ Not found in range {start}–{end}")
        return []

