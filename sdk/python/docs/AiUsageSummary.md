# AiUsageSummary


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**fallback_runs** | **int** |  | 
**last_run_at** | **datetime** |  | [optional] 
**org_id** | **int** |  | 
**total_completion_tokens** | **int** |  | 
**total_cost_estimate** | **float** | Sum of per-run cost estimates (NULL when a run&#39;s model has no known price). &#x60;None&#x60; when no run had a cost estimate. | [optional] 
**total_prompt_tokens** | **int** |  | 
**total_runs** | **int** |  | 
**total_tokens** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.ai_usage_summary import AiUsageSummary

# TODO update the JSON string below
json = "{}"
# create an instance of AiUsageSummary from a JSON string
ai_usage_summary_instance = AiUsageSummary.from_json(json)
# print the JSON string representation of the object
print(AiUsageSummary.to_json())

# convert the object into a dict
ai_usage_summary_dict = ai_usage_summary_instance.to_dict()
# create an instance of AiUsageSummary from a dict
ai_usage_summary_from_dict = AiUsageSummary.from_dict(ai_usage_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


