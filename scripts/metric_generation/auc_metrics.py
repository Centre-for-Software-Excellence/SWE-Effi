# %% init
"""
Standalone script to generate AUC metrics; the methods below are mainly used in gen_summary_stats.py to generate summary_stats.json
NOTE: the upper bounds for AUC normalization are found in path specified by AUC_UPPER_BOUND_JSON_PATH variable
"""

import pandas as pd
pd.options.mode.chained_assignment = None  # default='warn'
from io_utils import read_json, write_json
from sklearn import metrics

OPENROUTER_COSTS = read_json("../constants/openrouter_model_costs_july11.json")
TOKEN_UNIT_COST = 1e6 # costs are done on USD/1M tokens

AUC_UPPER_BOUND_JSON_PATH = '../constants/auc_upper_bounds_july11.json'

COMBINED_STATS_DATA_PATH  = "<path_to_shared_dir_with_combined_stats_json_files>"

# %%
def _calculate_residual_auc_to_boundary(df: pd.DataFrame, boundary: float, metric_key: str) -> float:
    """
    Calculate the residual AUC from where the metric plot ends to the 
    boundary (essentially area of the rectangle under extended curve); 
    will be added to actual AUC of the curve afterwards.
    
    residual_auc = (boundary - max(df[metric_key])) * max_resolved_at_boundary

    Args:
        df (pd.DataFrame): pandas DataFrame with the metric key and `cumsum_resolved` columns
        boundary (float): boundary value for the specified metric
        metric_key (str): metric column name in the DataFrame

    Returns:
        float: residual AUC
    """
    max_resolved_at_boundary = df[df[metric_key] < boundary]['cumsum_resolved'].max() # technically redundant? can just get the max directly
    max_metric = df[df[metric_key] < boundary][metric_key].max()

    return (boundary - max_metric) * max_resolved_at_boundary


# %% Token Efficiency AUC
def token_efficiency_auc(df: pd.DataFrame, auc_upper_bound_json: str=None) -> float:
    """
    Token Efficiency metric: Evaluates how economically an agent uses LLM tokens, the primary driver of cost. 
    Returns AUC of Cumulative Solved Cases vs. Cumulative Total Tokens Curve (sorted by ascending total_tokens)

    Args:
        df (pandas.DataFrame): DataFrame with sample rows and metric columns
        auc_upper_bound_json_path (str): path to .JSON file containing AUC metric upper bound values. Default None (no normalization)

    Returns:
        float: AUC for token efficiency metric
    """
    if auc_upper_bound_json:
        auc_bounds = read_json(auc_upper_bound_json) # for normalization

    temp_df = df[['input_tokens', 'output_tokens', 'resolved']].copy(deep=True)
    temp_df['total_tokens'] = df['input_tokens'] + df['output_tokens']

    temp_df = temp_df.sort_values(by='total_tokens', ascending=True)
    temp_df['resolved'] = temp_df['resolved'].astype(int)
    temp_df['cumsum_resolved'] = temp_df['resolved'].cumsum()
    temp_df['total_tokens'] = temp_df['total_tokens'].cumsum()

    # normalize if requested by bounding with the upper bound
    if auc_upper_bound_json:

        # check whether the metric reaches the upper bound at all.
        if temp_df['total_tokens'].max() < auc_bounds['token']:
            # if it doesn't: need to calculate the residual AUC from values
            # between where data points end and to the boundary
            residual_auc = _calculate_residual_auc_to_boundary(df=temp_df,
                                                               boundary=auc_bounds['token'],
                                                               metric_key="total_tokens")
        else:
            residual_auc = 0

        # cut off at the upper bound
        temp_df = temp_df[temp_df['total_tokens'] < auc_bounds['token']]
        
        # calculate AUC + residual AUC
        auc = metrics.auc(temp_df['total_tokens'], temp_df['cumsum_resolved']) + residual_auc
        
        # normalize
        auc = auc / (auc_bounds['num_samples'] * auc_bounds['token'])
    else:
        auc = metrics.auc(temp_df['total_tokens'], temp_df['cumsum_resolved'])

    return auc, temp_df


