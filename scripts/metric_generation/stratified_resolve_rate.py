"""Generates resolve rate stratified by the total number of tokens used"""

import json
import pandas as pd

def load_and_summarize_data(json_files, token_thresholds):
    # Storage for all summaries
    all_summaries = []

    # Iterate over each JSON file to compute summary statistics
    for json_file in json_files:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        entries = []
        for key, value in data.items():
            total_tokens = value['input_tokens'] + value['output_tokens']
            entries.append({
                "ID": key,
                "Input Tokens": value['input_tokens'],
                "Output Tokens": value['output_tokens'],
                "Total Tokens": total_tokens,
                "Resolved": value['resolved']
            })

        df = pd.DataFrame(entries)

        # Calculate mean statistics
        mean_input_tokens = df["Input Tokens"].mean()
        mean_output_tokens = df["Output Tokens"].mean()
        mean_total_tokens = df["Total Tokens"].mean()
        overall_resolve_rate = df["Resolved"].mean()
    
        # Initialize summary with overall stats
        summary = {
            "JSON File": json_file,
            "Mean Input Tokens": mean_input_tokens,
            "Mean Output Tokens": mean_output_tokens,
            "Mean Total Tokens": mean_total_tokens,
            "Overall Resolve Rate": overall_resolve_rate
        }

        # Compute resolve rates under each token threshold
        total_entries_count = len(df)
        for threshold in token_thresholds:
            resolved_under_threshold = df[(df["Total Tokens"] <= threshold) & (df["Resolved"])].shape[0]
            resolve_rate_under_threshold = resolved_under_threshold / total_entries_count if total_entries_count > 0 else None
            summary[f"Resolve Rate <= {threshold}"] = resolve_rate_under_threshold
        
        # Append result to summaries
        all_summaries.append(summary)

    # Convert summaries to a pandas DataFrame for tabular visualization
    summary_df = pd.DataFrame(all_summaries)
    print("Summary Table:")
    print(summary_df.to_string(index=False))  # Print DataFrame as formatted table without index

# Example usage
# NOTE: paths are to combined_stats.json files; can be absolute or relative depending on where this script is located
# Example here for agentless-mini scaffold
json_files = [
    "agentless-mini/gpt4omini/combined_stats.json",
    "agentless-mini/llama33-70b-inst-turbo/combined_stats.json",
    "agentless-mini/qwen3-32b/combined_stats.json",
]
token_thresholds = [100000, 250000, 500000, 1000000, 2000000]

load_and_summarize_data(json_files, token_thresholds)
