# AiRunRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**completion_tokens** | **int** |  | 
**cost_estimate** | **float** |  | [optional] 
**created_at** | **datetime** |  | 
**fallback_reason** | **str** |  | [optional] 
**id** | **int** |  | 
**kind** | **str** |  | 
**model** | **str** |  | [optional] 
**org_id** | **int** |  | 
**prompt_tokens** | **int** |  | 
**total_tokens** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.ai_run_read import AiRunRead

# TODO update the JSON string below
json = "{}"
# create an instance of AiRunRead from a JSON string
ai_run_read_instance = AiRunRead.from_json(json)
# print the JSON string representation of the object
print(AiRunRead.to_json())

# convert the object into a dict
ai_run_read_dict = ai_run_read_instance.to_dict()
# create an instance of AiRunRead from a dict
ai_run_read_from_dict = AiRunRead.from_dict(ai_run_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


