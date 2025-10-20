from pathlib import Path
from datetime import datetime, timedelta, timezone # timezone might not be used if not handling tz explicitly
import json
from collections import defaultdict
import math

# --- CONFIGURATION ---
base_log_root = Path(".") # Root containing 'openhands', etc.
INSTANCE_LOG_TIME_FORMAT = "%Y-%m-%d %H:%M:%S,%f"

output_stats_list_tool3 = [] # Global list for Tool 3 instances

# --- HELPER FUNCTIONS ---
def parse_instance_log_time(line: str) -> datetime | None:
    try:
        parts = line.split(" - ", 1)
        if parts:
            timestamp_str = parts[0].strip()
            return datetime.strptime(timestamp_str, INSTANCE_LOG_TIME_FORMAT)
        return None
    except (ValueError, IndexError): return None

def extract_instance_name_from_log(log_file_path: Path) -> str:
    name_part = log_file_path.stem
    if name_part.startswith("instance_"): return name_part[len("instance_"):]
    return name_part

def analyze_single_instance_tool3(instance_log_file: Path, run_dir: Path) -> dict | None:
    instance_name = extract_instance_name_from_log(instance_log_file)
    try:
        relative_instance_log_path = instance_log_file.relative_to(run_dir)
    except ValueError: 
        relative_instance_log_path = instance_log_file 

    stats = {
        "log_path": str(relative_instance_log_path),
        "total_run_time_seconds": 0.0,
        "model_time_seconds": 0.0,
        "cpu_time_seconds": 0.0,
        "inference_calls": 0,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "errors": []
    }

    # 1. Parse the instance_*.log for total_run_time
    try:
        with instance_log_file.open("r", encoding="utf-8", errors="ignore") as f:
            lines = [line for line in f if line.strip()]
        
        if not lines: 
            stats["errors"].append(f"Instance log empty: {instance_log_file.name}")
        else:
            true_start_ts = None
            for line_content in lines:
                if "Starting runtime with image" in line_content: # Specific start marker
                    ts = parse_instance_log_time(line_content)
                    if ts:
                        true_start_ts = ts
                        break 
            
            last_ts = None
            for line_content in reversed(lines):
                ts = parse_instance_log_time(line_content)
                if ts:
                    last_ts = ts
                    break 
            
            if true_start_ts and last_ts:
                if last_ts >= true_start_ts:
                    stats["total_run_time_seconds"] = (last_ts - true_start_ts).total_seconds()
                else:
                    stats["errors"].append(f"Log timestamps anomaly (end {last_ts} < start {true_start_ts}): {instance_log_file.name}")
            elif not true_start_ts and lines:
                stats["errors"].append(f"'Starting runtime with image' not found in log: {instance_log_file.name}")
            elif not last_ts and lines:
                 stats["errors"].append(f"Valid end timestamp not found in log: {instance_log_file.name}")
            elif lines: 
                stats["errors"].append(f"Could not determine valid start/end for total_run_time in log: {instance_log_file.name}")

    except Exception as e: 
        stats["errors"].append(f"Err parsing instance log {instance_log_file.name} for total_run_time: {e}")

    # 2. Parse corresponding llm_completions/instance_name/ directory
    llm_instance_completions_dir = run_dir / "llm_completions" / instance_name
    if not llm_instance_completions_dir.is_dir():
        stats["errors"].append(f"LLM dir missing for {instance_name}")
    else:
        json_files = sorted(list(llm_instance_completions_dir.glob("*.json")))
        if not json_files: stats["errors"].append(f"No JSONs for {instance_name}")
        else:
            stats["inference_calls"] = len(json_files)
            current_instance_total_model_duration = 0.0
            for json_file in json_files:
                try:
                    with json_file.open("r", encoding="utf-8") as f: data = json.load(f)
                    llm_end_time_unix = data.get("timestamp")
                    response_data = data.get("response")
                    llm_start_time_unix = response_data.get("created") if response_data and isinstance(response_data, dict) else None

                    if not (isinstance(llm_end_time_unix, (int, float)) and isinstance(llm_start_time_unix, (int, float))):
                        stats["errors"].append(f"Timestamp err in JSON: {json_file.name}")
                        continue
                    if llm_end_time_unix >= llm_start_time_unix:
                        current_instance_total_model_duration += (llm_end_time_unix - llm_start_time_unix)
                    else: stats["errors"].append(f"LLM time anomaly in JSON: {json_file.name}")
                    
                    if response_data and isinstance(response_data, dict) and isinstance(response_data.get("usage"), dict):
                        stats["total_input_tokens"] += response_data["usage"].get("prompt_tokens", 0)
                        stats["total_output_tokens"] += response_data["usage"].get("completion_tokens", 0)
                        tokens_details = response_data.get("usage", {}).get("completion_tokens_details")
                        if isinstance(tokens_details, dict):
                            stats["total_output_tokens"] += tokens_details.get("reasoning_tokens", 0)
                        else:
                            stats["total_output_tokens"] += 0  # 或跳过/记录缺失
                    else: stats["errors"].append(f"Usage err in JSON: {json_file.name}")
                except Exception as e: stats["errors"].append(f"Err parsing JSON {json_file.name}: {e}")
            stats["model_time_seconds"] = current_instance_total_model_duration
            
    if stats["total_run_time_seconds"] > 0 and stats["model_time_seconds"] >= 0: # Ensure total_run_time is positive
        stats["cpu_time_seconds"] = max(0, stats["total_run_time_seconds"] - stats["model_time_seconds"])
    
    if not stats.get("errors"):
        if "errors" in stats: del stats["errors"]
    
    stats["_internal_run_name_group_key"] = run_dir.name 
    return stats