# %% Cost Efficiency AUC
def cost_efficiency_auc(df: pd.DataFrame, log_path: str, auc_upper_bound_json: str=None) -> float:
    """
    Cost Efficiency metric: Assesses the real-world financial viability of an agent. 
    Returns AUC of Curve: Cumulative Solved Cases vs. Cumulative Monetary Cost (USD)
    Note: Costs are calculated using the standardized pricing from OpenRouter as a consistent reference for our experiments.
    taken from OPENROUTER_COSTS .json

    Args:
        df (pandas.DataFrame): DataFrame with sample rows and metric columns
        auc_upper_bound_json_path (str): path to .JSON file containing AUC metric upper bound values. Default None (no normalization)

    Returns:
        float: AUC for cost efficiency metric
    """

    if auc_upper_bound_json:
        auc_bounds = read_json(auc_upper_bound_json) # for normalization
    
    # get appropriate cost
    if 'gpt' in log_path:
        input_cost = OPENROUTER_COSTS['gpt-4o-mini-2024-07-18']['input_token_cost']
        output_cost = OPENROUTER_COSTS['gpt-4o-mini-2024-07-18']['output_token_cost']
    elif 'llama' in log_path:
        input_cost = OPENROUTER_COSTS['Llama-3.3-70B-Instruct-Turbo']['input_token_cost']
        output_cost = OPENROUTER_COSTS['Llama-3.3-70B-Instruct-Turbo']['output_token_cost']
    elif 'llama' in log_path:
        input_cost = OPENROUTER_COSTS['Llama-3.3-70B-Instruct-Turbo']['input_token_cost']
        output_cost = OPENROUTER_COSTS['Llama-3.3-70B-Instruct-Turbo']['output_token_cost']
    else:
        # uses gpt-4o-mini cost by default
        input_cost = OPENROUTER_COSTS['gpt-4o-mini-2024-07-18']['input_token_cost']
        output_cost = OPENROUTER_COSTS['gpt-4o-mini-2024-07-18']['output_token_cost']

    temp_df = df[['input_tokens', 'output_tokens', 'resolved']].copy(deep=True)
    temp_df['resolved'] = temp_df['resolved'].astype(int)

    # gen cost
    temp_df['total_cost'] = (temp_df['input_tokens'] / TOKEN_UNIT_COST) * input_cost + (temp_df['input_tokens'] / TOKEN_UNIT_COST) * output_cost

    # sort by ascending total cost, gen cumsum, and get auc
    temp_df = temp_df.sort_values(by='total_cost', ascending=True)
    temp_df['cumsum_resolved'] = temp_df['resolved'].cumsum()
    temp_df['total_cost'] = temp_df['total_cost'].cumsum()

    # normalize if requested by bounding with the upper bound
    if auc_upper_bound_json:

        # check whether the metric reaches the upper bound at all.
        if temp_df['total_cost'].max() < auc_bounds['cost']:
            # if it doesn't: need to calculate the residual AUC from values
            # between where data points end and to the boundary
            residual_auc = _calculate_residual_auc_to_boundary(df=temp_df,
                                                               boundary=auc_bounds['cost'],
                                                               metric_key="total_cost")
        else:
            residual_auc = 0

        # cut off at the upper bound
        temp_df = temp_df[temp_df['total_cost'] < auc_bounds['cost']]
        
        # calculate AUC + residual AUC
        auc = metrics.auc(temp_df['total_cost'], temp_df['cumsum_resolved']) + residual_auc     

        # normalize
        auc = auc / (auc_bounds['num_samples'] * auc_bounds['cost'])
    else:
        auc = metrics.auc(temp_df['total_cost'], temp_df['cumsum_resolved'])
    
    return auc, temp_df


