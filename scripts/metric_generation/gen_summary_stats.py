"""Generates a summary `summary_stats.json` from instance-wise `combined_stats.json`"""

import pandas as pd
from pathlib import Path

from io_utils import read_json, write_json
from auc_metrics import token_efficiency_auc, cost_efficiency_auc, cpu_efficiency_auc, gpu_efficiency_auc

OPENROUTER_COSTS = read_json("../constants/openrouter_model_costs_july11.json")      # model costs map
AUC_METRIC_UPPER_BOUNDS = "../constants/auc_upper_bounds_july11.json"                # AUC metric upper bounds (pre-calculated)
TOKEN_UNIT_COST = 1e6                                                                # costs are done on USD/1M tokens

PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON = "<path_here>"

def calculate_summary_metrics(root_metric_path) -> None:
    """
    Calculates summary metrics from combined stats.
    NOTE: `combined_stats.json` and `eval_result.json`/`eval_results.json` should be in the `root_metric_path` directory!
    Saves the `summary_stats.json` in the `root_metric_path`

    Args
        root_metric_path (str): absolute path to the directory containing `combined_stats.json` and `eval_result.json`/`eval_results.json`
    """
    print(f"calculating for {root_metric_path}")
    df = pd.read_json(f"{root_metric_path}/combined_stats.json") 

    # check for both eval_result.json and eval_results.json
    if Path(f"{root_metric_path}/eval_result.json").is_file():
        eval_result = read_json(f"{root_metric_path}/eval_result.json")

    if Path(f"{root_metric_path}/eval_results.json").is_file():
        eval_result = read_json(f"{root_metric_path}/eval_results.json")

    # insures that pandas import is correctly oriented (samples as rows, etc)
    df = df.T
    df['instance_id'] = df.index

    # === Checks if patch was empty, needed for precision ===
    # comment out if not needed
    empty_ids = eval_result['empty_patch_ids']
    df['is_empty'] = df.apply(lambda x: True if x['instance_id'] in empty_ids else False, axis=1)

    # ===== Summary statistics =====
    summary_keys = ["input_tokens", "output_tokens", "llm_calls"]
    for metric in ['cpu_time', 'gpu_time', "duration", 'cpu_time', 'gpu_time', 'measured_gpu_time', 'measured_duration']:   # can remove measured_* metrics as needed
        if metric in df.columns:
            summary_keys.append(metric)
    df_summary = {}

    # add resolved key if not there already
    if 'resolved' not in df.columns:
        df['resolved'] = df.apply(lambda x: x["instance_id"] in eval_result, axis=1)

    # global metrics
    df_summary["total_projects"] = len(df)
    df_summary['total_tokens'] = float((df["input_tokens"] + df["output_tokens"]).sum())
    df_summary['avg_total_tokens'] = df_summary['total_tokens'] / len(df)
    df_summary['resolved'] = len(df.loc[df['resolved'] == True])
    df_summary['avg_resolved'] = df_summary['resolved'] / len(df)

    # avg calculation across ALL samples
    for key in summary_keys:
        df_summary[key] = float(df[key].sum())
        df_summary[f"avg_{key}"] = df_summary[key] / df_summary["total_projects"]

    # avg calculation across only RESOLVED samples
    # done for llm calls, duration, and token metrics
    df_resolved = df[df.resolved == True]
    for key in summary_keys:
        df_summary[f"resolved_total_{key}"] = float(df_resolved[key].sum())
        df_summary[f"resolved_avg_{key}"] = df_summary[f"resolved_total_{key}"] / len(df_resolved)

    # avg calculation across only UNRESOLVED samples
    # done for llm calls, duration, and token metrics
    df_resolved = df[df.resolved == False]
    for key in summary_keys:
        df_summary[f"unresolved_total_{key}"] = float(df_resolved[key].sum())
        df_summary[f"unresolved_avg_{key}"] = df_summary[f"unresolved_total_{key}"] / len(df_resolved)

    # precision calculation (if applicable, comment-out if needed)
    df_summary['precision'] = df_summary["resolved"] / (df_summary["total_projects"] - len(df[df['is_empty'] == True]))

    # get AUC metrics
    df_summary['token_efficiency_auc'] = token_efficiency_auc(df, auc_upper_bound_json=AUC_METRIC_UPPER_BOUNDS)[0]
    df_summary['cost_efficiency_auc'] = cost_efficiency_auc(df, root_metric_path, auc_upper_bound_json=AUC_METRIC_UPPER_BOUNDS)[0]
    df_summary['cpu_efficiency_auc'] = cpu_efficiency_auc(df, auc_upper_bound_json=AUC_METRIC_UPPER_BOUNDS)[0]
    df_summary['gpu_efficiency_auc'] = gpu_efficiency_auc(df, auc_upper_bound_json=AUC_METRIC_UPPER_BOUNDS)[0]

    # save updated summary metrics.json in root_metric_path
    write_json(f"{root_metric_path}/summary_stats.json", df_summary)

if __name__ == "__main__":
    # === calculate for all logs all at once ===
    logs_paths = [
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/acr/gpt-4o-mini",                          # ACR
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/acr/llama33-70b-inst-turbo",
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/acr/qwen3-32b",
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/agentless/gpt-4o-mini",                    # Agentless
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/agentless/llama33-70b-inst-turbo",
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/agentless/qwen3-32b", 
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/agentless-mini/gpt4omini",                 # Agentless-Mini
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/agentless-mini/llama33-70b-inst-turbo",
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/agentless-mini/qwen3-32b",
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/openhands/gpt-4o-mini",                    # OpenHands
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/openhands/llama33-70b-inst-turbo",
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/openhands/qwen3-32b",    
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/swe-agent/gpt-4o-mini",                    # SWE-Agent
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/swe-agent/llama33-70b-inst-turbo",
        f"{PATH_TO_SHARED_DIR_WITH_COMBINED_STATS_JSON}/swe-agent/qwen3-32b"
    ]

    for p in logs_paths:
        calculate_summary_metrics(p)