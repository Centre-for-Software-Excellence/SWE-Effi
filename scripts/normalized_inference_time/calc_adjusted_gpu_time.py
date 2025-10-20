"""Calcuate normalized inference time with the pretrained linear regression model and update the metrics"""

import copy
import json 
import pickle
import sklearn
import shutil
import tqdm

ROOT_DATA_DIR = "path_to_data_directory"
MODEL_PATH = "./time_lr_model_r2_079_515k.pkl"

def read_json(fpath: str) -> dict:
    with open(fpath, "r") as file:
        data = json.load(file)
    return data


def write_json(fpath:str, data:dict):
    with open(fpath, 'w') as outfile:
        json.dump(data, outfile)


def update_stats(fpath:str, model_path:str) -> None:
    
    print(f"Going through {fpath}...")
    # load model and data
    with open(model_path, 'rb') as model_file:
        model = pickle.load(model_file)
    og_data = read_json(fpath)
    
    # go through every sample, generate new inference time, and update the values
    new_data = {}
    for k,v in tqdm.tqdm(og_data.items()):
        v_new = copy.deepcopy(v)
        v_new['measured_gpu_time'] = v['gpu_time']
        v_new['measured_duration'] = v['duration']
        v_new['gpu_time'] = float(model.predict([[v_new['input_tokens'], v_new['output_tokens']]])[0])
        v_new['duration'] = v_new['cpu_time'] + v_new['gpu_time']
        new_data[k] = copy.deepcopy(v_new)

    # rename original file
    base_path = "/".join(fpath.split('/')[:-1])
    shutil.move(fpath, f"{base_path}/combined_stats_non_adj.json")

    # save new data to combined_stats
    write_json(fpath, new_data)


if __name__ == "__main__":

    stat_paths = [
        f"{ROOT_DATA_DIR}/agentless-mini/gpt4omini/combined_stats.json",                 # Agentless-Mini
        f"{ROOT_DATA_DIR}/agentless-mini/qwen3-32b/combined_stats.json",
        f"{ROOT_DATA_DIR}/agentless-mini/llama33-70b-inst-turbo/combined_stats.json",
        f"{ROOT_DATA_DIR}/agentless/gpt-4o-mini/combined_stats.json",                    # Agentless
        f"{ROOT_DATA_DIR}/agentless/llama33-70b-inst-turbo/combined_stats.json",
        f"{ROOT_DATA_DIR}/agentless/qwen3-32b/combined_stats.json",
        f"{ROOT_DATA_DIR}/acr/gpt-4o-mini/combined_stats.json",                          # ACR
        f"{ROOT_DATA_DIR}/acr/llama33-70b-inst-turbo/combined_stats.json",
        f"{ROOT_DATA_DIR}/acr/qwen3-32b/combined_stats.json",
        f"{ROOT_DATA_DIR}/openhands/gpt-4o-mini/combined_stats.json",                    # OpenHands
        f"{ROOT_DATA_DIR}/openhands/llama33-70b-inst-turbo/combined_stats.json",
        f"{ROOT_DATA_DIR}/openhands/qwen3-32b/combined_stats.json",
        f"{ROOT_DATA_DIR}/swe-agent/gpt-4o-mini/combined_stats.json",                    # SWE-Agent
        f"{ROOT_DATA_DIR}/swe-agent/llama33-70b-inst-turbo/combined_stats.json",
        f"{ROOT_DATA_DIR}/swe-agent/qwen3-32b/combined_stats.json",
    ]

    for path in stat_paths:
        update_stats(path, MODEL_PATH)