# %% Init
"""Extracts token counts and request duration from scaffold .log files (Agentless, AutoCodeRover, SWE-Agent)"""
import os
import re
from typing import List, Dict
from datetime import datetime
import pandas as pd
from tqdm import tqdm

log_data: List[Dict] = []
entries: List[Dict] = []
log_files: List[str] = []

REQ_START_LOG = [
    "Creating API request", # Agentless
    "API request starts",   # ACR
    "Model Request Start"   # SWE-Agent
]

REQ_END_LOG = [
    "API response ChatCompletion(id=",  # Agentless
    "API request cost info:",           # ACR
    "Response: ModelResponse(id=",      # SWE-Agent
]

def find_log_files(root_dir: str, log_files: list[str]):
    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:
            if filename.endswith(".log"):
                log_files.append(os.path.join(dirpath, filename))

def extract_log_entries(file_path: str) -> List[Dict]:
    """
    Process the log file line by line to:
    - find starting tag (from REQ_START_LOG) timestamps
    - match them with ending tag (from REQ_END_LOG) timestamps
    - calculate duration
    """
    request_timestamp = None

    # pattern for timestamped line
    ts_line_pattern = re.compile(
        r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s*-\s*\w+\s*-\s*(.*)"
    )

    with open(file_path, 'r', encoding='utf-8') as f:
        
        # save scaffold type for ease of processinf the log message later
        if "acr" in file_path:
            scaffold_type = "acr"
        elif "swe-agent" in file_path:
            scaffold_type = "swe-agent"
        elif "agentless" in file_path:
            scaffold_type = "agentless"
        else:
            scaffold_type = "unknown"
        
        current_entry_lines = []
        current_response_timestamp = None
        for line in f:
            ts_match = ts_line_pattern.match(line)
            if ts_match:
                timestamp_str, message = ts_match.groups()

                if any(start_tag in message for start_tag in REQ_START_LOG):
                    request_timestamp = timestamp_str

                elif any(end_tag in message for end_tag in REQ_END_LOG):
                    current_response_timestamp = timestamp_str
                    current_entry_lines = [message]

                    # store duration
                    duration_seconds = None
                    if request_timestamp:
                        try:
                            fmt = "%Y-%m-%d %H:%M:%S,%f"
                            dt_req = datetime.strptime(request_timestamp, fmt)
                            dt_resp = datetime.strptime(current_response_timestamp, fmt)
                            duration_seconds = (dt_resp - dt_req).total_seconds()
                        except Exception as e:
                            print(f"Error parsing timestamps: {e}")

                    entries.append({
                        "log": message,
                        "request_timestamp": request_timestamp,
                        "response_timestamp": current_response_timestamp,
                        "duration_seconds": duration_seconds,
                        "scaffold_type": scaffold_type,
                    })

                    request_timestamp = None  # reset after pairing
            else:
                if current_entry_lines:
                    current_entry_lines.append(line.strip())

    return entries

def parse_log_entry(entry: Dict) -> Dict:
    """
    Parse the API response block for token values.
    """
    log_text = entry["log"]
    scaffold_type = entry["scaffold_type"]

    match scaffold_type:

        case "acr":
            completion_tokens_match = re.search(r"output_tokens=(\d+)", log_text)
            output_tokens = int(completion_tokens_match.group(1)) if completion_tokens_match else None

            prompt_tokens_match = re.search(r"input_tokens=(\d+)", log_text)
            input_tokens = int(prompt_tokens_match.group(1)) if prompt_tokens_match else None

        case "swe-agent" | "agentless":

            completion_tokens_match = re.search(r"completion_tokens=(\d+)", log_text)
            output_tokens = int(completion_tokens_match.group(1)) if completion_tokens_match else None

            prompt_tokens_match = re.search(r"prompt_tokens=(\d+)", log_text)
            input_tokens = int(prompt_tokens_match.group(1)) if prompt_tokens_match else None

        case _:
            print("Unknown type; returning empty dict")
            return {}

    return {
        # "id": log_id,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        # "total_tokens": total_tokens,
        "duration_seconds": entry["duration_seconds"],
        "scaffold_type": entry["scaffold_type"]
    }

def process_logs(root_dirs: list[str]):

    # list all log dirs
    for root_dir in root_dirs:
        find_log_files(root_dir, log_files) # accumulates in global log_files

    # go through each log file and extract input/output tokens and req duration in sec
    for file_path in tqdm(log_files):
        entries = extract_log_entries(file_path)
        print(f"Found {len(entries)} entries in {file_path}")  # debug
        for entry in entries:
            data = parse_log_entry(entry)
            log_data.append(data)

# %%
if __name__ == "__main__":

    # directory with logs from Agentless, AutoCodeRover (ACR), and SWE-Agent
    LOG_DIR = '<root_log_directory_here>'
    
    # get dirs with .log files for gpt-4o-mini for Agentless, ACR, and SWE-Agent 
    base_dirs = [
        f"{LOG_DIR}/agentless/results/verified-micro-gpt-4o-mini-2024-07-18",
        f"{LOG_DIR}/log.new/acr/acr_gpt4o_mini_output",    
        f"{LOG_DIR}/log.new/swe-agent/default__gpt-4o-mini-2024-07-18__t-0.00__p-1.00__c-1.00___swe_bench_verified_test"
    ]
    process_logs(base_dirs)

    df = pd.DataFrame(log_data)

    # %%
    df.to_csv("./agentles-sweagent-gpt4omini-token-usage.csv")