# %% CPU Efficiency AUC
def cpu_efficiency_auc(df: pd.DataFrame, auc_upper_bound_json: str=None) -> float:
    """
    CPU Efficiency metric: Isolates the performance of the agent's local logic, independent of the LLM. 
    Returns AUC of Curve: Cumulative Solved Cases vs. Cumulative CPU Time (seconds)

    Args:
        df (pandas.DataFrame): DataFrame with sample rows and metric columns
        auc_upper_bound_json_path (str): path to .JSON file containing AUC metric upper bound values. Default None (no normalization)

    Returns:
        float: AUC for CPU time efficiency metric
    """

    if auc_upper_bound_json:
        auc_bounds = read_json(auc_upper_bound_json) # for normalization

    temp_df = df[['cpu_time', 'resolved']].copy(deep=True)
    temp_df['resolved'] = temp_df['resolved'].astype(int)
    temp_df = temp_df.sort_values(by='cpu_time', ascending=True)
    temp_df['cumsum_resolved'] = temp_df['resolved'].cumsum()
    temp_df['cpu_time'] = temp_df['cpu_time'].cumsum()

    # normalize if requested by bounding with the upper bound
    if auc_upper_bound_json:

        # check whether the metric reaches the upper bound at all.
        if temp_df['cpu_time'].max() < auc_bounds['cpu']:
            # if it doesn't: need to calculate the residual AUC from values
            # between where data points end and to the boundary
            residual_auc = _calculate_residual_auc_to_boundary(df=temp_df,
                                                               boundary=auc_bounds['cpu'],
                                                               metric_key="cpu_time")
        else:
            residual_auc = 0

        # cut off at the upper bound
        temp_df = temp_df[temp_df['cpu_time'] < auc_bounds['cpu']]
        
        # calculate AUC + residual AUC
        auc = metrics.auc(temp_df['cpu_time'], temp_df['cumsum_resolved']) + residual_auc
        # normalize
        auc = auc / (auc_bounds['num_samples'] * auc_bounds['cpu'])
    else:
        auc = metrics.auc(temp_df['cpu_time'], temp_df['cumsum_resolved'])

    return auc, temp_df

# %% GPU Efficiency AUC
def gpu_efficiency_auc(df: pd.DataFrame, auc_upper_bound_json: str=None) -> float:
    """
    Inference Time Efficiency metric: Measures the agent's overall temporal footprint, standardized across different backends
    Returns AUC of Curve: Cumulative Solved Cases vs. Cumulative Normalized Inference Time (seconds)

    Args:
        df (pandas.DataFrame): DataFrame with sample rows and metric columns
        auc_upper_bound_json_path (str): path to .JSON file containing AUC metric upper bound values. Default None (no normalization)

    Returns:
        float: AUC for GPU time efficiency metric
    """

    if auc_upper_bound_json:
        auc_bounds = read_json(auc_upper_bound_json) # for normalization

    temp_df = df[['gpu_time', 'resolved']].copy(deep=True)
    temp_df['resolved'] = temp_df['resolved'].astype(int)
    temp_df = temp_df.sort_values(by='gpu_time', ascending=True)
    temp_df['cumsum_resolved'] = temp_df['resolved'].cumsum()
    temp_df['gpu_time'] = temp_df['gpu_time'].cumsum()

    # normalize if requested by bounding with the upper bound
    if auc_upper_bound_json:

        # check whether the metric reaches the upper bound at all.
        if temp_df['gpu_time'].max() < auc_bounds['gpu']:
            # if it doesn't: need to calculate the residual AUC from values
            # between where data points end and to the boundary
            residual_auc = _calculate_residual_auc_to_boundary(df=temp_df,
                                                               boundary=auc_bounds['gpu'],
                                                               metric_key="gpu_time")
        else:
            residual_auc = 0

        # cut off at the upper bound
        temp_df = temp_df[temp_df['gpu_time'] < auc_bounds['gpu']]
        
        # calculate AUC + residual AUC
        auc = metrics.auc(temp_df['gpu_time'], temp_df['cumsum_resolved']) + residual_auc
        
        # normalize
        auc = auc / (auc_bounds['num_samples'] * auc_bounds['gpu'])
    else:
        auc = metrics.auc(temp_df['gpu_time'], temp_df['cumsum_resolved'])

    return auc, temp_df

# %% Get the upper bound values for each of efficiency metrics by taking the max between experiments; can also add margin
# upper bound = max([efficiency_metrics_exp_1... n]) * (1 + margins)

