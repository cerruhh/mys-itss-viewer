import os
import json
import pandas as pd
import logging
import re

# --------------------------
# Logging Setup
# --------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)

INPUT_DIR = "odata"
OUTPUT_DIR = "recut"
CSV_PATH = "input.csv"   # adjust if needed

# --------------------------
# Helpers
# --------------------------

def sort_json_parts(files):
    """Sort filenames by trailing part number (e.g. ..._part0.json, ..._part12.json)."""
    def part_key(name):
        m = re.search(r'_part(\d+)\.json$', name)
        return int(m.group(1)) if m else 0
    return sorted(files, key=part_key)

def load_all_messages():
    """
    Load messages from all JSON parts, returning a list of message dicts.
    We'll later sort this list by message['id'] to ensure consistent ordering.
    """
    if not os.path.isdir(INPUT_DIR):
        logging.error("Input directory '%s' not found.", INPUT_DIR)
        return []

    part_files = [f for f in os.listdir(INPUT_DIR) if f.endswith(".json")]
    if not part_files:
        logging.warning("No JSON files found in '%s'.", INPUT_DIR)
        return []

    part_files = sort_json_parts(part_files)
    all_msgs = []
    total = 0

    for fn in part_files:
        path = os.path.join(INPUT_DIR, fn)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                msgs = data.get("messages", [])
                logging.info("Loaded %d messages from %s", len(msgs), fn)
                all_msgs.extend(msgs)
                total += len(msgs)
        except Exception as e:
            logging.exception("Failed to read %s: %s", fn, e)

    logging.info("Total messages read from parts: %d", total)
    return all_msgs

def minimize_message(msg):
    """
    Safely convert message to minimal format:
      { "content": "...", "name": "...", "id": ... }
    Handles mixed formats where msg['content'] may be dict or str and author
    might be nested or top-level.
    """
    try:
        mid = msg.get("id", None)

        raw_content = msg.get("content", "")
        name = ""

        if isinstance(raw_content, dict):
            content_text = raw_content.get("content", "")
            author = raw_content.get("author", {})
            if isinstance(author, dict):
                name = author.get("name", "") or ""
        elif isinstance(raw_content, str):
            content_text = raw_content
            author = msg.get("author", {})
            if isinstance(author, dict):
                name = author.get("name", "") or ""
        else:
            # unexpected type, coerce
            content_text = str(raw_content)

        return {"content": content_text, "name": name, "id": mid}
    except Exception as e:
        logging.exception("Error minimizing a message: %s", e)
        return None

# --------------------------
# Main recutting routine
# --------------------------

def recut_messages():
    logging.info("Starting recut run...")

    # ensure output dir
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)
        logging.info("Created output directory '%s'.", OUTPUT_DIR)

    # read CSV first sheet
    try:
        df = pd.read_csv(CSV_PATH)
    except Exception as e:
        logging.exception("Unable to read CSV at '%s': %s", CSV_PATH, e)
        return

    if "message_id_start" not in df.columns or "index" not in df.columns:
        logging.error("CSV must contain 'message_id_start' and 'index' columns.")
        return

    # convert index column from 1-based (CSV) to 0-based (filenames)
    df = df.copy()
    df["index"] = df["index"].astype(int) - 1
    df = df.sort_values("index").reset_index(drop=True)

    # load messages and build id->position index after sorting by id
    all_msgs = load_all_messages()
    if not all_msgs:
        logging.error("No messages loaded; aborting.")
        return

    # Ensure all messages have an 'id' and sort by id ascending
    msgs_with_ids = [m for m in all_msgs if "id" in m]
    missing_count = len(all_msgs) - len(msgs_with_ids)
    if missing_count:
        logging.warning("%d messages are missing 'id' and will be ignored.", missing_count)

    # Sort by numeric id (ensure id is int)
    try:
        msgs_with_ids.sort(key=lambda m: int(m["id"]))
    except Exception as e:
        logging.exception("Failed to sort messages by id: %s", e)
        # fallback: keep original order
        pass

    # build id -> index mapping for O(1) lookup
    id_to_pos = {}
    for pos, m in enumerate(msgs_with_ids):
        mid = m.get("id")
        if mid in id_to_pos:
            # duplicate id — warn once
            logging.warning("Duplicate message id encountered: %s (keeps first occurrence)", mid)
            continue
        id_to_pos[mid] = pos

    logging.info("Built id->position map for %d messages.", len(id_to_pos))

    # process each CSV row in index order
    for i in range(len(df)):
        start_id = df.at[i, "message_id_start"]
        next_start_id = df.at[i + 1, "message_id_start"] if (i + 1) < len(df) else None
        file_index = int(df.at[i, "index"])
        outname = f"M2K_cut_{file_index}.json"
        outpath = os.path.join(OUTPUT_DIR, outname)

        logging.info("Preparing segment: %s (start_id=%s, next_start_id=%s)",
                     outname, start_id, next_start_id if next_start_id is not None else "END")

        # find start position
        if start_id not in id_to_pos:
            logging.warning("Start ID %s not found in any messages — skipping segment %s", start_id, outname)
            # ensure old file removed
            if os.path.exists(outpath):
                os.remove(outpath)
                logging.info("Deleted stale file %s because start ID missing.", outname)
            continue

        start_pos = id_to_pos[start_id]

        # determine end position (exclusive)
        if next_start_id is not None:
            if next_start_id not in id_to_pos:
                logging.warning("Next start ID %s not found; treating end as END for segment %s",
                                next_start_id, outname)
                end_pos = len(msgs_with_ids)
            else:
                end_pos = id_to_pos[next_start_id]
        else:
            # last CSV row → include till end
            end_pos = len(msgs_with_ids)

        if end_pos <= start_pos:
            logging.warning("Computed empty/invalid slice for %s (start_pos=%d end_pos=%d). Skipping.",
                            outname, start_pos, end_pos)
            if os.path.exists(outpath):
                os.remove(outpath)
                logging.info("Deleted stale file %s due to empty slice.", outname)
            continue

        slice_msgs = msgs_with_ids[start_pos:end_pos]
        logging.info(" -> Sliced %d messages (positions %d..%d) for %s",
                     len(slice_msgs), start_pos, end_pos - 1, outname)

        # minimize messages
        minimized = [minimize_message(m) for m in slice_msgs]
        minimized = [m for m in minimized if m is not None]

        if not minimized:
            logging.warning("Segment %s results empty after minimization. Skipping and deleting any old file.", outname)
            if os.path.exists(outpath):
                os.remove(outpath)
                logging.info("Deleted old file %s", outname)
            continue

        # write minimized JSON
        try:
            with open(outpath, "w", encoding="utf-8") as fh:
                json.dump({"messages": minimized}, fh, indent=2, ensure_ascii=False)
            logging.info("Wrote %d minimized messages to %s", len(minimized), outname)
        except Exception as e:
            logging.exception("Failed to write %s: %s", outname, e)

    logging.info("Recutting finished.")

if __name__ == "__main__":
    recut_messages()
