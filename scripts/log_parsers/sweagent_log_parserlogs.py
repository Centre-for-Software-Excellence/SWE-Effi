from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict # Import defaultdict
import json
import re

# 根路径 - **确保这个路径正确，以便分组时能正确提取root_dir**
# 如果你的脚本在 log_root 的父目录运行，log_root = Path(".") 是对的
# 如果你的日志在 /some/path/tool2_results/runX/debug.log
# 并且你想按 "tool2_results" 分组，那么 log_root 应该是 /some/path/
# 或者在分组时从相对路径中取第一个部分。
# 为了与第一个脚本一致，我们假设脚本在 `log_root` 的父目录运行，
# 或者 `log_root` 下的第一级目录是分组键。
# 如果脚本就在 log_root 目录（例如 `.`），那么分组键会是 `debug.log` 所在目录的第一部分。
log_root = Path(".") # 假设这个是正确的，分组键将是此路径下的第一级目录

# 时间戳格式
time_format = "%Y-%m-%d %H:%M:%S,%f" # "2025-06-23 03:50:33,217"

# 匹配 ModelResponse 中的 token usage 信息
usage_pattern = re.compile(
    r"usage=Usage\(.*?completion_tokens=(\d+), prompt_tokens=(\d+), total_tokens=(\d+)",
    re.DOTALL
)

output_stats_list_tool2 = [] # Global list to store stats from each file

def parse_time_tool2(line: str) -> datetime | None:
    try:
        # 假设日志行格式是 "YYYY-MM-DD HH:MM:SS,fff - LEVEL - Message"
        parts = line.split(" - ", 1)
        if parts:
            timestamp_str = parts[0].strip()
            return datetime.strptime(timestamp_str, time_format)
        return None # Should not happen if " - " is present
    except ValueError:
        # print(f"Warning: Could not parse timestamp for tool 2: {line.strip()[:50]}")
        return None


def analyze_debug_log(log_file: Path) -> dict | None:
    try:
        with log_file.open("r", encoding="utf-8", errors="ignore") as f:
            lines = [line for line in f if line.strip()]

        if not lines:
            print(f"[SKIP] {log_file}: Empty log file.")
            return None

        free_port_ts, last_ts = None, None
        for line_content in lines:
            ts = parse_time_tool2(line_content)
            if ts:
                if free_port_ts is None and "free_port - Found free port" in line_content:
                    free_port_ts = ts
                last_ts = ts

        if not free_port_ts or not last_ts:
            print(f"[SKIP] {log_file}: Cannot determine start time from 'free_port'.")
            return None

        total_run_duration = max(timedelta(0), last_ts - free_port_ts)

        # 初始化统计
        pending_start_model_time = None
        model_total_duration = timedelta()
        inference_calls = 0
        total_input_tokens = 0
        total_output_tokens = 0
        total_reasoning_tokens = 0  # ✅ 新增字段

        for line in lines:
            # 请求开始
            if "Model Request Start" in line:
                if pending_start_model_time is None:
                    ts = parse_time_tool2(line)
                    if ts:
                        pending_start_model_time = ts

            # 响应处理
            elif "Response: ModelResponse" in line:
                response_ts = parse_time_tool2(line)
                if response_ts and pending_start_model_time:
                    if response_ts >= pending_start_model_time:
                        model_total_duration += (response_ts - pending_start_model_time)
                        inference_calls += 1
                    pending_start_model_time = None

                # 提取 completion_tokens
                match = usage_pattern.search(line)
                if match:
                    total_output_tokens += int(match.group(1))

                # ✅ 提取 reasoning_tokens
                reasoning_match = re.search(r"completion_tokens_details=.*?reasoning_tokens=(\d+)", line)
                if reasoning_match:
                    total_reasoning_tokens += int(reasoning_match.group(1))

            # 提取 input_tokens（来自 swea-lm 的日志）
            elif "input_tokens=" in line and "output_tokens=" in line:
                match = re.search(r"input_tokens=([\d,]+)", line)
                if match:
                    token_str = match.group(1).replace(",", "")  # 去掉逗号
                    total_input_tokens += int(token_str)

        # 计算时间
        model_time_sec = model_total_duration.total_seconds()
        total_run_time_sec = total_run_duration.total_seconds()
        cpu_time_sec = max(0, total_run_time_sec - model_time_sec)

        stats = {
            "log_path": str(log_file),
            "total_run_time_seconds": total_run_time_sec,
            "model_time_seconds": model_time_sec,
            "cpu_time_seconds": cpu_time_sec,
            "inference_calls": inference_calls,
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens+total_reasoning_tokens
        }

        print(f"[DONE] {log_file}")
        return stats

    except Exception as e:
        print(f"[ERROR] {log_file}: {e}")
        return None