def compute_group_averages_tool3(grouped_by_run_name: dict[str, list[dict]]) -> dict[str, dict]:
    """
    Computes averages for each run_name group.
    The input `grouped_by_run_name` is a dict where keys are run_names.
    """
    run_name_averages = {}
    for run_name, instance_records in grouped_by_run_name.items():
        valid_records = [r for r in instance_records if r is not None] # Should be pre-filtered if analyze_single_instance returns None
        n = len(valid_records)
        if n == 0:
            run_name_averages[run_name] = {"error": "No valid instance data for this run.", "instance_count": 0}
            continue

        # Sum for averages
        sum_total_run_time = sum(r.get("total_run_time_seconds", 0) for r in valid_records)
        sum_model_time = sum(r.get("model_time_seconds", 0) for r in valid_records)
        sum_cpu_time = sum(r.get("cpu_time_seconds", 0) for r in valid_records)
        
        # Sum for totals within the run, then average these totals per instance
        sum_inference_calls = sum(r.get("inference_calls", 0) for r in valid_records)
        sum_input_tokens = sum(r.get("total_input_tokens", 0) for r in valid_records)
        sum_output_tokens = sum(r.get("total_output_tokens", 0) for r in valid_records)

        avg_entry = {
            # These are averages of the per-instance values
            "avg_total_run_time_seconds": sum_total_run_time / n,
            "avg_model_time_seconds": sum_model_time / n,
            "avg_cpu_time_seconds": sum_cpu_time / n,
            
            # These are averages of per-instance totals
            "avg_inference_calls": sum_inference_calls / n,
            "avg_total_input_tokens": sum_input_tokens / n,
            "avg_total_output_tokens": sum_output_tokens / n,
            
            # These are sums for the entire run
            "total_inference_calls": sum_inference_calls,
            "total_input_tokens": sum_input_tokens,
            "total_output_tokens": sum_output_tokens,
            
            # "instance_count": n
        }
        run_name_averages[run_name] = avg_entry
    return run_name_averages

# --- 主逻辑 ---
if __name__ == "__main__":
    tool3_actual_root = base_log_root 

    if not tool3_actual_root.is_dir():
        print(f"Error: Tool 3 root directory not found: {tool3_actual_root.resolve()}")
        exit(1)

    print(f"Scanning run directories under: {tool3_actual_root.resolve()} for Tool 3...")
    
    # This will store data grouped by run_name directly
    grouped_stats_tool3 = defaultdict(list) 

    for run_dir_candidate in tool3_actual_root.iterdir(): # e.g. .../openhands/qwen3-32b_maxiter_60...
        if not run_dir_candidate.is_dir():
            continue

        infer_logs_dir = run_dir_candidate / "infer_logs"
        llm_completions_main_dir = run_dir_candidate / "llm_completions"

        if not infer_logs_dir.is_dir() or not llm_completions_main_dir.is_dir():
            continue
        
        current_run_name = run_dir_candidate.name
        print(f"\nProcessing run directory: {current_run_name} for Tool 3...")
        found_instances_in_run = 0
        
        for instance_log_file_path in infer_logs_dir.glob("instance_*.log"):
            found_instances_in_run += 1
            instance_summary = analyze_single_instance_tool3(instance_log_file_path, run_dir_candidate)
            if instance_summary:
                # Remove the internal grouping key before appending to the list for this run_name
                run_name_group_key = instance_summary.pop("_internal_run_name_group_key", current_run_name)
                grouped_stats_tool3[run_name_group_key].append(instance_summary)
        
        if found_instances_in_run == 0:
            print(f"  No 'instance_*.log' files found in {infer_logs_dir.relative_to(base_log_root)}")
        else:
            print(f"  Processed {found_instances_in_run} instance log(s) in {current_run_name}.")

    if not grouped_stats_tool3: # Check if the defaultdict is empty
        print("\nNo data collected from any run directory for Tool 3.")
    else:
        # The keys of grouped_stats_tool3 are now the run_names, matching the desired output format
        output_summary_path_tool3 = base_log_root / f"output_summary.json"
        try:
            with output_summary_path_tool3.open("w", encoding="utf-8") as f:
                json.dump(grouped_stats_tool3, f, indent=2, ensure_ascii=False)
            print(f"\n✅ Tool 3: Grouped by run summary written to {output_summary_path_tool3.resolve()}")
        except Exception as e: print(f"\n❌ Error writing Tool 3 summary file: {e}")
            
        # Now, `grouped_stats_tool3` is already in the format needed by `compute_group_averages_tool3`
        average_stats_tool3 = compute_group_averages_tool3(grouped_stats_tool3)
        avg_output_filename_tool3 = base_log_root / f"output_summary_avg.json"
        try:
            with avg_output_filename_tool3.open("w", encoding="utf-8") as f:
                json.dump(average_stats_tool3, f, indent=2, ensure_ascii=False)
            print(f"✅ Tool 3: Averages per run written to {avg_output_filename_tool3.resolve()}")
        except Exception as e: print(f"\n❌ Error writing Tool 3 averages file: {e}")