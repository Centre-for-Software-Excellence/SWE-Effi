# %%
"""Converts output_summary.json file to combined_stats.json format"""
import argparse
import os
import copy

# NOTE: Set these with proper paths
SOURCE_PATH = "<path_to_data_dir_change_accordingly>/acr/output_summary.json"
# SOURCE_PATH = "<path_to_data_dir_change_accordingly>/openhands/output_summary.json"
# SOURCE_PATH = "<path_to_data_dir_change_accordingly>/swe-agent/output_summary.json"

# example:
# EVAL_REPORT_PATHS = {
#     "qwen3-32b":,
#     "gpt-4o-mini": "<path_to_data_dir_change_accordingly>/log.new/acr/acr_gpt4o_mini_output/predictions_for_swebench.json",
#     "llama33-70b-inst-turbo"
# }

# %%
import json
def read_json(fpath: str) -> dict:
    with open(fpath, "r") as file:
        data = json.load(file)
    return data


def write_json(fpath:str, data:dict):
    with open(fpath, 'w') as outfile:
        json.dump(data, outfile)

# %%

# ADJUST AS NEEDED; not all scaffold follow the same model name convetion in their logs!
MODELS_MAP = {
    "qwen32b": "qwen3-32b",
    "gpt4o_mini": "gpt-4o-mini",
    "llama_3.3": "llama33-70b-inst-turbo"
}


# mapping keys from output_summary format to combined_stats format, also model and scaffold names
OUTPUT_SUMMARY_TO_COMB_STATS_MAP = {
    "total_run_time_seconds": "duration",
    "model_time_seconds": "gpu_time",
    "cpu_time_seconds": "cpu_time",
    "inference_calls": "llm_calls",
    "total_input_tokens": "input_tokens",
    "total_output_tokens": "output_tokens"    
}

SCAFFOLD_MAP = {
    "acr": "acr",
    "openhands": "openhands",
    "swe-agent": "swe-agent"
}

# %%
def main():
    new_data = {}
    # load the output_summary.json and the eval report
    old_data = read_json(SOURCE_PATH)
    root_dir = "/".join(SOURCE_PATH.split('/')[:-1])
    # eval_report = read_json(args.report)

    # get list of resolved instances (for resolved metric)
    # resolved_ids = eval_report['resolved_ids']

    # %%
    # go through the output_summary dict
    for model_key, logs in old_data.items():

        # extract model name
        if any(name in model_key for name in ['Qwen', 'qwen']):
            model = 'qwen3-32b'
        elif any(name in model_key for name in ['llama', 'Llama']):
            model = 'llama33-70b-inst-turbo'
        elif "gpt" in model_key:
            model = 'gpt-4o-mini'
        else:
            print(f"Can't find known model in name in {model_key}")
  
        # init model-specific dict if needed
        if not model in new_data.keys():
            new_data[model] = {}

        # process each instance
        new_model_data = {}
        for log in logs:

            instance_id = _extract_instance_id_from_log_path(log_path=log['log_path'],
                                                             source_path=SOURCE_PATH)
            # convert to combined_stats log format
            new_log = {}
            for m_id, m_val in log.items():
                if m_id == "log_path":
                    new_log[m_id] = m_val
                    continue

                new_log[OUTPUT_SUMMARY_TO_COMB_STATS_MAP[m_id]] = m_val
            
            # add info on whether it's resolved or not
            # new_log['resolved'] = instance_id in resolved_ids

            # append to master dict
            new_model_data[instance_id] = copy.deepcopy(new_log)

        # save to global dict
        new_data[model] = copy.deepcopy(new_model_data)

    # save model-specific combined_stats.json
    for model,logs in new_data.items():
        write_json(fpath=f"{root_dir}/{model}_combined_stats.json", data=logs)


def _extract_instance_id_from_log_path(log_path: str, source_path: str) -> str:
    """
    Scaffold-specific instance ID extraction from log path
    """
    if 'swe-agent' in source_path:
        instance_id = log_path.split('/')[-2]
    elif 'openhands' in source_path:
        instance_id = log_path.split('/instance_')[-1].split('.log')[0]
    elif any(acr_name in source_path for acr_name in ['acr', 'autocoderover']):
        instance_id = log_path.split('/')[1].split('_2025')[0]
    else:
        print("Unknown scaffold! Returning None")
        instance_id =  None

    return instance_id

# %%
if __name__ == "__main__":
    main()