def compute_group_averages_tool2(grouped_stats: dict[str, list[dict]]) -> dict[str, dict]:
    """
    Computes group averages, similar to script 1.
    """
    average_stats = {}
    for group, records in grouped_stats.items():
        valid_records = [r for r in records if r is not None] # Filter out None if analyze failed
        n = len(valid_records)
        if n == 0:
            continue

        avg_entry = {
            "avg_total_run_time_seconds": sum(r.get("total_run_time_seconds", 0) for r in valid_records) / n,
            "avg_model_time_seconds": sum(r.get("model_time_seconds", 0) for r in valid_records) / n,
            "avg_cpu_time_seconds": sum(r.get("cpu_time_seconds", 0) for r in valid_records) / n,
            "avg_inference_calls": sum(r.get("inference_calls", 0) for r in valid_records) / n,
            "avg_total_input_tokens": sum(r.get("total_input_tokens", 0) for r in valid_records) / n,
            "avg_total_output_tokens": sum(r.get("total_output_tokens", 0) for r in valid_records) / n,
            "file_count": n
        }
        average_stats[group] = avg_entry
    return average_stats

if __name__ == "__main__":
    # Glob pattern needs to be relative to where the script is run if log_root is "."
    # Or, adjust log_root and glob pattern accordingly.
    # E.g., if logs are ./groupA/run1/sub/run.debug.log, and log_root is ".",
    # glob might be "*/*/*/*.debug.log" or "groupA/**/*.debug.log"
    # For now, using a general recursive glob from log_root
    for log_file_path in log_root.glob("**/*.debug.log"):
        print(f"Processing {log_file_path} for Tool 2...")
        result = analyze_debug_log(log_file_path)
        if result:
            output_stats_list_tool2.append(result)

    if not output_stats_list_tool2:
        print("\nNo debug log files processed or no data extracted for Tool 2.")
    else:
        # Grouping logic, similar to script 1
        grouped_stats_tool2 = defaultdict(list)
        for entry in output_stats_list_tool2:
            full_path = Path(entry["log_path"])
            # Determine group key based on log_root
            # If log_root is Path("."), and full_path is "groupA/run1/file.debug.log",
            # relative_path parts will be ("groupA", "run1", "file.debug.log")
            # So parts[0] is "groupA".
            try:
                relative_path = full_path.relative_to(log_root)
                group_key = relative_path.parts[0] if relative_path.parts else "ungrouped"
                entry["log_path"] = str(Path(*relative_path.parts)) # Make log_path relative to log_root for output
            except ValueError: # If full_path is not under log_root (e.g. log_root is specific subdir)
                # Fallback: use the first directory component of the full_path if it's not absolute
                # Or handle as per your directory structure.
                # This assumes full_path.parts[0] is a meaningful group name.
                group_key = full_path.parts[0] if not full_path.is_absolute() and full_path.parts else "ungrouped"
                entry["log_path"] = str(full_path) # Keep original if can't make relative

            grouped_stats_tool2[group_key].append(entry)

        output_summary_path = log_root / "output_summary.json"
        with output_summary_path.open("w", encoding="utf-8") as f:
            json.dump(grouped_stats_tool2, f, indent=2)
        print(f"\n✅ Tool 2: Grouped summary written to {output_summary_path.resolve()}")

        average_stats_tool2 = compute_group_averages_tool2(grouped_stats_tool2)
        output_avg_path = log_root / "output_summary_avg.json"
        with output_avg_path.open("w", encoding="utf-8") as f:
            json.dump(average_stats_tool2, f, indent=2)
        print(f"✅ Tool 2: Averages written to {output_avg_path.resolve()}")