def _get_metric_auc_upper_bound(logs: list[str], metric: str, margin: float=0.0) -> float:
    """
    DEPRECATED; to be removed
    Calculates upper bound number on total token count
    used for calculating normalized AUC token metric.
    Works by calculating the max total token count across
    experiments and adding a margin (default 0%, set as 0.0):

    upper_bound = max([max_metric_for_exp_1... _exp_n]) * (1 + margin)

    Args:
        logs (str): list of paths to directories containing `combined_stats.json`
        metric (str): metric select, options are `token` for token_efficiency_auc, `cost` for cost_efficiency_auc, `cpu` for cpu_efficiency_auc, and `gpu` for gpu_efficiency_auc
        margin (float): magnitude of margin to add, default 0.0

    Returns:
        float: upper bound margin for selected metric
    """
    metric_max = []
    for log in logs:
        df = pd.read_json(f"{log}/combined_stats.json")
        df = df.T
        df['instance_id'] = df.index

        # extract metric max per experiment
        match metric:
            case "token":
                _, temp_df = token_efficiency_auc(df)
                metric_max.append(temp_df['cumsum_total_tokens'].max())
            case "cost":
                _, temp_df = cost_efficiency_auc(df, OPENROUTER_COSTS)
                metric_max.append(temp_df['cumsum_cost'].max())
            case "cpu":
                _, temp_df = cpu_efficiency_auc(df)
                metric_max.append(temp_df['cumsum_cpu_time'].max())
            case "gpu":
                _, temp_df = gpu_efficiency_auc(df)
                metric_max.append(temp_df['cumsum_gpu_time'].max())
            case "resolved":
                _, temp_df = token_efficiency_auc(df) # borrowing one of the effic. metrics
                metric_max.append(temp_df['cumsum_resolved'].max())
            case _:
                print("unknown metric! returning -1.0") 
                return -1.0
        

    # calculate upper bound
    return max(metric_max) * (1 + margin)

# %% 
def _test_upper_bounds():
    """
    Test function used to debug optimal upper bound AUCs
    """
    COMBINED_STAT_DIRS = [
            f"{COMBINED_STATS_DATA_PATH}/acr/gpt-4o-mini",                          # ACR
            f"{COMBINED_STATS_DATA_PATH}/acr/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/acr/qwen3-32b",
            f"{COMBINED_STATS_DATA_PATH}/agentless/gpt-4o-mini",                    # Agentless
            f"{COMBINED_STATS_DATA_PATH}/agentless/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/agentless/qwen3-32b", 
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/gpt4omini",                 # Agentless-Mini
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/qwen3-32b",
            f"{COMBINED_STATS_DATA_PATH}/openhands/gpt-4o-mini",                    # OpenHands
            f"{COMBINED_STATS_DATA_PATH}/openhands/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/openhands/qwen3-32b",    
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/gpt-4o-mini",                    # SWE-Agent
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/qwen3-32b"
        ]
    for log in COMBINED_STAT_DIRS:
        df = pd.read_json(f"{log}/combined_stats.json") 
        df = df.T
        df['instance_id'] = df.index

        t, tdf = token_efficiency_auc(df, AUC_UPPER_BOUND_JSON_PATH)
        c, cdf = cost_efficiency_auc(df, log, AUC_UPPER_BOUND_JSON_PATH)
        cpu, cpudf = cpu_efficiency_auc(df, AUC_UPPER_BOUND_JSON_PATH)
        gpu, gpudf = gpu_efficiency_auc(df, AUC_UPPER_BOUND_JSON_PATH)

        if "llama" in log:
            print(f"{log.split('/')[-1]}\t: tokens: {t},\t cost: {c},\t cpu: {cpu},\t gpu: {gpu}")
        else:
            print(f"{log.split('/')[-1]}\t\t: tokens: {t},\t cost: {c},\t cpu: {cpu},\t gpu: {gpu}")
        
    return gpudf
        
# %%
def _plot_with_upper_bounds():
    import matplotlib.pyplot as plt

    COMBINED_STAT_DIRS = [
            f"{COMBINED_STATS_DATA_PATH}/acr/gpt-4o-mini",                          # ACR
            f"{COMBINED_STATS_DATA_PATH}/acr/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/acr/qwen3-32b",
            f"{COMBINED_STATS_DATA_PATH}/agentless/gpt-4o-mini",                    # Agentless
            f"{COMBINED_STATS_DATA_PATH}/agentless/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/agentless/qwen3-32b", 
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/gpt4omini",                 # Agentless-Mini
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/qwen3-32b",
            f"{COMBINED_STATS_DATA_PATH}/openhands/gpt-4o-mini",                    # OpenHands
            f"{COMBINED_STATS_DATA_PATH}/openhands/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/openhands/qwen3-32b",    
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/gpt-4o-mini",                    # SWE-Agent
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/qwen3-32b"
        ]

    for log in COMBINED_STAT_DIRS:
        df = pd.read_json(f"{log}/combined_stats.json") 
        df = df.T
        df['instance_id'] = df.index
        df['total_tokens'] = df['input_tokens'] + df['output_tokens']

        # tokens
        # df = df.sort_values(by='total_tokens', ascending=True)
        # df['resolved'] = df['resolved'].astype(int)
        # df['cumsum_resolved'] = df['resolved'].cumsum()
        # df['total_tokens'] = df['total_tokens'].cumsum()
        # plt.plot(df['total_tokens'], df['cumsum_resolved'])
        # ax = plt.gca()
        # ax.set_xscale("log", base=10)
        # plt.title('total tokens vs. resolve rate')
        # plt.grid()

        # cpu
        # df['resolved'] = df['resolved'].astype(int)
        # df = df.sort_values(by='cpu_time', ascending=True)
        # df['cumsum_cpu_time'] = df['cpu_time'] .cumsum()
        # df['cumsum_resolved'] = df['resolved'].cumsum()
        # plt.plot(df['cumsum_cpu_time'], df['cumsum_resolved'])
        # ax = plt.gca()
        # ax.set_xscale("log", base=10)
        # plt.title('cpu time vs. resolve rate')
        # plt.grid()


        # cost
        # _, cdf = cost_efficiency_auc(df, f"{log}/combined_stats.json", AUC_UPPER_BOUND_JSON_PATH)
        # cdf['cumsum_cost'] = cdf['total_cost'].cumsum()
        # plt.plot(cdf['cumsum_cost'], cdf['cumsum_resolved'])
        # ax = plt.gca()
        # ax.set_xscale("log", base=10)
        # plt.title('Cost vs. resolve rate')
        # plt.grid()


        # gpu time
        df['resolved'] = df['resolved'].astype(int)
        df = df.sort_values(by='gpu_time', ascending=True)
        df['cumsum_gpu_time'] = df['gpu_time'].cumsum()
        df['cumsum_resolved'] = df['resolved'].cumsum()
        plt.plot(df['cumsum_gpu_time'], df['cumsum_resolved'])
        ax = plt.gca()
        ax.set_xscale("log", base=10)
        plt.title('nim vs. resolve rate')
        plt.grid()

    

# %%
if __name__ == "__main_":

    # Running this main function will generate upper bounds of AUC metrics and save them into ../constants/auc_upper_bounds.json

    # Provide paths to dirs containing combined_stats.json
    COMBINED_STAT_DIRS = [
            f"{COMBINED_STATS_DATA_PATH}/acr/gpt-4o-mini",                          # ACR
            f"{COMBINED_STATS_DATA_PATH}/acr/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/acr/qwen3-32b",
            f"{COMBINED_STATS_DATA_PATH}/agentless/gpt-4o-mini",                    # Agentless
            f"{COMBINED_STATS_DATA_PATH}/agentless/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/agentless/qwen3-32b", 
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/gpt4omini",                 # Agentless-Mini
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/agentless-mini/qwen3-32b",
            f"{COMBINED_STATS_DATA_PATH}/openhands/gpt-4o-mini",                    # OpenHands
            f"{COMBINED_STATS_DATA_PATH}/openhands/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/openhands/qwen3-32b",    
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/gpt-4o-mini",                    # SWE-Agent
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/llama33-70b-inst-turbo",
            f"{COMBINED_STATS_DATA_PATH}/swe-agent/qwen3-32b"
        ]

    # %% calculate upper bounds (deprecated)
    upper_bounds = {}
    upper_bounds['num_samples'] = 50 # hardcoded to the num samples in kirill-vas/SWE-bench_Verified_micro on HF
    for metric in ['token', 'cost', 'cpu', 'gpu', 'resolved']:
        upper_bounds[metric] = _get_metric_auc_upper_bound(logs=COMBINED_STAT_DIRS,
                                                           metric=metric,
                                                           margin=0.0)
        
    write_json(AUC_UPPER_BOUND_JSON_PATH, upper_bounds)

